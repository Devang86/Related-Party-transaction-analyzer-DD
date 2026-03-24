"""
utils/column_mapper.py — KKC RPT Analyzer
Fuzzy column detection and auditor override UI.

Detects standard GL field names from any uploaded DataFrame using
rapidfuzz token_sort_ratio scoring, presents a confirmation table
in Streamlit, allows per-column override via dropdown, and returns
a DataFrame with columns renamed to the standard field names.
"""

import pandas as pd
import streamlit as st
from rapidfuzz import fuzz
from typing import Optional

# ─── Standard GL field definitions ──────────────────────────────────────────
# Each standard field lists the known aliases used in real-world GL exports.
# Scoring is done against all aliases; the best match wins.

STANDARD_GL_FIELDS: dict[str, list[str]] = {
    "voucher_date": [
        "date", "transaction date", "trans date", "posting date",
        "voucher date", "doc date", "entry date", "txn date",
        "value date", "gl date",
    ],
    "voucher_no": [
        "voucher no", "voucher number", "doc no", "document no",
        "je no", "reference no", "ref no", "journal no",
        "entry no", "transaction no", "txn no", "vch no",
    ],
    "ledger_name": [
        "ledger name", "account name", "party name", "counterparty",
        "party ledger name", "ledger", "account", "party",
        "vendor name", "customer name", "gl account name",
        "party / ledger name", "ledger / party name",
    ],
    "ledger_code": [
        "ledger code", "account code", "gl code", "account no",
        "ledger no", "gl account code", "cost center code",
        "account id", "ledger id",
    ],
    "debit_amount": [
        "debit", "dr amount", "dr amt", "debit amount",
        "debit value", "dr", "debit side", "amount dr",
    ],
    "credit_amount": [
        "credit", "cr amount", "cr amt", "credit amount",
        "credit value", "cr", "credit side", "amount cr",
    ],
    "narration": [
        "narration", "description", "remarks", "particulars",
        "narr", "narr.", "details", "memo", "note",
        "transaction details", "txn description",
    ],
    "voucher_type": [
        "voucher type", "transaction type", "journal type",
        "vch type", "doc type", "entry type", "txn type",
        "transaction category",
    ],
    "entry_type": [
        "entry type", "manual", "auto", "system", "source",
        "entry mode", "input type", "created by type",
        "made by",
    ],
}

# Minimum score to auto-accept a match (0–100)
AUTO_ACCEPT_THRESHOLD = 65
# Minimum score to show a candidate (below this → "Not Mapped")
CANDIDATE_THRESHOLD = 40


# ─── Core scoring function ───────────────────────────────────────────────────

def _best_match_for_column(
    col_name: str,
    standard_fields: dict[str, list[str]],
) -> tuple[Optional[str], int]:
    """
    Given an uploaded column name, find the best matching standard field.

    Args:
        col_name: Raw column name from the uploaded file.
        standard_fields: Dict mapping standard field → list of known aliases.

    Returns:
        Tuple of (best_standard_field_name, best_score).
        best_standard_field_name is None if no alias scores above CANDIDATE_THRESHOLD.
    """
    col_lower = col_name.strip().lower()
    best_field = None
    best_score = 0

    for field, aliases in standard_fields.items():
        for alias in aliases:
            score = fuzz.token_sort_ratio(col_lower, alias.lower())
            if score > best_score:
                best_score = score
                best_field = field

    if best_score < CANDIDATE_THRESHOLD:
        return None, best_score
    return best_field, best_score


def build_mapping(
    uploaded_columns: list[str],
    standard_fields: dict[str, list[str]] = STANDARD_GL_FIELDS,
) -> dict[str, dict]:
    """
    Build an initial mapping from uploaded column names to standard fields.

    Args:
        uploaded_columns: List of column names from the uploaded DataFrame.
        standard_fields: Standard field definitions (default: GL fields).

    Returns:
        Dict keyed by uploaded column name, each value containing:
            {
                "mapped_to": str or None,   # best-match standard field
                "score":     int,           # fuzzy score 0–100
                "auto":      bool,          # True if score ≥ AUTO_ACCEPT_THRESHOLD
            }
    """
    mapping: dict[str, dict] = {}
    already_claimed: set[str] = set()  # prevent two cols mapping to same field

    # Score all columns first, then assign greedily (best score wins each field)
    scored: list[tuple[str, str | None, int]] = []
    for col in uploaded_columns:
        field, score = _best_match_for_column(col, standard_fields)
        scored.append((col, field, score))

    # Sort descending by score so high-confidence matches claim fields first
    scored.sort(key=lambda x: x[2], reverse=True)

    for col, field, score in scored:
        if field is None or field in already_claimed:
            mapping[col] = {"mapped_to": None, "score": score, "auto": False}
        else:
            auto = score >= AUTO_ACCEPT_THRESHOLD
            mapping[col] = {"mapped_to": field, "score": score, "auto": auto}
            already_claimed.add(field)

    return mapping


# ─── Streamlit UI component ──────────────────────────────────────────────────

