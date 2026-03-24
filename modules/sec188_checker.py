"""
modules/sec188_checker.py — KKC RPT Analyzer
Module 3: Section 188 Checker
Companies Act 2013 — Section 188 read with Rule 15 of Companies
(Meetings of Board and its Powers) Rules, 2014

Tests aggregated RPT amounts per RP per transaction category against
the applicable Section 188 approval thresholds.

Applicable to: All companies (Listed, Unlisted, NBFC, Bank).
Returns the standard module result dict defined in CLAUDE.md.
"""

import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from typing import Optional

import config
from modules.transaction_classifier import COL_TXN_NATURE, COL_PERIOD
from modules.entity_matcher import COL_MATCHED_NAME, COL_RELATIONSHIP, COL_IS_RP

# ─── Output column names ──────────────────────────────────────────────────────
COL_SEC188_CATEGORY   = "sec188_category"       # Section 188 bucket name
COL_THRESHOLD_BASIS   = "threshold_basis"       # "10% of Turnover" etc.
COL_THRESHOLD_AMT     = "threshold_amount"      # computed threshold in Rs
COL_AGGREGATE_AMT     = "aggregate_amount"      # total RPT amount for RP × category
COL_UTILISATION_PCT   = "utilisation_pct"       # aggregate / threshold × 100
COL_EXCESS_AMT        = "excess_amount"         # aggregate - threshold (0 if no breach)
COL_APPROVAL_REQUIRED = "approval_required"     # "Board" / "Shareholder" / "Compliant"
COL_STATUS            = "sec188_status"         # "Compliant" / "Warning" / "Breach"
COL_STATUS_COLOR      = "status_color"          # hex colour for Excel/UI

# Status labels
STATUS_COMPLIANT = "Compliant"
STATUS_WARNING   = "Warning (>75% of limit)"
STATUS_BREACH    = "Breach — Shareholder Approval Required"

# Approval labels
APPROVAL_COMPLIANT   = "Board Approval Sufficient"
APPROVAL_SHAREHOLDER = "Shareholder Ordinary Resolution Required"
APPROVAL_BOARD       = "Board Approval Required"

# ─── Section 188 category mapping ────────────────────────────────────────────
# Maps classifier transaction natures → Section 188 legal category.
# One nature can only belong to one Section 188 bucket.

SEC188_CATEGORY_MAP: dict[str, str] = {
    # Goods & Services bucket — threshold: lower of 10% turnover or ₹100 Cr
    "Sale of Goods":                      "Goods & Services",
    "Purchase of Goods":                  "Goods & Services",
    "Sale of Services":                   "Goods & Services",
    "Purchase / Availing of Services":    "Goods & Services",
    "Reimbursement of Expenses":          "Goods & Services",
    # Property bucket — threshold: lower of 10% net worth or ₹100 Cr
    "Sale of Fixed Assets / Property":    "Property",
    "Purchase of Fixed Assets / Property":"Property",
    "Lease / Rent Paid":                  "Property",
    "Lease / Rent Received":              "Property",
    # Loans / Guarantees bucket — reference to Section 186 limits
    "Loans Given":                        "Loans & Guarantees",
    "Loans Taken":                        "Loans & Guarantees",
    "Guarantees Given":                   "Loans & Guarantees",
    "Guarantees Received":                "Loans & Guarantees",
    "Deposits Placed":                    "Loans & Guarantees",
    "Security Deposits":                  "Loans & Guarantees",
    "Advances Given":                     "Loans & Guarantees",
    "Advances Received":                  "Loans & Guarantees",
    # KMP Remuneration — monthly limit of ₹2.5 lakh
    "Remuneration to KMP":                "Office / Place of Profit",
    "Commission / Sitting Fees":          "Office / Place of Profit",
    # Investment / Dividend — informational only (no Sec 188 threshold)
    "Investment Made (Equity)":           "Investment",
    "Dividend Received":                  "Investment",
    "Dividend Paid":                      "Investment",
    # Interest — informational (flows from loan category)
    "Interest Paid on Loans":             "Interest (Ref: Loan Category)",
    "Interest Received on Loans":         "Interest (Ref: Loan Category)",
    # Catch-all
    "Other Financial Transactions":       "Other",
}

# Categories where a quantitative threshold can be computed
QUANTITATIVE_CATEGORIES = {
    "Goods & Services",
    "Property",
    "Loans & Guarantees",
    "Office / Place of Profit",
}


# ─── Indian number formatting ─────────────────────────────────────────────────

def _to_cr(amount_rs: float) -> float:
    """Convert rupees to crores."""
    return amount_rs / 1_00_00_000

def fmt_cr(amount_rs: float) -> str:
    """
    Format a rupee amount as Indian crore string.
    e.g. 5_00_00_000 → 'Rs. 5.00 Cr'
    """
    cr = _to_cr(amount_rs)
    return f"Rs. {cr:,.2f} Cr"

