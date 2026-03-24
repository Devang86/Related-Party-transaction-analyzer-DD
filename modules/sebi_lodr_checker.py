"""
modules/sebi_lodr_checker.py — KKC RPT Analyzer
Module 4: SEBI LODR Regulation 23 Checker
SEBI (Listing Obligations and Disclosure Requirements) Regulations 2015
Regulation 23 as amended by SEBI circular dated 9 November 2021
(effective 1 April 2022)

Applicability: Listed companies ONLY.
Returns applicable=False for Unlisted, NBFC-UL, NBFC-ML, NBFC-BL, Bank.

Returns the standard module result dict defined in CLAUDE.md.
"""

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from typing import Optional

import config
from modules.entity_matcher          import COL_MATCHED_NAME, COL_RELATIONSHIP, COL_IS_RP
from modules.transaction_classifier  import COL_TXN_NATURE, COL_PERIOD

# ─── Client types where this module applies ───────────────────────────────────
APPLICABLE_CLIENT_TYPES = {"Listed Company"}

# ─── Output column names ──────────────────────────────────────────────────────
COL_AGGREGATE_AMT       = "aggregate_amount_rs"
COL_MATERIALITY_THR     = "materiality_threshold_rs"
COL_MATERIALITY_BASIS   = "materiality_basis"
COL_IS_MATERIAL         = "is_material"
COL_EXCEEDS_100CR       = "exceeds_100cr_enhanced"   # individual txn > Rs.100 Cr
COL_APPROVAL_STATUS     = "approval_status"
COL_STATUS              = "sebi_status"
COL_STATUS_COLOR        = "status_color"

# Status labels
STATUS_MATERIAL     = "Material RPT — Shareholder Approval Required"
STATUS_BELOW_LIMIT  = "Below Materiality — Audit Committee Approval Sufficient"
STATUS_ENHANCED     = "Enhanced Disclosure Required (txn > Rs.100 Cr)"

# Approval labels
APPROVAL_SHAREHOLDER  = "Shareholder Ordinary Resolution Required"
APPROVAL_AUDIT_COMM   = "Audit Committee Prior Approval Required"

# Checklist verification states
CHECKLIST_COMPLIANT     = "Compliant"
CHECKLIST_NOT_COMPLIANT = "Not Compliant"
CHECKLIST_NOT_VERIFIED  = "Not Verified"


# ─── Indian number formatting ─────────────────────────────────────────────────

def fmt_cr(amount_rs: float) -> str:
    """Format rupee amount as 'Rs. X.XX Cr'."""
    return f"Rs. {amount_rs / 1_00_00_000:,.2f} Cr"

def fmt_pct(pct: float) -> str:
    return f"{pct:.1f}%"


# ─── Materiality threshold computation ───────────────────────────────────────

def compute_materiality_threshold(consolidated_turnover_rs: float) -> tuple[float, str]:
    """
    Compute SEBI Reg 23 materiality threshold.
    Post-2022 amendment: lower of Rs.1,000 crore OR 10% of consolidated turnover.

    Args:
        consolidated_turnover_rs: Annual consolidated turnover in rupees.

    Returns:
        Tuple of (threshold_rupees, basis_description_string).
    """
    abs_limit = config.SEBI_MATERIAL_RPT_ABS
    pct_limit = consolidated_turnover_rs * config.SEBI_MATERIAL_RPT_PCT
    threshold = min(abs_limit, pct_limit)

    basis = (
        f"Lower of {fmt_cr(abs_limit)} (absolute) or "
        f"10% of Consolidated Turnover ({fmt_cr(pct_limit)}) "
        f"= {fmt_cr(threshold)}"
    )
    return threshold, basis


# ─── Core SEBI LODR analysis ──────────────────────────────────────────────────

