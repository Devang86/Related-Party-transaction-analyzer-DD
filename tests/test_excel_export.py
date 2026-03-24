"""
Test script for utils/excel_exporter.py
Generates TEST_RPT_OUTPUT.xlsx with dummy data for all 15 sheets.
"""
import sys, io, os
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import pandas as pd
import numpy as np
from openpyxl import load_workbook

from utils.excel_exporter import generate_workpaper, build_filename
import config

# ─── Dummy DataFrames ────────────────────────────────────────────────────────

def _make_rp_master():
    return pd.DataFrame({
        "rp_name":           ["Shriram Transport Finance Ltd", "Piramal Capital Ltd",
                              "Mr. Ajay Piramal (MD)", "Alpha Realty LLP"],
        "relationship_type": ["Subsidiary", "Associate",
                              "KMP - Managing Director", "Entity controlled by KMP"],
        "rp_aliases":        ["STFC|Shriram Transport", "", "Ajay Piramal", "Alpha Realty"],
        "entity_type":       ["Company", "Company", "Individual", "LLP"],
        "pan":               ["AABCS1234C", "AABCP5678C", "AAPPA1234P", "AABCA9999A"],
    })


def _make_gl_flagged():
    rows = []
    for i in range(20):
        rp = "Shriram Transport Finance Ltd" if i % 3 != 0 else "Piramal Capital Ltd"
        rows.append({
            "voucher_date":          pd.Timestamp(f"2024-{(i%12)+1:02d}-15"),
            "voucher_no":            f"JV-{i+1:04d}",
            "ledger_name":           rp,
            "debit_amount":          (i+1) * 5_00_00_000,
            "credit_amount":         0,
            "narration":             f"Sale of goods to {rp} — Q{(i%4)+1}",
            "voucher_type":          "Sales Voucher",
            "is_related_party":      True,
            "rp_match_type":         "Exact" if i % 2 == 0 else f"Fuzzy — Score: {80+i%10}%",
            "matched_rp_name":       rp,
            "relationship_type":     "Subsidiary" if i % 3 != 0 else "Associate",
            "match_confidence_score":100 if i % 2 == 0 else 80 + i % 10,
            "_net_amount":           (i+1) * 5_00_00_000,
            "transaction_nature":    "Sale of Goods",
            "narration_quality":     "Good" if i % 5 != 0 else "Poor — Requires Follow-up",
            "period":                f"{'Apr' if i<6 else ('Jul' if i<12 else 'Oct')}-2024",
        })
    return pd.DataFrame(rows)


def _make_fuzzy_review():
    return pd.DataFrame({
        "ledger_name":          ["Shriram Transport Fin Ltd", "Piramal Cap"],
        "rp_match_type":        ["Fuzzy — Score: 87%", "Fuzzy — Score: 82%"],
        "matched_rp_name":      ["Shriram Transport Finance Ltd", "Piramal Capital Ltd"],
        "relationship_type":    ["Subsidiary", "Associate"],
        "match_confidence_score":[87, 82],
        "_net_amount":          [12_00_00_000, 5_00_00_000],
    })


def _make_top_unmatched():
    return pd.DataFrame({
        "ledger_name":       [f"Unknown Vendor {i}" for i in range(1, 11)],
        "total_amount":      [(10-i) * 2_00_00_000 for i in range(10)],
        "transaction_count": [i*3 for i in range(1, 11)],
        "avg_amount":        [50_00_000] * 10,
    })


def _make_aggregated():
    return pd.DataFrame({
        "rp_name":             ["Shriram Transport Finance Ltd"] * 2 + ["Piramal Capital Ltd"],
        "transaction_nature":  ["Sale of Goods", "Loans Given", "Sale of Goods"],
        "period":              ["Apr-2024", "Apr-2024", "Jul-2024"],
        "relationship":        ["Subsidiary", "Subsidiary", "Associate"],
        "net_amount":          [45_00_00_000, 20_00_00_000, 15_00_00_000],
        "total_debit":         [45_00_00_000, 20_00_00_000, 15_00_00_000],
        "total_credit":        [0, 0, 0],
        "transaction_count":   [12, 3, 5],
        "largest_transaction": [8_00_00_000, 10_00_00_000, 5_00_00_000],
        "avg_transaction":     [3_75_00_000, 6_66_66_667, 3_00_00_000],
    })


