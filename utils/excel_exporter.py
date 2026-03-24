"""
utils/excel_exporter.py — KKC RPT Analyzer
Builds the 15-sheet Excel audit workpaper.

File naming: KKC_RPT_[ClientName]_[Period]_[DDMMYYYY].xlsx
Branding:
  - Header rows: KKC Green (#7CB542) fill, white bold text
  - Alternating data rows: white / light grey (#F2F2F2)
  - Risk cells: Red (#FF0000) / Orange (#FFA500) / Green (#7CB542)
  - Amounts: Indian number format ₹ #,##,##0.00
  - Dates: DD-MMM-YYYY
  - Freeze top row on every sheet
  - Auto-fit columns (capped at 50 chars)
  - Sheet tabs colour-coded by module risk rating
"""

import io
import re
import datetime
import pandas as pd
import numpy as np
from typing import Optional, Any
from openpyxl import Workbook
from openpyxl.styles import (
    PatternFill, Font, Alignment, Border, Side, numbers
)
from openpyxl.utils import get_column_letter
from openpyxl.styles.numbers import FORMAT_DATE_DDMMYY
from openpyxl.worksheet.worksheet import Worksheet

import config

# ─── Colour constants (openpyxl uses ARGB — prefix FF for full opacity) ───────
def _hex(h: str) -> str:
    """Strip leading # and ensure 6-char hex."""
    return h.lstrip("#").upper()

C_KKC_GREEN   = _hex(config.KKC_GREEN)       # 7CB542
C_KKC_GREY    = _hex(config.KKC_GREY)        # 808285
C_LIGHT_GREY  = _hex(config.KKC_LIGHT_GREY)  # F2F2F2
C_RED         = _hex(config.RISK_RED)         # FF0000
C_ORANGE      = _hex(config.RISK_ORANGE)      # FFA500
C_BLUE        = _hex(config.RISK_BLUE)        # 4472C4
C_WHITE       = "FFFFFF"
C_BLACK       = "000000"

# ─── Pre-built fill objects ───────────────────────────────────────────────────
FILL_GREEN      = PatternFill("solid", fgColor=C_KKC_GREEN)
FILL_GREY_ROW   = PatternFill("solid", fgColor=C_LIGHT_GREY)
FILL_WHITE      = PatternFill("solid", fgColor=C_WHITE)
FILL_RED        = PatternFill("solid", fgColor=C_RED)
FILL_ORANGE     = PatternFill("solid", fgColor=C_ORANGE)
FILL_BLUE       = PatternFill("solid", fgColor=C_BLUE)
FILL_RISK_GREEN = PatternFill("solid", fgColor=C_KKC_GREEN)

# ─── Font objects ─────────────────────────────────────────────────────────────
FONT_HEADER   = Font(name="Calibri", bold=True, color=C_WHITE, size=11)
FONT_TITLE    = Font(name="Calibri", bold=True, color=C_KKC_GREEN, size=13)
FONT_SUBTITLE = Font(name="Calibri", bold=True, color=C_BLACK, size=11)
FONT_BODY     = Font(name="Calibri", size=10)
FONT_BOLD     = Font(name="Calibri", bold=True, size=10)
FONT_RED      = Font(name="Calibri", bold=True, color=C_RED, size=10)
FONT_ORANGE   = Font(name="Calibri", bold=True, color=C_ORANGE, size=10)
FONT_GREEN_BLD= Font(name="Calibri", bold=True, color=C_KKC_GREEN, size=10)
FONT_WHITE_BLD= Font(name="Calibri", bold=True, color=C_WHITE, size=10)

# ─── Alignment ────────────────────────────────────────────────────────────────
ALIGN_LEFT   = Alignment(horizontal="left",   vertical="center", wrap_text=False)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=False)
ALIGN_RIGHT  = Alignment(horizontal="right",  vertical="center", wrap_text=False)
ALIGN_WRAP   = Alignment(horizontal="left",   vertical="center", wrap_text=True)

# ─── Thin border ─────────────────────────────────────────────────────────────
_THIN  = Side(style="thin",   color="CCCCCC")
_MED   = Side(style="medium", color="AAAAAA")
BORDER_THIN   = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
BORDER_BOTTOM = Border(bottom=_MED)

# ─── Number formats ───────────────────────────────────────────────────────────
# Indian lakh/crore format: uses comma groups of 2 after the first 3 digits
FMT_INR      = '#,##,##0.00'   # e.g. ₹1,23,45,678.00
FMT_INR_CR   = '#,##0.00" Cr"'
FMT_PCT      = '0.00"%"'
FMT_DATE     = 'DD-MMM-YYYY'
FMT_INT      = '#,##0'

