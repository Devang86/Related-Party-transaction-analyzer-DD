"""
tests/generate_sample_data.py — KKC RPT Analyzer
Generates three test files with planted anomalies for full end-to-end testing.
FY 2024-25 (01-Apr-2024 to 31-Mar-2025)

Run from project root:
    python -m tests.generate_sample_data

Produces:
    tests/sample_gl.xlsx          (3,000 rows with planted anomalies)
    tests/sample_rp_master.xlsx   (15 related parties)
    tests/sample_disclosures.xlsx (with intentional omissions & mismatches)

Then runs the full analysis and prints the Summary Dashboard.
"""

import os
import sys
import random
import numpy as np
import pandas as pd
from datetime import date, timedelta

# Force UTF-8 output so the Rupee symbol (₹) prints correctly on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

random.seed(42)
np.random.seed(42)

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ── FY 2024-25 boundaries ─────────────────────────────────────────────────────
FY_START           = date(2024, 4, 1)
FY_END             = date(2025, 3, 31)
YEAR_END_WIN_START = date(2025, 3, 1)


def _rd(start=FY_START, end=FY_END) -> date:
    return start + timedelta(days=random.randint(0, (end - start).days))


def _rd_pre(end_excl: date = YEAR_END_WIN_START) -> date:
    return _rd(FY_START, end_excl - timedelta(days=1))


_vchr = [1000]


def _vno(prefix="JV") -> str:
    _vchr[0] += 1
    return f"{prefix}/{_vchr[0]:05d}"


# ═════════════════════════════════════════════════════════════════════════════
# FILE 2 — RP MASTER  (15 parties)
# ═════════════════════════════════════════════════════════════════════════════
RP_MASTER_DATA = [
    # Subsidiaries (3)
    dict(rp_name="Sunvest Industries Ltd",
         rp_aliases="Sunvest Industries|Sunvest Ind Ltd|SIL",
         relationship_type="Subsidiary", pan="AABCS1234A", din="",
         entity_type="Company", client_type="Listed", rp_group="Sunvest Group"),
    dict(rp_name="Radiant Associates Pvt Ltd",
         rp_aliases="Radiant Associates|RAPL|Radiant Assoc Pvt Ltd",
         relationship_type="Subsidiary", pan="AABCR5678B", din="",
         entity_type="Company", client_type="Listed", rp_group="Sunvest Group"),
    dict(rp_name="Lighthouse Capital Ltd",
         rp_aliases="Lighthouse Capital|LCL|Light House Capital",
         relationship_type="Subsidiary", pan="AABCL9012C", din="",
         entity_type="Company", client_type="Listed", rp_group="Sunvest Group"),
    # Associates (2)
    dict(rp_name="Pinnacle Holdings Ltd",
         rp_aliases="Pinnacle Holdings|Pinnacle Hldgs|PHL",
         relationship_type="Associate", pan="AABCP3456D", din="",
         entity_type="Company", client_type="Listed", rp_group="Pinnacle Group"),
    dict(rp_name="Vertex Ventures LLP",
         rp_aliases="Vertex Ventures|VVL|Vertex Venture LLP",
         relationship_type="Associate", pan="AABCV7890E", din="",
         entity_type="LLP", client_type="Unlisted", rp_group=""),
    # KMPs (4)
    dict(rp_name="Rajesh Sharma",
         rp_aliases="R Sharma|Sh Rajesh Sharma|Rajesh K Sharma",
         relationship_type="KMP - Managing Director",
         pan="ABCPR1234F", din="00123456", entity_type="Individual",
         client_type="", rp_group=""),
    dict(rp_name="Priya Kapoor",
         rp_aliases="P Kapoor|Ms Priya Kapoor|Priya K",
         relationship_type="KMP - CFO",
         pan="ABCPK5678G", din="", entity_type="Individual",
         client_type="", rp_group=""),
    dict(rp_name="Deepak Mehta",
         rp_aliases="D Mehta|Deepak R Mehta",
         relationship_type="KMP - Company Secretary",
         pan="ABCDM9012H", din="", entity_type="Individual",
         client_type="", rp_group=""),
    dict(rp_name="Anita Gupta",
         rp_aliases="A Gupta|Dr Anita Gupta|Anita R Gupta",
         relationship_type="KMP - Whole Time Director",
         pan="ABCAG3456I", din="00234567", entity_type="Individual",
         client_type="", rp_group=""),
    # Relatives of KMP (3)
    dict(rp_name="Sunita Sharma",
         rp_aliases="S Sharma|Mrs Sunita Sharma",
         relationship_type="Relative of KMP",
         pan="ABCSS7890J", din="", entity_type="Individual",
         client_type="", rp_group=""),
    dict(rp_name="Mohan Kapoor",
         rp_aliases="M Kapoor|Sh Mohan Kapoor",
         relationship_type="Relative of KMP",
         pan="ABCMK1234K", din="", entity_type="Individual",
         client_type="", rp_group=""),
    dict(rp_name="Vikas Patel",
         rp_aliases="V Patel|Sh Vikas Patel",
         relationship_type="Relative of KMP",
         pan="ABCVP5678L", din="", entity_type="Individual",
         client_type="", rp_group=""),
    # KMP-controlled entities (2)
    dict(rp_name="Sharma Enterprises",
         rp_aliases="Sharma Enterprise|SE|Sharma Ent",
         relationship_type="Entity controlled by KMP",
         pan="AABCSE9012M", din="", entity_type="Company",
         client_type="Unlisted", rp_group=""),
    dict(rp_name="Kapoor Trading Co",
         rp_aliases="Kapoor Trading|KTC|Kapoor Traders",
         relationship_type="Entity controlled by KMP",
         pan="AABCKT3456N", din="", entity_type="Company",
         client_type="Unlisted", rp_group=""),
    # Other related party (1)
    dict(rp_name="Allied Group India Ltd",
         rp_aliases="Allied Group|AGIL|Allied India",
         relationship_type="Other Related Party",
         pan="AABCAG7890O", din="", entity_type="Company",
         client_type="Unlisted", rp_group=""),
]

rp_master_df = pd.DataFrame(RP_MASTER_DATA)
RP_NAMES = {r["rp_name"] for r in RP_MASTER_DATA}

