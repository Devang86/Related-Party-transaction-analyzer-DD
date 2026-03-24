"""
modules/entity_matcher.py — KKC RPT Analyzer
Module 1: Entity Matcher
SA 550.13 — Identifying related party transactions

Matches GL ledger names against the Related Party Master List through
five progressive steps:
  Step 1 — Exact match (case-insensitive, stripped)
  Step 2 — Alias match (pipe-separated rp_aliases column)
  Step 3 — Fuzzy match via rapidfuzz token_sort_ratio (threshold from config)
  Step 4 — Keyword pattern match (director names, group keywords)
  Step 5 — Top-N unmatched high-value ledger concentration check

Returns the standard module result dict defined in CLAUDE.md.
"""

import re
import pandas as pd
import numpy as np
import streamlit as st
from rapidfuzz import fuzz
from typing import Optional
import plotly.express as px

import config

# ─── Output column names appended to the GL ──────────────────────────────────
COL_IS_RP          = "is_related_party"
COL_MATCH_TYPE     = "rp_match_type"
COL_MATCHED_NAME   = "matched_rp_name"
COL_RELATIONSHIP   = "relationship_type"
COL_CONFIDENCE     = "match_confidence_score"

# Match type labels
MATCH_EXACT    = "Exact"
MATCH_ALIAS    = "Alias"
MATCH_FUZZY    = "Fuzzy"
MATCH_KEYWORD  = "Keyword Flag"
MATCH_NONE     = "No Match"

# Net-amount column added internally for concentration ranking
COL_NET_AMOUNT = "_net_amount"


# ─── Helper utilities ────────────────────────────────────────────────────────

def _normalise(text: str) -> str:
    """Lowercase, strip, collapse whitespace."""
    if not isinstance(text, str):
        return ""
    t = text.strip().lower()
    t = re.sub(r"\s+", " ", t)
    return t


def _normalise_acronym(text: str) -> str:
    """
    Acronym-safe normalisation: removes all dots, spaces, and hyphens so that
    'S.T.F.C.', 'STFC', 'S T F C', and 'S-T-F-C' all collapse to 'stfc'.
    Used as a secondary key in the alias lookup.
    """
    if not isinstance(text, str):
        return ""
    return re.sub(r"[\s.\-/]+", "", text).strip().lower()


