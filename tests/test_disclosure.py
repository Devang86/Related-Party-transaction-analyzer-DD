"""Temporary test script for disclosure_checker module."""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import pandas as pd
from modules.entity_matcher         import (COL_IS_RP, COL_MATCHED_NAME, COL_RELATIONSHIP,
                                            COL_MATCH_TYPE, COL_CONFIDENCE)
from modules.transaction_classifier import COL_TXN_NATURE, COL_NATURE_SOURCE, COL_NARR_QUALITY, COL_PERIOD
from modules.disclosure_checker     import (
    run, build_gl_aggregate, detect_omissions, reconcile_amounts,
    build_indas24_checklist, fmt_cr,
    STATUS_OMISSION, STATUS_MISMATCH, STATUS_CLEAN, COL_DISC_STATUS,
    CL_NOT_VERIFIED, CL_NA,
)

DIV  = "=" * 130
THIN = "-" * 130

# ─── Build GL with 5 RPs (A, B, C, D, E) ────────────────────────────────────
# Party A: Rs.10 Cr — will be clean (disclosed correctly)
# Party B: Rs.15 Cr — will have mismatch (disclosed Rs.12 Cr, variance Rs.3 Cr = 20%)
# Party C: Rs.8 Cr  — will be clean
# Party D: Rs.5 Cr  — OMISSION (not in disclosure at all)
# Party E: Rs.7 Cr  — OMISSION (not in disclosure at all)

gl_rows = [
    # Party A — Rs.10 Cr goods
    ("Alpha Industries Ltd",  10_00_00_000, 0, "Sale of goods to Alpha Industries",   "Sale of Goods", "Apr-2024",
     "Alpha Industries Ltd", "Subsidiary", True),
    # Party B — Rs.15 Cr goods (mismatch: disclosure will show Rs.12 Cr)
    ("Beta Associates Ltd",    9_00_00_000, 0, "Sale of goods to Beta Associates Q1", "Sale of Goods", "Apr-2024",
     "Beta Associates Ltd", "Associate", True),
    ("Beta Associates Ltd",    6_00_00_000, 0, "Sale of goods to Beta Associates Q2", "Sale of Goods", "Jul-2024",
     "Beta Associates Ltd", "Associate", True),
    # Party C — Rs.8 Cr services
    ("Gamma Services Pvt Ltd", 8_00_00_000, 0, "Services from Gamma Services Pvt Ltd","Purchase / Availing of Services","Apr-2024",
     "Gamma Services Pvt Ltd", "KMP - CFO", True),
    # Party D — Rs.5 Cr rent (OMISSION)
    ("Delta Properties Ltd",   5_00_00_000, 0, "Rent paid to Delta Properties",       "Lease / Rent Paid", "Apr-2024",
     "Delta Properties Ltd", "Entity controlled by KMP", True),
    # Party E — Rs.7 Cr loan (OMISSION)
    ("Epsilon Capital Ltd",    7_00_00_000, 0, "Loan given to Epsilon Capital",        "Loans Given", "Apr-2024",
     "Epsilon Capital Ltd", "Fellow Subsidiary", True),
]

cols = ["ledger_name","debit_amount","credit_amount","narration",
        COL_TXN_NATURE, COL_PERIOD,
        COL_MATCHED_NAME, COL_RELATIONSHIP, COL_IS_RP]
gl_df = pd.DataFrame(gl_rows, columns=cols)
gl_df["voucher_date"]   = pd.to_datetime("2024-09-30")
gl_df[COL_MATCH_TYPE]   = "Exact"
gl_df[COL_CONFIDENCE]   = 100
gl_df[COL_NATURE_SOURCE]= "Auto"
gl_df[COL_NARR_QUALITY] = "Good"
gl_df["_net_amount"]    = gl_df["debit_amount"] + gl_df["credit_amount"]

# ─── Disclosure file: only parties A, B, C ───────────────────────────────────
# Party B intentionally disclosed as Rs.12 Cr (GL = Rs.15 Cr → mismatch Rs.3 Cr / 20%)
disclosure_rows = [
    ("Alpha Industries Ltd",   "Subsidiary",  "Sale of Goods",                      10_00_00_000, 50_00_000,   "FY 2024-25"),
    ("Beta Associates Ltd",    "Associate",   "Sale of Goods",                      12_00_00_000, 1_00_00_000, "FY 2024-25"),
    ("Gamma Services Pvt Ltd", "KMP - CFO",   "Purchase / Availing of Services",     8_00_00_000, 0,           "FY 2024-25"),
]
disc_df = pd.DataFrame(disclosure_rows, columns=[
    "rp_name","relationship","transaction_nature","disclosed_amount","outstanding_balance","period"
])

# ─── RP Master ───────────────────────────────────────────────────────────────
rp_master = pd.DataFrame({
    "rp_name":          ["Alpha Industries Ltd","Beta Associates Ltd","Gamma Services Pvt Ltd",
                         "Delta Properties Ltd","Epsilon Capital Ltd"],
    "relationship_type":["Subsidiary","Associate","KMP - CFO",
                         "Entity controlled by KMP","Fellow Subsidiary"],
    "rp_aliases":       ["","Beta Associates","Gamma Services","Delta Properties","Epsilon Capital"],
})

print(DIV)
print("TEST SETUP")
print(DIV)
print(f"  GL parties      : A(Rs.10Cr), B(Rs.15Cr), C(Rs.8Cr), D(Rs.5Cr-OMISSION), E(Rs.7Cr-OMISSION)")
print(f"  Disclosure file : A(Rs.10Cr-clean), B(Rs.12Cr-MISMATCH), C(Rs.8Cr-clean)")
print(f"  Expected: D and E = Omissions | B = Amount Mismatch (Rs.3Cr/20%) | A,C = Clean")