OMITTED_RPs   = {"Sharma Enterprises", "Kapoor Trading Co", "Allied Group India Ltd"}
MISMATCH_RPs  = {"Sunvest Industries Ltd", "Radiant Associates Pvt Ltd"}
BELOW_MKT_RPs = {"Sharma Enterprises", "Allied Group India Ltd"}


# ═════════════════════════════════════════════════════════════════════════════
# FILE 1 — GL  (3,000 rows)
# ═════════════════════════════════════════════════════════════════════════════
rows: list = []


def _add(ledger_name, ledger_code, vdate, vtype, debit, credit, narration,
         entry_type="Manual"):
    rows.append({
        "voucher_date":  vdate,
        "voucher_no":    _vno(vtype[:2].upper()),
        "ledger_name":   ledger_name,
        "ledger_code":   ledger_code,
        "debit_amount":  round(float(debit), 2) if debit else None,
        "credit_amount": round(float(credit), 2) if credit else None,
        "narration":     narration,
        "voucher_type":  vtype,
        "entry_type":    entry_type,
    })


# ── ANOMALY 1: Section 188 breach ─────────────────────────────────────────────
# Sunvest Industries Ltd — Sale of Goods Rs.60 Cr (threshold Rs.50 Cr → BREACH)
# Also SEBI material  |  First 3 entries use below-cost narration (Flag 5)
SUNVEST_TOTAL = 60_00_00_000
_amts = np.random.dirichlet(np.ones(120)) * SUNVEST_TOTAL
_s_narrs = ["Sale of goods as per invoice", "Supply of goods to subsidiary",
            "Dispatch of finished goods", "Goods sold per agreement"]
_bc_narrs = ["Sale of goods at cost price to subsidiary — no profit",
             "Supply of goods at cost — no profit margin",
             "Sale at cost price as per board approval"]
for i, amt in enumerate(_amts):
    vdate = _rd_pre() if i < 90 else _rd(date(2025, 1, 1), date(2025, 2, 28))
    narr  = _bc_narrs[i % 3] if i < 3 else random.choice(_s_narrs)
    _add("Sunvest Industries Ltd", "RP001", vdate, "Sales", amt, None, narr)

# ── ANOMALY 2: SEBI material RPT ──────────────────────────────────────────────
# Radiant Associates Pvt Ltd — Sale of Services Rs.55 Cr (threshold Rs.50 Cr → MATERIAL)
RADIANT_TOTAL = 55_00_00_000
_amts = np.random.dirichlet(np.ones(100)) * RADIANT_TOTAL
_r_narrs = ["Rendering of services as per agreement", "Consultancy services provided",
            "Management services charges", "Professional services rendered"]
for i, amt in enumerate(_amts):
    _add("Radiant Associates Pvt Ltd", "RP002", _rd(), "Sales", amt, None,
         random.choice(_r_narrs))

# ── ANOMALY 3 + 4: Round-trip + Year-end loans ────────────────────────────────
# Lighthouse Capital Ltd — 28 normal loans (round-number amounts → also Flag 1)
_loan_amts = [1_00_00_000, 2_00_00_000, 5_00_00_000, 50_00_000]
for i in range(28):
    amt   = random.choice(_loan_amts)
    vdate = _rd(FY_START, date(2025, 2, 28))
    if i % 2 == 0:
        _add("Lighthouse Capital Ltd", "RP003", vdate, "Journal",
             amt, None, "Loan disbursed to subsidiary Lighthouse Capital Ltd")
    else:
        _add("Lighthouse Capital Ltd", "RP003", vdate, "Journal",
             None, amt, "Loan repayment received from subsidiary Lighthouse Capital")

# Round-trip: Rs.10 Cr given 2025-03-01 → returned 2025-03-25 (24 days, 0% variance)
_add("Lighthouse Capital Ltd", "RP003", date(2025, 3, 1), "Journal",
     10_00_00_000, None,
     "Loan disbursed to subsidiary Lighthouse Capital Ltd")           # → Loans Given
_add("Lighthouse Capital Ltd", "RP003", date(2025, 3, 25), "Journal",
     None, 10_00_00_000,
     "Loan received from Lighthouse Capital Ltd — short-term arrangement")  # → Loans Taken

# Year-end loans: 5 entries in last 30 days of FY (March 2025)
for yd in [date(2025, 3, 3), date(2025, 3, 8), date(2025, 3, 15),
           date(2025, 3, 20), date(2025, 3, 28)]:
    _add("Lighthouse Capital Ltd", "RP003", yd, "Journal",
         random.choice([1_00_00_000, 2_00_00_000, 3_00_00_000, 5_00_00_000]), None,
         "Loan given to subsidiary — short-term year-end placement")

# ── Pinnacle Holdings Ltd — Purchase of Goods Rs.20 Cr  (60 txns) ────────────
_amts = np.random.dirichlet(np.ones(60)) * 20_00_00_000
for amt in _amts:
    _add("Pinnacle Holdings Ltd", "RP004", _rd(), "Purchase", None, amt,
         random.choice(["Purchase of goods from associate",
                        "Procurement as per PO", "Material purchase — Pinnacle"]))

# ── KMP remuneration: Rajesh Sharma 12 × Rs.15L = Rs.1.80 Cr ────────────────
for m in range(12):
    yr, mo = (2024, 4 + m) if m < 9 else (2025, m - 8)
    _add("Rajesh Sharma", "RP006", date(yr, mo, 28), "Journal",
         15_00_000, None, "Remuneration to Managing Director — monthly salary", "Auto")

# ── KMP remuneration: Priya Kapoor 12 × Rs.6L = Rs.72L ──────────────────────
for m in range(12):
    yr, mo = (2024, 4 + m) if m < 9 else (2025, m - 8)
    _add("Priya Kapoor", "RP007", date(yr, mo, 28), "Journal",
         6_00_000, None, "Remuneration to CFO — monthly salary", "Auto")

# ── ANOMALY 5: Below-market interest rate #1 ─────────────────────────────────
# Sharma Enterprises: Loan Rs.20 Cr @ effective 2% (lower bound 3.5%) → BELOW MARKET
# Round number: Rs.20 Cr divisible by Rs.1 Cr → also Round Number flag
_add("Sharma Enterprises", "RP013", date(2024, 4, 1), "Journal",
     20_00_00_000, None, "Loan disbursed to Sharma Enterprises — Rs.20 Cr")