def render_column_mapper(
    df: pd.DataFrame,
    key_prefix: str = "col_map",
    standard_fields: dict[str, list[str]] = STANDARD_GL_FIELDS,
) -> pd.DataFrame:
    """
    Render the column mapping confirmation UI in Streamlit and return
    a DataFrame with columns renamed to standard field names.

    Args:
        df: Uploaded DataFrame with original column names.
        key_prefix: Unique prefix for Streamlit widget keys (avoids conflicts
                    if multiple mappers are shown on the same page).
        standard_fields: Standard field definitions (default: GL fields).

    Returns:
        DataFrame with columns renamed to matched standard fields.
        Columns that could not be mapped retain their original names.
    """
    uploaded_cols = list(df.columns)
    initial_mapping = build_mapping(uploaded_cols, standard_fields)

    st.markdown("#### Column Mapping")
    st.caption(
        "Auto-detected column mapping is shown below. "
        "Review and override any incorrect mappings before proceeding."
    )

    # ── Dropdown options ──
    field_options = ["(Not Mapped)"] + list(standard_fields.keys())

    # ── Build the UI table row-by-row ──
    final_mapping: dict[str, str | None] = {}   # uploaded col → standard field or None
    has_unmapped_required = False

    header_cols = st.columns([2.5, 2.5, 1.2, 1.5])
    header_cols[0].markdown("**Uploaded Column**")
    header_cols[1].markdown("**Mapped To (Standard Field)**")
    header_cols[2].markdown("**Score**")
    header_cols[3].markdown("**Status**")

    st.markdown('<hr style="margin:4px 0 8px 0">', unsafe_allow_html=True)

    # Track which standard fields have already been selected (for duplicate detection)
    selected_fields: dict[str, str] = {}   # standard_field → uploaded col that claimed it

    override_values: dict[str, str] = {}  # collect all widget values first

    for col in uploaded_cols:
        info = initial_mapping[col]
        auto_field = info["mapped_to"]
        score = info["score"]
        default_idx = (
            field_options.index(auto_field)
            if auto_field and auto_field in field_options
            else 0
        )

        row = st.columns([2.5, 2.5, 1.2, 1.5])
        row[0].markdown(f"`{col}`")
        chosen = row[1].selectbox(
            label=f"map_{col}",
            options=field_options,
            index=default_idx,
            key=f"{key_prefix}_{col}",
            label_visibility="collapsed",
        )
        override_values[col] = chosen

        # Score badge
        if chosen == "(Not Mapped)":
            row[2].markdown("—")
        else:
            color = "#7CB542" if score >= AUTO_ACCEPT_THRESHOLD else (
                "#FFA500" if score >= CANDIDATE_THRESHOLD else "#FF0000"
            )
            row[2].markdown(
                f'<span style="color:{color};font-weight:600">{score}</span>',
                unsafe_allow_html=True,
            )

    # ── Second pass: resolve final mapping and show status badges ──
    # (We do this after all widgets are rendered so Streamlit doesn't re-render)
    claimed_fields: dict[str, str] = {}  # standard_field → first col that claimed it

    for col in uploaded_cols:
        chosen = override_values[col]
        if chosen == "(Not Mapped)":
            final_mapping[col] = None
        elif chosen in claimed_fields:
            # Duplicate — user mapped two cols to same standard field
            final_mapping[col] = None  # let the first claimant keep it
        else:
            final_mapping[col] = chosen
            claimed_fields[chosen] = col

    # ── Summary warnings ──
    unmapped_cols = [c for c, v in final_mapping.items() if v is None]
    duplicate_warning = [
        c for c in uploaded_cols
        if override_values[c] != "(Not Mapped)"
        and final_mapping[c] is None  # was overridden but lost to duplicate
    ]

    # Required fields check
    required_fields = {"voucher_date", "ledger_name"}
    mapped_standard = set(v for v in final_mapping.values() if v)
    missing_required = required_fields - mapped_standard

    st.markdown("---")
    col_sum1, col_sum2 = st.columns(2)

    with col_sum1:
        mapped_count = len([v for v in final_mapping.values() if v])
        st.markdown(
            f"**{mapped_count} of {len(uploaded_cols)} columns mapped** "
            f"to standard fields."
        )

    with col_sum2:
        if missing_required:
            st.error(
                f"Required field(s) not mapped: "
                f"**{', '.join(missing_required)}**. "
                f"Analysis cannot proceed without these."
            )
        elif unmapped_cols:
            st.warning(
                f"{len(unmapped_cols)} column(s) not mapped and will be "
                f"excluded from analysis: `{'`, `'.join(unmapped_cols)}`"
            )
        else:
            st.success("All columns mapped successfully.")

    if duplicate_warning:
        st.warning(
            f"Duplicate mapping detected. The following column(s) were mapped "
            f"to a field already claimed by another column and have been reset "
            f"to Not Mapped: `{'`, `'.join(duplicate_warning)}`"
        )

    # ── Build and return the renamed DataFrame ──
    rename_map = {col: std for col, std in final_mapping.items() if std}
    df_renamed = df.rename(columns=rename_map)

    # Drop columns that were explicitly not mapped (keep originals for unmapped)
    return df_renamed, final_mapping


# ─── Standalone (non-Streamlit) rename utility ───────────────────────────────

def apply_mapping(
    df: pd.DataFrame,
    final_mapping: dict[str, str | None],
) -> pd.DataFrame:
    """
    Apply a pre-computed mapping dict to a DataFrame.
    Useful for re-applying a confirmed mapping without re-rendering UI.

    Args:
        df: Original DataFrame.
        final_mapping: Dict of {uploaded_col → standard_field or None}.

    Returns:
        DataFrame with columns renamed per the mapping.
    """
    rename_map = {col: std for col, std in final_mapping.items() if std}
    return df.rename(columns=rename_map)


def get_mapping_summary(final_mapping: dict[str, str | None]) -> pd.DataFrame:
    """
    Return a plain DataFrame summarising the column mapping.
    Suitable for display or inclusion in audit workpapers.

    Args:
        final_mapping: Dict of {uploaded_col → standard_field or None}.

    Returns:
        DataFrame with columns: Uploaded Column, Standard Field, Status.
    """
    rows = []
    for col, std in final_mapping.items():
        rows.append({
            "Uploaded Column":  col,
            "Standard Field":   std if std else "Not Mapped",
            "Status":           "Mapped" if std else "Not Mapped",
        })
    return pd.DataFrame(rows)