def _make_sec188():
    return pd.DataFrame({
        "rp_name":            ["Shriram Transport Finance Ltd", "Piramal Capital Ltd", "Alpha Realty LLP"],
        "sec188_category":    ["Goods & Services", "Goods & Services", "Property"],
        "relationship":       ["Subsidiary", "Associate", "Entity controlled by KMP"],
        "aggregate_amount_rs":[60_00_00_000, 45_00_00_000, 25_00_00_000],
        "transaction_count":  [12, 5, 1],
        "threshold_basis":    [
            "Lower of 10% of Turnover (Rs. 50.00 Cr) or Rs. 100.00 Cr → Rs. 50.00 Cr",
            "Lower of 10% of Turnover (Rs. 50.00 Cr) or Rs. 100.00 Cr → Rs. 50.00 Cr",
            "Lower of 10% of Net Worth (Rs. 20.00 Cr) or Rs. 100.00 Cr → Rs. 20.00 Cr",
        ],
        "threshold_amount":   [50_00_00_000, 50_00_00_000, 20_00_00_000],
        "utilisation_pct":    [120.0, 90.0, 125.0],
        "excess_amount":      [10_00_00_000, 0, 5_00_00_000],
        "sec188_status":      [
            "Breach — Shareholder Approval Required",
            "Warning (>75% of limit)",
            "Breach — Shareholder Approval Required",
        ],
        "approval_required":  [
            "Shareholder Ordinary Resolution Required",
            "Board Approval Required",
            "Shareholder Ordinary Resolution Required",
        ],
        "status_color":       ["#FF0000", "#FFA500", "#FF0000"],
        "Aggregate Amount":   ["Rs. 60.00 Cr", "Rs. 45.00 Cr", "Rs. 25.00 Cr"],
        "Threshold":          ["Rs. 50.00 Cr", "Rs. 50.00 Cr", "Rs. 20.00 Cr"],
        "Utilisation":        ["120.0%", "90.0%", "125.0%"],
        "Excess Amount":      ["Rs. 10.00 Cr", "—", "Rs. 5.00 Cr"],
    })


def _make_sebi():
    return pd.DataFrame({
        "rp_name":                ["Shriram Transport Finance Ltd", "Piramal Capital Ltd"],
        "relationship":           ["Subsidiary", "Associate"],
        "aggregate_amount_rs":    [90_00_00_000, 50_00_00_000],
        "transaction_count":      [10, 5],
        "largest_txn_rs":         [20_00_00_000, 15_00_00_000],
        "materiality_threshold_rs":[80_00_00_000, 80_00_00_000],
        "utilisation_pct":        [112.5, 62.5],
        "is_material":            [True, False],
        "exceeds_100cr_enhanced": [False, False],
        "sebi_status":            [
            "Material RPT — Shareholder Approval Required",
            "Below Materiality — Audit Committee Approval Sufficient",
        ],
        "approval_status":        [
            "Shareholder Ordinary Resolution Required",
            "Audit Committee Prior Approval Required",
        ],
        "Aggregate Amount":       ["Rs. 90.00 Cr", "Rs. 50.00 Cr"],
        "Materiality Threshold":  ["Rs. 80.00 Cr", "Rs. 80.00 Cr"],
        "Utilisation":            ["112.5%", "62.5%"],
    })


def _make_sebi_checklist():
    return pd.DataFrame({
        "#":            list(range(1, 15)),
        "Requirement":  [f"SEBI Reg 23 requirement {i}" for i in range(1, 15)],
        "Reference":    [f"Reg 23({i})" for i in range(1, 15)],
        "Status":       ["Not Verified"] * 14,
        "Notes":        ["Verify with management"] * 14,
    })


