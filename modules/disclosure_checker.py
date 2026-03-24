"""
modules/disclosure_checker.py — KKC RPT Analyzer
Module 6: Disclosure Completeness Checker
SA 550.25 — Evaluating RPT disclosures
Ind AS 24 — Related Party Disclosures

Five-step process:
  Step 1 — GL vs Disclosure Matching (fuzzy RP name + transaction nature)
  Step 2 — Omission Detection (GL has RPT, disclosure does not)
  Step 3 — Amount Reconciliation (GL aggregate vs disclosed amount, flag variances)
  Step 4 — Ind AS 24 Completeness Checklist (10-point)
  Step 5 — Outstanding Balance Reconciliation (GL closing balances vs disclosed balances)

Returns the standard module result dict defined in CLAUDE.md.
"""

import re
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from rapidfuzz import fuzz
from typing import Optional

import config
from modules.entity_matcher          import COL_MATCHED_NAME, COL_RELATIONSHIP, COL_IS_RP
from modules.transaction_classifier  import COL_TXN_NATURE, COL_PERIOD

# ─── Output column names ──────────────────────────────────────────────────────
COL_DISC_STATUS       = "disclosure_status"
COL_DISC_GL_AMT       = "gl_aggregate_rs"
COL_DISC_DISCLOSED    = "disclosed_amount_rs"
COL_DISC_VARIANCE     = "variance_rs"
COL_DISC_VARIANCE_PCT = "variance_pct"
COL_DISC_FLAG         = "disclosure_flag"
COL_MATCH_KEY         = "match_key"            # rp_name|transaction_nature

# Disclosure status labels
STATUS_OMISSION      = "Disclosure Gap — Possible Omission"
STATUS_MISMATCH      = "Amount Mismatch"
STATUS_CLEAN         = "Reconciled"
STATUS_DISC_ONLY     = "In Disclosure, Not in GL"

# Checklist statuses
CL_NOT_VERIFIED  = "Not Verified"
CL_COMPLIANT     = "Compliant"
CL_NOT_COMPLIANT = "Not Compliant"
CL_NA            = "Not Applicable"

# Thresholds from config
ABS_THRESHOLD  = config.DISCLOSURE_MISMATCH_ABS   # Rs.1 lakh
PCT_THRESHOLD  = config.DISCLOSURE_MISMATCH_PCT    # 5%


# ─── Formatting helpers ───────────────────────────────────────────────────────

def fmt_cr(amount_rs: float) -> str:
    if pd.isna(amount_rs) or amount_rs is None:
        return "—"
    return f"Rs. {float(amount_rs) / 1_00_00_000:,.2f} Cr"

def fmt_pct(pct: float) -> str:
    if pd.isna(pct):
        return "—"
    return f"{float(pct):.1f}%"

def _safe_float(val) -> float:
    try:
        return float(val) if pd.notna(val) and val is not None else 0.0
    except (ValueError, TypeError):
        return 0.0

def _normalise(text: str) -> str:
    """Lowercase, strip, collapse whitespace."""
    if not isinstance(text, str):
        return ""
    return re.sub(r"\s+", " ", text.strip().lower())


# ─── Step 1: GL vs Disclosure Matching ───────────────────────────────────────

def _fuzzy_rp_match(gl_name: str, disc_names: list[str], threshold: int = 80) -> Optional[str]:
    """
    Find the best fuzzy match for a GL RP name in the disclosure name list.
    Returns the matched disclosure name if score >= threshold, else None.
    """
    best_score = 0
    best_name  = None
    norm_gl = _normalise(gl_name)
    for disc in disc_names:
        score = fuzz.token_sort_ratio(norm_gl, _normalise(disc))
        if score > best_score:
            best_score = score
            best_name  = disc
    return best_name if best_score >= threshold else None