# ─── Tab colours by risk rating ───────────────────────────────────────────────
TAB_COLOURS = {
    "High":   C_RED,
    "Medium": C_ORANGE,
    "Low":    C_KKC_GREEN,
    "N/A":    C_KKC_GREY,
}


# ─────────────────────────────────────────────────────────────────────────────
#  LOW-LEVEL HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def _cell(ws: Worksheet, row: int, col: int, value=None,
          font=None, fill=None, align=None, border=None, fmt=None):
    """Write a cell and apply formatting in one call."""
    c = ws.cell(row=row, column=col, value=value)
    if font:   c.font      = font
    if fill:   c.fill      = fill
    if align:  c.alignment = align
    if border: c.border    = border
    if fmt:    c.number_format = fmt
    return c


def _header_row(ws: Worksheet, row: int, columns: list[str]):
    """Write a green header row with white bold text."""
    for col_idx, col_name in enumerate(columns, 1):
        _cell(ws, row, col_idx, col_name,
              font=FONT_HEADER, fill=FILL_GREEN,
              align=ALIGN_CENTER, border=BORDER_THIN)


def _data_row(ws: Worksheet, row: int, values: list,
              is_even: bool, formats: dict = None, risk_col: int = None):
    """
    Write a data row with alternating fills.
    formats: {col_index: number_format_string}
    risk_col: 1-based column index whose value determines risk fill colour.
    """
    fill = FILL_GREY_ROW if is_even else FILL_WHITE
    formats = formats or {}
    for col_idx, val in enumerate(values, 1):
        fmt = formats.get(col_idx)
        c = _cell(ws, row, col_idx, val,
                  font=FONT_BODY, fill=fill,
                  align=ALIGN_LEFT, border=BORDER_THIN, fmt=fmt)
        if col_idx == risk_col and isinstance(val, str):
            risk_fill, risk_font = _risk_style(val)
            c.fill = risk_fill
            c.font = risk_font


def _risk_style(risk_text: str):
    """Return (fill, font) tuple for a risk/status cell."""
    t = risk_text.upper()
    if any(w in t for w in ("HIGH", "BREACH", "RED", "FAIL", "OMISSION", "MISMATCH")):
        return FILL_RED, FONT_WHITE_BLD
    elif any(w in t for w in ("MEDIUM", "WARNING", "ORANGE")):
        return FILL_ORANGE, FONT_WHITE_BLD
    elif any(w in t for w in ("LOW", "COMPLIANT", "GREEN", "CLEAN", "RECONCILED", "PASS")):
        return FILL_RISK_GREEN, FONT_WHITE_BLD
    elif any(w in t for w in ("N/A", "NOT APPLICABLE", "BLUE", "INFORMATION")):
        return FILL_BLUE, FONT_WHITE_BLD
    else:
        return FILL_WHITE, FONT_BODY


def _autofit_columns(ws: Worksheet, max_width: int = 50, min_width: int = 8):
    """Auto-fit column widths by scanning cell content."""
    col_widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is not None:
                try:
                    length = len(str(cell.value))
                    col = cell.column
                    if col not in col_widths or length > col_widths[col]:
                        col_widths[col] = length
                except Exception:
                    pass
    for col_idx, width in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = (
            max(min_width, min(width + 2, max_width))
        )


def _freeze_top_row(ws: Worksheet):
    """Freeze the first row (header) of the sheet."""
    ws.freeze_panes = "A2"


def _write_df(ws: Worksheet, df: pd.DataFrame,
              start_row: int = 1,
              col_formats: dict = None,
              risk_col_name: str = None) -> int:
    """
    Write a DataFrame to a worksheet starting at start_row.
    Returns the last row written.

    col_formats: {column_name: openpyxl_format_string}
    risk_col_name: column name whose values are risk-coloured.
    """
    if df is None or df.empty:
        _cell(ws, start_row, 1, "No data available.",
              font=FONT_BODY, fill=FILL_WHITE, align=ALIGN_LEFT)
        return start_row

    col_formats = col_formats or {}
    display_cols = [c for c in df.columns if not c.startswith("_")]
    col_list = display_cols

    # Detect risk column index (1-based)
    risk_col_idx = None
    if risk_col_name and risk_col_name in col_list:
        risk_col_idx = col_list.index(risk_col_name) + 1

    # Header
    _header_row(ws, start_row, col_list)

    # Data
    fmt_map: dict[int, str] = {}
    for col_name, fmt in col_formats.items():
        if col_name in col_list:
            fmt_map[col_list.index(col_name) + 1] = fmt

    for i, (_, row) in enumerate(df[col_list].iterrows()):
        row_idx = start_row + 1 + i
        values  = [_clean_val(v) for v in row]
        _data_row(ws, row_idx, values,
                  is_even=(i % 2 == 1),
                  formats=fmt_map,
                  risk_col=risk_col_idx)

    return start_row + len(df)