def run_sebi_analysis(
    classified_df: pd.DataFrame,
    consolidated_turnover_rs: float,
) -> pd.DataFrame:
    """
    Aggregate RPTs by related party and test against SEBI Reg 23 materiality.

    Per Reg 23: all transactions with a related party are aggregated for the
    financial year (across all transaction types) before testing materiality.

    Args:
        classified_df: Classified RPT DataFrame (confirmed RPs, from Module 2).
        consolidated_turnover_rs: Annual consolidated turnover in rupees.

    Returns:
        DataFrame with one row per RP containing materiality assessment.
    """
    net_col = "_net_amount"
    df = classified_df.copy()
    if net_col not in df.columns:
        df[net_col] = (
            df.get("debit_amount",  pd.Series(0, index=df.index)).fillna(0)
            + df.get("credit_amount", pd.Series(0, index=df.index)).fillna(0)
        )

    materiality_thr, mat_basis = compute_materiality_threshold(consolidated_turnover_rs)
    enhanced_thr = config.SEBI_ENHANCED_DISCLOSURE_ABS

    # Aggregate all transactions per RP (Reg 23 tests cumulative annual aggregate)
    agg = (
        df.groupby([COL_MATCHED_NAME, COL_RELATIONSHIP], dropna=False)
        .agg(
            aggregate_amount_rs =(net_col,        "sum"),
            transaction_count   =(net_col,        "count"),
            largest_txn_rs      =(net_col,        "max"),
            nature_count        =(COL_TXN_NATURE, "nunique"),
            transaction_natures =(COL_TXN_NATURE,
                                  lambda x: ", ".join(sorted(x.dropna().unique()))),
        )
        .reset_index()
    )
    agg.columns = [
        "rp_name", "relationship", "aggregate_amount_rs",
        "transaction_count", "largest_txn_rs",
        "nature_count", "transaction_natures",
    ]

    agg[COL_MATERIALITY_THR]   = materiality_thr
    agg[COL_MATERIALITY_BASIS] = mat_basis
    agg["utilisation_pct"]     = agg["aggregate_amount_rs"] / materiality_thr * 100

    agg[COL_IS_MATERIAL]   = agg["aggregate_amount_rs"] >= materiality_thr
    agg[COL_EXCEEDS_100CR] = agg["largest_txn_rs"]       >= enhanced_thr

    statuses, approvals, colours = [], [], []
    for _, row in agg.iterrows():
        if row[COL_IS_MATERIAL]:
            statuses.append(STATUS_MATERIAL)
            approvals.append(APPROVAL_SHAREHOLDER)
            colours.append(config.RISK_RED)
        elif row[COL_EXCEEDS_100CR]:
            statuses.append(STATUS_ENHANCED)
            approvals.append(APPROVAL_AUDIT_COMM)
            colours.append(config.RISK_ORANGE)
        else:
            statuses.append(STATUS_BELOW_LIMIT)
            approvals.append(APPROVAL_AUDIT_COMM)
            colours.append(config.KKC_GREEN)

    agg[COL_STATUS]          = statuses
    agg[COL_APPROVAL_STATUS] = approvals
    agg[COL_STATUS_COLOR]    = colours

    # Formatted display columns (Indian crore format)
    agg["Aggregate Amount"]      = agg["aggregate_amount_rs"].apply(fmt_cr)
    agg["Materiality Threshold"] = agg[COL_MATERIALITY_THR].apply(fmt_cr)
    agg["Utilisation"]           = agg["utilisation_pct"].apply(fmt_pct)
    agg["Largest Single Txn"]    = agg["largest_txn_rs"].apply(fmt_cr)

    order_map = {STATUS_MATERIAL: 0, STATUS_ENHANCED: 1, STATUS_BELOW_LIMIT: 2}
    agg["_sort"] = agg[COL_STATUS].map(order_map).fillna(3)
    agg = agg.sort_values(["_sort", "aggregate_amount_rs"], ascending=[True, False])
    return agg.drop(columns=["_sort"]).reset_index(drop=True)


# ─── SEBI Reg 23 Compliance Checklist ────────────────────────────────────────

