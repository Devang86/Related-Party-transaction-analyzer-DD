"""
modules/rbi_checker.py — KKC RPT Analyzer
Module 5: RBI NBFC Checker
RBI Master Direction — NBFC (Systemically Important Non-Deposit Taking Company
and Deposit Taking Company) Directions, 2016
RBI Master Direction on NBFCs — Scale Based Regulation (SBR), 2023

Applicability: NBFC-UL, NBFC-ML, NBFC-BL ONLY.
Returns applicable=False for Listed Company, Unlisted Company, Bank.

Tests:
  (a) Single related-party exposure vs capital limit
  (b) Group (aggregate) exposure vs group capital limit
  (c) Director loan register — Section 20A of RBI Act

Exposure = Loans + Investments + Guarantees (outstanding balance,
computed as net of debit and credit on loan/investment/guarantee natures).

Returns the standard module result dict defined in CLAUDE.md.
"""

import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from typing import Optional

import config
from modules.entity_matcher          import COL_MATCHED_NAME, COL_RELATIONSHIP, COL_IS_RP
from modules.transaction_classifier  import COL_TXN_NATURE

# ─── Client types where this module applies ───────────────────────────────────
APPLICABLE_CLIENT_TYPES = {"NBFC-UL", "NBFC-ML", "NBFC-BL"}

# ─── Exposure transaction nature buckets ─────────────────────────────────────
LOAN_NATURES = {
    "Loans Given", "Loans Taken", "Advances Given", "Advances Received",
}
INVESTMENT_NATURES = {
    "Investment Made (Equity)",
}
GUARANTEE_NATURES = {
    "Guarantees Given", "Guarantees Received",
}
DEPOSIT_NATURES = {
    "Deposits Placed", "Security Deposits",
}
ALL_EXPOSURE_NATURES = LOAN_NATURES | INVESTMENT_NATURES | GUARANTEE_NATURES | DEPOSIT_NATURES

# Director / KMP relationship types (Section 20A applies)
DIRECTOR_RELATIONSHIPS = {
    "KMP - Managing Director",
    "KMP - Whole Time Director",
    "KMP - CFO",
    "KMP - Company Secretary",
    "KMP - Other Key Managerial Personnel",
    "Relative of KMP",
    "Entity controlled by KMP",
    "Entity controlled by relative of KMP",
}

# ─── Output column names ──────────────────────────────────────────────────────
COL_LOAN_EXPOSURE    = "loan_exposure_rs"
COL_INV_EXPOSURE     = "investment_exposure_rs"
COL_GUAR_EXPOSURE    = "guarantee_exposure_rs"
COL_TOTAL_EXPOSURE   = "total_exposure_rs"
COL_CAPITAL_BASE     = "capital_base_rs"        # Tier I (UL) or Owned Funds (ML/BL)
COL_SINGLE_LIMIT_RS  = "single_rp_limit_rs"
COL_SINGLE_LIMIT_PCT = "single_rp_limit_pct"
COL_UTILISATION_PCT  = "utilisation_pct"
COL_SINGLE_BREACH    = "single_rp_breach"
COL_GROUP_NAME       = "rp_group"
COL_GROUP_EXPOSURE   = "group_total_exposure_rs"
COL_GROUP_LIMIT_RS   = "group_limit_rs"
COL_GROUP_BREACH     = "group_breach"
COL_IS_DIRECTOR      = "is_director_related"
COL_STATUS           = "rbi_status"
COL_STATUS_COLOR     = "status_color"

# Status labels
STATUS_SINGLE_BREACH = "BREACH — Single RP Limit Exceeded"
STATUS_GROUP_BREACH  = "BREACH — Group Exposure Limit Exceeded"
STATUS_BOTH_BREACH   = "BREACH — Both Single and Group Limits Exceeded"
STATUS_COMPLIANT     = "Compliant"
STATUS_BL_ARMLENGTH  = "NBFC-BL — No Cap; Arm's Length Review Required"