def fmt_pct(pct: float) -> str:
    """Format a percentage with 1 decimal place."""
    return f"{pct:.1f}%"


# ─── Threshold computation ────────────────────────────────────────────────────

def compute_threshold(
    category: str,
    turnover_rs: float,
    net_worth_rs: float,
) -> tuple[float, str]:
    """
    Compute the Section 188 approval threshold for a given category.

    Args:
        category:     Section 188 category (from SEC188_CATEGORY_MAP values).
        turnover_rs:  Annual turnover in rupees.
        net_worth_rs: Net worth in rupees.

    Returns:
        Tuple of (threshold_in_rupees, basis_description_string).
        Returns (None, description) for informational-only categories.
    """
    if category == "Goods & Services":
        pct_limit = turnover_rs * config.SEC188_GOODS_SERVICES_PCT
        abs_limit = config.SEC188_GOODS_SERVICES_ABS
        threshold = min(pct_limit, abs_limit)
        basis = (
            f"Lower of 10% of Turnover ({fmt_cr(pct_limit)}) "
            f"or {fmt_cr(abs_limit)} → {fmt_cr(threshold)}"
        )
        return threshold, basis

    elif category == "Property":
        pct_limit = net_worth_rs * config.SEC188_PROPERTY_PCT
        abs_limit = config.SEC188_PROPERTY_ABS
        threshold = min(pct_limit, abs_limit)
        basis = (
            f"Lower of 10% of Net Worth ({fmt_cr(pct_limit)}) "
            f"or {fmt_cr(abs_limit)} → {fmt_cr(threshold)}"
        )
        return threshold, basis

    elif category == "Loans & Guarantees":
        # Governed by Section 186 — we flag all for information; no hard threshold here
        return None, "Refer to Section 186 limits (60% of paid-up + free reserves or 100% of free reserves, whichever higher)"

    elif category == "Office / Place of Profit":
        # Monthly limit — annualise for comparison
        monthly_limit = config.SEC188_OFFICE_PROFIT_MONTHLY
        annual_limit  = monthly_limit * 12
        basis = (
            f"Monthly remuneration limit: {fmt_cr(monthly_limit)} p.m. "
            f"(Annualised: {fmt_cr(annual_limit)})"
        )
        return annual_limit, basis

    else:
        return None, "Informational — no Section 188 quantitative threshold"


# ─── Status assignment ────────────────────────────────────────────────────────

def _assign_status(
    aggregate: float,
    threshold: Optional[float],
) -> tuple[str, str, float, float, str]:
    """
    Assign compliance status, approval requirement, utilisation %, excess amount,
    and display colour.

    Returns:
        (status, approval_required, utilisation_pct, excess_amount, colour_hex)
    """
    if threshold is None:
        # No numeric threshold — informational only
        return (
            STATUS_COMPLIANT,
            "Refer to applicable limit",
            0.0,
            0.0,
            config.RISK_BLUE,
        )

    utilisation = (aggregate / threshold * 100) if threshold > 0 else 0.0
    excess      = max(0.0, aggregate - threshold)

    if aggregate > threshold:
        return (
            STATUS_BREACH,
            APPROVAL_SHAREHOLDER,
            utilisation,
            excess,
            config.RISK_RED,
        )
    elif aggregate >= threshold * config.SEC188_WARNING_PCT:
        return (
            STATUS_WARNING,
            APPROVAL_BOARD,
            utilisation,
            excess,
            config.RISK_ORANGE,
        )
    else:
        return (
            STATUS_COMPLIANT,
            APPROVAL_COMPLIANT,
            utilisation,
            0.0,
            config.KKC_GREEN,
        )


# ─── Core Section 188 analysis ───────────────────────────────────────────────