def build_reg23_checklist(
    analysis_df: pd.DataFrame,
    has_material_rpts: bool,
    has_subsidiary_rpts: bool = False,
) -> pd.DataFrame:
    """
    Build the 14-point SEBI Regulation 23 compliance checklist DataFrame.

    All items default to 'Not Verified' — auditor updates status during fieldwork.
    Context-aware items are pre-set to 'Not Applicable' where appropriate.

    Args:
        analysis_df:         SEBI analysis result from run_sebi_analysis().
        has_material_rpts:   Whether any material RPTs were found.
        has_subsidiary_rpts: Whether RPTs with subsidiaries exist in data.

    Returns:
        DataFrame with columns: #, Requirement, Reference, Status, Notes.
    """
    enhanced_count = int(analysis_df[COL_EXCEEDS_100CR].sum()) if not analysis_df.empty else 0

    items = [
        {
            "#": 1,
            "Requirement": "RPT policy adopted by the Board and published on the company's website",
            "Reference":   "Reg 23(1)",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       "Verify RPT policy document and website publication date.",
        },
        {
            "#": 2,
            "Requirement": "All RPTs placed before Audit Committee for prior approval before entering into the transaction",
            "Reference":   "Reg 23(2)",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       "Verify Audit Committee minutes for each RPT identified in the GL analysis.",
        },
        {
            "#": 3,
            "Requirement": "Omnibus approval obtained where required for repetitive/anticipated RPTs",
            "Reference":   "Reg 23(3)",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       "Verify omnibus approval covers all repetitive transactions; check value limits and validity period.",
        },
        {
            "#": 4,
            "Requirement": (
                "Material RPTs placed before shareholders for approval by ordinary resolution"
                if has_material_rpts else
                "Material RPTs — shareholder approval not applicable (no material RPTs found this period)"
            ),
            "Reference":   "Reg 23(4)",
            "Status":      CHECKLIST_NOT_VERIFIED if has_material_rpts else "Not Applicable",
            "Notes":       (
                "Verify shareholder resolution text, meeting notice, and voting results. "
                "Confirm related parties did not vote."
                if has_material_rpts else
                "No RPTs exceed materiality threshold — shareholder approval not required."
            ),
        },
        {
            "#": 5,
            "Requirement": (
                "RPTs with subsidiaries — Audit Committee of the relevant subsidiary also approved"
                if has_subsidiary_rpts else
                "RPTs with subsidiaries — subsidiary Audit Committee approval not applicable"
            ),
            "Reference":   "Reg 23(2) r/w SEBI circular Nov 2021",
            "Status":      CHECKLIST_NOT_VERIFIED if has_subsidiary_rpts else "Not Applicable",
            "Notes":       (
                "Verify subsidiary Audit Committee minutes for all RPTs between listed entity and its subsidiaries."
                if has_subsidiary_rpts else
                "No subsidiary RPTs identified in the data."
            ),
        },
        {
            "#": 6,
            "Requirement": "Related parties abstained from voting on shareholder resolutions approving RPTs",
            "Reference":   "Reg 23(4) proviso",
            "Status":      CHECKLIST_NOT_VERIFIED if has_material_rpts else "Not Applicable",
            "Notes":       (
                "Verify voting pattern in shareholder meeting minutes — related parties must not vote on RPT resolutions."
                if has_material_rpts else
                "Not applicable — no shareholder approval required this period."
            ),
        },
        {
            "#": 7,
            "Requirement": (
                "Half-yearly disclosure of material modifications to RPTs filed with stock exchanges "
                "within 15 days of end of each half-year"
            ),
            "Reference":   "Reg 23(9)",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       (
                "Verify BSE/NSE filings for H1 (ending 30 Sep) and H2 (ending 31 Mar). "
                "Filing must include party name, nature, value, and approval status."
            ),
        },
        {
            "#": 8,
            "Requirement": (
                "Annual RPT disclosures included in Annual Report — "
                "Corporate Governance Report (Schedule V Part C)"
            ),
            "Reference":   "Reg 34(3) r/w Schedule V",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       (
                "Verify Annual Report CG section includes: RPT policy link, "
                "details of all material RPTs, and justification of arm's length pricing."
            ),
        },
        {
            "#": 9,
            "Requirement": (
                "Transactions between the listed entity's subsidiary and third parties "
                "that benefit the listed entity — captured as RPTs of the listed entity "
                "(expanded scope effective April 2022)"
            ),
            "Reference":   "SEBI circular 9 Nov 2021 — expanded RPT definition",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       (
                "Review subsidiary GL transactions for back-to-back contracts, "
                "pass-through arrangements, or guarantees that benefit the listed entity "
                "or its other related parties."
            ),
        },
        {
            "#": 10,
            "Requirement": (
                "Related party definition used by the company aligned with post-April 2022 "
                "SEBI amendment — broader than Ind AS 24 definition"
            ),
            "Reference":   "Reg 2(1)(zb) as amended",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       (
                "SEBI post-2022 definition includes: promoter group entities; "
                "entities where KMP/promoter holds >= 20% equity. "
                "Verify RP Master includes these entities."
            ),
        },
        {
            "#": 11,
            "Requirement": (
                "Existing material RPTs reviewed by Audit Committee for annual renewal / continuation"
                if has_material_rpts else
                "Annual renewal of material RPTs — not applicable (no material RPTs)"
            ),
            "Reference":   "Reg 23(2A)",
            "Status":      CHECKLIST_NOT_VERIFIED if has_material_rpts else "Not Applicable",
            "Notes":       (
                "Verify Audit Committee minutes contain annual review and re-approval "
                "of all ongoing material RPT contracts."
                if has_material_rpts else
                "Not applicable — no material RPTs identified."
            ),
        },
        {
            "#": 12,
            "Requirement": (
                f"Individual RPTs exceeding Rs.100 crore — enhanced disclosure "
                f"made in half-yearly stock exchange filing"
                f" ({enhanced_count} RPT(s) identified above this threshold)"
                if enhanced_count else
                "Individual RPTs exceeding Rs.100 crore — enhanced disclosure "
                "(no transactions above Rs.100 Cr identified)"
            ),
            "Reference":   "SEBI circular — enhanced disclosure",
            "Status":      CHECKLIST_NOT_VERIFIED if enhanced_count else "Not Applicable",
            "Notes":       (
                f"{enhanced_count} transaction group(s) have single transactions >= Rs.100 Cr. "
                "Verify enhanced item-level disclosure in half-yearly filing."
                if enhanced_count else
                "No individual transactions exceed Rs.100 Cr."
            ),
        },
        {
            "#": 13,
            "Requirement": (
                "RPT policy reviewed and updated to reflect current year changes "
                "(new subsidiaries, KMP changes, promoter group changes)"
            ),
            "Reference":   "Reg 23(1)",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       (
                "Verify board resolution or Audit Committee minutes approving "
                "the updated RPT policy for the current financial year."
            ),
        },
        {
            "#": 14,
            "Requirement": (
                "Compliance officer / CFO certification for RPT approval process "
                "completed as per internal RPT policy"
            ),
            "Reference":   "Internal governance — SEBI best practice",
            "Status":      CHECKLIST_NOT_VERIFIED,
            "Notes":       (
                "Verify sign-off documentation in RPT approval workflow. "
                "Confirm no RPT was entered into without Audit Committee approval."
            ),
        },
    ]

    return pd.DataFrame(items)[["#", "Requirement", "Reference", "Status", "Notes"]]