def _clean_val(val):
    """Convert pandas NA / numpy types to plain Python for openpyxl."""
    if val is None:
        return None
    if isinstance(val, float) and np.isnan(val):
        return None
    if isinstance(val, (np.integer,)):
        return int(val)
    if isinstance(val, (np.floating,)):
        return float(val)
    if isinstance(val, pd.Timestamp):
        return val.to_pydatetime()
    if isinstance(val, (pd.NaT.__class__,)):
        return None
    return val


def _section_title(ws: Worksheet, row: int, title: str, ncols: int = 10):
    """Write a merged section title with KKC green text, no fill."""
    ws.merge_cells(start_row=row, start_column=1,
                   end_row=row, end_column=min(ncols, 15))
    c = ws.cell(row=row, column=1, value=title)
    c.font      = FONT_TITLE
    c.alignment = ALIGN_LEFT
    c.border    = BORDER_BOTTOM


def _kv_row(ws: Worksheet, row: int, key: str, value, bold_value: bool = False):
    """Write a key-value pair row (label in col 1, value in col 2)."""
    _cell(ws, row, 1, key,   font=FONT_BOLD,  fill=FILL_WHITE, align=ALIGN_LEFT)
    vfont = FONT_BOLD if bold_value else FONT_BODY
    _cell(ws, row, 2, value, font=vfont,       fill=FILL_WHITE, align=ALIGN_LEFT)


# ─────────────────────────────────────────────────────────────────────────────
#  SHEET BUILDERS
# ─────────────────────────────────────────────────────────────────────────────

def _sheet1_summary(ws: Worksheet, results: dict, params: dict):
    """Sheet 1: Summary Dashboard — layout exactly per CLAUDE.md."""
    ws.column_dimensions["A"].width = 32
    ws.column_dimensions["B"].width = 28
    ws.column_dimensions["C"].width = 18
    ws.column_dimensions["D"].width = 28
    ws.column_dimensions["E"].width = 22

    run_date = datetime.datetime.now().strftime(config.DISPLAY_DATE_FORMAT)
    overall_risk = _compute_overall_risk(results)

    # Row 1 — Firm name banner
    ws.merge_cells("A1:E1")
    c = ws.cell(row=1, column=1,
                value="KKC & Associates LLP — Related Party Transaction Analysis")
    c.font = Font(name="Calibri", bold=True, color=C_WHITE, size=14)
    c.fill = FILL_GREEN
    c.alignment = ALIGN_CENTER
    ws.row_dimensions[1].height = 22

    # Row 2 — Client / Period / Type
    r2 = [
        f"Client: {params.get('client_name', '')}",
        f"Period: {params.get('financial_year', '')}",
        f"Client Type: {params.get('client_type', '')}",
    ]
    for ci, txt in enumerate(r2, 1):
        _cell(ws, 2, ci, txt, font=FONT_BOLD, fill=FILL_WHITE, align=ALIGN_LEFT)

    # Row 3 — Prepared by / Run date
    _cell(ws, 3, 1, f"Prepared By: {params.get('prepared_by', '')}",
          font=FONT_BODY, fill=FILL_WHITE, align=ALIGN_LEFT)
    _cell(ws, 3, 2, f"Run Date: {run_date}",
          font=FONT_BODY, fill=FILL_WHITE, align=ALIGN_LEFT)

    # Row 4 — Financial parameters
    _cell(ws, 4, 1,
          f"Annual Turnover: Rs. {params.get('turnover_cr', 0):,.2f} Cr",
          font=FONT_BODY, fill=FILL_WHITE, align=ALIGN_LEFT)
    _cell(ws, 4, 2,
          f"Net Worth: Rs. {params.get('net_worth_cr', 0):,.2f} Cr",
          font=FONT_BODY, fill=FILL_WHITE, align=ALIGN_LEFT)

    # Row 5 blank
    ws.row_dimensions[5].height = 8

    # Row 6 — Overall risk rating
    ws.merge_cells("A6:E6")
    risk_fill, _ = _risk_style(overall_risk)
    c = ws.cell(row=6, column=1,
                value=f"OVERALL RPT RISK RATING:  {overall_risk.upper()}")
    c.font = Font(name="Calibri", bold=True, color=C_WHITE, size=14)
    c.fill = risk_fill
    c.alignment = ALIGN_CENTER
    ws.row_dimensions[6].height = 24

    # Row 7 blank
    ws.row_dimensions[7].height = 8

    # Row 8 — Total RPTs
    total_rpts = results.get("total_rpt_count", 0)
    total_rpt_val = results.get("total_rpt_value_cr", 0)
    _cell(ws, 8, 1,
          f"Total RPTs Identified: {total_rpts:,} transactions / Rs. {total_rpt_val:,.2f} Cr",
          font=FONT_BOLD, fill=FILL_WHITE)
    # Row 9 — Total RPs
    total_rps = results.get("total_rp_count", 0)
    _cell(ws, 9, 1,
          f"Total Related Parties Identified: {total_rps}",
          font=FONT_BOLD, fill=FILL_WHITE)

    # Row 10 blank
    ws.row_dimensions[10].height = 8

    # Row 11 — Module findings table header
    _header_row(ws, 11, ["Module", "Finding", "Risk Rating", "Action Required"])

    # Rows 12+ — one per module
    module_order = [
        "Entity Matcher", "Transaction Classifier", "Section 188 Checker",
        "SEBI LODR Checker", "RBI NBFC Checker", "Disclosure Completeness Checker",
        "Concentration Analyzer", "Arms Length Checker",
    ]
    row_idx = 12
    for i, mod_name in enumerate(module_order):
        mod = results.get("modules", {}).get(mod_name, {})
        if not mod.get("applicable", False):
            finding = mod.get("key_findings", ["Not Applicable"])[0]
            risk    = "N/A"
            action  = "Module skipped for this client type"
        else:
            finding = mod.get("key_findings", ["No findings"])[0][:120]
            risk    = mod.get("risk_rating", "N/A")
            action  = _risk_to_action(risk)

        values = [mod_name, finding, risk, action]
        is_even = i % 2 == 1
        fill = FILL_GREY_ROW if is_even else FILL_WHITE
        for ci, val in enumerate(values, 1):
            c = ws.cell(row=row_idx, column=ci, value=val)
            c.font   = FONT_BODY
            c.fill   = fill
            c.border = BORDER_THIN
            c.alignment = ALIGN_LEFT
            # Colour the risk cell
            if ci == 3:
                rf, rft = _risk_style(str(val))
                c.fill = rf
                c.font = rft
        row_idx += 1

    _freeze_top_row(ws)