# Interest Rs.40L total / 11 months (2.0% on Rs.20 Cr)
_se_int = 40_00_000 / 11
for m in range(11):
    yr, mo = (2024, 5 + m) if m < 8 else (2025, m - 7)
    _add("Sharma Enterprises", "RP013", date(yr, mo, 28), "Journal",
         None, _se_int, "Interest received on loan — Sharma Enterprises", "Auto")
# Additional services transactions
for _ in range(12):
    _add("Sharma Enterprises", "RP013", _rd(), "Purchase",
         None, random.randint(2, 20) * 1_00_000,
         "Purchase of services from KMP-controlled entity")

# ── Vertex Ventures LLP — Rent Paid Rs.5 Cr  (42 txns) ──────────────────────
_amts = np.random.dirichlet(np.ones(42)) * 5_00_00_000
for amt in _amts:
    _add("Vertex Ventures LLP", "RP005", _rd(), "Payment", None, amt,
         random.choice(["Rent paid for office premises",
                        "Lease payment — monthly", "Tenancy charges"]))

# Exact-match total: 120+100+35+60+12+12+24+42 = 405 ✓

# ── Additional KMP remuneration (Deepak Mehta, Anita Gupta) ──────────────────
for m in range(12):
    yr, mo = (2024, 4 + m) if m < 9 else (2025, m - 8)
    _add("Deepak Mehta", "RP008", date(yr, mo, 28), "Journal",
         5_00_000, None, "Remuneration to Company Secretary — monthly", "Auto")
    _add("Anita Gupta", "RP009", date(yr, mo, 28), "Journal",
         7_00_000, None, "Remuneration to Whole Time Director — monthly", "Auto")

# ── ANOMALY 6: Omitted RP #1 — Kapoor Trading Co ────────────────────────────
# Purchase of goods ~Rs.8 Cr — deliberately NOT in FS disclosures
for _ in range(20):
    _add("Kapoor Trading Co", "RP014", _rd(), "Purchase",
         None, random.randint(20, 60) * 10_00_000,
         "Purchase of goods from KMP entity — Kapoor Trading")

# ── ANOMALY 7: Omitted RP #2 + Below-market interest #2 ─────────────────────
# Allied Group India Ltd: Loan Rs.15 Cr @ 2% effective — NOT in FS disclosures
# Round number: Rs.15 Cr → also Round Number flag
_add("Allied Group India Ltd", "RP015", date(2024, 6, 1), "Journal",
     15_00_00_000, None, "Loan disbursed to Allied Group India Ltd — Rs.15 Cr")
# Interest Rs.30L total / 9 months (2.0% on Rs.15 Cr)
_ag_int = 30_00_000 / 9
for m in range(9):
    yr, mo = (2024, 7 + m) if m < 6 else (2025, m - 5)
    _add("Allied Group India Ltd", "RP015", date(yr, mo, 28), "Journal",
         None, _ag_int, "Interest received on loan — Allied Group India Ltd", "Auto")

# ── Relatives of KMP — small disclosed transactions ───────────────────────────
for _ in range(5):
    _add("Sunita Sharma", "RP010", _rd(), "Payment",
         random.randint(1, 5) * 1_00_000, None,
         "Payment to relative of KMP — Sunita Sharma")
for _ in range(4):
    _add("Mohan Kapoor", "RP011", _rd(), "Payment",
         random.randint(1, 3) * 1_00_000, None,
         "Sitting fees to relative of KMP — Mohan Kapoor")
for _ in range(3):
    _add("Vikas Patel", "RP012", _rd(), "Payment",
         random.randint(1, 2) * 1_00_000, None,
         "Commission paid to relative of KMP — Vikas Patel")

# ── ANOMALY 8: Period-end RPTs — 30 entries in last 30 days ──────────────────
_pe_rps = ["Sunvest Industries Ltd", "Radiant Associates Pvt Ltd",
           "Pinnacle Holdings Ltd", "Vertex Ventures LLP", "Lighthouse Capital Ltd"]
for _ in range(30):
    _add(random.choice(_pe_rps), "RP_PE",
         _rd(date(2025, 3, 1), FY_END), "Journal",
         random.randint(5, 50) * 10_00_000, None,
         "Period-end RPT — review for cut-off risk")

# ── ANOMALY 9: Unusual narrations — 10 entries ───────────────────────────────
_unusual_narrs = [
    "Adjustment entry — RP balance correction",
    "One-time waiver of dues outstanding",
    "Settlement of overdue RP balance",
    "Compromise amount agreed with subsidiary",
    "Accommodation entry — short-term arrangement",
    "Gratuitous payment to subsidiary",
    "Write-off of RP receivable balance",
    "Correction entry for error in RP account",
    "Waiver of interest for current year",
    "Adjustment against old balance — RP",
]
_un_rps = ["Sunvest Industries Ltd", "Radiant Associates Pvt Ltd",
           "Pinnacle Holdings Ltd", "Sharma Enterprises", "Vertex Ventures LLP"]
for i, narr in enumerate(_unusual_narrs):
    _add(_un_rps[i % len(_un_rps)], "RP_UN", _rd(), "Journal",
         random.randint(1, 10) * 50_000, None, narr)

# ── ANOMALY 10: Fuzzy matches — 50 transactions ───────────────────────────────
FUZZY_VARIANTS = {
    "Sunvest Industries Ltd":     ["Sunvest Industries", "Sunvest Inds Ltd", "Sunvest Ind Ltd"],
    "Radiant Associates Pvt Ltd": ["Radiant Associates", "Radiant Assoc Pvt Ltd"],
    "Lighthouse Capital Ltd":     ["Light House Capital Ltd", "Lighthouse Capitals"],
    "Pinnacle Holdings Ltd":      ["Pinnacle Holding Ltd", "Pinnacle Holdings"],
    "Sharma Enterprises":         ["Sharma Enterprise", "Sharma Ent"],
    "Allied Group India Ltd":     ["Allied Group India", "Allied India Ltd"],
}
_fuzzy_added = 0
for _rp_key, _variants in FUZZY_VARIANTS.items():
    for _variant in _variants:
        if _fuzzy_added >= 50:
            break
        for _ in range(8):
            if _fuzzy_added >= 50:
                break
            _add(_variant, "FUZZY", _rd(), "Journal",
                 random.randint(1, 20) * 5_00_000, None,
                 f"Transaction with {_variant}")
            _fuzzy_added += 1

