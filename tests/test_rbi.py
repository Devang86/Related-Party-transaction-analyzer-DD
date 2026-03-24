"""Temporary test script for rbi_checker module."""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

import pandas as pd
from modules.entity_matcher         import COL_IS_RP, COL_MATCHED_NAME, COL_RELATIONSHIP, COL_MATCH_TYPE, COL_CONFIDENCE
from modules.transaction_classifier import COL_TXN_NATURE, COL_NATURE_SOURCE, COL_NARR_QUALITY, COL_PERIOD
from modules.rbi_checker            import (
    run, compute_limits, fmt_cr,
    COL_SINGLE_BREACH, COL_GROUP_BREACH, COL_STATUS, COL_GROUP_NAME,
    COL_TOTAL_EXPOSURE, COL_GROUP_EXPOSURE, COL_SINGLE_LIMIT_RS, COL_GROUP_LIMIT_RS,
    STATUS_SINGLE_BREACH, STATUS_GROUP_BREACH, STATUS_COMPLIANT,
)

NBFC_CAT    = "NBFC-ML"
OWNED_FUNDS = 300_00_00_000   # Rs.300 Cr

limits = compute_limits(NBFC_CAT, 0, OWNED_FUNDS)
SL = limits["single_limit_rs"]   # 25% x 300 = Rs.75 Cr
GL = limits["group_limit_rs"]    # 40% x 300 = Rs.120 Cr

DIV  = "=" * 140
THIN = "-" * 140

print("PARAMETER RECAP")
print(f"  NBFC Category  : {NBFC_CAT}")
print(f"  Owned Funds    : {fmt_cr(OWNED_FUNDS)}")
print(f"  Single RP limit: 25% x {fmt_cr(OWNED_FUNDS)} = {fmt_cr(SL)}")
print(f"  Group limit    : 40% x {fmt_cr(OWNED_FUNDS)} = {fmt_cr(GL)}")

# Build test data
# RP1 (subsidiary)        : Rs.60 Cr  -> below Rs.75 Cr -> Compliant
# RP2 (associate)         : Rs.80 Cr  -> breaches Rs.75 Cr -> SINGLE BREACH
# RP3 (group Alpha)       : Rs.70 Cr  -> individually ok, group total Rs.130 Cr
# RP4 (group Alpha)       : Rs.60 Cr  -> individually ok, group total Rs.130 Cr -> GROUP BREACH
# RP5 (MD - director)     : Rs.2 Cr   -> director loan register

rows = [
    ("Shriram Subsidiary Ltd", 60_00_00_000, 0,
     "Loan disbursed to Shriram Subsidiary Ltd", "Journal Voucher", "2024-04-01",
     "Shriram Subsidiary Ltd", "Subsidiary", True, "Loans Given", "Auto", "Good", "RP1 Group"),
    ("Piramal Associate Ltd", 80_00_00_000, 0,
     "Loan disbursed to Piramal Associate Ltd", "Journal Voucher", "2024-05-01",
     "Piramal Associate Ltd", "Associate", True, "Loans Given", "Auto", "Good", "RP2 Group"),
    ("Alpha Holdings Ltd", 70_00_00_000, 0,
     "Loan to Alpha Holdings Ltd", "Journal Voucher", "2024-06-01",
     "Alpha Holdings Ltd", "Entity controlled by KMP", True, "Loans Given", "Auto", "Good", "Alpha Group"),
    ("Alpha Ventures Ltd", 60_00_00_000, 0,
     "Loan to Alpha Ventures Ltd", "Journal Voucher", "2024-07-01",
     "Alpha Ventures Ltd", "Entity controlled by KMP", True, "Loans Given", "Auto", "Good", "Alpha Group"),
    ("Mr. Rajan Mehta (MD)", 2_00_00_000, 0,
     "Loan to Managing Director", "Journal Voucher", "2024-08-01",
     "Mr. Rajan Mehta (MD)", "KMP - Managing Director", True, "Loans Given", "Auto", "Good", "Director"),
]

cols = ["ledger_name","debit_amount","credit_amount","narration","voucher_type",
        "voucher_date", COL_MATCHED_NAME, COL_RELATIONSHIP, COL_IS_RP,
        COL_TXN_NATURE, COL_NATURE_SOURCE, COL_NARR_QUALITY, "rp_group"]

df = pd.DataFrame(rows, columns=cols)
df["voucher_date"] = pd.to_datetime(df["voucher_date"])
df[COL_MATCH_TYPE]  = "Exact"
df[COL_CONFIDENCE]  = 100
df[COL_PERIOD]      = df["voucher_date"].dt.strftime("%b-%Y")
df["_net_amount"]   = df["debit_amount"] + df["credit_amount"]

rp_master = pd.DataFrame({
    "rp_name":          ["Shriram Subsidiary Ltd","Piramal Associate Ltd",
                         "Alpha Holdings Ltd","Alpha Ventures Ltd","Mr. Rajan Mehta (MD)"],
    "relationship_type":["Subsidiary","Associate",
                         "Entity controlled by KMP","Entity controlled by KMP","KMP - Managing Director"],
    "rp_aliases":       ["","","","","Rajan Mehta|MD Mehta"],
    "rp_group":         ["RP1 Group","RP2 Group","Alpha Group","Alpha Group","Director"],
})