def _risk_to_action(risk: str) -> str:
    mapping = {
        "High":   "Immediate follow-up required — obtain management explanation",
        "Medium": "Review and document — assess audit impact",
        "Low":    "Document as performed — no further action",
        "N/A":    "Module not applicable for this client type",
    }
    return mapping.get(risk, "Review required")


def _compute_overall_risk(results: dict) -> str:
    ratings = [
        m.get("risk_rating", "N/A")
        for m in results.get("modules", {}).values()
        if m.get("applicable", False)
    ]
    if "High"   in ratings: return "High"
    if "Medium" in ratings: return "Medium"
    if "Low"    in ratings: return "Low"
    return "N/A"


def _sheet_from_df(ws: Worksheet, df: pd.DataFrame,
                   title: str, subtitle: str = "",
                   col_formats: dict = None,
                   risk_col_name: str = None):
    """Generic sheet: title + optional subtitle + DataFrame table."""
    row = 1
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=12)
    c = ws.cell(row=row, column=1, value=title)
    c.font = FONT_TITLE; c.alignment = ALIGN_LEFT
    ws.row_dimensions[row].height = 18
    row += 1

    if subtitle:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=12)
        c = ws.cell(row=row, column=1, value=subtitle)
        c.font = FONT_BODY; c.alignment = ALIGN_LEFT
        row += 1

    row += 1  # blank spacer
    _write_df(ws, df, start_row=row,
              col_formats=col_formats, risk_col_name=risk_col_name)
    _freeze_top_row(ws)
    _autofit_columns(ws)


def _sheet2_rp_master(ws, results, params):
    df = results.get("modules", {}).get("Entity Matcher", {}).get("gl_flagged_df", pd.DataFrame())
    # Pull RP master separately if available
    rp_df = results.get("rp_master_df", pd.DataFrame())
    _sheet_from_df(ws, rp_df, "Sheet 2 — Related Party Master Used",
                   f"Client: {params.get('client_name','')}  |  "
                   f"Period: {params.get('financial_year','')}")


def _sheet3_all_rpts(ws, results, params):
    em = results.get("modules", {}).get("Entity Matcher", {})
    df = em.get("flagged_df", pd.DataFrame())
    _sheet_from_df(ws, df, "Sheet 3 — All RPTs Identified",
                   "All GL transactions matched to related parties",
                   risk_col_name="rp_match_type")


def _sheet4_fuzzy(ws, results, params):
    em = results.get("modules", {}).get("Entity Matcher", {})
    df = em.get("fuzzy_review_df", pd.DataFrame())
    _sheet_from_df(ws, df,
                   "Sheet 4 — Fuzzy Matches Requiring Auditor Confirmation",
                   "These ledger names scored >= 80% similarity. "
                   "Auditor must confirm or reject each match.")