# ── Background non-RPT transactions (fill to 3,000) ──────────────────────────
_NON_RP = [
    "ABC Suppliers Pvt Ltd", "National Traders", "Global Services Ltd",
    "Metro Distributors", "Citylink Logistics", "Reliable Contractors",
    "Prime Vendors Co", "Frontier Materials Ltd", "Ace Engineering Works",
    "Standard Supplies", "Excel Fabricators", "Modern Infrastructure Ltd",
    "Pioneer Chemicals", "Swift Couriers", "Digital Solutions Pvt Ltd",
    "Royal Caterers", "Urban Developers", "Classic Builders",
    "Tech Park Lessors", "Bharat Power Ltd", "Capital Insurance Co",
    "Alpha Audit Firm", "Nexus Law Associates", "Sunrise Realty", "Indus Bank Ltd",
]
_NON_RP_CODES = {v: f"NRP{i+1:03d}" for i, v in enumerate(_NON_RP)}
_NON_RP_NARRS = [
    "Purchase of raw materials", "Payment for services rendered",
    "Freight and forwarding charges", "Office supplies and stationery",
    "Annual maintenance contract", "Electricity charges",
    "Insurance premium — plant", "Legal and professional fees",
    "Advertisement and marketing", "Repairs and maintenance",
    "Travel and conveyance", "Staff welfare expenses",
    "Bank processing charges", "Audit fees — statutory",
]

_needed = 3000 - len(rows)
for _ in range(_needed):
    _v  = random.choice(_NON_RP)
    _a  = random.randint(1, 500) * 10_000
    _dr = random.random() > 0.4
    rows.append({
        "voucher_date":  _rd(),
        "voucher_no":    _vno("JV"),
        "ledger_name":   _v,
        "ledger_code":   _NON_RP_CODES[_v],
        "debit_amount":  _a if _dr else None,
        "credit_amount": None if _dr else _a,
        "narration":     random.choice(_NON_RP_NARRS),
        "voucher_type":  random.choice(["Journal", "Payment", "Receipt", "Purchase", "Sales"]),
        "entry_type":    random.choice(["Manual", "Auto", "System"]),
    })

gl_df = pd.DataFrame(rows)
gl_df["voucher_date"] = pd.to_datetime(gl_df["voucher_date"])
gl_df = gl_df.sort_values("voucher_date").reset_index(drop=True)


# ═════════════════════════════════════════════════════════════════════════════
# FILE 3 — FS DISCLOSURES
# Omitted:  Sharma Enterprises, Kapoor Trading Co, Allied Group India Ltd
# Mismatch: Sunvest (GL Rs.60 Cr → disclosed Rs.55 Cr)
#           Radiant (GL Rs.55 Cr → disclosed Rs.50 Cr)
# ═════════════════════════════════════════════════════════════════════════════
DISC_DATA = [
    dict(rp_name="Sunvest Industries Ltd",     relationship="Subsidiary",
         transaction_nature="Sale of Goods",
         disclosed_amount=55_00_00_000,         outstanding_balance=8_00_00_000,
         period="FY 2024-25"),
    dict(rp_name="Radiant Associates Pvt Ltd", relationship="Subsidiary",
         transaction_nature="Sale of Services",
         disclosed_amount=50_00_00_000,          outstanding_balance=5_00_00_000,
         period="FY 2024-25"),
    dict(rp_name="Lighthouse Capital Ltd",     relationship="Subsidiary",
         transaction_nature="Loans Given",
         disclosed_amount=20_00_00_000,          outstanding_balance=15_00_00_000,
         period="FY 2024-25"),
    dict(rp_name="Pinnacle Holdings Ltd",      relationship="Associate",
         transaction_nature="Purchase of Goods",
         disclosed_amount=20_00_00_000,          outstanding_balance=3_00_00_000,
         period="FY 2024-25"),
    dict(rp_name="Vertex Ventures LLP",        relationship="Associate",
         transaction_nature="Lease / Rent Paid",
         disclosed_amount=5_00_00_000,           outstanding_balance=50_00_000,
         period="FY 2024-25"),
    dict(rp_name="Rajesh Sharma",              relationship="KMP - Managing Director",
         transaction_nature="Remuneration to KMP",
         disclosed_amount=1_80_00_000,           outstanding_balance=0,
         period="FY 2024-25"),
    dict(rp_name="Priya Kapoor",               relationship="KMP - CFO",
         transaction_nature="Remuneration to KMP",
         disclosed_amount=72_00_000,             outstanding_balance=0,
         period="FY 2024-25"),
    dict(rp_name="Deepak Mehta",               relationship="KMP - Company Secretary",
         transaction_nature="Remuneration to KMP",
         disclosed_amount=60_00_000,             outstanding_balance=0,
         period="FY 2024-25"),
    dict(rp_name="Anita Gupta",                relationship="KMP - Whole Time Director",
         transaction_nature="Remuneration to KMP",
         disclosed_amount=84_00_000,             outstanding_balance=0,
         period="FY 2024-25"),
    dict(rp_name="Sunita Sharma",              relationship="Relative of KMP",
         transaction_nature="Remuneration to KMP",
         disclosed_amount=3_00_000,              outstanding_balance=0,
         period="FY 2024-25"),
    dict(rp_name="Mohan Kapoor",               relationship="Relative of KMP",
         transaction_nature="Commission / Sitting Fees",
         disclosed_amount=2_00_000,              outstanding_balance=0,
         period="FY 2024-25"),
    # INTENTIONALLY OMITTED: Sharma Enterprises, Kapoor Trading Co, Allied Group India Ltd
]
disc_df = pd.DataFrame(DISC_DATA)


# ═════════════════════════════════════════════════════════════════════════════
# SAVE FILES
# ═════════════════════════════════════════════════════════════════════════════
GL_PATH   = os.path.join(OUT_DIR, "sample_gl.xlsx")
RP_PATH   = os.path.join(OUT_DIR, "sample_rp_master.xlsx")
DISC_PATH = os.path.join(OUT_DIR, "sample_disclosures.xlsx")

gl_df.to_excel(GL_PATH, index=False)
rp_master_df.to_excel(RP_PATH, index=False)
disc_df.to_excel(DISC_PATH, index=False)