# TEST 1 — Applicability gates
print()
print(DIV)
print("TEST 1 — APPLICABILITY GATES")
print(DIV)
for ct in ["Listed Company", "Unlisted Company", "Bank"]:
    r = run(df, NBFC_CAT, owned_funds_rs=OWNED_FUNDS, client_type=ct)
    tag = "PASS" if not r["applicable"] else "FAIL"
    print(f"  [{tag}]  {ct:<22}  applicable={r['applicable']}  | {r['key_findings'][0]}")

# TEST 2 — NBFC-ML full analysis
print()
print(DIV)
print("TEST 2 — FULL ANALYSIS: NBFC-ML | Owned Funds Rs.300 Cr")
print(DIV)
result = run(df, NBFC_CAT, owned_funds_rs=OWNED_FUNDS,
             rp_master_df=rp_master, client_type=NBFC_CAT)

tested = result["tested_df"]
print(f"  risk_rating  : {result['risk_rating']}")
print(f"  flag_count   : {result['flag_count']}")
print()
hdr = f"  {'RP Name':<25} {'Group':<13} {'Total Exp':>14} {'Single Lmt':>12} {'Group Exp':>13} {'Grp Lmt':>12} {'S-Brch':>8} {'G-Brch':>8}  Status"
print(hdr)
print("  " + THIN)
for _, row in tested.iterrows():
    rp    = str(row["rp_name"])[:24]
    grp   = str(row[COL_GROUP_NAME])[:12]
    tot   = str(row["Total Exposure"])
    sl_   = str(row["Single RP Limit"])
    ge    = str(row["Group Exposure"])
    gl_   = str(row["Group Limit"])
    sb    = "YES" if row[COL_SINGLE_BREACH] else "no"
    gb    = "YES" if row[COL_GROUP_BREACH]  else "no"
    st    = str(row[COL_STATUS])
    print(f"  {rp:<25} {grp:<13} {tot:>14} {sl_:>12} {ge:>13} {gl_:>12} {sb:>8} {gb:>8}  {st}")

# TEST 3 — Pass/Fail checks
print()
print(DIV)
print("TEST 3 — PASS / FAIL CHECKS")
print(DIV)
expected = {
    "Shriram Subsidiary Ltd": (False, False, 60_00_00_000),
    "Piramal Associate Ltd":  (True,  False, 80_00_00_000),
    "Alpha Holdings Ltd":     (False, True,  70_00_00_000),
    "Alpha Ventures Ltd":     (False, True,  60_00_00_000),
    "Mr. Rajan Mehta (MD)":   (False, False,  2_00_00_000),
}
all_pass = True
for _, row in tested.iterrows():
    rp = row["rp_name"]
    if rp not in expected:
        continue
    exp_s, exp_g, exp_t = expected[rp]
    got_s = bool(row[COL_SINGLE_BREACH])
    got_g = bool(row[COL_GROUP_BREACH])
    got_t = float(row[COL_TOTAL_EXPOSURE])
    ok    = (got_s == exp_s and got_g == exp_g and abs(got_t - exp_t) < 1)
    if not ok:
        all_pass = False
    tag = "PASS" if ok else "FAIL"
    ge_note = (f"  grp_exp={fmt_cr(row[COL_GROUP_EXPOSURE])} vs limit {fmt_cr(row[COL_GROUP_LIMIT_RS])}"
               if exp_g else "")
    print(f"  [{tag}]  {rp:<27}  exp={fmt_cr(got_t):>14}  S={str(got_s):<6} G={str(got_g):<6}  => {row[COL_STATUS]}{ge_note}")

# TEST 4 — Director loan register
print()
print(DIV)
print("TEST 4 — DIRECTOR LOAN REGISTER (Section 20A)")
print(DIV)
dr = result["director_register_df"]
print(f"  Transactions flagged: {len(dr)}")
for _, row in dr.iterrows():
    print(f"  Party: {row[COL_MATCHED_NAME]}  |  Rel: {row[COL_RELATIONSHIP]}"
          f"  |  Nature: {row[COL_TXN_NATURE]}  |  Dr: {fmt_cr(row.get('debit_amount', 0))}")
pass4 = len(dr) == 3   # MD + 2 KMP-controlled entities all in DIRECTOR_RELATIONSHIPS
print(f"  [{'PASS' if pass4 else 'FAIL'}]  3 director/KMP-related transactions captured "
      f"(KMP-MD + 2x Entity controlled by KMP)")

# Group breach summary
grp_breach_names = tested[tested[COL_GROUP_BREACH] == True][COL_GROUP_NAME].unique().tolist()
print()
print(DIV)
print("TEST 5 — GROUP BREACH DETAIL")
print(DIV)
for grp in grp_breach_names:
    grp_rows  = tested[tested[COL_GROUP_NAME] == grp]
    grp_total = grp_rows[COL_TOTAL_EXPOSURE].sum()
    members   = ", ".join(grp_rows["rp_name"].tolist())
    print(f"  Group: '{grp}'")
    print(f"    Members         : {members}")
    print(f"    Combined Exp    : {fmt_cr(grp_total)}")
    print(f"    Group Limit     : {fmt_cr(GL)}")
    print(f"    Excess          : {fmt_cr(grp_total - GL)}")
pass5 = "Alpha Group" in grp_breach_names
print(f"  [{'PASS' if pass5 else 'FAIL'}]  Alpha Group correctly flagged as group breach")

print()
print(DIV)
all_tests = all_pass and pass4 and pass5
print("OVERALL:", "ALL PASS" if all_tests else "SOME FAILURES")
print(DIV)

print()
print("KEY FINDINGS:")
for f in result["key_findings"]:
    print(f"  - {f}")
