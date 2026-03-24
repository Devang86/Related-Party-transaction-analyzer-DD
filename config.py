# config.py — KKC RPT Analyzer: All constants, thresholds, and lookup tables
# All monetary thresholds are in Indian Rupees (absolute values)
# All percentages are expressed as decimals (e.g. 0.10 = 10%)

# ─── Branding ───────────────────────────────────────────────────────────────
KKC_GREEN        = "#7CB542"
KKC_GREY         = "#808285"
KKC_LIGHT_GREY   = "#F2F2F2"
RISK_RED         = "#FF0000"
RISK_ORANGE      = "#FFA500"
RISK_BLUE        = "#4472C4"
OUTPUT_PREFIX    = "KKC_RPT_"
DATE_FORMAT      = "%d%m%Y"
DISPLAY_DATE_FORMAT = "%d %B %Y"

# ─── Section 188 Thresholds ─────────────────────────────────────────────────
SEC188_GOODS_SERVICES_PCT   = 0.10              # 10% of turnover
SEC188_GOODS_SERVICES_ABS   = 100_00_00_000     # ₹100 crore
SEC188_PROPERTY_PCT         = 0.10              # 10% of net worth
SEC188_PROPERTY_ABS         = 100_00_00_000     # ₹100 crore
SEC188_OFFICE_PROFIT_MONTHLY = 2_50_000         # ₹2.5 lakh per month
SEC188_UNDERWRITING_PCT     = 0.01              # 1% of net worth
SEC188_WARNING_PCT          = 0.75              # Orange warning at 75% of limit

# ─── SEBI LODR Regulation 23 ────────────────────────────────────────────────
SEBI_MATERIAL_RPT_ABS = 1000_00_00_000          # ₹1,000 crore (absolute)
SEBI_MATERIAL_RPT_PCT = 0.10                    # 10% of consolidated turnover
# Materiality threshold = min(SEBI_MATERIAL_RPT_ABS, 10% of turnover) — computed at runtime
SEBI_ENHANCED_DISCLOSURE_ABS = 100_00_00_000    # ₹100 crore — enhanced disclosure

# ─── RBI NBFC Exposure Limits ───────────────────────────────────────────────
RBI_UL_SINGLE_RP_PCT = 0.20     # 20% of Tier I capital — NBFC Upper Layer
RBI_UL_GROUP_RP_PCT  = 0.25     # 25% of Tier I capital — NBFC Upper Layer
RBI_ML_SINGLE_RP_PCT = 0.25     # 25% of owned funds — NBFC Middle Layer
RBI_ML_GROUP_RP_PCT  = 0.40     # 40% of owned funds — NBFC Middle Layer
# NBFC Base Layer: no specific cap but arm's length required

# ─── Arm's Length — Interest Rate Bands ─────────────────────────────────────
RBI_REPO_RATE_DEFAULT  = 6.50   # % — update each engagement (current as of config)
ARMS_LENGTH_LOWER_BAND = -3.00  # repo rate - 300 bps (below = below-market lending to RP)
ARMS_LENGTH_UPPER_BAND = +5.00  # repo rate + 500 bps (above = above-market borrowing from RP)

# ─── Round-Trip Transaction Detection ───────────────────────────────────────
ROUND_TRIP_DAYS      = 90       # Flag if loan repaid within 90 days
ROUND_TRIP_TOLERANCE = 0.05     # 5% amount tolerance for near-equal round-trip match

# ─── Year-End Window Dressing Detection ─────────────────────────────────────
YEAR_END_LOAN_WINDOW_DAYS  = 30  # Loans originated in last 30 days of FY
YEAR_END_REPAY_TENOR_DAYS  = 60  # Repaid within 60 days — window dressing flag

# ─── Fuzzy Matching ─────────────────────────────────────────────────────────
FUZZY_MATCH_THRESHOLD = 80      # Minimum similarity score (0–100) for fuzzy flag

# ─── Concentration Risk Thresholds ──────────────────────────────────────────
RPT_TURNOVER_HIGH   = 0.20      # RPT > 20% of turnover → High risk
RPT_TURNOVER_MEDIUM = 0.10      # RPT 10–20% of turnover → Medium risk
PERIOD_END_DAYS     = 30        # Last 30 days of FY — period-end concentration flag
TOP_UNMATCHED_LEDGERS = 20      # Top N unmatched ledgers shown for auditor review

# ─── Disclosure Mismatch Tolerance ──────────────────────────────────────────
DISCLOSURE_MISMATCH_ABS = 1_00_000   # ₹1 lakh absolute mismatch threshold
DISCLOSURE_MISMATCH_PCT = 0.05        # 5% of disclosed amount — whichever is lower