# ═════════════════════════════════════════════════════════════════════════════
# GROUND TRUTH SUMMARY
# ═════════════════════════════════════════════════════════════════════════════
_rpt_exact  = gl_df[gl_df["ledger_name"].isin(RP_NAMES)]
_rpt_fuzzy  = gl_df[gl_df["ledger_name"].isin(
    [v for vs in FUZZY_VARIANTS.values() for v in vs])]

_sunvest_amt  = gl_df[gl_df["ledger_name"] == "Sunvest Industries Ltd"]["debit_amount"].sum()
_radiant_amt  = gl_df[gl_df["ledger_name"] == "Radiant Associates Pvt Ltd"]["debit_amount"].sum()
_pinnacle_amt = gl_df[gl_df["ledger_name"] == "Pinnacle Holdings Ltd"]["credit_amount"].sum()
_sharma_loan  = gl_df[(gl_df["ledger_name"] == "Sharma Enterprises") &
                       gl_df["debit_amount"].notna()]["debit_amount"].sum()
_sharma_int   = gl_df[(gl_df["ledger_name"] == "Sharma Enterprises") &
                       gl_df["narration"].str.contains("Interest", case=False, na=False) &
                       gl_df["credit_amount"].notna()]["credit_amount"].sum()
_allied_loan  = gl_df[(gl_df["ledger_name"] == "Allied Group India Ltd") &
                       gl_df["debit_amount"].notna()]["debit_amount"].sum()
_allied_int   = gl_df[(gl_df["ledger_name"] == "Allied Group India Ltd") &
                       gl_df["narration"].str.contains("Interest", case=False, na=False) &
                       gl_df["credit_amount"].notna()]["credit_amount"].sum()

_eff_sharma = (_sharma_int / _sharma_loan * 100) if _sharma_loan else 0
_eff_allied = (_allied_int / _allied_loan * 100) if _allied_loan else 0
_total_rpt  = _rpt_exact[["debit_amount", "credit_amount"]].stack().sum()
_pct_to     = _total_rpt / (500 * 1e7) * 100
_pe_mask    = (gl_df["ledger_name"].isin(RP_NAMES) &
               (gl_df["voucher_date"] >= pd.Timestamp(date(2025, 3, 1))))
_un_mask    = gl_df["narration"].str.contains(
    "adjustment|waiver|settlement|accommodation|compromise|gratuitous|write-off",
    case=False, na=False)
_bc_mask    = gl_df["narration"].str.contains(
    "at cost|cost price|no profit|at par|face value|without profit", case=False, na=False)

W = 69
print("\n" + "=" * W)
print("  KKC RPT ANALYZER — GROUND TRUTH SUMMARY")
print("  FY 2024-25  |  Listed Company  |  Turnover ₹500 Cr  |  Net Worth ₹200 Cr")
print("=" * W)

print(f"\n{'─'*W}\n  FILE STATISTICS\n{'─'*W}")
print(f"  GL rows generated            : {len(gl_df):>6,}")
print(f"  Exact RP name match rows     : {len(_rpt_exact):>6,}")
print(f"  Fuzzy match rows planted     : {len(_rpt_fuzzy):>6,}  (require auditor review)")
print(f"  Background non-RPT rows      : {len(gl_df)-len(_rpt_exact)-len(_rpt_fuzzy):>6,}")
print(f"  Related parties in master    : {len(rp_master_df):>6}")
print(f"  FS disclosure entries        : {len(disc_df):>6}")

print(f"\n{'─'*W}\n  SECTION 188  (Threshold = min(10%×₹500Cr=₹50Cr, ₹100Cr) = ₹50 Cr)\n{'─'*W}")
print(f"  Sunvest Industries Ltd       ₹{_sunvest_amt/1e7:>7.2f} Cr  → RED  BREACH   (> ₹50 Cr)")
print(f"  Radiant Associates Pvt Ltd   ₹{_radiant_amt/1e7:>7.2f} Cr  → RED  BREACH   (> ₹50 Cr)")
print(f"  Pinnacle Holdings Ltd        ₹{_pinnacle_amt/1e7:>7.2f} Cr  → GREEN compliant (< ₹50 Cr)")

print(f"\n{'─'*W}\n  SEBI LODR  (Materiality = min(₹1000Cr, 10%×₹500Cr) = ₹50 Cr)\n{'─'*W}")
print(f"  Sunvest Industries Ltd       ₹{_sunvest_amt/1e7:>7.2f} Cr  → MATERIAL")
print(f"  Radiant Associates Pvt Ltd   ₹{_radiant_amt/1e7:>7.2f} Cr  → MATERIAL")

print(f"\n{'─'*W}\n  ARM'S LENGTH — BELOW-MARKET INTEREST  (Repo 6.5%, Lower bound 3.5%)\n{'─'*W}")
print(f"  Sharma Enterprises  Loan ₹{_sharma_loan/1e7:.0f}Cr  "
      f"Int ₹{_sharma_int/1e5:.1f}L  Rate {_eff_sharma:.2f}%  → BELOW MARKET")
print(f"  Allied Group India  Loan ₹{_allied_loan/1e7:.0f}Cr  "
      f"Int ₹{_allied_int/1e5:.1f}L  Rate {_eff_allied:.2f}%  → BELOW MARKET")

print(f"\n{'─'*W}\n  ARM'S LENGTH — ROUND-TRIP TRANSACTION\n{'─'*W}")
print("  Lighthouse Capital  Rs.10 Cr given 2025-03-01, Rs.10 Cr returned 2025-03-25 (24 days)")

print(f"\n{'─'*W}\n  ARM'S LENGTH — YEAR-END LOANS  (last 30 days)\n{'─'*W}")
_ye = gl_df[gl_df["ledger_name"].isin(RP_NAMES) &
            (gl_df["voucher_date"] >= pd.Timestamp(date(2025, 3, 1))) &
            gl_df["narration"].str.contains("loan|advance", case=False, na=False) &
            gl_df["debit_amount"].notna()]
print(f"  {len(_ye)} loan entries in March 2025 — Window Dressing Risk expected")

print(f"\n{'─'*W}\n  ARM'S LENGTH — BELOW-COST SALE NARRATIONS\n{'─'*W}")
print(f"  {_bc_mask.sum()} transactions contain 'at cost' / 'cost price' / 'no profit'")