def _make_rbi():
    return pd.DataFrame({
        "rp_name":             ["Piramal Capital Ltd", "Alpha Holdings Ltd",
                                "Alpha Ventures Ltd", "Shriram Transport Finance Ltd"],
        "relationship":        ["Associate", "Entity controlled by KMP",
                                "Entity controlled by KMP", "Subsidiary"],
        "loan_exposure_rs":    [80_00_00_000, 70_00_00_000, 60_00_00_000, 60_00_00_000],
        "investment_exposure_rs":[0]*4,
        "guarantee_exposure_rs":[0]*4,
        "total_exposure_rs":   [80_00_00_000, 70_00_00_000, 60_00_00_000, 60_00_00_000],
        "rp_group":            ["RP2 Group", "Alpha Group", "Alpha Group", "RP1 Group"],
        "group_total_exposure_rs":[80_00_00_000, 130_00_00_000, 130_00_00_000, 60_00_00_000],
        "single_rp_limit_rs":  [75_00_00_000]*4,
        "group_limit_rs":      [120_00_00_000]*4,
        "utilisation_pct":     [106.7, 93.3, 80.0, 80.0],
        "single_rp_breach":    [True, False, False, False],
        "group_breach":        [False, True, True, False],
        "is_director_related": [False, True, True, False],
        "rbi_status":          [
            "BREACH — Single RP Limit Exceeded",
            "BREACH — Group Exposure Limit Exceeded",
            "BREACH — Group Exposure Limit Exceeded",
            "Compliant",
        ],
        "Total Exposure":      ["Rs. 80.00 Cr","Rs. 70.00 Cr","Rs. 60.00 Cr","Rs. 60.00 Cr"],
        "Single RP Limit":     ["Rs. 75.00 Cr"]*4,
        "Group Exposure":      ["Rs. 80.00 Cr","Rs. 130.00 Cr","Rs. 130.00 Cr","Rs. 60.00 Cr"],
        "Group Limit":         ["Rs. 120.00 Cr"]*4,
        "Utilisation %":       ["106.7%","93.3%","80.0%","80.0%"],
    })


def _make_omissions():
    return pd.DataFrame({
        "rp_name":            ["Delta Properties Ltd", "Epsilon Capital Ltd"],
        "relationship":       ["Entity controlled by KMP", "Fellow Subsidiary"],
        "transaction_nature": ["Lease / Rent Paid", "Loans Given"],
        "gl_aggregate_rs":    [5_00_00_000, 7_00_00_000],
        "transaction_count":  [12, 2],
        "disclosure_status":  ["Disclosure Gap — Possible Omission"] * 2,
        "disclosure_flag":    ["RP not found in disclosure file"] * 2,
    })


def _make_recon():
    return pd.DataFrame({
        "rp_name":            ["Alpha Industries Ltd","Beta Associates Ltd","Gamma Services Pvt Ltd"],
        "relationship":       ["Subsidiary","Associate","KMP - CFO"],
        "transaction_nature": ["Sale of Goods","Sale of Goods","Services"],
        "gl_aggregate_rs":    [10_00_00_000, 15_00_00_000, 8_00_00_000],
        "disclosed_amount_rs":[10_00_00_000, 12_00_00_000, 8_00_00_000],
        "variance_rs":        [0, 3_00_00_000, 0],
        "variance_pct":       [0.0, 25.0, 0.0],
        "disclosure_status":  ["Reconciled","Amount Mismatch","Reconciled"],
        "GL Amount":          ["Rs. 10.00 Cr","Rs. 15.00 Cr","Rs. 8.00 Cr"],
        "Disclosed Amount":   ["Rs. 10.00 Cr","Rs. 12.00 Cr","Rs. 8.00 Cr"],
        "Variance":           ["Rs. 0.00 Cr","Rs. 3.00 Cr","Rs. 0.00 Cr"],
        "Variance %":         ["0.0%","25.0%","0.0%"],
    })


def _make_indas24_checklist():
    items = [
        ("1","Ind AS 24.18(a)","Name of related party and nature of relationship disclosed"),
        ("2","Ind AS 24.18(b)","Nature of transactions disclosed"),
        ("3","Ind AS 24.18(b)(i)","Amount of transactions during the period disclosed"),
        ("4","Ind AS 24.18(b)(ii)","Outstanding balances at period end disclosed"),
        ("5","Ind AS 24.18(b)(iii)","Provisions for doubtful debts on outstanding balances"),
        ("6","Ind AS 24.18(b)(iv)","Bad/doubtful debts expense from RPs disclosed"),
        ("7","Ind AS 24.17","KMP compensation by category disclosed"),
        ("8","Ind AS 24.13","Parent company name disclosed"),
        ("9","Ind AS 24.13","Ultimate controlling entity disclosed"),
        ("10","Ind AS 24.25-27","Government-related entity exemptions justified"),
    ]
    return pd.DataFrame(items, columns=["#","Ind AS Reference","Requirement"]).assign(
        Status="Not Verified",
        Notes="Auditor to verify"
    )