def _sheet5_unmatched(ws, results, params):
    em = results.get("modules", {}).get("Entity Matcher", {})
    df = em.get("top_unmatched_df", pd.DataFrame())
    _sheet_from_df(ws, df,
                   "Sheet 5 — Top Unmatched High-Value Ledgers",
                   f"Top {config.TOP_UNMATCHED_LEDGERS} unmatched ledger names by "
                   "total transaction value — possible unidentified related parties",
                   col_formats={"total_amount": FMT_INR, "avg_amount": FMT_INR})


def _sheet6_rpt_category(ws, results, params):
    tc = results.get("modules", {}).get("Transaction Classifier", {})
    df = tc.get("aggregated_df", pd.DataFrame())
    _sheet_from_df(ws, df,
                   "Sheet 6 — RPT by Category (RP × Nature × Period)",
                   "Aggregated by Related Party × Transaction Nature × Period",
                   col_formats={
                       "net_amount": FMT_INR, "total_debit": FMT_INR,
                       "total_credit": FMT_INR, "largest_transaction": FMT_INR,
                       "avg_transaction": FMT_INR,
                   })


def _sheet7_sec188(ws, results, params):
    s188 = results.get("modules", {}).get("Section 188 Checker", {})
    if not s188.get("applicable", False):
        _not_applicable_sheet(ws, "Sheet 7 — Section 188 Analysis", s188)
        return
    df = s188.get("analysis_df", pd.DataFrame())
    _sheet_from_df(ws, df,
                   "Sheet 7 — Section 188 Threshold Analysis",
                   f"Turnover: Rs.{params.get('turnover_cr',0):,.2f} Cr  |  "
                   f"Net Worth: Rs.{params.get('net_worth_cr',0):,.2f} Cr",
                   col_formats={"aggregate_amount_rs": FMT_INR,
                                "threshold_amount": FMT_INR,
                                "excess_amount": FMT_INR},
                   risk_col_name="sec188_status")


def _sheet8_sebi(ws, results, params):
    sebi = results.get("modules", {}).get("SEBI LODR Checker", {})
    if not sebi.get("applicable", False):
        _not_applicable_sheet(ws, "Sheet 8 — SEBI LODR Analysis", sebi)
        return

    row = 1
    _section_title(ws, row, "Sheet 8 — SEBI LODR Regulation 23 Analysis", 10)
    row += 2

    # Analysis table
    df = sebi.get("analysis_df", pd.DataFrame())
    _write_df(ws, df, start_row=row,
              col_formats={"aggregate_amount_rs": FMT_INR,
                           "materiality_threshold_rs": FMT_INR},
              risk_col_name="sebi_status")
    row += len(df) + 3

    # Checklist table
    _section_title(ws, row, "SEBI Reg 23 — 14-Point Compliance Checklist", 10)
    row += 2
    cl_df = sebi.get("checklist_df", pd.DataFrame())
    _write_df(ws, cl_df, start_row=row, risk_col_name="Status")

    _freeze_top_row(ws)
    _autofit_columns(ws)


def _sheet9_rbi(ws, results, params):
    rbi = results.get("modules", {}).get("RBI NBFC Checker", {})
    if not rbi.get("applicable", False):
        _not_applicable_sheet(ws, "Sheet 9 — RBI NBFC Analysis", rbi)
        return

    row = 1
    _section_title(ws, row, "Sheet 9 — RBI NBFC Exposure Limit Analysis", 10)
    row += 2

    limits = rbi.get("limits", {})
    _kv_row(ws, row, "NBFC Category", rbi.get("nbfc_category", ""))
    row += 1
    _kv_row(ws, row, f"Capital Base ({limits.get('capital_base_label','Owned Funds')})",
            f"Rs. {limits.get('capital_base_rs',0)/1e7:,.2f} Cr")
    row += 1
    if limits.get("single_limit_rs"):
        _kv_row(ws, row, "Single RP Limit",
                f"Rs. {limits['single_limit_rs']/1e7:,.2f} Cr "
                f"({limits.get('single_pct',0)*100:.0f}%)")
        row += 1
    if limits.get("group_limit_rs"):
        _kv_row(ws, row, "Group Exposure Limit",
                f"Rs. {limits['group_limit_rs']/1e7:,.2f} Cr "
                f"({limits.get('group_pct',0)*100:.0f}%)")
        row += 1
    row += 1

    tested_df = rbi.get("tested_df", pd.DataFrame())
    _write_df(ws, tested_df, start_row=row,
              col_formats={"total_exposure_rs": FMT_INR,
                           "loan_exposure_rs": FMT_INR,
                           "investment_exposure_rs": FMT_INR,
                           "guarantee_exposure_rs": FMT_INR},
              risk_col_name="rbi_status")
    row += len(tested_df) + 3

    # Director register
    _section_title(ws, row, "Director Loan Register — Section 20A (RBI Act)", 10)
    row += 2
    dir_df = rbi.get("director_register_df", pd.DataFrame())
    _write_df(ws, dir_df, start_row=row,
              col_formats={"debit_amount": FMT_INR, "credit_amount": FMT_INR})

    _freeze_top_row(ws)
    _autofit_columns(ws)