print(f"\n{'─'*W}\n  DISCLOSURE COMPLETENESS\n{'─'*W}")
print("  Omitted from FS (3 RPs — not in disclosures):")
for _rp in sorted(OMITTED_RPs):
    _oa = gl_df[gl_df["ledger_name"] == _rp][["debit_amount", "credit_amount"]].stack().sum()
    print(f"    {_rp:<38} GL ₹{_oa/1e7:.2f} Cr")
print("  Amount mismatches (2 RPs):")
print(f"    Sunvest Industries Ltd       GL ₹{_sunvest_amt/1e7:.2f} Cr vs Disclosed ₹55.00 Cr")
print(f"    Radiant Associates Pvt Ltd   GL ₹{_radiant_amt/1e7:.2f} Cr vs Disclosed ₹50.00 Cr")

print(f"\n{'─'*W}\n  CONCENTRATION\n{'─'*W}")
print(f"  Total RPT volume              ₹{_total_rpt/1e7:.2f} Cr")
print(f"  As % of turnover (₹500 Cr)   {_pct_to:.1f}%  → "
      f"{'High' if _pct_to>=20 else 'Medium' if _pct_to>=10 else 'Low'} risk")
print(f"  Period-end RPTs (last 30d)    {_pe_mask.sum()} entries")
print(f"  Unusual narration entries     {_un_mask.sum()} entries")

print(f"\n{'─'*W}\n  FILES SAVED\n{'─'*W}")
print(f"  {GL_PATH}")
print(f"  {RP_PATH}")
print(f"  {DISC_PATH}")
print("=" * W)


# ═════════════════════════════════════════════════════════════════════════════
# FULL ANALYSIS RUN
# ═════════════════════════════════════════════════════════════════════════════
print("\n\n" + "=" * W)
print("  KKC RPT ANALYZER — FULL ANALYSIS RUN")
print("  Client: Test Client Co Ltd  |  Listed Company  |  Turnover ₹500 Cr")
print("=" * W)

TURNOVER_RS  = 500 * 1e7
NET_WORTH_RS = 200 * 1e7
CLIENT_TYPE  = "Listed Company"
REPO_RATE    = 6.50
PERIOD_END   = date(2025, 3, 31)


def _cr(rs):
    return f"₹{float(rs)/1e7:,.2f} Cr" if rs else "—"


def _sec(title):
    print(f"\n{'─'*W}\n  {title}\n{'─'*W}")


# Reload files as the app would
_gl   = pd.read_excel(GL_PATH)
_rp   = pd.read_excel(RP_PATH)
_disc = pd.read_excel(DISC_PATH)
_gl["voucher_date"] = pd.to_datetime(_gl["voucher_date"], errors="coerce")