# ─── Indian number formatting ─────────────────────────────────────────────────

def fmt_cr(amount_rs: float) -> str:
    """Format rupee amount as 'Rs. X.XX Cr'."""
    if pd.isna(amount_rs) or amount_rs is None:
        return "—"
    return f"Rs. {float(amount_rs) / 1_00_00_000:,.2f} Cr"

def fmt_pct(pct: float) -> str:
    if pd.isna(pct):
        return "—"
    return f"{float(pct):.1f}%"


# ─── Limit computation ────────────────────────────────────────────────────────

def compute_limits(
    nbfc_category: str,
    tier1_capital_rs: float,
    owned_funds_rs: float,
) -> dict:
    """
    Compute single-RP and group exposure limits based on NBFC category.

    Args:
        nbfc_category:    "NBFC-UL", "NBFC-ML", or "NBFC-BL".
        tier1_capital_rs: Tier I Capital in rupees (used for NBFC-UL).
        owned_funds_rs:   Owned Funds in rupees (used for NBFC-ML / NBFC-BL).

    Returns:
        Dict with keys: single_limit_rs, group_limit_rs, capital_base_rs,
                        capital_base_label, single_pct, group_pct.
    """
    if nbfc_category == "NBFC-UL":
        capital_base    = tier1_capital_rs
        capital_label   = "Tier I Capital"
        single_pct      = config.RBI_UL_SINGLE_RP_PCT
        group_pct       = config.RBI_UL_GROUP_RP_PCT
    elif nbfc_category == "NBFC-ML":
        capital_base    = owned_funds_rs
        capital_label   = "Owned Funds"
        single_pct      = config.RBI_ML_SINGLE_RP_PCT
        group_pct       = config.RBI_ML_GROUP_RP_PCT
    else:  # NBFC-BL
        capital_base    = owned_funds_rs
        capital_label   = "Owned Funds"
        single_pct      = None   # No hard cap for BL
        group_pct       = None

    single_limit = capital_base * single_pct if single_pct is not None else None
    group_limit  = capital_base * group_pct  if group_pct  is not None else None

    return {
        "single_limit_rs":  single_limit,
        "group_limit_rs":   group_limit,
        "capital_base_rs":  capital_base,
        "capital_base_label": capital_label,
        "single_pct":       single_pct,
        "group_pct":        group_pct,
    }


# ─── Exposure aggregation ────────────────────────────────────────────────────

def _net_outstanding(group: pd.DataFrame) -> float:
    """
    Compute net outstanding exposure from a group of GL rows.
    For loans given: debit = disbursement (increases exposure),
                     credit = repayment (reduces exposure).
    Net = sum(debit) - sum(credit) floored at 0.
    """
    dr = float(group.get("debit_amount",  pd.Series(0)).fillna(0).sum())
    cr = float(group.get("credit_amount", pd.Series(0)).fillna(0).sum())
    return max(0.0, dr - cr)