def _sheet10_disclosure(ws, results, params):
    disc = results.get("modules", {}).get("Disclosure Completeness Checker", {})
    if not disc.get("applicable", False):
        _not_applicable_sheet(ws, "Sheet 10 — Disclosure Gaps", disc)
        return

    row = 1
    _section_title(ws, row, "Sheet 10 — Disclosure Gaps & Amount Mismatches", 10)
    row += 2

    # Omissions
    _section_title(ws, row, "Section A: Disclosure Omissions (In GL, Not Disclosed)", 10)
    row += 2
    omit_df = disc.get("omissions_df", pd.DataFrame())
    _write_df(ws, omit_df, start_row=row,
              col_formats={"gl_aggregate_rs": FMT_INR, "variance_rs": FMT_INR},
              risk_col_name="disclosure_status")
    row += max(len(omit_df), 1) + 3

    # Mismatches
    _section_title(ws, row, "Section B: Amount Mismatches (GL vs Disclosed)", 10)
    row += 2
    recon_df = disc.get("recon_df", pd.DataFrame())
    _write_df(ws, recon_df, start_row=row,
              col_formats={"gl_aggregate_rs": FMT_INR, "disclosed_amount_rs": FMT_INR,
                           "variance_rs": FMT_INR},
              risk_col_name="disclosure_status")
    row += max(len(recon_df) if recon_df is not None else 0, 1) + 3

    # Balance reconciliation
    _section_title(ws, row, "Section C: Outstanding Balance Reconciliation", 10)
    row += 2
    bal_df = disc.get("balance_recon_df", pd.DataFrame())
    _write_df(ws, bal_df, start_row=row,
              col_formats={"gl_balance_rs": FMT_INR, "disclosed_balance_rs": FMT_INR,
                           "variance_rs": FMT_INR},
              risk_col_name="status")

    _freeze_top_row(ws)
    _autofit_columns(ws)


def _sheet11_indas24(ws, results, params):
    disc = results.get("modules", {}).get("Disclosure Completeness Checker", {})
    cl_df = disc.get("checklist_df", pd.DataFrame())
    if cl_df is None or cl_df.empty:
        cl_df = pd.DataFrame({
            "#": range(1, 11),
            "Requirement": [f"Ind AS 24 item {i}" for i in range(1, 11)],
            "Ind AS Reference": ["Ind AS 24.18"] * 10,
            "Status": ["Not Verified"] * 10,
            "Notes": ["Verify with client"] * 10,
        })
    _sheet_from_df(ws, cl_df,
                   "Sheet 11 — Ind AS 24 Disclosure Completeness Checklist",
                   "Per Ind AS 24.18 — auditor to update Status for each item",
                   risk_col_name="Status")


def _sheet12_concentration(ws, results, params):
    conc = results.get("modules", {}).get("Concentration Analyzer", {})
    if not conc.get("applicable", False):
        _not_applicable_sheet(ws, "Sheet 12 — Concentration Analysis", conc)
        return
    df = conc.get("summary_df", pd.DataFrame())
    _sheet_from_df(ws, df,
                   "Sheet 12 — RPT Concentration Analysis",
                   "HHI index, top-5 RPs, period-end clustering",
                   risk_col_name="risk_rating")


def _sheet13_armslength(ws, results, params):
    al = results.get("modules", {}).get("Arms Length Checker", {})
    if not al.get("applicable", False):
        _not_applicable_sheet(ws, "Sheet 13 — Arms Length Flags", al)
        return
    df = al.get("flagged_df", pd.DataFrame())
    _sheet_from_df(ws, df,
                   "Sheet 13 — Arm's Length Risk Indicators",
                   "Transactions flagged for non-arm's length pricing indicators",
                   risk_col_name="flag_type")


def _sheet14_full_gl(ws, results, params):
    em = results.get("modules", {}).get("Entity Matcher", {})
    df = em.get("gl_flagged_df", pd.DataFrame())
    _sheet_from_df(ws, df,
                   "Sheet 14 — Full GL with Flags",
                   "Original GL export with all entity matching and classification flags appended",
                   col_formats={"debit_amount": FMT_INR, "credit_amount": FMT_INR,
                                "_net_amount": FMT_INR},
                   risk_col_name="rp_match_type")