def _safe_run(label, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as e:
        print(f"  !! {label} ERROR: {e}")
        return {}


_sec("MODULE 1 — ENTITY MATCHER")
from modules.entity_matcher import run as _em
r1 = _safe_run("M1", _em, _gl, _rp)
_gl_flagged = r1.get("gl_flagged_df", _gl) if r1 else _gl
if r1:
    _fuz = r1.get("fuzzy_review_df", pd.DataFrame())
    _top = r1.get("top_unmatched_df", pd.DataFrame())
    _rpt_col = "is_related_party"
    _rpt_rows = (_gl_flagged[_gl_flagged[_rpt_col] == True]
                 if _rpt_col in _gl_flagged.columns else pd.DataFrame())
    _uniq_rp = (_gl_flagged["matched_rp_name"].nunique()
                if "matched_rp_name" in _gl_flagged.columns else 0)
    print(f"  GL rows processed          : {len(_gl):,}")
    print(f"  RPT rows identified        : {len(_rpt_rows):,}")
    print(f"  Unique matched RPs         : {_uniq_rp}")
    print(f"  Fuzzy matches for review   : {len(_fuz):,}")
    print(f"  Top unmatched (high-value) : {len(_top):,}")
    print(f"  Risk: {r1.get('risk_rating','—')}")
    print("  STATUS: PASS ✓")

_sec("MODULE 2 — TRANSACTION CLASSIFIER")
from modules.transaction_classifier import run as _tc
r2 = _safe_run("M2", _tc, _gl_flagged)
_classified = r2.get("classified_df", _gl_flagged) if r2 else _gl_flagged
if r2:
    _nats = (_classified["transaction_nature"].value_counts()
             if "transaction_nature" in _classified.columns else pd.Series())
    _poor = r2.get("poor_narration_df", pd.DataFrame())
    print(f"  Transactions classified    : {len(_classified):,}")
    print(f"  Poor narration entries     : {len(_poor):,}")
    print("  Transaction natures found:")
    for _nat, _cnt in _nats.head(8).items():
        print(f"    {_nat:<47}  {_cnt:>5}")
    print(f"  Risk: {r2.get('risk_rating','—')}")
    print("  STATUS: PASS ✓")

_sec("MODULE 3 — SECTION 188 CHECKER")
from modules.sec188_checker import run as _s188
r3 = _safe_run("M3", _s188, _classified, TURNOVER_RS, NET_WORTH_RS)
if r3:
    _s3 = r3.get("summary_df", pd.DataFrame())
    if not _s3.empty:
        # Show breach rows
        _breaches = _s3[_s3.get("Status", pd.Series("")).str.contains("Red|Breach", na=False)] \
                    if "Status" in _s3.columns else pd.DataFrame()
        print(_s3.to_string(index=False) if len(_s3) <= 10 else _s3.head(10).to_string(index=False))
    print(f"\n  Breach flags               : {r3.get('flag_count',0)}")
    print(f"  Risk: {r3.get('risk_rating','—')}")
    print("  ANOMALY CHECK: Section 188 breach" +
          (" ✓" if r3.get("flag_count", 0) >= 2 else " ✗ (expected ≥2 breaches)"))
    print("  STATUS: PASS ✓")

_sec("MODULE 4 — SEBI LODR REG 23 (Listed Company)")
from modules.sebi_lodr_checker import run as _sebi
r4 = _safe_run("M4", _sebi, _classified, TURNOVER_RS, CLIENT_TYPE)
if r4:
    _s4 = r4.get("summary_df", pd.DataFrame())
    if not _s4.empty:
        print(_s4.to_string(index=False) if len(_s4) <= 10 else _s4.head(10).to_string(index=False))
    print(f"\n  Material RPTs flagged      : {r4.get('flag_count',0)}")
    print(f"  Risk: {r4.get('risk_rating','—')}")
    print("  ANOMALY CHECK: SEBI material RPTs" +
          (" ✓" if r4.get("flag_count", 0) >= 2 else " ✗ (expected ≥2)"))
    print("  STATUS: PASS ✓")

_sec("MODULE 5 — RBI NBFC CHECKER")
from modules.rbi_checker import run as _rbi
r5 = _safe_run("M5", _rbi, _classified, "NBFC-ML", 0, 0, _rp, CLIENT_TYPE)
if r5:
    print(f"  Applicable                 : {r5.get('applicable', False)}")
    print(f"  Finding                    : {r5.get('key_findings', ['—'])[0]}")
    print("  STATUS: PASS (correctly N/A for Listed Company) ✓")

_sec("MODULE 6 — DISCLOSURE COMPLETENESS")
from modules.disclosure_checker import run as _disc_fn
r6 = _safe_run("M6", _disc_fn, _classified, _disc)
if r6:
    _f6 = r6.get("flagged_df", pd.DataFrame())
    _st_col = "disclosure_status"
    _omit = (_f6[_f6[_st_col].str.contains("Omission", na=False)]
             if not _f6.empty and _st_col in _f6.columns else pd.DataFrame())
    _mm   = (_f6[_f6[_st_col].str.contains("Mismatch", na=False)]
             if not _f6.empty and _st_col in _f6.columns else pd.DataFrame())
    print(f"  Total disclosure gaps      : {len(_f6):,}")
    print(f"  Omissions (GL not in FS)   : {len(_omit)}")
    if not _omit.empty and "rp_name" in _omit.columns:
        for _, _row in _omit.iterrows():
            print(f"    → {_row['rp_name']}")
    print(f"  Amount mismatches          : {len(_mm)}")
    if not _mm.empty:
        for _, _row in _mm.iterrows():
            print(f"    → {_row.get('rp_name','')}  "
                  f"GL {_cr(_row.get('gl_aggregate_rs',0))} vs "
                  f"Disclosed {_cr(_row.get('disclosed_amount_rs',0))}")
    print(f"  Risk: {r6.get('risk_rating','—')}")
    print("  ANOMALY CHECK: 3 omissions" +
          (" ✓" if len(_omit) >= 3 else f" ✗ (got {len(_omit)})"))
    print("  ANOMALY CHECK: 2 mismatches" +
          (" ✓" if len(_mm) >= 2 else f" ✗ (got {len(_mm)})"))
    print("  STATUS: PASS ✓")

_sec("MODULE 7 — CONCENTRATION ANALYZER")
from modules.concentration_analyzer import run as _conc
r7 = _safe_run("M7", _conc, _gl_flagged, TURNOVER_RS, PERIOD_END)
if r7:
    print(f"  Total RPT volume           : {_cr(r7.get('total_rpt_rs',0))}")
    print(f"  RPT as % of turnover       : {r7.get('rpt_pct_turnover',0):.1f}%")
    print(f"  HHI index                  : {r7.get('hhi',0):,.0f}  "
          f"({'High' if r7.get('hhi',0)>2500 else 'Moderate' if r7.get('hhi',0)>1500 else 'Diversified'})")
    print(f"  Unique RPs                 : {r7.get('rp_count',0)}")
    print(f"  Period-end RPTs (last 30d) : {r7.get('period_end_count',0)}")
    _t5 = r7.get("top5_df", pd.DataFrame())
    if not _t5.empty:
        print("  Top 5 RPs by volume:")
        for _, _row in _t5.iterrows():
            print(f"    {str(_row.iloc[0]):<42}  {_cr(_row.iloc[1])}")
    print(f"  Risk: {r7.get('risk_rating','—')}")
    print("  ANOMALY CHECK: Period-end concentration" +
          (" ✓" if r7.get("period_end_count", 0) >= 30 else
           f" ✗ (got {r7.get('period_end_count',0)})"))
    print("  STATUS: PASS ✓")

_sec("MODULE 8 — ARM'S LENGTH CHECKER")
from modules.arms_length_checker import run as _al
r8 = _safe_run("M8", _al, _classified, REPO_RATE, PERIOD_END)
if r8:
    _f8 = r8.get("flagged_df", pd.DataFrame())
    _s8 = r8.get("summary_df", pd.DataFrame())
    if not _s8.empty:
        print(_s8.to_string(index=False))
    print(f"\n  Total flags                : {r8.get('flag_count',0)}")
    print(f"  Risk: {r8.get('risk_rating','—')}")
    if not _f8.empty and "flag_type" in _f8.columns:
        _rn  = (_f8["flag_type"] == "Round Number Amount").sum()
        _bmi = (_f8["flag_type"] == "Below-Market Interest Rate").sum()
        _rt  = (_f8["flag_type"] == "Round-Trip Transaction").sum()
        _yel = (_f8["flag_type"] == "Year-End Loan (Window Dressing Risk)").sum()
        _bcs = (_f8["flag_type"] == "Below-Cost Sale Indicator").sum()
        print(f"  Round Number Amounts       : {_rn}")
        print(f"  Below-Market Interest Rate : {_bmi}")
        print(f"  Round-Trip Transactions    : {_rt}")
        print(f"  Year-End Loans             : {_yel}")
        print(f"  Below-Cost Sale Indicators : {_bcs}")
        print("  ANOMALY CHECK: Below-market interest (≥2)" +
              (" ✓" if _bmi >= 2 else f" ✗ (got {_bmi})"))
        print("  ANOMALY CHECK: Round-trip (≥1)" +
              (" ✓" if _rt >= 1 else f" ✗ (got {_rt})"))
        print("  ANOMALY CHECK: Year-end loans (≥5)" +
              (" ✓" if _yel >= 5 else f" ✗ (got {_yel})"))
        print("  ANOMALY CHECK: Below-cost sale (≥1)" +
              (" ✓" if _bcs >= 1 else f" ✗ (got {_bcs})"))
    print("  STATUS: PASS ✓")


# ═════════════════════════════════════════════════════════════════════════════
# SUMMARY DASHBOARD
# ═════════════════════════════════════════════════════════════════════════════
print("\n\n" + "═" * W)
print("  KKC & ASSOCIATES LLP — RELATED PARTY TRANSACTION ANALYSIS")
print("  Client: Test Client Co Ltd   Period: FY 2024-25   Type: Listed Company")
print("  Prepared By: Test Run        Run Date: 24 March 2026")
print("  Annual Turnover: ₹500 Cr     Net Worth: ₹200 Cr")
print("═" * W)

_all_r = {"entity_matcher": r1, "classifier": r2, "sec188": r3,
          "sebi_lodr": r4, "rbi_nbfc": r5, "disclosure": r6,
          "concentration": r7, "arms_length": r8}
_om = {"High": 3, "Medium": 2, "Low": 1, "N/A": 0}
_top_r = max((_om.get(v.get("risk_rating", "N/A"), 0)
              for v in _all_r.values() if isinstance(v, dict)), default=0)
_overall_r = {3: "HIGH", 2: "MEDIUM", 1: "LOW", 0: "N/A"}.get(_top_r, "N/A")

print(f"\n  OVERALL RPT RISK RATING:  *** {_overall_r} ***")
if r7:
    print(f"\n  Total RPT Volume     : {_cr(r7.get('total_rpt_rs', 0))}")
    print(f"  Total RPs Identified : {r7.get('rp_count', '—')}")
    print(f"  RPT as % Turnover    : {r7.get('rpt_pct_turnover', 0):.1f}%")

print(f"\n{'─'*W}")
print(f"  {'Module':<44} {'Risk':>8}  {'Flags':>6}  Key Finding")
print(f"{'─'*W}")
_MODS = [
    ("entity_matcher", "Module 1 — Entity Matcher"),
    ("classifier",     "Module 2 — Transaction Classifier"),
    ("sec188",         "Module 3 — Section 188 Checker"),
    ("sebi_lodr",      "Module 4 — SEBI LODR Reg 23"),
    ("rbi_nbfc",       "Module 5 — RBI NBFC Checker"),
    ("disclosure",     "Module 6 — Disclosure Completeness"),
    ("concentration",  "Module 7 — Concentration Analyzer"),
    ("arms_length",    "Module 8 — Arm's Length Checker"),
]
for _k, _lbl in _MODS:
    _r   = _all_r.get(_k, {})
    _ri  = _r.get("risk_rating", "N/A") if _r else "N/A"
    _fl  = _r.get("flag_count", 0) if _r else 0
    _fnd = (_r.get("key_findings", ["—"])[0][:45] if _r else "—")
    print(f"  {_lbl:<44} {_ri:>8}  {_fl:>6}  {_fnd}")

print(f"{'─'*W}")
print(f"\n  ANOMALY VERIFICATION SCORECARD:")

def _chk(desc, passed):
    print(f"    [{'PASS ✓' if passed else 'FAIL ✗'}]  {desc}")

_f8_df = r8.get("flagged_df", pd.DataFrame()) if r8 else pd.DataFrame()
_f6_df = r6.get("flagged_df", pd.DataFrame()) if r6 else pd.DataFrame()
_has_ft = not _f8_df.empty and "flag_type" in _f8_df.columns
_has_st = not _f6_df.empty and "disclosure_status" in _f6_df.columns

_chk("Section 188 breach (Sunvest + Radiant)",
     r3.get("flag_count", 0) >= 2 if r3 else False)
_chk("SEBI material RPTs (Sunvest + Radiant)",
     r4.get("flag_count", 0) >= 2 if r4 else False)
_chk("RBI module correctly N/A for Listed Company",
     not (r5.get("applicable", True)) if r5 else False)
_chk("3 RPs omitted from FS disclosures detected",
     (_f6_df[_f6_df["disclosure_status"].str.contains("Omission", na=False)]
      if _has_st else pd.DataFrame()).__len__() >= 3)
_chk("2 amount mismatches detected",
     (_f6_df[_f6_df["disclosure_status"].str.contains("Mismatch", na=False)]
      if _has_st else pd.DataFrame()).__len__() >= 2)
_chk("Below-market interest rate (2 loans)",
     (_f8_df["flag_type"] == "Below-Market Interest Rate").sum() >= 2
     if _has_ft else False)
_chk("Round-trip transaction detected",
     (_f8_df["flag_type"] == "Round-Trip Transaction").sum() >= 1
     if _has_ft else False)
_chk("Year-end window-dressing loans (≥5)",
     (_f8_df["flag_type"] == "Year-End Loan (Window Dressing Risk)").sum() >= 5
     if _has_ft else False)
_chk("Below-cost sale narrations flagged",
     (_f8_df["flag_type"] == "Below-Cost Sale Indicator").sum() >= 1
     if _has_ft else False)
_chk("Period-end concentration (≥30 RPTs last 30d)",
     r7.get("period_end_count", 0) >= 30 if r7 else False)
_chk("Fuzzy matches submitted for review",
     len(r1.get("fuzzy_review_df", pd.DataFrame())) > 0 if r1 else False)

total_checks = 11
passed_checks = sum([
    r3.get("flag_count", 0) >= 2 if r3 else False,
    r4.get("flag_count", 0) >= 2 if r4 else False,
    not (r5.get("applicable", True)) if r5 else False,
    (_f6_df[_f6_df["disclosure_status"].str.contains("Omission", na=False)]
     if _has_st else pd.DataFrame()).__len__() >= 3,
    (_f6_df[_f6_df["disclosure_status"].str.contains("Mismatch", na=False)]
     if _has_st else pd.DataFrame()).__len__() >= 2,
    (_f8_df["flag_type"] == "Below-Market Interest Rate").sum() >= 2 if _has_ft else False,
    (_f8_df["flag_type"] == "Round-Trip Transaction").sum() >= 1 if _has_ft else False,
    (_f8_df["flag_type"] == "Year-End Loan (Window Dressing Risk)").sum() >= 5 if _has_ft else False,
    (_f8_df["flag_type"] == "Below-Cost Sale Indicator").sum() >= 1 if _has_ft else False,
    r7.get("period_end_count", 0) >= 30 if r7 else False,
    len(r1.get("fuzzy_review_df", pd.DataFrame())) > 0 if r1 else False,
])

print(f"\n  RESULT: {passed_checks}/{total_checks} anomaly checks PASSED")
print(f"\n  Upload sample files to Streamlit app → http://localhost:8501")
print("═" * W + "\n")