def aggregate_exposures(
    classified_df: pd.DataFrame,
    rp_master_df:  Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """
    Aggregate net outstanding exposure per RP, broken down by:
        loan_exposure, investment_exposure, guarantee_exposure, total_exposure.

    Also attaches group information from RP master if available.

    Args:
        classified_df: Classified RPT DataFrame (confirmed RPs, from Module 2).
        rp_master_df:  RP Master DataFrame (used to attach rp_group if present).

    Returns:
        Aggregated exposure DataFrame, one row per RP.
    """
    df = classified_df.copy()

    # Keep only exposure-type transactions
    exposure_df = df[df[COL_TXN_NATURE].isin(ALL_EXPOSURE_NATURES)].copy()

    if exposure_df.empty:
        # No exposure transactions — return skeleton
        return pd.DataFrame(columns=[
            "rp_name", "relationship", COL_LOAN_EXPOSURE,
            COL_INV_EXPOSURE, COL_GUAR_EXPOSURE, COL_TOTAL_EXPOSURE,
            COL_GROUP_NAME, COL_IS_DIRECTOR,
        ])

    results = []
    for rp_name, rp_group in exposure_df.groupby(COL_MATCHED_NAME, dropna=False):
        rel = rp_group[COL_RELATIONSHIP].iloc[0] if COL_RELATIONSHIP in rp_group else ""

        loan_rows  = rp_group[rp_group[COL_TXN_NATURE].isin(LOAN_NATURES)]
        inv_rows   = rp_group[rp_group[COL_TXN_NATURE].isin(INVESTMENT_NATURES)]
        guar_rows  = rp_group[rp_group[COL_TXN_NATURE].isin(GUARANTEE_NATURES)]
        dep_rows   = rp_group[rp_group[COL_TXN_NATURE].isin(DEPOSIT_NATURES)]

        loan_exp  = _net_outstanding(loan_rows)
        inv_exp   = _net_outstanding(inv_rows)
        guar_exp  = _net_outstanding(guar_rows)
        dep_exp   = _net_outstanding(dep_rows)
        total_exp = loan_exp + inv_exp + guar_exp + dep_exp

        is_director = str(rel) in DIRECTOR_RELATIONSHIPS

        results.append({
            "rp_name":                rp_name,
            "relationship":           rel,
            COL_LOAN_EXPOSURE:        loan_exp,
            COL_INV_EXPOSURE:         inv_exp,
            COL_GUAR_EXPOSURE:        guar_exp,
            "deposit_exposure_rs":    dep_exp,
            COL_TOTAL_EXPOSURE:       total_exp,
            COL_IS_DIRECTOR:          is_director,
        })

    agg = pd.DataFrame(results)

    # Attach group name from RP master if available
    if rp_master_df is not None and "rp_group" in rp_master_df.columns:
        group_map = rp_master_df.set_index("rp_name")["rp_group"].to_dict()
        agg[COL_GROUP_NAME] = agg["rp_name"].map(group_map).fillna(agg["rp_name"])
    else:
        # Default: each RP is its own group (no group-level testing unless explicit)
        agg[COL_GROUP_NAME] = agg["rp_name"]

    return agg.reset_index(drop=True)


# ─── Limit testing ────────────────────────────────────────────────────────────

def test_exposure_limits(
    exposure_df: pd.DataFrame,
    limits: dict,
    nbfc_category: str,
) -> pd.DataFrame:
    """
    Apply single-RP and group-RP exposure limit tests to the aggregated exposure DataFrame.

    Adds columns: single_rp_limit_rs, utilisation_pct, single_rp_breach,
                  group_total_exposure_rs, group_limit_rs, group_breach,
                  rbi_status, status_color.

    Args:
        exposure_df:    Aggregated exposure DataFrame from aggregate_exposures().
        limits:         Dict from compute_limits().
        nbfc_category:  "NBFC-UL", "NBFC-ML", or "NBFC-BL".

    Returns:
        exposure_df with limit test columns appended.
    """
    df = exposure_df.copy()

    single_limit = limits["single_limit_rs"]
    group_limit  = limits["group_limit_rs"]
    cap_base     = limits["capital_base_rs"]

    df[COL_CAPITAL_BASE]    = cap_base
    df[COL_SINGLE_LIMIT_RS] = single_limit if single_limit is not None else np.nan
    df[COL_SINGLE_LIMIT_PCT]= limits["single_pct"] if limits["single_pct"] else np.nan

    # Utilisation
    if single_limit and single_limit > 0:
        df[COL_UTILISATION_PCT] = df[COL_TOTAL_EXPOSURE] / single_limit * 100
    else:
        df[COL_UTILISATION_PCT] = np.nan

    # Single-RP breach
    if single_limit is not None:
        df[COL_SINGLE_BREACH] = df[COL_TOTAL_EXPOSURE] > single_limit
    else:
        df[COL_SINGLE_BREACH] = False  # NBFC-BL — no hard cap

    # Group exposure: aggregate by rp_group
    if COL_GROUP_NAME in df.columns:
        group_totals = (
            df.groupby(COL_GROUP_NAME)[COL_TOTAL_EXPOSURE]
            .sum()
            .rename(COL_GROUP_EXPOSURE)
        )
        df = df.join(group_totals, on=COL_GROUP_NAME)
    else:
        df[COL_GROUP_EXPOSURE] = df[COL_TOTAL_EXPOSURE]

    df[COL_GROUP_LIMIT_RS] = group_limit if group_limit is not None else np.nan

    if group_limit is not None:
        df[COL_GROUP_BREACH] = df[COL_GROUP_EXPOSURE] > group_limit
    else:
        df[COL_GROUP_BREACH] = False

    # Status and colour
    statuses, colours = [], []
    for _, row in df.iterrows():
        s_breach = bool(row.get(COL_SINGLE_BREACH, False))
        g_breach = bool(row.get(COL_GROUP_BREACH,  False))

        if nbfc_category == "NBFC-BL":
            statuses.append(STATUS_BL_ARMLENGTH)
            colours.append(config.RISK_BLUE)
        elif s_breach and g_breach:
            statuses.append(STATUS_BOTH_BREACH)
            colours.append(config.RISK_RED)
        elif s_breach:
            statuses.append(STATUS_SINGLE_BREACH)
            colours.append(config.RISK_RED)
        elif g_breach:
            statuses.append(STATUS_GROUP_BREACH)
            colours.append(config.RISK_ORANGE)
        else:
            statuses.append(STATUS_COMPLIANT)
            colours.append(config.KKC_GREEN)

    df[COL_STATUS]       = statuses
    df[COL_STATUS_COLOR] = colours

    # Formatted display columns
    df["Total Exposure"]      = df[COL_TOTAL_EXPOSURE].apply(fmt_cr)
    df["Loan Exposure"]       = df[COL_LOAN_EXPOSURE].apply(fmt_cr)
    df["Investment Exposure"] = df[COL_INV_EXPOSURE].apply(fmt_cr)
    df["Guarantee Exposure"]  = df[COL_GUAR_EXPOSURE].apply(fmt_cr)
    df["Single RP Limit"]     = df[COL_SINGLE_LIMIT_RS].apply(fmt_cr)
    df["Group Exposure"]      = df[COL_GROUP_EXPOSURE].apply(fmt_cr)
    df["Group Limit"]         = df[COL_GROUP_LIMIT_RS].apply(fmt_cr)
    df["Utilisation %"]       = df[COL_UTILISATION_PCT].apply(fmt_pct)

    # Sort: both breach → single breach → group breach → compliant
    sort_order = {
        STATUS_BOTH_BREACH:  0,
        STATUS_SINGLE_BREACH:1,
        STATUS_GROUP_BREACH: 2,
        STATUS_COMPLIANT:    3,
        STATUS_BL_ARMLENGTH: 4,
    }
    df["_sort"] = df[COL_STATUS].map(sort_order).fillna(5)
    df = df.sort_values(["_sort", COL_TOTAL_EXPOSURE], ascending=[True, False])
    return df.drop(columns=["_sort"]).reset_index(drop=True)


# ─── Director loan register ───────────────────────────────────────────────────

def build_director_loan_register(
    classified_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Extract all loan/advance/guarantee transactions where the counterparty
    is a director or KMP-related entity.

    Section 20A of the RBI Act: No NBFC shall grant loans/advances to, or
    invest in shares of, its directors or their relatives without board approval.

    Args:
        classified_df: Classified RPT DataFrame from Module 2.

    Returns:
        DataFrame of director-related transactions for the register.
    """
    if classified_df.empty:
        return pd.DataFrame()

    # Filter to director/KMP relationships
    dir_mask = classified_df[COL_RELATIONSHIP].isin(DIRECTOR_RELATIONSHIPS)
    # AND exposure-type transactions
    exp_mask = classified_df[COL_TXN_NATURE].isin(ALL_EXPOSURE_NATURES)

    dir_rows = classified_df[dir_mask & exp_mask].copy()
    if dir_rows.empty:
        return pd.DataFrame(columns=[
            "voucher_date", "voucher_no", "ledger_name",
            COL_MATCHED_NAME, COL_RELATIONSHIP, COL_TXN_NATURE,
            "debit_amount", "credit_amount", "_net_amount",
        ])

    keep = [
        c for c in [
            "voucher_date", "voucher_no", "ledger_name",
            COL_MATCHED_NAME, COL_RELATIONSHIP, COL_TXN_NATURE,
            "narration", "debit_amount", "credit_amount", "_net_amount",
        ]
        if c in dir_rows.columns
    ]
    return dir_rows[keep].sort_values(
        "voucher_date" if "voucher_date" in dir_rows.columns else dir_rows.columns[0]
    ).reset_index(drop=True)


# ─── Plotly chart ─────────────────────────────────────────────────────────────

def build_chart(
    tested_df: pd.DataFrame,
    single_limit: Optional[float],
    group_limit:  Optional[float],
) -> Optional[go.Figure]:
    """
    Horizontal grouped bar: total exposure per RP with single-limit and
    group-limit reference lines.
    """
    if tested_df.empty:
        return None

    df = tested_df.copy().sort_values(COL_TOTAL_EXPOSURE)
    df["label"]  = df["rp_name"].str[:28]
    df["exp_cr"] = df[COL_TOTAL_EXPOSURE] / 1_00_00_000

    fig = go.Figure()

    # Loan / Investment / Guarantee stacked bars
    for col, name, colour in [
        (COL_LOAN_EXPOSURE,  "Loans",       "#4472C4"),
        (COL_INV_EXPOSURE,   "Investments", "#ED7D31"),
        (COL_GUAR_EXPOSURE,  "Guarantees",  "#A9D18E"),
    ]:
        vals = df[col] / 1_00_00_000
        if vals.sum() > 0:
            fig.add_trace(go.Bar(
                name=name,
                y=df["label"],
                x=vals,
                orientation="h",
                marker_color=colour,
                opacity=0.85,
            ))

    # Single RP limit line
    if single_limit:
        sl_cr = single_limit / 1_00_00_000
        fig.add_vline(
            x=sl_cr,
            line_width=2, line_dash="dash", line_color=config.RISK_RED,
            annotation_text=f"Single RP Limit<br>{fmt_cr(single_limit)}",
            annotation_position="top",
            annotation_font_color=config.RISK_RED,
            annotation_font_size=10,
        )

    # Group limit line
    if group_limit:
        gl_cr = group_limit / 1_00_00_000
        fig.add_vline(
            x=gl_cr,
            line_width=2, line_dash="dot", line_color=config.RISK_ORANGE,
            annotation_text=f"Group Limit<br>{fmt_cr(group_limit)}",
            annotation_position="bottom right",
            annotation_font_color=config.RISK_ORANGE,
            annotation_font_size=10,
        )

    fig.update_layout(
        title="RBI NBFC — RP Exposure vs Limit (Rs. Crore)",
        xaxis_title="Exposure (Rs. Crore)",
        barmode="stack",
        plot_bgcolor="white",
        margin=dict(l=20, r=100, t=60, b=20),
        height=max(320, len(df) * 65 + 130),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


# ─── Module entry point ───────────────────────────────────────────────────────

def run(
    classified_df:   pd.DataFrame,
    nbfc_category:   str,
    tier1_capital_rs: float = 0,
    owned_funds_rs:  float  = 0,
    rp_master_df:    Optional[pd.DataFrame] = None,
    client_type:     str    = "NBFC-ML",
) -> dict:
    """
    Module 5 entry point — RBI NBFC Checker.

    SKIPPED for: Listed Company, Unlisted Company, Bank.

    Args:
        classified_df:    Classified RPT DataFrame from Module 2.
        nbfc_category:    "NBFC-UL", "NBFC-ML", or "NBFC-BL".
        tier1_capital_rs: Tier I Capital in rupees (required for NBFC-UL).
        owned_funds_rs:   Owned Funds in rupees (required for NBFC-ML / BL).
        rp_master_df:     Optional RP Master (used to read rp_group column).
        client_type:      Client type from sidebar (applicability gate).

    Returns:
        Standard module result dict as specified in CLAUDE.md.
    """
    # ── Applicability gate ──────────────────────────────────────────────────
    if client_type not in APPLICABLE_CLIENT_TYPES:
        return _not_applicable(
            f"RBI NBFC norms do NOT apply to '{client_type}'. "
            "This module applies to NBFC-UL, NBFC-ML, and NBFC-BL only."
        )

    if classified_df is None or classified_df.empty:
        return _not_applicable("No classified RPT data provided. Run Module 2 first.")

    # Validate capital inputs
    if nbfc_category == "NBFC-UL" and tier1_capital_rs <= 0:
        return _not_applicable(
            "Tier I Capital must be entered in the sidebar for NBFC-UL limit testing."
        )
    if nbfc_category in {"NBFC-ML", "NBFC-BL"} and owned_funds_rs <= 0:
        return _not_applicable(
            "Owned Funds must be entered in the sidebar for NBFC-ML / NBFC-BL limit testing."
        )

    # ── Compute limits ───────────────────────────────────────────────────────
    limits = compute_limits(nbfc_category, tier1_capital_rs, owned_funds_rs)

    # ── Aggregate exposures ──────────────────────────────────────────────────
    exposure_df = aggregate_exposures(classified_df, rp_master_df)

    if exposure_df.empty:
        return _not_applicable(
            "No exposure-type transactions (loans, investments, guarantees) "
            "found in the RPT data."
        )

    # ── Test limits ──────────────────────────────────────────────────────────
    tested_df = test_exposure_limits(exposure_df, limits, nbfc_category)

    # ── Director loan register ───────────────────────────────────────────────
    director_register_df = build_director_loan_register(classified_df)

    # ── Summaries ────────────────────────────────────────────────────────────
    single_breach_df = tested_df[tested_df[COL_SINGLE_BREACH] == True].copy()
    group_breach_df  = tested_df[tested_df[COL_GROUP_BREACH]  == True].copy()
    total_rps        = len(tested_df)
    single_breach_n  = len(single_breach_df)
    group_breach_n   = len(tested_df[
        (tested_df[COL_GROUP_BREACH] == True) & (tested_df[COL_SINGLE_BREACH] == False)
    ])
    director_loan_n  = len(director_register_df)

    flag_count = single_breach_n + group_breach_n

    # ── Risk rating ──────────────────────────────────────────────────────────
    if single_breach_n > 0:
        risk = "High"
    elif group_breach_n > 0 or director_loan_n > 0:
        risk = "Medium"
    elif nbfc_category == "NBFC-BL":
        risk = "Low"
    else:
        risk = "Low"

    # ── Key findings ─────────────────────────────────────────────────────────
    cap_label = limits["capital_base_label"]
    cap_base  = limits["capital_base_rs"]
    sl        = limits["single_limit_rs"]
    gl        = limits["group_limit_rs"]

    key_findings = [
        f"RBI NBFC norms applicable — category: {nbfc_category}.",
        f"Capital base ({cap_label}): {fmt_cr(cap_base)}.",
    ]

    if sl:
        key_findings.append(
            f"Single RP exposure limit: {fmt_pct(limits['single_pct'] * 100)} of {cap_label} = {fmt_cr(sl)}."
        )
    if gl:
        key_findings.append(
            f"Group exposure limit: {fmt_pct(limits['group_pct'] * 100)} of {cap_label} = {fmt_cr(gl)}."
        )
    if nbfc_category == "NBFC-BL":
        key_findings.append(
            "NBFC-BL: No specific quantitative cap. All exposures flagged for arm's length review."
        )

    key_findings.append(
        f"{total_rps} related {'party' if total_rps == 1 else 'parties'} with exposure transactions assessed."
    )

    if single_breach_n:
        names = ", ".join(single_breach_df["rp_name"].tolist())
        key_findings.append(
            f"SINGLE RP BREACH: {single_breach_n} RP(s) exceed the single-party limit "
            f"({fmt_cr(sl)}). Parties: {names}."
        )
        for _, r in single_breach_df.iterrows():
            key_findings.append(
                f"  {r['rp_name']}: Total exposure {r['Total Exposure']} "
                f"({r['Utilisation %']} of limit)."
            )
    else:
        key_findings.append(f"No single-RP exposure breaches detected.")

    grp_only = tested_df[
        (tested_df[COL_GROUP_BREACH] == True) & (tested_df[COL_SINGLE_BREACH] == False)
    ]
    if not grp_only.empty:
        groups = ", ".join(grp_only[COL_GROUP_NAME].unique().tolist())
        key_findings.append(
            f"GROUP EXPOSURE BREACH: Group(s) {groups} exceed the group limit "
            f"({fmt_cr(gl)})."
        )
        for grp, grp_rows in grp_only.groupby(COL_GROUP_NAME):
            grp_total = grp_rows[COL_TOTAL_EXPOSURE].sum()
            members   = ", ".join(grp_rows["rp_name"].tolist())
            key_findings.append(
                f"  Group '{grp}': Members = {members}; "
                f"Combined exposure = {fmt_cr(grp_total)} vs limit {fmt_cr(gl)}."
            )

    if director_loan_n:
        key_findings.append(
            f"DIRECTOR LOAN REGISTER: {director_loan_n} transaction(s) involve "
            "directors / KMP-related entities — verify Section 20A compliance "
            "and board approval documentation."
        )
    else:
        key_findings.append("No director-related loan/investment transactions identified.")

    return {
        "module_name":        "RBI NBFC Checker",
        "applicable":         True,
        "flagged_df":         single_breach_df,
        "summary_df":         tested_df,
        "flag_count":         flag_count,
        "population_count":   total_rps,
        "flag_pct":           round(flag_count / total_rps * 100, 1) if total_rps else 0,
        "risk_rating":        risk,
        "key_findings":       key_findings,
        "chart":              build_chart(tested_df, sl, gl),
        "checklist":          None,
        # Extra outputs
        "tested_df":          tested_df,
        "single_breach_df":   single_breach_df,
        "group_breach_df":    group_breach_df,
        "director_register_df": director_register_df,
        "limits":             limits,
        "nbfc_category":      nbfc_category,
    }


def _not_applicable(reason: str) -> dict:
    """Return a standard 'not applicable' result dict."""
    return {
        "module_name":          "RBI NBFC Checker",
        "applicable":           False,
        "flagged_df":           pd.DataFrame(),
        "summary_df":           pd.DataFrame(),
        "flag_count":           0,
        "population_count":     0,
        "flag_pct":             0.0,
        "risk_rating":          "N/A",
        "key_findings":         [reason],
        "chart":                None,
        "checklist":            None,
        "tested_df":            pd.DataFrame(),
        "single_breach_df":     pd.DataFrame(),
        "group_breach_df":      pd.DataFrame(),
        "director_register_df": pd.DataFrame(),
        "limits":               {},
        "nbfc_category":        "",
    }