def _sheet15_parameters(ws, results, params):
    """Sheet 15: Run parameters, thresholds used, auditor signature block."""
    row = 1
    _section_title(ws, row, "Sheet 15 — Run Parameters & Thresholds", 6)
    ws.column_dimensions["A"].width = 35
    ws.column_dimensions["B"].width = 40
    row += 2

    run_date = datetime.datetime.now().strftime(config.DISPLAY_DATE_FORMAT)

    param_rows = [
        ("Run Date",             run_date),
        ("Client Name",          params.get("client_name", "")),
        ("Financial Year",       params.get("financial_year", "")),
        ("Period End Date",       params.get("period_end", "")),
        ("Prepared By",          params.get("prepared_by", "")),
        ("Client Type",          params.get("client_type", "")),
        ("",                     ""),
        ("── Financial Parameters ──", ""),
        ("Annual Turnover",      f"Rs. {params.get('turnover_cr', 0):,.2f} Cr"),
        ("Net Worth",            f"Rs. {params.get('net_worth_cr', 0):,.2f} Cr"),
        ("Consolidated Turnover",f"Rs. {params.get('consol_turnover_cr', 0):,.2f} Cr"),
        ("Tier I Capital",       f"Rs. {params.get('tier1_cr', 0):,.2f} Cr"),
        ("Owned Funds",          f"Rs. {params.get('owned_funds_cr', 0):,.2f} Cr"),
        ("Repo Rate (used)",     f"{params.get('repo_rate', config.RBI_REPO_RATE_DEFAULT):.2f}%"),
        ("",                     ""),
        ("── Thresholds Applied ──", ""),
        ("Sec 188 Goods/Services Limit",
         f"Lower of {config.SEC188_GOODS_SERVICES_PCT*100:.0f}% of Turnover or "
         f"Rs. {config.SEC188_GOODS_SERVICES_ABS/1e7:.0f} Cr"),
        ("Sec 188 Property Limit",
         f"Lower of {config.SEC188_PROPERTY_PCT*100:.0f}% of Net Worth or "
         f"Rs. {config.SEC188_PROPERTY_ABS/1e7:.0f} Cr"),
        ("SEBI Materiality Threshold",
         f"Lower of Rs. {config.SEBI_MATERIAL_RPT_ABS/1e7:.0f} Cr or "
         f"{config.SEBI_MATERIAL_RPT_PCT*100:.0f}% of Consolidated Turnover"),
        ("RBI UL Single RP Limit",
         f"{config.RBI_UL_SINGLE_RP_PCT*100:.0f}% of Tier I Capital"),
        ("RBI ML Single RP Limit",
         f"{config.RBI_ML_SINGLE_RP_PCT*100:.0f}% of Owned Funds"),
        ("Fuzzy Match Threshold", f"{config.FUZZY_MATCH_THRESHOLD}%"),
        ("Disclosure Mismatch Tolerance",
         f"Rs. {config.DISCLOSURE_MISMATCH_ABS/1e5:.0f} lakh OR "
         f"{config.DISCLOSURE_MISMATCH_PCT*100:.0f}% — whichever lower"),
        ("",                     ""),
        ("── Tool Information ──", ""),
        ("Tool Name",            "KKC RPT Analyzer"),
        ("Version",              "1.0.0"),
        ("Firm",                 "KKC & Associates LLP, Chartered Accountants"),
        ("Data Storage",         "Fully offline — no data transmitted externally"),
        ("",                     ""),
        ("── Auditor Sign-off ──", ""),
        ("Prepared By (Signature)", ""),
        ("Date",                 ""),
        ("Reviewed By",          ""),
        ("Review Date",          ""),
    ]

    for i, (key, val) in enumerate(param_rows):
        if key.startswith("──"):
            _cell(ws, row + i, 1, key, font=FONT_SUBTITLE,
                  fill=FILL_GREEN, align=ALIGN_LEFT)
            ws.merge_cells(
                start_row=row+i, start_column=1,
                end_row=row+i, end_column=2
            )
            ws.cell(row=row+i, column=1).font = Font(
                name="Calibri", bold=True, color=C_WHITE, size=10
            )
        else:
            _kv_row(ws, row + i, key, val, bold_value=bool(key))

    _freeze_top_row(ws)


