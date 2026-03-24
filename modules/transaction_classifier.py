"""
modules/transaction_classifier.py — KKC RPT Analyzer
Module 2: Transaction Classifier
SA 550.15 — Understanding RPTs

Classifies each confirmed RPT by transaction nature using voucher_type
and narration keyword analysis, aggregates by RP × Nature × Period,
and flags poor-quality narrations.

Returns the standard module result dict defined in CLAUDE.md.
"""

import re
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from typing import Optional

import config
from modules.entity_matcher import COL_MATCHED_NAME, COL_RELATIONSHIP, COL_IS_RP

# ─── Output column names ──────────────────────────────────────────────────────
COL_TXN_NATURE    = "transaction_nature"
COL_NATURE_SOURCE = "nature_source"       # "Auto" or "Manual Override"
COL_NARR_QUALITY  = "narration_quality"   # "Good", "Poor"
COL_PERIOD        = "period"              # e.g. "Apr-2024"
COL_NET_AMOUNT    = "_net_amount"         # carried from entity_matcher if present

# Nature source labels
SOURCE_AUTO     = "Auto"
SOURCE_MANUAL   = "Manual Override"
SOURCE_FALLBACK = "Unclassified"

# Narration quality labels
NARR_GOOD = "Good"
NARR_POOR = "Poor — Requires Follow-up"

# ─── Generic / poor-quality narration patterns ────────────────────────────────
# If a narration matches ONLY these words it is considered poor quality
GENERIC_NARRATION_TOKENS = {
    "being", "entry", "journal", "jv", "transfer", "amount",
    "payment", "receipt", "misc", "miscellaneous", "other",
    "transaction", "txn", "contra", "by", "to", "from",
    "as per", "per", "n/a", "na", "nil", "none", "",
}

# Minimum meaningful word count after removing generic tokens
NARR_MIN_MEANINGFUL_WORDS = 2


# ─── Helper utilities ─────────────────────────────────────────────────────────

def _safe_str(val) -> str:
    """Return a clean lowercase string, empty string if null."""
    if pd.isna(val) or val is None:
        return ""
    return str(val).strip().lower()


def _net_amount(row: pd.Series) -> float:
    """Total monetary movement for the row (debit + credit absolute)."""
    d = float(row.get("debit_amount",  0) or 0)
    c = float(row.get("credit_amount", 0) or 0)
    return d + c


def _derive_period(date_val) -> str:
    """
    Convert a date value to a 'Mon-YYYY' period label.
    Returns 'Unknown' if date cannot be parsed.
    """
    try:
        dt = pd.to_datetime(date_val)
        return dt.strftime("%b-%Y")
    except Exception:
        return "Unknown"


def _meaningful_words(narration: str) -> list[str]:
    """
    Extract words from a narration that are NOT in the generic token list.
    Used to judge narration quality.
    """
    tokens = re.split(r"[\s,;/\-\.]+", narration.lower())
    return [t for t in tokens if t and t not in GENERIC_NARRATION_TOKENS]


# ─── Auto-classification logic ────────────────────────────────────────────────

def _classify_one(
    narration: str,
    voucher_type: str,
    keywords_map: dict[str, list[str]],
) -> tuple[str, str]:
    """
    Classify a single transaction into a nature category.

    Strategy:
      1. Score each nature category by counting how many of its keywords
         appear in the combined narration + voucher_type string.
      2. The category with the highest keyword hit count wins.
      3. Tie-break: category that appears first in the keywords_map dict.
      4. If no keyword matches: return "Other Financial Transactions".

    Args:
        narration:    Narration / description text from the GL row.
        voucher_type: Voucher type field from the GL row.
        keywords_map: config.TRANSACTION_NATURE_KEYWORDS.

    Returns:
        Tuple of (transaction_nature, nature_source).
    """
    search_text = f"{narration} {voucher_type}".lower()

    best_nature    = None
    best_hits      = 0
    best_max_len   = 0   # tie-break: longest single keyword matched (more specific wins)

    for nature, kw_list in keywords_map.items():
        if not kw_list:           # skip catch-all "Other Financial Transactions"
            continue
        matched_kws = [kw for kw in kw_list if kw.lower() in search_text]
        hits = len(matched_kws)
        max_len = max((len(kw) for kw in matched_kws), default=0)
        # Primary sort: hit count. Tie-break: longest keyword matched (specificity).
        if hits > best_hits or (hits == best_hits and hits > 0 and max_len > best_max_len):
            best_hits    = hits
            best_max_len = max_len
            best_nature  = nature

    if best_nature:
        return best_nature, SOURCE_AUTO

    # Fallback
    return "Other Financial Transactions", SOURCE_FALLBACK