def _nature_keyword_overlap(gl_nature: str, disc_nature: str) -> bool:
    """
    Check if two transaction nature strings share significant keywords.
    Used as a secondary match for Step 1 — tolerates "Sale of Goods" vs "Sales".
    """
    if not gl_nature or not disc_nature:
        return True   # If either is empty, don't penalise
    gl_words   = set(re.split(r"[\s/\-,]+", _normalise(gl_nature)))
    disc_words = set(re.split(r"[\s/\-,]+", _normalise(disc_nature)))
    # Remove stopwords
    stopwords = {"of", "to", "and", "or", "the", "a", "an", "in", "on",
                 "for", "at", "by", "from", "availing", "rendering"}
    gl_words   -= stopwords
    disc_words -= stopwords
    return bool(gl_words & disc_words)   # Non-empty intersection = match


def build_gl_aggregate(classified_df: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate GL RPTs by RP name × transaction nature for comparison.

    Returns DataFrame with columns:
        rp_name, relationship, transaction_nature, gl_aggregate_rs,
        transaction_count, outstanding_balance_rs (net debit-credit).
    """
    net_col = "_net_amount"
    df = classified_df.copy()
    if net_col not in df.columns:
        df[net_col] = (
            df.get("debit_amount",  pd.Series(0, index=df.index)).fillna(0)
            + df.get("credit_amount", pd.Series(0, index=df.index)).fillna(0)
        )

    # Net outstanding (debit - credit) for balance reconciliation
    def _net_balance(g):
        dr = float(g.get("debit_amount",  pd.Series(0)).fillna(0).sum())
        cr = float(g.get("credit_amount", pd.Series(0)).fillna(0).sum())
        return dr - cr

    grp_cols = [COL_MATCHED_NAME, COL_RELATIONSHIP, COL_TXN_NATURE]
    grp_cols = [c for c in grp_cols if c in df.columns]

    agg = (
        df.groupby(grp_cols, dropna=False)
        .agg(
            gl_aggregate_rs     =(net_col, "sum"),
            transaction_count   =(net_col, "count"),
        )
        .reset_index()
    )
    # Outstanding balance per RP (across all natures, used in Step 5)
    if COL_MATCHED_NAME in df.columns:
        bal_grp = (
            df.groupby(COL_MATCHED_NAME, dropna=False)
            .apply(
                lambda g: (
                    g["debit_amount"].fillna(0).sum()
                    - g["credit_amount"].fillna(0).sum()
                ) if "debit_amount" in g.columns and "credit_amount" in g.columns
                else 0.0,
                include_groups=False,
            )
            .rename("gl_outstanding_rs")
            .reset_index()
        )
        bal_grp.columns = ["rp_name", "gl_outstanding_rs"]
    else:
        bal_grp = pd.DataFrame(columns=["rp_name", "gl_outstanding_rs"])

    # Rename group col to standard
    rename = {COL_MATCHED_NAME: "rp_name", COL_TXN_NATURE: "transaction_nature"}
    if COL_RELATIONSHIP in agg.columns:
        rename[COL_RELATIONSHIP] = "relationship"
    agg = agg.rename(columns=rename)
    agg[COL_MATCH_KEY] = (
        agg["rp_name"].str.lower().str.strip()
        + "|"
        + agg["transaction_nature"].str.lower().str.strip()
    )
    return agg, bal_grp


# ─── Step 2: Omission Detection ──────────────────────────────────────────────

def detect_omissions(
    gl_agg: pd.DataFrame,
    disclosure_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Find GL RPT combinations (RP × nature) that have NO matching entry
    in the disclosure file.

    Matching uses:
        (a) Fuzzy RP name match (rapidfuzz token_sort_ratio >= 80)
        (b) Transaction nature keyword overlap

    Args:
        gl_agg:        Aggregated GL DataFrame from build_gl_aggregate().
        disclosure_df: FS disclosure DataFrame (Input 3).
                       Expected columns: rp_name, transaction_nature, disclosed_amount.

    Returns:
        DataFrame of GL entries with no disclosure match (omissions).
    """
    if disclosure_df is None or disclosure_df.empty:
        # No disclosure file — all GL RPTs are potential omissions
        omissions = gl_agg.copy()
        omissions[COL_DISC_STATUS]    = STATUS_OMISSION
        omissions[COL_DISC_DISCLOSED] = 0.0
        omissions[COL_DISC_VARIANCE]  = omissions["gl_aggregate_rs"]
        omissions[COL_DISC_FLAG]      = "Disclosure file not uploaded"
        return omissions

    disc_rp_names = disclosure_df["rp_name"].dropna().tolist()

    omissions = []
    for _, row in gl_agg.iterrows():
        # Step 1a: fuzzy RP match
        matched_disc_rp = _fuzzy_rp_match(row["rp_name"], disc_rp_names)

        if matched_disc_rp is None:
            # No RP match at all — definite omission
            row_dict = row.to_dict()
            row_dict[COL_DISC_STATUS]    = STATUS_OMISSION
            row_dict[COL_DISC_DISCLOSED] = 0.0
            row_dict[COL_DISC_VARIANCE]  = row["gl_aggregate_rs"]
            row_dict[COL_DISC_FLAG]      = "RP not found in disclosure file"
            omissions.append(row_dict)
            continue

        # Step 1b: check transaction nature overlap within the matched RP
        disc_for_rp = disclosure_df[
            disclosure_df["rp_name"].apply(
                lambda n: fuzz.token_sort_ratio(_normalise(n), _normalise(matched_disc_rp)) >= 80
            )
        ]
        nature_matched = any(
            _nature_keyword_overlap(row.get("transaction_nature", ""), dn)
            for dn in disc_for_rp.get("transaction_nature", pd.Series(dtype=str)).dropna()
        )
        if not nature_matched:
            row_dict = row.to_dict()
            row_dict[COL_DISC_STATUS]    = STATUS_OMISSION
            row_dict[COL_DISC_DISCLOSED] = 0.0
            row_dict[COL_DISC_VARIANCE]  = row["gl_aggregate_rs"]
            row_dict[COL_DISC_FLAG]      = (
                f"Transaction nature '{row.get('transaction_nature', '')}' "
                f"not found in disclosure for '{matched_disc_rp}'"
            )
            omissions.append(row_dict)

    if not omissions:
        return pd.DataFrame(columns=list(gl_agg.columns) + [
            COL_DISC_STATUS, COL_DISC_DISCLOSED, COL_DISC_VARIANCE, COL_DISC_FLAG
        ])
    return pd.DataFrame(omissions).reset_index(drop=True)


# ─── Step 3: Amount Reconciliation ───────────────────────────────────────────

def reconcile_amounts(
    gl_agg: pd.DataFrame,
    disclosure_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    For each RP × nature that exists in BOTH GL and disclosure,
    compare the aggregated GL amount vs the disclosed amount.
    Flag variances > Rs.1 lakh OR > 5% of disclosed amount (whichever lower).

    Args:
        gl_agg:        Aggregated GL DataFrame from build_gl_aggregate().
        disclosure_df: FS disclosure DataFrame.

    Returns:
        Full reconciliation DataFrame with status (Reconciled / Mismatch).
    """
    if disclosure_df is None or disclosure_df.empty:
        return pd.DataFrame()

    disc_rp_names = disclosure_df["rp_name"].dropna().tolist()
    results = []

    for _, gl_row in gl_agg.iterrows():
        matched_disc_rp = _fuzzy_rp_match(gl_row["rp_name"], disc_rp_names)
        if matched_disc_rp is None:
            continue  # Already captured as omission in Step 2

        disc_for_rp = disclosure_df[
            disclosure_df["rp_name"].apply(
                lambda n: fuzz.token_sort_ratio(_normalise(n), _normalise(matched_disc_rp)) >= 80
            )
        ]

        # Find matching nature rows in disclosure
        gl_nature = gl_row.get("transaction_nature", "")
        disc_nature_rows = disc_for_rp[
            disc_for_rp.get("transaction_nature", pd.Series(dtype=str)).apply(
                lambda n: _nature_keyword_overlap(gl_nature, str(n))
            )
        ] if "transaction_nature" in disc_for_rp.columns else disc_for_rp

        if disc_nature_rows.empty:
            continue  # No nature match — already in omissions

        disc_amt = _safe_float(disc_nature_rows["disclosed_amount"].sum())
        gl_amt   = _safe_float(gl_row["gl_aggregate_rs"])
        variance = abs(gl_amt - disc_amt)

        # Tolerance: flag if variance > ABS_THRESHOLD AND > PCT_THRESHOLD of disclosed
        pct_of_disc = (variance / disc_amt * 100) if disc_amt > 0 else 100.0

        is_mismatch = (
            variance > ABS_THRESHOLD
            and pct_of_disc > (PCT_THRESHOLD * 100)
        )

        # Outstanding balance from disclosure
        disc_outstanding = 0.0
        if "outstanding_balance" in disc_for_rp.columns:
            disc_outstanding = _safe_float(disc_nature_rows["outstanding_balance"].sum())

        results.append({
            "rp_name":                gl_row.get("rp_name", ""),
            "relationship":           gl_row.get("relationship", ""),
            "transaction_nature":     gl_nature,
            "matched_disclosure_rp":  matched_disc_rp,
            "gl_aggregate_rs":        gl_amt,
            "disclosed_amount_rs":    disc_amt,
            "variance_rs":            gl_amt - disc_amt,   # signed (GL minus Disclosed)
            "variance_abs_rs":        variance,
            "variance_pct":           pct_of_disc,
            "disclosed_outstanding":  disc_outstanding,
            COL_DISC_STATUS:          STATUS_MISMATCH if is_mismatch else STATUS_CLEAN,
            COL_DISC_FLAG: (
                f"GL = {fmt_cr(gl_amt)}, Disclosed = {fmt_cr(disc_amt)}, "
                f"Variance = {fmt_cr(gl_amt - disc_amt)} ({pct_of_disc:.1f}%)"
                if is_mismatch else "Reconciled"
            ),
        })

    if not results:
        return pd.DataFrame()

    df = pd.DataFrame(results)
    # Format display columns
    df["GL Amount"]          = df["gl_aggregate_rs"].apply(fmt_cr)
    df["Disclosed Amount"]   = df["disclosed_amount_rs"].apply(fmt_cr)
    df["Variance"]           = df["variance_rs"].apply(fmt_cr)
    df["Variance %"]         = df["variance_pct"].apply(fmt_pct)
    return df.sort_values(COL_DISC_STATUS).reset_index(drop=True)


# ─── Step 4: Ind AS 24 Completeness Checklist ────────────────────────────────

def build_indas24_checklist(
    has_kmp: bool = True,
    has_parent: bool = True,
    has_govt_entity: bool = False,
) -> pd.DataFrame:
    """
    Build the 10-point Ind AS 24 completeness checklist.
    All items default to 'Not Verified' — auditor updates during fieldwork.

    Per Ind AS 24.18 disclosure requirements.

    Args:
        has_kmp:         Whether KMP-related parties exist in the RP master.
        has_parent:      Whether the entity has a parent company.
        has_govt_entity: Whether government-related entity exemptions may apply.

    Returns:
        DataFrame with columns: #, Requirement, Ind AS Reference, Status, Notes.
    """
    items = [
        {
            "#": 1,
            "Requirement": (
                "Name of each related party and nature of relationship disclosed "
                "for ALL related parties with transactions"
            ),
            "Ind AS Reference": "Ind AS 24.18(a)",
            "Status": CL_NOT_VERIFIED,
            "Notes": (
                "Verify that every RP identified in Module 1 (entity matcher) "
                "appears in the Notes to Accounts with relationship description."
            ),
        },
        {
            "#": 2,
            "Requirement": (
                "Nature of related party transactions disclosed "
                "(e.g., sale of goods, loans, services, leases, etc.)"
            ),
            "Ind AS Reference": "Ind AS 24.18(b)",
            "Status": CL_NOT_VERIFIED,
            "Notes": (
                "Verify that the transaction nature in the disclosure "
                "matches the classification in Module 2 for each RP."
            ),
        },
        {
            "#": 3,
            "Requirement": (
                "Amount of transactions during the period disclosed "
                "(gross transaction amount, not just net)"
            ),
            "Ind AS Reference": "Ind AS 24.18(b)(i)",
            "Status": CL_NOT_VERIFIED,
            "Notes": (
                "Cross-check disclosed amount vs GL aggregate (Module 6 Step 3). "
                f"Tolerance: Rs.{config.DISCLOSURE_MISMATCH_ABS/1_00_000:.0f} lakh or "
                f"{config.DISCLOSURE_MISMATCH_PCT*100:.0f}% — whichever lower."
            ),
        },
        {
            "#": 4,
            "Requirement": (
                "Outstanding balances at period end disclosed for each RP, "
                "including terms, conditions, and whether secured"
            ),
            "Ind AS Reference": "Ind AS 24.18(b)(ii)",
            "Status": CL_NOT_VERIFIED,
            "Notes": (
                "Verify closing balances in disclosure match the GL ledger "
                "balances as at period end (Module 6 Step 5)."
            ),
        },
        {
            "#": 5,
            "Requirement": (
                "Provisions for doubtful debts on outstanding balances with "
                "related parties disclosed"
            ),
            "Ind AS Reference": "Ind AS 24.18(b)(iii)",
            "Status": CL_NOT_VERIFIED,
            "Notes": (
                "Check if any RP receivable has an associated provision; "
                "disclosure must quantify the provision separately."
            ),
        },
        {
            "#": 6,
            "Requirement": (
                "Expense recognised during the period for bad or doubtful debts "
                "due from related parties disclosed"
            ),
            "Ind AS Reference": "Ind AS 24.18(b)(iv)",
            "Status": CL_NOT_VERIFIED,
            "Notes": (
                "Verify P&L for any write-offs or provisions charged on RP balances "
                "and confirm they are specifically disclosed."
            ),
        },
        {
            "#": 7,
            "Requirement": (
                "KMP compensation disclosed in total and by category: "
                "(i) short-term employee benefits, (ii) post-employment benefits, "
                "(iii) other long-term benefits, (iv) termination benefits, "
                "(v) share-based payments"
                if has_kmp else
                "KMP compensation — not applicable (no KMP identified in RP Master)"
            ),
            "Ind AS Reference": "Ind AS 24.17",
            "Status": CL_NOT_VERIFIED if has_kmp else CL_NA,
            "Notes": (
                "Verify Note on Employee Benefits / Related Party disclosures shows "
                "KMP compensation split into all five categories per Ind AS 24.17."
                if has_kmp else
                "No KMP in RP Master."
            ),
        },
        {
            "#": 8,
            "Requirement": (
                "Parent company name disclosed even if no transactions occurred "
                "between the entity and its parent during the period"
                if has_parent else
                "Parent company — not applicable (entity has no parent)"
            ),
            "Ind AS Reference": "Ind AS 24.13",
            "Status": CL_NOT_VERIFIED if has_parent else CL_NA,
            "Notes": (
                "Per Ind AS 24.13, the parent's name must be disclosed irrespective "
                "of whether any transactions took place."
                if has_parent else
                "No parent company."
            ),
        },
        {
            "#": 9,
            "Requirement": (
                "Ultimate controlling entity (or entity at the top of the group) "
                "name disclosed if different from the immediate parent"
            ),
            "Ind AS Reference": "Ind AS 24.13",
            "Status": CL_NOT_VERIFIED,
            "Notes": (
                "If the immediate parent is not the ultimate controlling entity, "
                "both must be separately named in the disclosure."
            ),
        },
        {
            "#": 10,
            "Requirement": (
                "Government-related entity exemptions claimed — adequate "
                "justification and quantification provided"
                if has_govt_entity else
                "Government-related entity exemptions — not applicable "
                "(no government-related entities identified)"
            ),
            "Ind AS Reference": "Ind AS 24.25–27",
            "Status": CL_NOT_VERIFIED if has_govt_entity else CL_NA,
            "Notes": (
                "Per Ind AS 24.26, even with the exemption, the entity must disclose "
                "the nature and amount of individually significant transactions."
                if has_govt_entity else
                "No government-related entities in RP Master."
            ),
        },
    ]

    return pd.DataFrame(items)[["#", "Requirement", "Ind AS Reference", "Status", "Notes"]]


# ─── Step 5: Outstanding Balance Reconciliation ──────────────────────────────

def reconcile_outstanding_balances(
    gl_balances: pd.DataFrame,
    disclosure_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Compare GL closing balances (debit - credit net) per RP against the
    outstanding_balance column in the disclosure file.

    Args:
        gl_balances:   DataFrame with columns: rp_name, gl_outstanding_rs.
                       (from build_gl_aggregate second return value)
        disclosure_df: FS disclosure DataFrame.

    Returns:
        Reconciliation DataFrame with GL balance vs disclosed balance and variance.
    """
    if disclosure_df is None or disclosure_df.empty:
        return pd.DataFrame()
    if "outstanding_balance" not in disclosure_df.columns:
        return pd.DataFrame()
    if gl_balances.empty:
        return pd.DataFrame()

    disc_rp_names = disclosure_df["rp_name"].dropna().tolist()
    results = []

    # Aggregate outstanding balances by RP in disclosure
    disc_bal = (
        disclosure_df.groupby("rp_name")["outstanding_balance"]
        .sum()
        .reset_index()
    )
    disc_bal.columns = ["rp_name", "disc_outstanding_rs"]

    for _, gl_row in gl_balances.iterrows():
        matched = _fuzzy_rp_match(gl_row["rp_name"], disc_rp_names)
        if matched is None:
            continue

        disc_rows = disc_bal[
            disc_bal["rp_name"].apply(
                lambda n: fuzz.token_sort_ratio(_normalise(n), _normalise(matched)) >= 80
            )
        ]
        disc_bal_amt = _safe_float(disc_rows["disc_outstanding_rs"].sum()) if not disc_rows.empty else 0.0
        gl_bal_amt   = _safe_float(gl_row["gl_outstanding_rs"])
        variance     = abs(gl_bal_amt - disc_bal_amt)
        pct          = (variance / disc_bal_amt * 100) if disc_bal_amt else 100.0

        is_mismatch = variance > ABS_THRESHOLD and pct > (PCT_THRESHOLD * 100)

        results.append({
            "rp_name":             gl_row["rp_name"],
            "gl_balance_rs":       gl_bal_amt,
            "disclosed_balance_rs":disc_bal_amt,
            "variance_rs":         gl_bal_amt - disc_bal_amt,
            "variance_pct":        pct,
            "status":              STATUS_MISMATCH if is_mismatch else STATUS_CLEAN,
            "GL Balance":          fmt_cr(gl_bal_amt),
            "Disclosed Balance":   fmt_cr(disc_bal_amt),
            "Variance":            fmt_cr(gl_bal_amt - disc_bal_amt),
            "Variance %":          fmt_pct(pct),
        })

    if not results:
        return pd.DataFrame()
    return pd.DataFrame(results).sort_values("status").reset_index(drop=True)


# ─── Plotly chart ─────────────────────────────────────────────────────────────

def build_chart(
    omissions_df: pd.DataFrame,
    recon_df: pd.DataFrame,
) -> Optional[go.Figure]:
    """
    Bar chart showing: GL amount vs Disclosed amount per RP × nature.
    Omissions shown in red, mismatches in orange, reconciled in green.
    """
    rows = []

    if recon_df is not None and not recon_df.empty:
        for _, r in recon_df.iterrows():
            colour = config.RISK_ORANGE if r[COL_DISC_STATUS] == STATUS_MISMATCH else config.KKC_GREEN
            rows.append({
                "label":    f"{str(r.get('rp_name',''))[:18]} / {str(r.get('transaction_nature',''))[:12]}",
                "GL":       r.get("gl_aggregate_rs", 0) / 1_00_00_000,
                "Disclosed":r.get("disclosed_amount_rs", 0) / 1_00_00_000,
                "colour":   colour,
            })

    if omissions_df is not None and not omissions_df.empty:
        for _, r in omissions_df.iterrows():
            rows.append({
                "label":    f"{str(r.get('rp_name',''))[:18]} / {str(r.get('transaction_nature',''))[:12]}",
                "GL":       r.get("gl_aggregate_rs", 0) / 1_00_00_000,
                "Disclosed":0,
                "colour":   config.RISK_RED,
            })

    if not rows:
        return None

    df = pd.DataFrame(rows)
    fig = go.Figure()

    fig.add_trace(go.Bar(
        name="GL Aggregate",
        y=df["label"],
        x=df["GL"],
        orientation="h",
        marker_color=df["colour"].tolist(),
        opacity=0.9,
        text=[f"Rs.{v:.1f}Cr" for v in df["GL"]],
        textposition="auto",
    ))
    fig.add_trace(go.Bar(
        name="Disclosed Amount",
        y=df["label"],
        x=df["Disclosed"],
        orientation="h",
        marker_color="rgba(70,114,196,0.6)",
        opacity=0.7,
        text=[f"Rs.{v:.1f}Cr" if v else "NOT DISCLOSED" for v in df["Disclosed"]],
        textposition="auto",
    ))

    fig.update_layout(
        title="Ind AS 24 Disclosure Completeness — GL vs Disclosed Amount (Rs. Crore)",
        xaxis_title="Amount (Rs. Crore)",
        barmode="overlay",
        plot_bgcolor="white",
        margin=dict(l=20, r=40, t=50, b=20),
        height=max(350, len(df) * 55 + 130),
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    return fig


# ─── Module entry point ───────────────────────────────────────────────────────

def run(
    classified_df:  pd.DataFrame,
    disclosure_df:  Optional[pd.DataFrame],
    rp_master_df:   Optional[pd.DataFrame] = None,
) -> dict:
    """
    Module 6 entry point — Disclosure Completeness Checker.
    Applicable to all client types.

    Args:
        classified_df: Classified RPT DataFrame from Module 2
                       (confirmed RPs with transaction_nature).
        disclosure_df: FS disclosure DataFrame (Input 3). May be None if not uploaded.
        rp_master_df:  RP Master (optional — used to detect KMP, parent, govt entities).

    Returns:
        Standard module result dict as specified in CLAUDE.md.
    """
    if classified_df is None or classified_df.empty:
        return _not_applicable("No classified RPT data provided. Run Module 2 first.")

    if disclosure_df is None or disclosure_df.empty:
        return _not_applicable(
            "Disclosure file (Input 3) not uploaded. "
            "Upload the FS RPT disclosure table to run completeness checks."
        )

    # ── Detect context flags from RP master ──────────────────────────────────
    has_kmp = has_parent = False
    has_govt = False
    if rp_master_df is not None and not rp_master_df.empty:
        if "relationship_type" in rp_master_df.columns:
            rels = rp_master_df["relationship_type"].str.lower().fillna("").tolist()
            has_kmp    = any("kmp" in r or "relative" in r for r in rels)
            has_parent = any("parent" in r for r in rels)
            has_govt   = any("government" in r for r in rels)

    # ── Step 1 & aggregation: build GL aggregate ─────────────────────────────
    gl_agg, gl_balances = build_gl_aggregate(classified_df)

    # ── Step 2: Omission detection ────────────────────────────────────────────
    omissions_df = detect_omissions(gl_agg, disclosure_df)

    # ── Step 3: Amount reconciliation ────────────────────────────────────────
    recon_df = reconcile_amounts(gl_agg, disclosure_df)

    # ── Step 4: Ind AS 24 checklist ───────────────────────────────────────────
    checklist_df = build_indas24_checklist(
        has_kmp=has_kmp, has_parent=has_parent, has_govt_entity=has_govt
    )

    # ── Step 5: Outstanding balance reconciliation ────────────────────────────
    balance_recon_df = reconcile_outstanding_balances(gl_balances, disclosure_df)

    # ── Compute summary stats ─────────────────────────────────────────────────
    omission_count  = len(omissions_df) if omissions_df is not None else 0
    mismatch_count  = (
        int((recon_df[COL_DISC_STATUS] == STATUS_MISMATCH).sum())
        if recon_df is not None and not recon_df.empty else 0
    )
    bal_mismatch_n  = (
        int((balance_recon_df["status"] == STATUS_MISMATCH).sum())
        if balance_recon_df is not None and not balance_recon_df.empty else 0
    )
    total_gl_rp_nature = len(gl_agg)
    flag_count = omission_count + mismatch_count

    # Total undisclosed amount
    undisclosed_amt = (
        omissions_df["gl_aggregate_rs"].sum()
        if omissions_df is not None and not omissions_df.empty
        and "gl_aggregate_rs" in omissions_df.columns else 0
    )
    total_gl_amt = gl_agg["gl_aggregate_rs"].sum() if not gl_agg.empty else 0
    undisclosed_pct = undisclosed_amt / total_gl_amt * 100 if total_gl_amt > 0 else 0

    # ── Risk rating ───────────────────────────────────────────────────────────
    if omission_count > 0:
        risk = "High"
    elif mismatch_count > 0 or bal_mismatch_n > 0:
        risk = "Medium"
    else:
        risk = "Low"

    # ── Key findings ──────────────────────────────────────────────────────────
    key_findings = [
        f"{total_gl_rp_nature} GL RPT combinations (RP x Nature) analysed.",
    ]
    if omission_count:
        omit_rps = (
            omissions_df["rp_name"].unique().tolist()
            if "rp_name" in omissions_df.columns else []
        )
        key_findings.append(
            f"DISCLOSURE GAPS: {omission_count} RP-nature combination(s) found in GL "
            f"but NOT disclosed in financial statements. "
            f"RPs: {', '.join(omit_rps)}. "
            f"Undisclosed amount: {fmt_cr(undisclosed_amt)} "
            f"({undisclosed_pct:.1f}% of total RPT volume)."
        )
    else:
        key_findings.append("No disclosure omissions detected — all GL RPTs have matching disclosures.")

    if mismatch_count:
        mismatch_rows = recon_df[recon_df[COL_DISC_STATUS] == STATUS_MISMATCH]
        for _, r in mismatch_rows.iterrows():
            key_findings.append(
                f"AMOUNT MISMATCH: {r.get('rp_name','')} / {r.get('transaction_nature','')} — "
                f"GL = {r.get('GL Amount','')}, Disclosed = {r.get('Disclosed Amount','')}, "
                f"Variance = {r.get('Variance','')} ({r.get('Variance %','')})."
            )
    else:
        key_findings.append(
            "No material amount mismatches detected between GL and disclosed amounts."
        )

    if bal_mismatch_n:
        key_findings.append(
            f"{bal_mismatch_n} outstanding balance mismatch(es) detected — "
            "verify closing balances in Notes to Accounts."
        )

    not_verified = int((checklist_df["Status"] == CL_NOT_VERIFIED).sum())
    key_findings.append(
        f"Ind AS 24 checklist: {len(checklist_df)} items — "
        f"{not_verified} require auditor verification."
    )

    # Combine flagged items into one flagged_df
    flagged_parts = []
    if omissions_df is not None and not omissions_df.empty:
        flagged_parts.append(omissions_df)
    if recon_df is not None and not recon_df.empty:
        mismatch_rows = recon_df[recon_df[COL_DISC_STATUS] == STATUS_MISMATCH].copy()
        if not mismatch_rows.empty:
            flagged_parts.append(mismatch_rows)
    flagged_df = pd.concat(flagged_parts, ignore_index=True) if flagged_parts else pd.DataFrame()

    return {
        "module_name":       "Disclosure Completeness Checker",
        "applicable":        True,
        "flagged_df":        flagged_df,
        "summary_df":        recon_df if recon_df is not None else pd.DataFrame(),
        "flag_count":        flag_count,
        "population_count":  total_gl_rp_nature,
        "flag_pct":          round(flag_count / total_gl_rp_nature * 100, 1) if total_gl_rp_nature else 0,
        "risk_rating":       risk,
        "key_findings":      key_findings,
        "chart":             build_chart(omissions_df, recon_df),
        "checklist":         checklist_df.to_dict(orient="records"),
        # Extra outputs
        "omissions_df":      omissions_df,
        "recon_df":          recon_df,
        "balance_recon_df":  balance_recon_df,
        "checklist_df":      checklist_df,
        "gl_agg":            gl_agg,
        "gl_balances":       gl_balances,
    }


def _not_applicable(reason: str) -> dict:
    """Return a standard 'not applicable' result dict."""
    return {
        "module_name":      "Disclosure Completeness Checker",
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
        "omissions_df":     pd.DataFrame(),
        "recon_df":         pd.DataFrame(),
        "balance_recon_df": pd.DataFrame(),
        "checklist_df":     pd.DataFrame(),
        "gl_agg":           pd.DataFrame(),
        "gl_balances":      pd.DataFrame(),
    }