def run_sec188_analysis(
    classified_df: pd.DataFrame,
    turnover_rs: float,
    net_worth_rs: float,
) -> pd.DataFrame:
    """
    Aggregate RPTs into Section 188 categories and test against thresholds.

    Args:
        classified_df: Classified RPT DataFrame (output of transaction_classifier).
                       Must have: matched_rp_name, transaction_nature, _net_amount.
        turnover_rs:   Annual turnover in rupees (entered by auditor in UI).
        net_worth_rs:  Net worth in rupees.

    Returns:
        DataFrame with one row per RP × Section 188 Category, with all
        threshold, utilisation, status, and approval columns populated.
    """
    net_col = "_net_amount"
    if net_col not in classified_df.columns:
        classified_df = classified_df.copy()
        classified_df[net_col] = (
            classified_df.get("debit_amount",  pd.Series(0)).fillna(0)
            + classified_df.get("credit_amount", pd.Series(0)).fillna(0)
        )

    # Map each row to a Section 188 category
    df = classified_df.copy()
    df[COL_SEC188_CATEGORY] = df[COL_TXN_NATURE].map(SEC188_CATEGORY_MAP).fillna("Other")

    # Aggregate: RP × Section 188 category
    agg = (
        df.groupby([COL_MATCHED_NAME, COL_SEC188_CATEGORY, COL_RELATIONSHIP], dropna=False)
        .agg(
            aggregate_amount =(net_col, "sum"),
            transaction_count=(net_col, "count"),
            largest_txn      =(net_col, "max"),
        )
        .reset_index()
    )
    agg.columns = [
        "rp_name", COL_SEC188_CATEGORY, "relationship",
        "aggregate_amount_rs", "transaction_count", "largest_txn_rs",
    ]

    # Compute threshold and status per row
    thresholds, bases, utilisations, excesses = [], [], [], []
    statuses, approvals, colours = [], [], []

    for _, row in agg.iterrows():
        threshold, basis = compute_threshold(
            row[COL_SEC188_CATEGORY], turnover_rs, net_worth_rs
        )
        status, approval, util_pct, excess, colour = _assign_status(
            row["aggregate_amount_rs"], threshold
        )
        thresholds.append(threshold)
        bases.append(basis)
        utilisations.append(util_pct)
        excesses.append(excess)
        statuses.append(status)
        approvals.append(approval)
        colours.append(colour)

    agg[COL_THRESHOLD_BASIS]   = bases
    agg[COL_THRESHOLD_AMT]     = thresholds           # None for Sec 186 ref categories
    agg[COL_UTILISATION_PCT]   = utilisations
    agg[COL_EXCESS_AMT]        = excesses
    agg[COL_STATUS]            = statuses
    agg[COL_APPROVAL_REQUIRED] = approvals
    agg[COL_STATUS_COLOR]      = colours

    # Formatted display columns (Indian crore format)
    agg["Aggregate Amount"]    = agg["aggregate_amount_rs"].apply(fmt_cr)
    agg["Threshold"]           = agg[COL_THRESHOLD_AMT].apply(
        lambda x: fmt_cr(x) if pd.notna(x) and x is not None else "Refer Sec 186"
    )
    agg["Utilisation"]         = agg[COL_UTILISATION_PCT].apply(
        lambda x: fmt_pct(x) if x > 0 else "—"
    )
    agg["Excess Amount"]       = agg[COL_EXCESS_AMT].apply(
        lambda x: fmt_cr(x) if x > 0 else "—"
    )

    # Sort: Breach first, then Warning, then others
    sort_order = {STATUS_BREACH: 0, STATUS_WARNING: 1, STATUS_COMPLIANT: 2}
    agg["_sort"] = agg[COL_STATUS].map(sort_order).fillna(3)
    agg = agg.sort_values(["_sort", "aggregate_amount_rs"], ascending=[True, False])
    agg = agg.drop(columns=["_sort"]).reset_index(drop=True)

    return agg


# ─── Breach and warning summaries ────────────────────────────────────────────

def get_breach_df(analysis_df: pd.DataFrame) -> pd.DataFrame:
    """Return only the breach rows (status = Breach)."""
    return analysis_df[analysis_df[COL_STATUS] == STATUS_BREACH].copy()

def get_warning_df(analysis_df: pd.DataFrame) -> pd.DataFrame:
    """Return only the warning rows (75–100% of threshold)."""
    return analysis_df[analysis_df[COL_STATUS] == STATUS_WARNING].copy()


# ─── Plotly chart ─────────────────────────────────────────────────────────────