def _narration_quality(narration: str) -> str:
    """
    Judge narration quality.
    Poor if: empty, or meaningful word count after removing generic tokens < threshold.
    """
    if not narration.strip():
        return NARR_POOR
    meaningful = _meaningful_words(narration)
    if len(meaningful) < NARR_MIN_MEANINGFUL_WORDS:
        return NARR_POOR
    # Also flag unusual narration keywords from config
    for kw in config.UNUSUAL_NARRATION_KEYWORDS:
        if kw.lower() in narration.lower():
            return NARR_POOR
    return NARR_GOOD


# ─── Core classification function ────────────────────────────────────────────

def classify_transactions(
    rpt_df: pd.DataFrame,
    keywords_map: dict[str, list[str]] = None,
) -> pd.DataFrame:
    """
    Apply auto-classification to every row in the RPT DataFrame.

    Adds columns:
        transaction_nature  — classified nature string
        nature_source       — "Auto" / "Unclassified"
        narration_quality   — "Good" / "Poor — Requires Follow-up"
        period              — "Mon-YYYY" derived from voucher_date
        _net_amount         — debit + credit (if not already present)

    Args:
        rpt_df:       DataFrame of matched RPTs (output from entity_matcher).
        keywords_map: Override keyword map (defaults to config).

    Returns:
        rpt_df with new columns added.
    """
    if keywords_map is None:
        keywords_map = config.TRANSACTION_NATURE_KEYWORDS

    df = rpt_df.copy()

    # Ensure net amount column exists
    if COL_NET_AMOUNT not in df.columns:
        df[COL_NET_AMOUNT] = df.apply(_net_amount, axis=1)

    # Derive period from voucher_date
    date_col = "voucher_date" if "voucher_date" in df.columns else None
    df[COL_PERIOD] = (
        df[date_col].apply(_derive_period) if date_col else "Unknown"
    )

    # Classify each row
    narrations   = df.get("narration",    pd.Series([""] * len(df))).fillna("")
    vtypes       = df.get("voucher_type", pd.Series([""] * len(df))).fillna("")

    natures, sources, qualities = [], [], []
    for narr, vtype in zip(narrations, vtypes):
        nature, source = _classify_one(
            _safe_str(narr), _safe_str(vtype), keywords_map
        )
        quality = _narration_quality(_safe_str(narr))
        natures.append(nature)
        sources.append(source)
        qualities.append(quality)

    df[COL_TXN_NATURE]    = natures
    df[COL_NATURE_SOURCE] = sources
    df[COL_NARR_QUALITY]  = qualities

    return df


# ─── Aggregation ─────────────────────────────────────────────────────────────