# ─── Plotly chart ─────────────────────────────────────────────────────────────

def build_chart(analysis_df: pd.DataFrame, materiality_thr: float) -> Optional[go.Figure]:
    """
    Horizontal bar: each RP's aggregate vs materiality threshold (dashed line).
    Colour: red = material, orange = enhanced disclosure, green = compliant.
    """
    if analysis_df.empty:
        return None

    df = analysis_df.copy().sort_values("aggregate_amount_rs")
    df["label"] = df["rp_name"].str[:30]
    df["agg_cr"] = df["aggregate_amount_rs"] / 1_00_00_000
    mat_cr       = materiality_thr / 1_00_00_000

    fig = go.Figure()

    fig.add_trace(go.Bar(
        name="Aggregate RPT Amount",
        y=df["label"],
        x=df["agg_cr"],
        orientation="h",
        marker_color=df[COL_STATUS_COLOR].tolist(),
        text=df["Aggregate Amount"],
        textposition="inside",
        insidetextanchor="middle",
        textfont=dict(color="white", size=11),
    ))

    fig.add_vline(
        x=mat_cr,
        line_width=2,
        line_dash="dash",
        line_color=config.RISK_RED,
        annotation_text=f"Materiality<br>{fmt_cr(materiality_thr)}",
        annotation_position="top right",
        annotation_font_color=config.RISK_RED,
        annotation_font_size=11,
    )

    fig.update_layout(
        title="SEBI Reg 23 — RP Aggregate Amount vs Materiality Threshold",
        xaxis_title="Aggregate Amount (Rs. Crore)",
        plot_bgcolor="white",
        margin=dict(l=20, r=80, t=60, b=20),
        height=max(300, len(df) * 65 + 120),
    )
    return fig


# ─── Module entry point ───────────────────────────────────────────────────────