def _not_applicable_sheet(ws: Worksheet, title: str, module_result: dict):
    """Write a simple 'not applicable' notice on a sheet."""
    row = 1
    ws.merge_cells("A1:F1")
    c = ws.cell(row=1, column=1, value=title)
    c.font = FONT_TITLE; c.alignment = ALIGN_LEFT
    row = 3
    reason = module_result.get("key_findings", ["Not applicable."])[0]
    ws.merge_cells(f"A{row}:F{row}")
    c = ws.cell(row=row, column=1,
                value=f"Module Not Applicable: {reason}")
    c.font = Font(name="Calibri", italic=True, color=C_KKC_GREY, size=10)
    c.fill = FILL_GREY_ROW
    c.alignment = ALIGN_LEFT
    _autofit_columns(ws)


# ─────────────────────────────────────────────────────────────────────────────
#  MAIN WORKPAPER GENERATOR
# ─────────────────────────────────────────────────────────────────────────────

# Sheet definitions: (tab_name, builder_function, module_key_for_risk)
_SHEET_DEFS = [
    ("1.Summary",         _sheet1_summary,      None),
    ("2.RP Master",       _sheet2_rp_master,    "Entity Matcher"),
    ("3.All RPTs",        _sheet3_all_rpts,     "Entity Matcher"),
    ("4.Fuzzy Matches",   _sheet4_fuzzy,        "Entity Matcher"),
    ("5.Unmatched",       _sheet5_unmatched,    "Entity Matcher"),
    ("6.RPT Category",    _sheet6_rpt_category, "Transaction Classifier"),
    ("7.Sec 188",         _sheet7_sec188,       "Section 188 Checker"),
    ("8.SEBI LODR",       _sheet8_sebi,         "SEBI LODR Checker"),
    ("9.RBI NBFC",        _sheet9_rbi,          "RBI NBFC Checker"),
    ("10.Disc Gaps",      _sheet10_disclosure,  "Disclosure Completeness Checker"),
    ("11.IndAS24 CL",     _sheet11_indas24,     "Disclosure Completeness Checker"),
    ("12.Concentration",  _sheet12_concentration,"Concentration Analyzer"),
    ("13.Arms Length",    _sheet13_armslength,  "Arms Length Checker"),
    ("14.Full GL",        _sheet14_full_gl,     "Entity Matcher"),
    ("15.Parameters",     _sheet15_parameters,  None),
]


def generate_workpaper(
    all_module_results: dict,
    client_params: dict,
) -> bytes:
    """
    Build the complete 15-sheet Excel audit workpaper.

    Args:
        all_module_results: Dict containing:
            {
                "modules": {
                    "Entity Matcher": <module result dict>,
                    "Transaction Classifier": <module result dict>,
                    ... (8 modules)
                },
                "rp_master_df": pd.DataFrame,
                "total_rpt_count": int,
                "total_rpt_value_cr": float,
                "total_rp_count": int,
            }
        client_params: Dict containing:
            {
                "client_name": str,
                "financial_year": str,
                "period_end": str,
                "prepared_by": str,
                "client_type": str,
                "turnover_cr": float,
                "net_worth_cr": float,
                "consol_turnover_cr": float,
                "tier1_cr": float,
                "owned_funds_cr": float,
                "repo_rate": float,
            }

    Returns:
        Bytes of the generated .xlsx file (suitable for st.download_button).
    """
    wb = Workbook()
    wb.remove(wb.active)   # remove default blank sheet

    for tab_name, builder_fn, risk_module_key in _SHEET_DEFS:
        ws = wb.create_sheet(title=tab_name)

        # Determine tab colour
        if tab_name.startswith("1.") or tab_name.startswith("15."):
            tab_colour = C_KKC_GREEN
        elif risk_module_key:
            mod = all_module_results.get("modules", {}).get(risk_module_key, {})
            risk = mod.get("risk_rating", "N/A")
            tab_colour = TAB_COLOURS.get(risk, C_KKC_GREY)
        else:
            tab_colour = C_KKC_GREY

        ws.sheet_properties.tabColor = tab_colour

        # Call the builder
        try:
            builder_fn(ws, all_module_results, client_params)
        except Exception as exc:
            # Never crash the export — write error notice to sheet instead
            ws.cell(row=1, column=1,
                    value=f"Error generating sheet '{tab_name}': {exc}")
            ws.cell(row=1, column=1).font = FONT_RED

    # Activate first sheet
    wb.active = wb["1.Summary"]

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


def build_filename(client_name: str, period: str) -> str:
    """
    Build the output filename per CLAUDE.md convention.
    e.g. KKC_RPT_ShriramFinance_Mar2025_15042025.xlsx
    """
    safe_client = re.sub(r"[^\w]", "", client_name.replace(" ", ""))
    safe_period = re.sub(r"[^\w]", "", period.replace(" ", ""))
    date_stamp  = datetime.datetime.now().strftime(config.DATE_FORMAT)
    return f"{config.OUTPUT_PREFIX}{safe_client}_{safe_period}_{date_stamp}.xlsx"