def _strip_legal(text: str) -> str:
    """
    Remove common Indian legal-entity suffixes to improve fuzzy matching
    between shortened and full entity names.
    e.g. 'Shriram Transport Finance Company Limited' → 'shriram transport finance'
    """
    suffixes = [
        r"\blimited\b", r"\bltd\.?\b", r"\bprivate\b", r"\bpvt\.?\b",
        r"\bllp\b", r"\bllc\b", r"\bcorporation\b", r"\bcorp\.?\b",
        r"\bcompany\b", r"\bco\.?\b", r"\benterprises\b", r"\benterprise\b",
        r"\bindustries\b", r"\bindustry\b", r"\bholdings\b", r"\bholding\b",
        r"\bgroup\b", r"\bservices\b", r"\bservice\b", r"\bassociates\b",
        r"\bassociate\b", r"\bcapital\b", r"\bfinance\b", r"\bfinancial\b",
        r"\bventures\b", r"\bventure\b", r"\binvestments\b", r"\binvestment\b",
        r"\bsolutions\b", r"\bconsulting\b", r"\binfrastructure\b",
    ]
    t = _normalise(text)
    for sfx in suffixes:
        t = re.sub(sfx, "", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _parse_aliases(alias_str) -> list[str]:
    """
    Parse the pipe-separated rp_aliases field into a clean list of strings.
    Returns empty list if field is null/empty.
    """
    if not isinstance(alias_str, str) or not alias_str.strip():
        return []
    return [a.strip() for a in alias_str.split("|") if a.strip()]


def _net_amount(row: pd.Series) -> float:
    """Compute net transaction amount from debit/credit columns."""
    import math
    d = row.get("debit_amount",  0)
    c = row.get("credit_amount", 0)
    debit  = 0.0 if (d is None or (isinstance(d, float) and math.isnan(d))) else float(d)
    credit = 0.0 if (c is None or (isinstance(c, float) and math.isnan(c))) else float(c)
    return debit + credit          # absolute total movement (not net)


# ─── Step 1: Exact Match ─────────────────────────────────────────────────────

def _step1_exact(
    ledger_name: str,
    rp_lookup: dict[str, dict],          # normalised rp_name → {rp_name, relationship, ...}
) -> Optional[dict]:
    """
    Case-insensitive, stripped exact match of ledger_name against rp_name.

    Args:
        ledger_name: Raw ledger name from GL row.
        rp_lookup: Dict keyed by normalised rp_name strings.

    Returns:
        Match dict or None.
    """
    key = _normalise(ledger_name)
    if key in rp_lookup:
        rp = rp_lookup[key]
        return {
            COL_IS_RP:        True,
            COL_MATCH_TYPE:   MATCH_EXACT,
            COL_MATCHED_NAME: rp["rp_name"],
            COL_RELATIONSHIP: rp["relationship_type"],
            COL_CONFIDENCE:   100,
        }
    return None


# ─── Step 2: Alias Match ─────────────────────────────────────────────────────

def _step2_alias(
    ledger_name: str,
    alias_lookup: dict[str, dict],       # normalised alias → rp info dict
) -> Optional[dict]:
    """
    Match ledger_name against every alias in the RP master (pipe-split).
    Tries two normalisation forms:
      (a) Standard normalise  — handles 'Shriram Transport Finance'
      (b) Acronym-collapsed   — handles 'S.T.F.C.' ↔ 'STFC'

    Args:
        ledger_name: Raw ledger name from GL row.
        alias_lookup: Dict keyed by both normalised and acronym-collapsed alias strings.

    Returns:
        Match dict or None.
    """
    for key in (_normalise(ledger_name), _normalise_acronym(ledger_name)):
        if key and key in alias_lookup:
            rp = alias_lookup[key]
            return {
                COL_IS_RP:        True,
                COL_MATCH_TYPE:   MATCH_ALIAS,
                COL_MATCHED_NAME: rp["rp_name"],
                COL_RELATIONSHIP: rp["relationship_type"],
                COL_CONFIDENCE:   100,
            }
    return None


# ─── Step 3: Fuzzy Match ─────────────────────────────────────────────────────

def _step3_fuzzy(
    ledger_name: str,
    rp_master_df: pd.DataFrame,
    threshold: int = config.FUZZY_MATCH_THRESHOLD,
) -> Optional[dict]:
    """
    Use rapidfuzz token_sort_ratio to find the closest RP master entry.
    Scores both the raw normalised name and the legal-suffix-stripped name,
    takes the maximum, and flags if ≥ threshold.

    Args:
        ledger_name: Raw ledger name from GL row.
        rp_master_df: Full RP master DataFrame.
        threshold: Minimum score to flag (default from config.FUZZY_MATCH_THRESHOLD).

    Returns:
        Match dict (with Fuzzy match type and score) or None.
    """
    norm_ledger       = _normalise(ledger_name)
    stripped_ledger   = _strip_legal(ledger_name)

    best_score = 0
    best_rp    = None

    for _, rp_row in rp_master_df.iterrows():
        norm_rp     = _normalise(rp_row["rp_name"])
        stripped_rp = _strip_legal(rp_row["rp_name"])

        # Score against raw and suffix-stripped forms; take the best
        scores = [
            fuzz.token_sort_ratio(norm_ledger,     norm_rp),
            fuzz.token_sort_ratio(norm_ledger,     stripped_rp),
            fuzz.token_sort_ratio(stripped_ledger, norm_rp),
            fuzz.token_sort_ratio(stripped_ledger, stripped_rp),
        ]
        # Also score all aliases
        for alias in _parse_aliases(rp_row.get("rp_aliases", "")):
            norm_alias    = _normalise(alias)
            stripped_alias = _strip_legal(alias)
            scores.append(fuzz.token_sort_ratio(norm_ledger,     norm_alias))
            scores.append(fuzz.token_sort_ratio(norm_ledger,     stripped_alias))
            scores.append(fuzz.token_sort_ratio(stripped_ledger, norm_alias))

        row_best = max(scores)
        if row_best > best_score:
            best_score = row_best
            best_rp = rp_row

    if best_score >= threshold and best_rp is not None:
        return {
            COL_IS_RP:        True,
            COL_MATCH_TYPE:   f"{MATCH_FUZZY} — Score: {best_score}%",
            COL_MATCHED_NAME: best_rp["rp_name"],
            COL_RELATIONSHIP: best_rp["relationship_type"],
            COL_CONFIDENCE:   best_score,
        }
    return None


# ─── Step 4: Keyword Pattern Match ───────────────────────────────────────────

def _build_keyword_patterns(rp_master_df: pd.DataFrame) -> list[re.Pattern]:
    """
    Build regex patterns from:
      (a) Individual words (≥4 chars) from every rp_name — catches surname/keyword matches.
      (b) Any extra keywords defined in config (e.g. promoter surnames).

    Returns:
        List of compiled regex patterns.
    """
    keywords: set[str] = set()

    for _, row in rp_master_df.iterrows():
        name = str(row.get("rp_name", ""))
        # Extract meaningful words (≥4 chars, skip common legal words)
        skip = {
            "limited", "private", "company", "finance", "capital",
            "holdings", "enterprises", "industries", "services",
            "trust", "bank", "fund", "india", "bharat",
        }
        for word in re.split(r"[\s\-&/,\.]+", name):
            w = word.strip().lower()
            if len(w) >= 4 and w not in skip:
                keywords.add(w)

        # Also add alias words
        for alias in _parse_aliases(row.get("rp_aliases", "")):
            for word in re.split(r"[\s\-&/,\.]+", alias):
                w = word.strip().lower()
                if len(w) >= 4 and w not in skip:
                    keywords.add(w)

    patterns = []
    for kw in keywords:
        try:
            patterns.append(re.compile(r"\b" + re.escape(kw) + r"\b", re.IGNORECASE))
        except re.error:
            pass
    return patterns


def _step4_keyword(
    ledger_name: str,
    keyword_patterns: list[re.Pattern],
) -> Optional[dict]:
    """
    Flag ledger names that contain keywords derived from the RP master.
    These require auditor review — not auto-classified as related party.

    Args:
        ledger_name: Raw ledger name from GL row.
        keyword_patterns: Pre-compiled regex patterns from _build_keyword_patterns().

    Returns:
        Partial match dict (is_related_party=False pending review) or None.
    """
    matched_keywords = [
        p.pattern.replace("\\b", "").replace("\\", "")
        for p in keyword_patterns
        if p.search(ledger_name)
    ]
    if matched_keywords:
        return {
            COL_IS_RP:        False,        # Requires auditor confirmation
            COL_MATCH_TYPE:   f"{MATCH_KEYWORD} — Requires Review",
            COL_MATCHED_NAME: f"Keyword(s): {', '.join(matched_keywords[:5])}",
            COL_RELATIONSHIP: "Pending Review",
            COL_CONFIDENCE:   0,
        }
    return None


# ─── Step 5: Unmatched High-Value Concentration ───────────────────────────────

def _step5_top_unmatched(
    gl_df: pd.DataFrame,
    top_n: int = config.TOP_UNMATCHED_LEDGERS,
) -> pd.DataFrame:
    """
    From GL rows that did not match any RP (is_related_party = False and
    match_type = No Match), find the top N ledger names by total transaction
    value for auditor review.

    Args:
        gl_df: GL DataFrame after steps 1-4 have been applied (must have
               COL_IS_RP, COL_MATCH_TYPE, and COL_NET_AMOUNT columns).
        top_n: Number of top ledgers to return (default from config).

    Returns:
        DataFrame: ledger_name, total_amount, transaction_count, avg_amount.
    """
    unmatched = gl_df[gl_df[COL_MATCH_TYPE] == MATCH_NONE].copy()

    if unmatched.empty:
        return pd.DataFrame(columns=[
            "ledger_name", "total_amount", "transaction_count", "avg_amount"
        ])

    ledger_col = "ledger_name" if "ledger_name" in unmatched.columns else unmatched.columns[0]

    grp = (
        unmatched
        .groupby(ledger_col)[COL_NET_AMOUNT]
        .agg(total_amount="sum", transaction_count="count")
        .reset_index()
    )
    grp["avg_amount"] = grp["total_amount"] / grp["transaction_count"]
    grp = grp.sort_values("total_amount", ascending=False).head(top_n)
    grp.columns = ["ledger_name", "total_amount", "transaction_count", "avg_amount"]
    return grp.reset_index(drop=True)


# ─── Master matching function ─────────────────────────────────────────────────

def match_entities(
    gl_df: pd.DataFrame,
    rp_master_df: pd.DataFrame,
    fuzzy_threshold: int = config.FUZZY_MATCH_THRESHOLD,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """
    Run all five matching steps on the GL DataFrame against the RP Master.

    Args:
        gl_df: GL DataFrame (must have 'ledger_name' column after column mapping).
        rp_master_df: RP Master DataFrame (must have 'rp_name', 'rp_aliases',
                      'relationship_type' columns).
        fuzzy_threshold: Minimum fuzzy score to flag (default from config).

    Returns:
        Tuple of:
          gl_flagged_df    — Full GL with 5 new flag columns appended.
          fuzzy_review_df  — Subset of fuzzy-matched rows for auditor confirmation.
          top_unmatched_df — Top-N unmatched high-value ledgers.
    """
    # ── Validate inputs ──
    if "ledger_name" not in gl_df.columns:
        raise ValueError(
            "GL DataFrame must have a 'ledger_name' column. "
            "Run column_mapper first."
        )
    for req in ["rp_name", "relationship_type"]:
        if req not in rp_master_df.columns:
            raise ValueError(f"RP Master DataFrame must have a '{req}' column.")

    if "rp_aliases" not in rp_master_df.columns:
        rp_master_df = rp_master_df.copy()
        rp_master_df["rp_aliases"] = ""

    # ── Pre-build lookups ──
    # Step 1 lookup: normalised rp_name → row info
    rp_lookup: dict[str, dict] = {}
    for _, row in rp_master_df.iterrows():
        key = _normalise(str(row["rp_name"]))
        rp_lookup[key] = {
            "rp_name":         row["rp_name"],
            "relationship_type": row.get("relationship_type", "Other Related Party"),
        }

    # Step 2 lookup: normalised alias → row info
    # Two keys per alias: normal and acronym-collapsed (handles S.T.F.C. ↔ STFC)
    alias_lookup: dict[str, dict] = {}
    for _, row in rp_master_df.iterrows():
        rp_info = {
            "rp_name":           row["rp_name"],
            "relationship_type": row.get("relationship_type", "Other Related Party"),
        }
        # Also index the rp_name itself under its acronym form
        acronym_rp = _normalise_acronym(str(row["rp_name"]))
        if acronym_rp:
            alias_lookup[acronym_rp] = rp_info

        for alias in _parse_aliases(row.get("rp_aliases", "")):
            norm_key    = _normalise(alias)
            acronym_key = _normalise_acronym(alias)
            if norm_key:
                alias_lookup[norm_key]    = rp_info
            if acronym_key and acronym_key != norm_key:
                alias_lookup[acronym_key] = rp_info

    # Step 4 keyword patterns
    keyword_patterns = _build_keyword_patterns(rp_master_df)

    # ── Compute net amount for each GL row ──
    gl_work = gl_df.copy()
    gl_work[COL_NET_AMOUNT] = gl_work.apply(_net_amount, axis=1)

    # ── Initialise output columns ──
    gl_work[COL_IS_RP]        = False
    gl_work[COL_MATCH_TYPE]   = MATCH_NONE
    gl_work[COL_MATCHED_NAME] = ""
    gl_work[COL_RELATIONSHIP] = ""
    gl_work[COL_CONFIDENCE]   = 0

    # ── Process each unique ledger name (not each row) for efficiency ──
    unique_ledgers = gl_work["ledger_name"].dropna().unique()
    ledger_results: dict[str, dict] = {}

    for ledger in unique_ledgers:
        result = (
            _step1_exact(ledger, rp_lookup)
            or _step2_alias(ledger, alias_lookup)
            or _step3_fuzzy(ledger, rp_master_df, fuzzy_threshold)
            or _step4_keyword(ledger, keyword_patterns)
        )
        ledger_results[ledger] = result or {
            COL_IS_RP:        False,
            COL_MATCH_TYPE:   MATCH_NONE,
            COL_MATCHED_NAME: "",
            COL_RELATIONSHIP: "",
            COL_CONFIDENCE:   0,
        }

    # ── Apply results back to all GL rows ──
    for col in [COL_IS_RP, COL_MATCH_TYPE, COL_MATCHED_NAME, COL_RELATIONSHIP, COL_CONFIDENCE]:
        gl_work[col] = gl_work["ledger_name"].map(
            lambda name, c=col: ledger_results.get(name, {}).get(c, None)
        )

    # ── Step 5: Top unmatched ──
    top_unmatched_df = _step5_top_unmatched(gl_work)

    # ── Fuzzy review subset (requires auditor confirmation) ──
    fuzzy_mask = gl_work[COL_MATCH_TYPE].str.startswith(MATCH_FUZZY, na=False)
    keyword_mask = gl_work[COL_MATCH_TYPE].str.startswith(MATCH_KEYWORD, na=False)
    fuzzy_review_df = (
        gl_work[fuzzy_mask | keyword_mask]
        [[
            "ledger_name", COL_MATCH_TYPE, COL_MATCHED_NAME,
            COL_RELATIONSHIP, COL_CONFIDENCE, COL_NET_AMOUNT,
        ]]
        .drop_duplicates(subset=["ledger_name"])
        .sort_values(COL_CONFIDENCE, ascending=False)
        .reset_index(drop=True)
    )

    return gl_work, fuzzy_review_df, top_unmatched_df


# ─── Streamlit confirmation UI ────────────────────────────────────────────────

def render_fuzzy_confirmation(
    fuzzy_review_df: pd.DataFrame,
    key_prefix: str = "fuzzy_confirm",
) -> dict[str, bool]:
    """
    Render a Streamlit table for auditor to confirm or reject fuzzy/keyword matches.

    Args:
        fuzzy_review_df: Output of match_entities() — fuzzy/keyword rows.
        key_prefix: Unique widget key prefix.

    Returns:
        Dict mapping ledger_name → True (confirmed RP) / False (rejected).
    """
    if fuzzy_review_df.empty:
        st.success("No fuzzy or keyword matches require auditor review.")
        return {}

    st.markdown(
        f"**{len(fuzzy_review_df)} ledger name(s) require your review.** "
        "Confirm whether each is a related party:"
    )

    confirmations: dict[str, bool] = {}
    for _, row in fuzzy_review_df.iterrows():
        col1, col2, col3, col4 = st.columns([3, 3, 1.5, 2])
        col1.markdown(f"`{row['ledger_name']}`")
        col2.markdown(
            f"→ **{row[COL_MATCHED_NAME]}**  \n"
            f"<small style='color:grey'>{row[COL_MATCH_TYPE]}</small>",
            unsafe_allow_html=True,
        )
        col3.markdown(f"_{row[COL_RELATIONSHIP]}_")
        confirmed = col4.checkbox(
            "Confirm as RP",
            key=f"{key_prefix}_{row['ledger_name'][:30]}",
        )
        confirmations[row["ledger_name"]] = confirmed

    return confirmations


def apply_fuzzy_confirmations(
    gl_flagged_df: pd.DataFrame,
    confirmations: dict[str, bool],
) -> pd.DataFrame:
    """
    Update gl_flagged_df based on auditor confirmations of fuzzy/keyword matches.
    Rejected fuzzy matches are downgraded to MATCH_NONE.

    Args:
        gl_flagged_df: GL DataFrame from match_entities().
        confirmations: Dict from render_fuzzy_confirmation().

    Returns:
        Updated GL DataFrame.
    """
    df = gl_flagged_df.copy()
    for ledger, confirmed in confirmations.items():
        mask = df["ledger_name"] == ledger
        if confirmed:
            df.loc[mask, COL_IS_RP] = True
        else:
            df.loc[mask, COL_IS_RP]        = False
            df.loc[mask, COL_MATCH_TYPE]   = MATCH_NONE
            df.loc[mask, COL_MATCHED_NAME] = ""
            df.loc[mask, COL_RELATIONSHIP] = ""
            df.loc[mask, COL_CONFIDENCE]   = 0
    return df


# ─── Summary builder ─────────────────────────────────────────────────────────

def build_summary(gl_flagged_df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate matched RPTs: total amount, count, and unique RPs per match type.

    Args:
        gl_flagged_df: GL DataFrame after match_entities().

    Returns:
        Summary DataFrame suitable for the Results Dashboard.
    """
    rpt_rows = gl_flagged_df[gl_flagged_df[COL_IS_RP] == True].copy()

    if rpt_rows.empty:
        return pd.DataFrame(columns=[
            "Match Type", "Unique RPs", "Transaction Count",
            "Total Amount (₹)", "Avg Amount (₹)"
        ])

    grp = (
        rpt_rows.groupby(COL_MATCH_TYPE)
        .agg(
            unique_rps    =(COL_MATCHED_NAME, "nunique"),
            txn_count     =(COL_NET_AMOUNT,  "count"),
            total_amount  =(COL_NET_AMOUNT,  "sum"),
            avg_amount    =(COL_NET_AMOUNT,  "mean"),
        )
        .reset_index()
    )
    grp.columns = [
        "Match Type", "Unique RPs", "Transaction Count",
        "Total Amount (₹)", "Avg Amount (₹)"
    ]
    return grp


# ─── Plotly chart ─────────────────────────────────────────────────────────────

def build_chart(gl_flagged_df: pd.DataFrame):
    """
    Build a Plotly bar chart: top 10 related party ledgers by transaction volume.

    Args:
        gl_flagged_df: GL DataFrame after match_entities().

    Returns:
        Plotly figure or None if no RPTs found.
    """
    rpt_rows = gl_flagged_df[gl_flagged_df[COL_IS_RP] == True].copy()
    if rpt_rows.empty:
        return None

    top = (
        rpt_rows.groupby(COL_MATCHED_NAME)[COL_NET_AMOUNT]
        .sum()
        .nlargest(10)
        .reset_index()
    )
    top.columns = ["Related Party", "Total Amount (₹)"]

    fig = px.bar(
        top,
        x="Total Amount (₹)",
        y="Related Party",
        orientation="h",
        title="Top 10 Related Parties by Transaction Volume",
        color_discrete_sequence=[config.KKC_GREEN],
        text_auto=".2s",
    )
    fig.update_layout(
        plot_bgcolor="white",
        yaxis=dict(autorange="reversed"),
        margin=dict(l=10, r=10, t=40, b=10),
    )
    return fig


# ─── Module entry point ───────────────────────────────────────────────────────

def run(
    gl_df: pd.DataFrame,
    rp_master_df: pd.DataFrame,
    fuzzy_threshold: int = config.FUZZY_MATCH_THRESHOLD,
) -> dict:
    """
    Module 1 entry point — Entity Matcher.

    Args:
        gl_df: Standardised GL DataFrame (column-mapped).
        rp_master_df: Related Party Master DataFrame.
        fuzzy_threshold: Override fuzzy score threshold (default from config).

    Returns:
        Standard module result dict as specified in CLAUDE.md.
    """
    if gl_df is None or gl_df.empty:
        return _not_applicable("GL data not provided.")

    if rp_master_df is None or rp_master_df.empty:
        return _not_applicable("RP Master not uploaded — entity matching skipped.")

    try:
        gl_flagged, fuzzy_review, top_unmatched = match_entities(
            gl_df, rp_master_df, fuzzy_threshold
        )
    except ValueError as e:
        return _not_applicable(str(e))

    rpt_mask        = gl_flagged[COL_IS_RP] == True
    flagged_df      = gl_flagged[rpt_mask].copy()
    summary_df      = build_summary(gl_flagged)
    flag_count      = int(rpt_mask.sum())
    population_count= len(gl_flagged)
    flag_pct        = round(flag_count / population_count * 100, 2) if population_count else 0
    rp_count        = flagged_df[COL_MATCHED_NAME].nunique() if flag_count else 0

    # Risk rating based on RPT share of total transactions
    if flag_pct >= 20:
        risk = "High"
    elif flag_pct >= 10:
        risk = "Medium"
    else:
        risk = "Low"

    key_findings = [
        f"{flag_count} RPTs identified across {rp_count} unique related parties.",
        f"RPTs represent {flag_pct:.1f}% of total GL transactions by count.",
        f"{len(fuzzy_review)} ledger name(s) require auditor confirmation (fuzzy/keyword matches).",
        f"Top {len(top_unmatched)} unmatched high-value ledgers flagged for review.",
    ]

    # Match type breakdown for findings
    if not gl_flagged.empty:
        type_counts = gl_flagged[COL_MATCH_TYPE].value_counts()
        exact_n   = int(type_counts.get(MATCH_EXACT, 0))
        alias_n   = int(type_counts.get(MATCH_ALIAS, 0))
        fuzzy_n   = int(gl_flagged[COL_MATCH_TYPE].str.startswith(MATCH_FUZZY, na=False).sum())
        kw_n      = int(gl_flagged[COL_MATCH_TYPE].str.startswith(MATCH_KEYWORD, na=False).sum())
        key_findings.append(
            f"Match breakdown — Exact: {exact_n}, Alias: {alias_n}, "
            f"Fuzzy: {fuzzy_n}, Keyword: {kw_n}."
        )

    return {
        "module_name":        "Entity Matcher",
        "applicable":         True,
        "flagged_df":         flagged_df,
        "summary_df":         summary_df,
        "flag_count":         flag_count,
        "population_count":   population_count,
        "flag_pct":           flag_pct,
        "risk_rating":        risk,
        "key_findings":       key_findings,
        "chart":              build_chart(gl_flagged),
        "checklist":          None,
        # Extra outputs specific to this module
        "gl_flagged_df":      gl_flagged,
        "fuzzy_review_df":    fuzzy_review,
        "top_unmatched_df":   top_unmatched,
    }


def _not_applicable(reason: str) -> dict:
    """Return a standard 'not applicable' result dict."""
    return {
        "module_name":      "Entity Matcher",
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
        "gl_flagged_df":    pd.DataFrame(),
        "fuzzy_review_df":  pd.DataFrame(),
        "top_unmatched_df": pd.DataFrame(),
    }