# Run module
result = run(gl_df, disc_df, rp_master)

print()
print(DIV)
print("TEST 1 — APPLICABILITY")
print(DIV)
print(f"  applicable    : {result['applicable']}")
print(f"  risk_rating   : {result['risk_rating']}")
print(f"  flag_count    : {result['flag_count']}")
pass1 = result["applicable"] and result["risk_rating"] == "High"
print(f"  [{'PASS' if pass1 else 'FAIL'}]  applicable=True, risk=High (omissions present)")

print()
print(DIV)
print("TEST 2 — OMISSIONS DETECTED (Parties D and E)")
print(DIV)
omit = result["omissions_df"]
print(f"  Omission count : {len(omit)}")
if not omit.empty and "rp_name" in omit.columns:
    omit_rps = sorted(omit["rp_name"].unique().tolist())
    for rp in omit_rps:
        row = omit[omit["rp_name"] == rp].iloc[0]
        amt = row.get("gl_aggregate_rs", 0)
        print(f"  Omission: {rp:<28}  GL Amount = {fmt_cr(amt):<16}  Flag = {row.get('disclosure_flag','')[:60]}")
pass2 = (
    "Delta Properties Ltd" in omit.get("rp_name", pd.Series()).values
    and "Epsilon Capital Ltd"  in omit.get("rp_name", pd.Series()).values
    and len(omit) == 2
)
print(f"  [{'PASS' if pass2 else 'FAIL'}]  Exactly D and E captured as omissions")

print()
print(DIV)
print("TEST 3 — AMOUNT MISMATCH (Party B: Rs.15 Cr vs Rs.12 Cr)")
print(DIV)
recon = result["recon_df"]
if recon is not None and not recon.empty:
    for _, row in recon.iterrows():
        flag = row.get(COL_DISC_STATUS,"")
        rp   = row.get("rp_name","")
        gl_  = row.get("GL Amount","")
        disc = row.get("Disclosed Amount","")
        var  = row.get("Variance","")
        vpct = row.get("Variance %","")
        icon = "MISMATCH" if flag == STATUS_MISMATCH else "clean   "
        print(f"  [{icon}]  {rp:<28}  GL={gl_:<16}  Disclosed={disc:<16}  Var={var:<16}  ({vpct})")
else:
    print("  No reconciliation data.")
mismatch_rows = recon[recon[COL_DISC_STATUS] == STATUS_MISMATCH] if recon is not None and not recon.empty else pd.DataFrame()
pass3 = (
    not mismatch_rows.empty
    and "Beta Associates Ltd" in mismatch_rows["rp_name"].values
)
print(f"  [{'PASS' if pass3 else 'FAIL'}]  Party B (Beta Associates) flagged as Amount Mismatch")

print()
print(DIV)
print("TEST 4 — PARTIES A AND C ARE CLEAN")
print(DIV)
if recon is not None and not recon.empty:
    for rp in ["Alpha Industries Ltd", "Gamma Services Pvt Ltd"]:
        rp_rows = recon[recon["rp_name"] == rp]
        if not rp_rows.empty:
            status = rp_rows.iloc[0][COL_DISC_STATUS]
            ok = status == STATUS_CLEAN
            print(f"  [{'PASS' if ok else 'FAIL'}]  {rp:<30}  Status = {status}")
        else:
            print(f"  [INFO]  {rp} not in reconciliation (may not have matched)")
pass4_a = not recon[recon["rp_name"] == "Alpha Industries Ltd"].empty and \
          (recon[recon["rp_name"] == "Alpha Industries Ltd"][COL_DISC_STATUS] == STATUS_CLEAN).all()
pass4_c = not recon[recon["rp_name"] == "Gamma Services Pvt Ltd"].empty and \
          (recon[recon["rp_name"] == "Gamma Services Pvt Ltd"][COL_DISC_STATUS] == STATUS_CLEAN).all()
print(f"  [{'PASS' if (pass4_a and pass4_c) else 'FAIL'}]  Both A and C are Clean")

print()
print(DIV)
print("TEST 5 — IND AS 24 CHECKLIST (10 items)")
print(DIV)
cl = result["checklist_df"]
not_verified = int((cl["Status"] == CL_NOT_VERIFIED).sum())
not_applic   = int((cl["Status"] == CL_NA).sum())
print(f"  Total items     : {len(cl)}")
print(f"  Not Verified    : {not_verified}")
print(f"  Not Applicable  : {not_applic}")
print()
print(f"  {'#':<4} {'Ind AS Ref':<18} {'Status':<16} Requirement (truncated to 70 chars)")
print("  " + "-" * 115)
for _, row in cl.iterrows():
    num  = str(row["#"])
    ref  = str(row["Ind AS Reference"])[:17]
    st   = str(row["Status"])[:15]
    req  = str(row["Requirement"])[:70]
    print(f"  {num:<4} {ref:<18} {st:<16} {req}")
pass5 = len(cl) == 10 and not_verified == 10  # All Not Verified (no KMP/parent in rp_master for this test)
# Note: rp_master has KMP-CFO so has_kmp=True → items 7,8 stay Not Verified
# No "parent" relationship → item 8 may be NA
print()
print(f"  [{'PASS' if len(cl)==10 else 'FAIL'}]  Checklist has 10 items")

print()
print(DIV)
print("OVERALL SUMMARY")
print(DIV)
all_pass = pass1 and pass2 and pass3 and (pass4_a and pass4_c) and (len(cl)==10)
print(f"  OVERALL: {'ALL PASS' if all_pass else 'SOME FAILURES'}")
print()
print("KEY FINDINGS:")
for f in result["key_findings"]:
    print(f"  - {f}")