def aggregate_by_rp_nature_period(df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate classified RPTs by Related Party × Transaction Nature × Period.

    Computes per group:
        total_debit          — sum of debit_amount
        total_credit         — sum of credit_amount
        net_amount           — sum of _net_amount
        transaction_count    — row count
        largest_transaction  — max _net_amount in the group
        avg_transaction      — mean _net_amount in the group

    Args:
        df: Classified RPT DataFrame (output of classify_transactions).

    Returns:
        Aggregated summary DataFrame sorted by net_amount descending.
    """
    debit_col  = "debit_amount"  if "debit_amount"  in df.columns else None
    credit_col = "credit_amount" if "credit_amount" in df.columns else None

    agg_dict = {
        COL_NET_AMOUNT: ["sum", "count", "max", "mean"],
    }
    if debit_col:
        agg_dict[debit_col]  = "sum"
    if credit_col:
        agg_dict[credit_col] = "sum"

    grp_cols = [COL_MATCHED_NAME, COL_TXN_NATURE, COL_PERIOD, COL_RELATIONSHIP]
    # Only use columns that exist
    grp_cols = [c for c in grp_cols if c in df.columns]

    grp = df.groupby(grp_cols, dropna=False).agg(agg_dict).reset_index()

    # Flatten multi-level column names
    flat_cols = []
    for col in grp.columns:
        if isinstance(col, tuple):
            base, agg = col
            if agg == "":
                flat_cols.append(base)
            elif base == COL_NET_AMOUNT:
                mapping = {"sum": "net_amount", "count": "transaction_count",
                           "max": "largest_transaction", "mean": "avg_transaction"}
                flat_cols.append(mapping.get(agg, f"{base}_{agg}"))
            else:
                suffix_map = {"sum": "total_debit" if "debit" in base else "total_credit"}
                flat_cols.append(suffix_map.get(agg, f"{base}_{agg}"))
        else:
            flat_cols.append(col)

    grp.columns = flat_cols

    # Rename groupby columns to friendlier names
    rename = {COL_MATCHED_NAME: "rp_name"}
    grp = grp.rename(columns=rename)

    # Sort by net amount descending
    if "net_amount" in grp.columns:
        grp = grp.sort_values("net_amount", ascending=False)

    return grp.reset_index(drop=True)


# ─── Poor narration summary ───────────────────────────────────────────────────

def get_poor_narration_rows(df: pd.DataFrame) -> pd.DataFrame:
    """
    Return rows with poor narration quality for auditor follow-up.

    Args:
        df: Classified RPT DataFrame.

    Returns:
        Filtered DataFrame with key columns only.
    """
    poor = df[df[COL_NARR_QUALITY] == NARR_POOR].copy()
    keep = [
        c for c in [
            "voucher_date", "voucher_no", "ledger_name",
            COL_MATCHED_NAME, COL_TXN_NATURE, "narration",
            "debit_amount", "credit_amount", COL_NET_AMOUNT,
        ]
        if c in poor.columns
    ]
    return poor[keep].reset_index(drop=True)


# ─── Plotly charts ────────────────────────────────────────────────────────────

def build_nature_pie_chart(agg_df: pd.DataFrame):
    """
    Pie chart: RPT volume breakdown by transaction nature.
    """
    if agg_df.empty or "net_amount" not in agg_df.columns:
        return None

    nature_grp = (
        agg_df.groupby(COL_TXN_NATURE)["net_amount"]
        .sum()
        .reset_index()
        .sort_values("net_amount", ascending=False)
    )
    nature_grp.columns = ["Transaction Nature", "Total Amount"]

    fig = px.pie(
        nature_grp,
        names="Transaction Nature",
        values="Total Amount",
        title="RPT Volume by Transaction Nature",
        color_discrete_sequence=px.colors.qualitative.Set2,
        hole=0.35,
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(showlegend=True, margin=dict(t=50, b=10, l=10, r=10))
    return fig


def build_rp_bar_chart(agg_df: pd.DataFrame):
    """
    Horizontal bar chart: top 10 RPs by total transaction value.
    """
    if agg_df.empty or "net_amount" not in agg_df.columns or "rp_name" not in agg_df.columns:
        return None

    rp_grp = (
        agg_df.groupby("rp_name")["net_amount"]
        .sum()
        .nlargest(10)
        .reset_index()
        .sort_values("net_amount")
    )
    rp_grp.columns = ["Related Party", "Total Amount (Rs)"]

    fig = px.bar(
        rp_grp,
        x="Total Amount (Rs)",
        y="Related Party",
        orientation="h",
        title="Top 10 Related Parties by RPT Volume",
        color_discrete_sequence=[config.KKC_GREEN],
        text_auto=".2s",
    )
    fig.update_layout(
        plot_bgcolor="white",
        margin=dict(l=10, r=10, t=40, b=10),
    )
    return fig


# ─── Module entry point ───────────────────────────────────────────────────────

def run(
    gl_flagged_df: pd.DataFrame,
    keywords_map: dict[str, list[str]] = None,
) -> dict:
    """
    Module 2 entry point — Transaction Classifier.

    Args:
        gl_flagged_df: Full GL DataFrame from entity_matcher (with is_related_party column).
        keywords_map:  Override keyword map (default: config.TRANSACTION_NATURE_KEYWORDS).

    Returns:
        Standard module result dict as specified in CLAUDE.md.
    """
    if gl_flagged_df is None or gl_flagged_df.empty:
        return _not_applicable("GL data not provided.")

    if COL_IS_RP not in gl_flagged_df.columns:
        return _not_applicable(
            "Entity Matcher has not been run. Run Module 1 first."
        )

    # Work only on confirmed RPT rows
    rpt_df = gl_flagged_df[gl_flagged_df[COL_IS_RP] == True].copy()

    if rpt_df.empty:
        return _not_applicable("No related party transactions found to classify.")

    # Classify
    classified_df = classify_transactions(rpt_df, keywords_map)

    # Aggregate
    agg_df = aggregate_by_rp_nature_period(classified_df)

    # Poor narration rows
    poor_narr_df = get_poor_narration_rows(classified_df)

    # Stats
    population_count  = len(rpt_df)
    poor_count        = len(poor_narr_df)
    poor_pct          = round(poor_count / population_count * 100, 1) if population_count else 0
    nature_count      = classified_df[COL_TXN_NATURE].nunique()
    rp_count          = classified_df[COL_MATCHED_NAME].nunique() if COL_MATCHED_NAME in classified_df.columns else 0
    unclassified_count= int((classified_df[COL_NATURE_SOURCE] == SOURCE_FALLBACK).sum())

    # Risk: based on poor narration % and unclassified count
    if poor_pct >= 30 or unclassified_count >= 10:
        risk = "High"
    elif poor_pct >= 15 or unclassified_count >= 3:
        risk = "Medium"
    else:
        risk = "Low"

    # Nature distribution summary string
    top_natures = (
        classified_df[COL_TXN_NATURE]
        .value_counts()
        .head(3)
        .to_dict()
    )
    nature_str = ", ".join(f"{n} ({c})" for n, c in top_natures.items())

    key_findings = [
        f"{population_count} RPTs classified across {rp_count} related parties.",
        f"{nature_count} distinct transaction nature(s) identified.",
        f"Top natures by count: {nature_str}.",
        f"{poor_count} transactions ({poor_pct}%) have poor narration quality — follow-up required.",
        f"{unclassified_count} transaction(s) could not be auto-classified → 'Other Financial Transactions'.",
    ]

    return {
        "module_name":      "Transaction Classifier",
        "applicable":       True,
        "flagged_df":       poor_narr_df,          # Flagged = poor narration rows
        "summary_df":       agg_df,
        "flag_count":       poor_count,
        "population_count": population_count,
        "flag_pct":         poor_pct,
        "risk_rating":      risk,
        "key_findings":     key_findings,
        "chart":            build_nature_pie_chart(agg_df),
        "checklist":        None,
        # Extra outputs
        "classified_df":    classified_df,
        "aggregated_df":    agg_df,
        "poor_narration_df":poor_narr_df,
        "rp_chart":         build_rp_bar_chart(agg_df),
    }


def _not_applicable(reason: str) -> dict:
    """Return a standard 'not applicable' result dict."""
    return {
        "module_name":       "Transaction Classifier",
        "applicable":        False,
        "flagged_df":        pd.DataFrame(),
        "summary_df":        pd.DataFrame(),
        "flag_count":        0,
        "population_count":  0,
        "flag_pct":          0.0,
        "risk_rating":       "N/A",
        "key_findings":      [reason],
        "chart":             None,
        "checklist":         None,
        "classified_df":     pd.DataFrame(),
        "aggregated_df":     pd.DataFrame(),
        "poor_narration_df": pd.DataFrame(),
        "rp_chart":          None,
    }