def run(
    classified_df: pd.DataFrame,
    consolidated_turnover_rs: float,
    client_type: str = "Listed Company",
) -> dict:
    """
    Module 4 entry point — SEBI LODR Regulation 23 Checker.

    SKIPPED (applicable=False) for: Unlisted Company, NBFC-UL, NBFC-ML, NBFC-BL, Bank.

    Args:
        classified_df:            Classified RPT DataFrame from Module 2.
        consolidated_turnover_rs: Annual consolidated turnover in rupees.
        client_type:              Client type from sidebar dropdown.

    Returns:
        Standard module result dict as specified in CLAUDE.md.
    """
    # ── Applicability gate ──────────────────────────────────────────────────
    if client_type not in APPLICABLE_CLIENT_TYPES:
        return _not_applicable(
            f"SEBI LODR Regulation 23 is NOT applicable to '{client_type}'. "
            "This module applies to Listed Companies only."
        )

    if classified_df is None or classified_df.empty:
        return _not_applicable("No classified RPT data provided. Run Module 2 first.")

    if consolidated_turnover_rs <= 0:
        return _not_applicable(
            "Annual Consolidated Turnover must be entered in the sidebar "
            "to compute the SEBI Reg 23 materiality threshold."
        )

    # ── Run analysis ────────────────────────────────────────────────────────
    analysis_df = run_sebi_analysis(classified_df, consolidated_turnover_rs)

    materiality_thr, mat_basis = compute_materiality_threshold(consolidated_turnover_rs)

    material_df = analysis_df[analysis_df[COL_IS_MATERIAL]   == True].copy()
    enhanced_df = analysis_df[analysis_df[COL_EXCEEDS_100CR] == True].copy()

    material_count = len(material_df)
    enhanced_count = len(enhanced_df)
    total_rps      = len(analysis_df)

    subsidiary_keywords = ["subsidiary", "fellow subsidiary"]
    has_subsidiary_rpts = bool(
        analysis_df["relationship"].str.lower()
        .str.contains("|".join(subsidiary_keywords), na=False)
        .any()
    )

    checklist_df = build_reg23_checklist(
        analysis_df,
        has_material_rpts   = material_count > 0,
        has_subsidiary_rpts = has_subsidiary_rpts,
    )

    # ── Risk rating ──────────────────────────────────────────────────────────
    if material_count > 0:
        risk = "High"
    elif enhanced_count > 0:
        risk = "Medium"
    else:
        risk = "Low"

    # ── Key findings ─────────────────────────────────────────────────────────
    key_findings = [
        f"SEBI Reg 23 applicable — client type: {client_type}.",
        f"Materiality threshold: {mat_basis}.",
        f"{total_rps} related {'party' if total_rps == 1 else 'parties'} assessed.",
    ]
    if material_count:
        mat_names = ", ".join(material_df["rp_name"].tolist())
        key_findings.append(
            f"MATERIAL RPTs: {material_count} RP(s) exceed the materiality threshold — "
            f"Shareholder Ordinary Resolution required. Parties: {mat_names}."
        )
        for _, r in material_df.iterrows():
            key_findings.append(
                f"  {r['rp_name']}: {r['Aggregate Amount']} "
                f"({r['Utilisation']} of threshold {r['Materiality Threshold']})."
            )
    else:
        key_findings.append(
            "No RPTs exceed the materiality threshold. "
            "Audit Committee prior approval is sufficient for all RPTs."
        )
    if enhanced_count:
        key_findings.append(
            f"{enhanced_count} RPT(s) contain individual transactions > Rs.100 Cr — "
            "enhanced disclosure required in half-yearly stock exchange filing."
        )
    not_verified = int((checklist_df["Status"] == CHECKLIST_NOT_VERIFIED).sum())
    key_findings.append(
        f"SEBI Reg 23 checklist: {len(checklist_df)} items — "
        f"{not_verified} require auditor verification."
    )

    return {
        "module_name":        "SEBI LODR Checker",
        "applicable":         True,
        "flagged_df":         material_df,
        "summary_df":         analysis_df,
        "flag_count":         material_count,
        "population_count":   total_rps,
        "flag_pct":           round(material_count / total_rps * 100, 1) if total_rps else 0,
        "risk_rating":        risk,
        "key_findings":       key_findings,
        "chart":              build_chart(analysis_df, materiality_thr),
        "checklist":          checklist_df.to_dict(orient="records"),
        # Extra outputs
        "analysis_df":        analysis_df,
        "material_df":        material_df,
        "enhanced_df":        enhanced_df,
        "checklist_df":       checklist_df,
        "materiality_thr_rs": materiality_thr,
        "materiality_basis":  mat_basis,
    }


def _not_applicable(reason: str) -> dict:
    """Return a standard 'not applicable' result dict."""
    return {
        "module_name":        "SEBI LODR Checker",
        "applicable":         False,
        "flagged_df":         pd.DataFrame(),
        "summary_df":         pd.DataFrame(),
        "flag_count":         0,
        "population_count":   0,
        "flag_pct":           0.0,
        "risk_rating":        "N/A",
        "key_findings":       [reason],
        "chart":              None,
        "checklist":          None,
        "analysis_df":        pd.DataFrame(),
        "material_df":        pd.DataFrame(),
        "enhanced_df":        pd.DataFrame(),
        "checklist_df":       pd.DataFrame(),
        "materiality_thr_rs": 0,
        "materiality_basis":  "",
    }