def build_chart(analysis_df: pd.DataFrame) -> Optional[go.Figure]:
    """
    Horizontal grouped bar: aggregate amount vs threshold per RP × category
    for all quantitative categories. Colour-coded by status.
    """
    quant_df = analysis_df[
        (analysis_df[COL_SEC188_CATEGORY].isin(QUANTITATIVE_CATEGORIES))
        & (analysis_df[COL_THRESHOLD_AMT].notna())
    ].copy()

    if quant_df.empty:
        return None

    quant_df["label"] = quant_df["rp_name"].str[:25] + " / " + quant_df[COL_SEC188_CATEGORY]
    quant_df["agg_cr"]       = quant_df["aggregate_amount_rs"] / 1_00_00_000
    quant_df["threshold_cr"] = quant_df[COL_THRESHOLD_AMT]    / 1_00_00_000

    fig = go.Figure()

    # Threshold line (background reference bars in light grey)
    fig.add_trace(go.Bar(
        name="Threshold",
        y=quant_df["label"],
        x=quant_df["threshold_cr"],
        orientation="h",
        marker_color="rgba(128,130,133,0.25)",
        marker_line_color=config.KKC_GREY,
        marker_line_width=1,
        text=quant_df["Threshold"],
        textposition="outside",
    ))

    # Actual aggregate — colour by status
    bar_colours = quant_df[COL_STATUS_COLOR].tolist()
    fig.add_trace(go.Bar(
        name="Aggregate RPT Amount",
        y=quant_df["label"],
        x=quant_df["agg_cr"],
        orientation="h",
        marker_color=bar_colours,
        text=quant_df["Aggregate Amount"],
        textposition="inside",
        insidetextanchor="middle",
        textfont=dict(color="white", size=11),
    ))

    fig.update_layout(
        title="Section 188 Threshold Testing — Aggregate vs Limit (Rs. Crore)",
        barmode="overlay",
        plot_bgcolor="white",
        xaxis_title="Amount (Rs. Crore)",
        yaxis=dict(autorange="reversed"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
        margin=dict(l=20, r=60, t=60, b=20),
        height=max(300, len(quant_df) * 70),
    )
    return fig


# ─── Module entry point ───────────────────────────────────────────────────────

def run(
    classified_df: pd.DataFrame,
    turnover_rs:   float,
    net_worth_rs:  float,
    client_type:   str = "Listed Company",
) -> dict:
    """
    Module 3 entry point — Section 188 Checker.
    Applicable to all company types.

    Args:
        classified_df: RPT DataFrame from transaction_classifier (confirmed RPs only).
        turnover_rs:   Annual turnover in rupees.
        net_worth_rs:  Net worth in rupees.
        client_type:   Client type string (for display only — Sec 188 applies to all).

    Returns:
        Standard module result dict as specified in CLAUDE.md.
    """
    if classified_df is None or classified_df.empty:
        return _not_applicable("No classified RPT data provided. Run Module 2 first.")

    if turnover_rs <= 0 or net_worth_rs <= 0:
        return _not_applicable(
            "Annual Turnover and Net Worth must be entered in the sidebar "
            "to compute Section 188 thresholds."
        )

    analysis_df  = run_sec188_analysis(classified_df, turnover_rs, net_worth_rs)
    breach_df    = get_breach_df(analysis_df)
    warning_df   = get_warning_df(analysis_df)

    breach_count  = len(breach_df)
    warning_count = len(warning_df)
    total_rps     = analysis_df["rp_name"].nunique()

    # Risk rating
    if breach_count > 0:
        risk = "High"
    elif warning_count > 0:
        risk = "Medium"
    else:
        risk = "Low"

    # Key findings
    key_findings = [
        f"Section 188 analysis completed for {total_rps} related parties.",
        f"Thresholds: Goods & Services = {fmt_cr(min(turnover_rs * 0.10, config.SEC188_GOODS_SERVICES_ABS))} | "
        f"Property = {fmt_cr(min(net_worth_rs * 0.10, config.SEC188_PROPERTY_ABS))}.",
    ]
    if breach_count:
        breach_names = ", ".join(breach_df["rp_name"].tolist())
        key_findings.append(
            f"BREACH: {breach_count} RP-category combination(s) exceed the threshold — "
            f"Shareholder approval required. Parties: {breach_names}."
        )
    if warning_count:
        warn_names = ", ".join(warning_df["rp_name"].tolist())
        key_findings.append(
            f"WARNING: {warning_count} RP-category combination(s) are between 75%–100% of limit — "
            f"monitor closely. Parties: {warn_names}."
        )
    if breach_count == 0 and warning_count == 0:
        key_findings.append("All RPTs are within Section 188 thresholds. Board approval sufficient.")

    return {
        "module_name":      "Section 188 Checker",
        "applicable":       True,
        "flagged_df":       breach_df,
        "summary_df":       analysis_df,
        "flag_count":       breach_count,
        "population_count": len(analysis_df),
        "flag_pct":         round(breach_count / len(analysis_df) * 100, 1) if len(analysis_df) else 0,
        "risk_rating":      risk,
        "key_findings":     key_findings,
        "chart":            build_chart(analysis_df),
        "checklist":        None,
        # Extra outputs
        "analysis_df":      analysis_df,
        "breach_df":        breach_df,
        "warning_df":       warning_df,
        "turnover_rs":      turnover_rs,
        "net_worth_rs":     net_worth_rs,
    }


def _not_applicable(reason: str) -> dict:
    """Return a standard 'not applicable' result dict."""
    return {
        "module_name":      "Section 188 Checker",
        "applicable":       False,
        "flagged_df":       pd.DataFrame(),
        "summary_df":       pd.DataFrame(),
        "flag_count":       0,
        "population_count": 0,
        "flag_pct":         0.0,
        "risk_rating":      "N/A",
        "key_findings":     [reason],
        "chart":            None,
        "checklist":        None,
        "analysis_df":      pd.DataFrame(),
        "breach_df":        pd.DataFrame(),
        "warning_df":       pd.DataFrame(),
        "turnover_rs":      0,
        "net_worth_rs":     0,
    }