# ─── Assemble all_module_results ─────────────────────────────────────────────

def build_dummy_results():
    gl_flagged = _make_gl_flagged()
    sec188_df  = _make_sec188()
    sebi_df    = _make_sebi()
    rbi_df     = _make_rbi()
    omit_df    = _make_omissions()
    recon_df   = _make_recon()

    return {
        "rp_master_df":      _make_rp_master(),
        "total_rpt_count":   len(gl_flagged),
        "total_rpt_value_cr":80.0,
        "total_rp_count":    4,
        "modules": {
            "Entity Matcher": {
                "applicable":       True,
                "risk_rating":      "High",
                "key_findings":     ["20 RPTs identified across 4 related parties."],
                "flagged_df":       gl_flagged[gl_flagged["is_related_party"] == True],
                "gl_flagged_df":    gl_flagged,
                "fuzzy_review_df":  _make_fuzzy_review(),
                "top_unmatched_df": _make_top_unmatched(),
            },
            "Transaction Classifier": {
                "applicable":       True,
                "risk_rating":      "Low",
                "key_findings":     ["20 RPTs classified. 2 poor narrations."],
                "flagged_df":       pd.DataFrame(),
                "aggregated_df":    _make_aggregated(),
                "summary_df":       _make_aggregated(),
            },
            "Section 188 Checker": {
                "applicable":       True,
                "risk_rating":      "High",
                "key_findings":     ["2 Section 188 breaches — shareholder approval required."],
                "flagged_df":       sec188_df[sec188_df["sec188_status"].str.contains("Breach")],
                "analysis_df":      sec188_df,
                "summary_df":       sec188_df,
            },
            "SEBI LODR Checker": {
                "applicable":       True,
                "risk_rating":      "High",
                "key_findings":     ["1 material RPT — shareholder approval required."],
                "flagged_df":       sebi_df[sebi_df["is_material"] == True],
                "analysis_df":      sebi_df,
                "summary_df":       sebi_df,
                "checklist_df":     _make_sebi_checklist(),
                "materiality_thr_rs": 80_00_00_000,
                "materiality_basis": "Lower of Rs. 1,000.00 Cr or 10% of Rs. 800.00 Cr = Rs. 80.00 Cr",
            },
            "RBI NBFC Checker": {
                "applicable":       False,
                "risk_rating":      "N/A",
                "key_findings":     ["RBI NBFC norms do NOT apply to 'Listed Company'."],
                "flagged_df":       pd.DataFrame(),
                "tested_df":        pd.DataFrame(),
                "summary_df":       pd.DataFrame(),
                "director_register_df": pd.DataFrame(),
                "limits":           {},
                "nbfc_category":    "",
            },
            "Disclosure Completeness Checker": {
                "applicable":       True,
                "risk_rating":      "High",
                "key_findings":     ["2 omissions, 1 mismatch."],
                "flagged_df":       omit_df,
                "omissions_df":     omit_df,
                "recon_df":         recon_df,
                "balance_recon_df": pd.DataFrame(),
                "checklist_df":     _make_indas24_checklist(),
                "summary_df":       recon_df,
            },
            "Concentration Analyzer": {
                "applicable":       True,
                "risk_rating":      "Medium",
                "key_findings":     ["RPT concentration: 80% in top 2 parties."],
                "flagged_df":       pd.DataFrame(),
                "summary_df":       pd.DataFrame({"Metric":["HHI Index","Top RP %"],
                                                  "Value":["4,500","67%"],
                                                  "risk_rating":["High","High"]}),
            },
            "Arms Length Checker": {
                "applicable":       True,
                "risk_rating":      "Medium",
                "key_findings":     ["3 arm's length indicators flagged."],
                "flagged_df":       pd.DataFrame({
                    "rp_name":      ["Shriram Transport Finance Ltd"]*3,
                    "flag_type":    ["Round Number Amount","Below-Market Rate","Round-Trip Loan"],
                    "narration":    ["Loan to STFC","Interest @ 4%","Loan repaid in 45 days"],
                    "amount_rs":    [10_00_00_000, 5_00_00_000, 8_00_00_000],
                }),
                "summary_df":       pd.DataFrame(),
            },
        },
    }