# ─── Transaction Nature Keywords (for auto-classification) ──────────────────
TRANSACTION_NATURE_KEYWORDS = {
    "Sale of Goods":                  ["sales", "sold", "supply of goods", "goods sold"],
    "Purchase of Goods":              ["purchase", "bought", "procurement", "goods purchased"],
    "Sale of Services":               ["service rendered", "services provided", "service income"],
    "Purchase / Availing of Services":["service availed", "services received", "professional fees"],
    "Sale of Fixed Assets / Property":["sale of asset", "disposal of asset", "property sold"],
    "Purchase of Fixed Assets / Property": ["purchase of asset", "capex", "property purchased"],
    "Lease / Rent Paid":              ["rent", "lease payment", "tenancy", "rental paid"],
    "Lease / Rent Received":          ["rent received", "lease income", "rental income"],
    "Loans Given":                    ["loan given", "loan disbursed", "loan to", "advance to party",
                                       "loan repaid", "repayment of loan given", "loan repayment received"],
    "Loans Taken":                    ["loan taken", "loan from", "borrowed from", "loan received",
                                       "repayment of loan taken", "repaid to lender", "loan repaid to"],
    "Advances Given":                 ["advance given", "advance paid", "mobilisation advance"],
    "Advances Received":              ["advance received", "advance from"],
    "Guarantees Given":               ["guarantee given", "guarantee issued", "counter guarantee"],
    "Guarantees Received":            ["guarantee received", "guarantee from"],
    "Investment Made (Equity)":       ["investment", "equity", "shares subscribed", "share capital"],
    "Dividend Received":              ["dividend received", "dividend income"],
    "Dividend Paid":                  ["dividend paid", "dividend declared"],
    "Remuneration to KMP":            ["salary", "remuneration", "managerial remuneration",
                                       "commission", "sitting fee", "director remuneration"],
    "Interest Paid on Loans":         ["interest paid", "interest on loan", "interest expense"],
    "Interest Received on Loans":     ["interest received", "interest income", "interest on advance",
                                       "interest received on loan", "interest on loan given"],
    "Deposits Placed":                ["deposit placed", "fixed deposit", "fd placed"],
    "Security Deposits":              ["security deposit", "earnest money deposit"],
    "Reimbursement of Expenses":      ["reimbursement", "reimburse", "expense reimbursed"],
    "Other Financial Transactions":   [],  # Catch-all
}

# ─── Unusual Narration Keywords (require auditor review) ────────────────────
UNUSUAL_NARRATION_KEYWORDS = [
    "adjustment",
    "correction",
    "write-off",
    "waiver",
    "accommodation",
    "one-time",
    "settlement",
    "compromise",
    "gratuitous",
    "gift",
    "donation to director",
]

# ─── Relationship Types (per Ind AS 24) ─────────────────────────────────────
RELATIONSHIP_TYPES = [
    "Subsidiary",
    "Associate",
    "Joint Venture",
    "Joint Operation",
    "Parent Company",
    "Fellow Subsidiary",
    "KMP - Managing Director",
    "KMP - Whole Time Director",
    "KMP - CFO",
    "KMP - Company Secretary",
    "KMP - Other Key Managerial Personnel",
    "Relative of KMP",
    "Entity controlled by KMP",
    "Entity controlled by relative of KMP",
    "Post Employment Benefit Plan",
    "Other Related Party",
]

# ─── Client Types ────────────────────────────────────────────────────────────
CLIENT_TYPES = [
    "Listed Company",
    "Unlisted Company",
    "NBFC-UL",
    "NBFC-ML",
    "NBFC-BL",
    "Bank",
]

# ─── Ind AS 24 Completeness Checklist Items ──────────────────────────────────
INDAS24_CHECKLIST = [
    "Name of related party and nature of relationship disclosed",
    "Nature of transactions disclosed",
    "Amount of transactions during the period disclosed",
    "Outstanding balances at period end disclosed",
    "Provisions for doubtful debts on outstanding balances disclosed",
    "Expense recognised for bad/doubtful debts from RPs disclosed",
    "KMP compensation — short-term employee benefits disclosed",
    "KMP compensation — post-employment benefits disclosed",
    "KMP compensation — other long-term benefits disclosed",
    "KMP compensation — termination benefits disclosed",
    "KMP compensation — share-based payments disclosed",
    "Parent company name disclosed (even if no transactions)",
    "Ultimate controlling entity disclosed",
    "Government-related entity exemptions claimed and justified",
]

# ─── SEBI Reg 23 Compliance Checklist ────────────────────────────────────────
SEBI_REG23_CHECKLIST = [
    "RPT policy adopted and published on website",
    "All RPTs placed before Audit Committee for prior approval",
    "Omnibus approval obtained for repetitive transactions (if applicable)",
    "Material RPTs placed before shareholders for approval",
    "RPTs with subsidiaries — subsidiary Audit Committee approval obtained",
    "No related party voted on RPT shareholder resolution",
    "Half-yearly disclosure of RPTs filed with stock exchanges",
    "Annual RPT disclosure in Annual Report as per Schedule V",
    "Transactions between subsidiaries benefiting listed entity — captured as RPTs",
    "Related party definition aligned with post-2022 amendment",
    "Audit Committee reviewed existing material RPTs for annual renewal",
    "Individual transactions > ₹100 crore — enhanced disclosure made",
    "RPT policy reviewed and updated in current year",
    "Compliance officer certification obtained for RPT approvals",
]

# ─── Excel Column Widths (for formatting) ────────────────────────────────────
EXCEL_COL_WIDTHS = {
    "default":        18,
    "rp_name":        35,
    "narration":      45,
    "amount":         18,
    "date":           14,
    "status":         20,
    "flag":           25,
}