# ─── Generate and verify ──────────────────────────────────────────────────────

client_params = {
    "client_name":         "Shriram Finance Ltd",
    "financial_year":      "FY 2024-25",
    "period_end":          "31-Mar-2025",
    "prepared_by":         "CA Devang Shah",
    "client_type":         "Listed Company",
    "turnover_cr":         500.0,
    "net_worth_cr":        200.0,
    "consol_turnover_cr":  800.0,
    "tier1_cr":            0.0,
    "owned_funds_cr":      0.0,
    "repo_rate":           6.50,
}

print("Generating TEST_RPT_OUTPUT.xlsx ...")
results  = build_dummy_results()
xlsx_bytes = generate_workpaper(results, client_params)

outpath = os.path.join(
    r"d:\OneDrive - kkc & associates llp\1# tablet folder\2# New Knowledge Bank"
    r"\AI\AI Tools- KKC\Claude code\Related party Transaction analyzer",
    "TEST_RPT_OUTPUT.xlsx"
)
with open(outpath, "wb") as f:
    f.write(xlsx_bytes)
print(f"Saved: {outpath}")

# ─── Verify ───────────────────────────────────────────────────────────────────
wb = load_workbook(outpath)
sheet_names = wb.sheetnames

print()
print("=" * 80)
print("SHEET VERIFICATION")
print("=" * 80)

expected_sheets = [
    "1.Summary", "2.RP Master", "3.All RPTs", "4.Fuzzy Matches",
    "5.Unmatched", "6.RPT Category", "7.Sec 188", "8.SEBI LODR",
    "9.RBI NBFC", "10.Disc Gaps", "11.IndAS24 CL", "12.Concentration",
    "13.Arms Length", "14.Full GL", "15.Parameters",
]

all_pass = True
for expected in expected_sheets:
    found = expected in sheet_names
    if not found:
        all_pass = False
    ws        = wb[expected]
    row_count = ws.max_row
    col_count = ws.max_column
    tab_col   = ws.sheet_properties.tabColor.rgb if ws.sheet_properties.tabColor else "NONE"
    # Check freeze pane
    frozen    = ws.freeze_panes is not None
    tag       = "PASS" if found else "FAIL"
    print(f"  [{tag}]  {expected:<18}  rows={row_count:>3}  cols={col_count:>2}  "
          f"tab={tab_col}  frozen={'YES' if frozen else 'NO'}")

# Check Sheet 1 header cell content
ws1 = wb["1.Summary"]
cell_a1 = ws1["A1"].value or ""
header_ok = "KKC" in str(cell_a1)
print()
print(f"  Sheet 1 A1 content : '{cell_a1[:60]}...'")
print(f"  [{'PASS' if header_ok else 'FAIL'}]  Sheet 1 banner contains 'KKC'")

# Check Sheet 1 row 6 (overall risk rating)
risk_cell = ws1.cell(row=6, column=1).value or ""
risk_ok   = "RISK RATING" in str(risk_cell).upper()
print(f"  [{'PASS' if risk_ok else 'FAIL'}]  Sheet 1 row 6 = '{risk_cell}'")

# Filename helper
fname = build_filename("ShriramFinanceLtd", "Mar2025")
print()
print(f"  build_filename() = '{fname}'")
fname_ok = fname.startswith("KKC_RPT_") and fname.endswith(".xlsx")
print(f"  [{'PASS' if fname_ok else 'FAIL'}]  Filename follows KKC_RPT_ convention")

print()
print("=" * 80)
print(f"OVERALL:  {'ALL PASS' if (all_pass and header_ok and risk_ok and fname_ok) else 'SOME FAILURES'}")
print(f"Total sheets in workbook: {len(sheet_names)}")
print("=" * 80)
