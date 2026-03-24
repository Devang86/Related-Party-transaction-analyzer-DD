# KKC Related Party Transaction Analyzer
## Project Identity
- **Firm:** KKC & Associates LLP, Chartered Accountants
- **Purpose:** SA 550 Related Party Transaction Analysis — identification,
  classification, threshold testing, and disclosure completeness verification
- **Standards Covered:**
  - SA 550 (Related Parties)
  - Ind AS 24 (Related Party Disclosures)
  - Companies Act 2013 — Section 188, Section 189, Section 184
  - SEBI LODR Regulations 2015 — Regulation 23 (as amended 2022)
  - RBI Master Direction on NBFCs — Related Party norms
- **Data Security:** Fully offline. No external API calls. No cloud storage.
  All data stays on the auditor's local machine.
- **Client Types Supported:** Listed Companies, Unlisted Companies,
  NBFCs, Banks
- **Version:** 1.0.0

---

## Tech Stack
| Library | Purpose |
|---|---|
| Python 3.11+ | Core runtime |
| Streamlit | Browser-based UI (local only) |
| pandas | Data processing and analysis |
| openpyxl | Excel workpaper generation |
| rapidfuzz | Fuzzy name matching for entity detection |
| plotly | Interactive charts |
| numpy | Statistical calculations |
| re | Regex for name pattern matching |

---

## Branding
- **Primary Colour:** KKC Green `#7CB542` (RGB: 124, 181, 66)
- **Secondary Colour:** KKC Grey `#808285` (RGB: 128, 130, 133)
- **Font:** Source Sans Pro (system sans-serif fallback in Streamlit)
- **All output Excel files:** Prefixed with `KKC_RPT_`
- **Header rows in Excel:** KKC Green fill, white bold text
- **Alternating data rows:** Light grey `#F2F2F2`
- **Risk colour coding:**
  - Breach / High Risk: Red `#FF0000`
  - Threshold Warning: Orange `#FFA500`
  - Compliant / Low: KKC Green `#7CB542`
  - Information only: Blue `#4472C4`

---

## Project Folder Structure
```
RPT-Analyzer/
│
├── CLAUDE.md                    ← This file
├── app.py                       ← Main Streamlit application
├── config.py                    ← Constants, thresholds, regulatory limits
├── requirements.txt             ← All Python dependencies
├── run.bat                      ← Windows double-click launcher
├── README.md                    ← Team usage instructions
│
├── modules/
│   ├── __init__.py
│   ├── entity_matcher.py        ← Module 1: RP Master + GL fuzzy matching
│   ├── transaction_classifier.py← Module 2: Classify RPTs by nature
│   ├── sec188_checker.py        ← Module 3: Section 188 threshold testing
│   ├── sebi_lodr_checker.py     ← Module 4: SEBI LODR Regulation 23
│   ├── rbi_checker.py           ← Module 5: RBI NBFC related party norms
│   ├── disclosure_checker.py    ← Module 6: Ind AS 24 completeness check
│   ├── concentration_analyzer.py← Module 7: RP concentration & trend
│   └── arms_length_checker.py   ← Module 8: Arm's length indicators
│
├── utils/
│   ├── __init__.py
│   ├── column_mapper.py         ← Fuzzy column detection and override UI
│   ├── excel_exporter.py        ← Builds the full Excel workpaper
│   └── regulatory_limits.py    ← All statutory thresholds in one place
│
└── tests/
    ├── __init__.py
    └── generate_sample_data.py  ← Creates test GL + RP master + disclosures
```

---

## Input Files — Three Uploads Required

### Input 1 — GL / Ledger Export (Primary Transaction Data)
**Formats accepted:** `.xlsx`, `.xls`, `.csv`

**Standard fields (auto-detected via fuzzy matching):**

| Standard Field | Common Column Names |
|---|---|
| `voucher_date` | Date, Transaction Date, Posting Date, Voucher Date |
| `voucher_no` | Voucher No, Doc No, JE No, Reference No |
| `ledger_name` | Ledger Name, Account Name, Party Name, Counterparty |
| `ledger_code` | Ledger Code, Account Code, GL Code |
| `debit_amount` | Debit, Dr Amount, Debit Amount |
| `credit_amount` | Credit, Cr Amount, Credit Amount |
| `narration` | Narration, Description, Remarks, Particulars |
| `voucher_type` | Voucher Type, Transaction Type, Journal Type |
| `entry_type` | Manual / Auto / System |

**Minimum required:** `voucher_date`, `ledger_name`, and at least one 
of `debit_amount` or `credit_amount`

---

### Input 2 — Related Party Master List
**Formats accepted:** `.xlsx`, `.csv`

This is the auditor-prepared or client-provided list of all related parties.
The tool will use this to match against GL ledger names.

**Required columns:**

| Standard Field | Description |
|---|---|
| `rp_name` | Full legal name of the related party |
| `rp_aliases` | Other names / abbreviations (pipe-separated: "ABC Ltd\|ABC\|A.B.C") |
| `relationship_type` | See relationship type list below |
| `pan` | PAN of the entity (optional but improves matching) |
| `din` | Director Identification Number (for individuals) |
| `entity_type` | Company / Individual / HUF / Partnership / LLP / Trust |
| `client_type` | Listed / Unlisted / NBFC / Bank |

**Relationship Type Standard List (per Ind AS 24):**
```
Subsidiary
Associate
Joint Venture
Joint Operation
Parent Company
Fellow Subsidiary
KMP - Managing Director
KMP - Whole Time Director
KMP - CFO
KMP - Company Secretary
KMP - Other Key Managerial Personnel
Relative of KMP
Entity controlled by KMP
Entity controlled by relative of KMP
Post Employment Benefit Plan (PF Trust / Gratuity Trust)
Other Related Party
```

---

### Input 3 — Financial Statement RPT Disclosures
**Formats accepted:** `.xlsx`, `.csv`

This is the RPT disclosure table as it appears in the financial statements
(Notes to Accounts — Ind AS 24 disclosure). Used for completeness testing.

**Required columns:**

| Standard Field | Description |
|---|---|
| `rp_name` | Related party name as disclosed |
| `relationship` | Relationship as disclosed |
| `transaction_nature` | Nature of transaction (sale, purchase, loan, etc.) |
| `disclosed_amount` | Amount disclosed in financial statements |
| `outstanding_balance` | Closing balance disclosed (receivable/payable) |
| `period` | Financial year / period of disclosure |

---

## Module Specifications

### Module 1 — Entity Matcher (`modules/entity_matcher.py`)
**SA Reference:** SA 550.13 — Identifying related party transactions

**Purpose:** Match GL ledger names against the Related Party Master List
to find transactions with related parties — including those where the
ledger name does not exactly match the RP master (fuzzy match).

**Logic:**

**Step 1 — Exact Match:**
- Direct string match between `ledger_name` in GL and `rp_name` in RP Master
- Mark as `Match Type: Exact`

**Step 2 — Alias Match:**
- Match `ledger_name` against all aliases in `rp_aliases` column
- Mark as `Match Type: Alias`

**Step 3 — Fuzzy Match:**
- Use rapidfuzz token_sort_ratio on all unmatched GL ledger names
- Flag any ledger name with similarity score ≥ 80% to any RP Master entry
- Mark as `Match Type: Fuzzy — Score: XX%`
- Present these to auditor for confirmation (not auto-classified)

**Step 4 — Keyword Pattern Match:**
- Flag GL ledger names containing keywords from config.py
  (e.g., director names, promoter surnames, known group company keywords)
- Mark as `Match Type: Keyword Flag — Requires Review`

**Step 5 — Unmatched Concentration Check:**
- Identify top 20 GL ledger names by total transaction value that did NOT
  match any RP — flag for auditor review (possible unidentified RPs)

**Output:**
- Full GL with new columns: `is_related_party`, `rp_match_type`,
  `matched_rp_name`, `relationship_type`, `match_confidence_score`
- Separate table: Fuzzy matches requiring auditor confirmation
- Separate table: Top 20 unmatched high-value ledgers

---

### Module 2 — Transaction Classifier (`modules/transaction_classifier.py`)
**SA Reference:** SA 550.15 — Understanding RPTs

**Purpose:** Classify each confirmed RPT by its nature and map it to
the relevant regulatory framework.

**Transaction Nature Categories:**
```
Sale of Goods
Purchase of Goods
Sale of Services
Purchase / Availing of Services
Sale of Fixed Assets / Property
Purchase of Fixed Assets / Property
Lease / Rent Paid
Lease / Rent Received
Loans Given
Loans Taken
Advances Given
Advances Received
Guarantees Given
Guarantees Received
Investment Made (Equity)
Dividend Received
Dividend Paid
Remuneration to KMP
Commission / Sitting Fees
Reimbursement of Expenses
Interest Paid on Loans
Interest Received on Loans
Deposits Placed
Security Deposits
Other Financial Transactions
```

**Classification Logic:**
- Use `voucher_type` + `narration` keyword analysis to auto-suggest
  transaction nature
- Allow auditor to override classification via dropdown in UI
- Flag transactions with narration containing only generic terms as
  `Narration Quality: Poor` (requires follow-up)

**Aggregation:**
- Aggregate by: RP Name × Transaction Nature × Period
- Compute: Total debit, total credit, net amount, transaction count,
  largest single transaction, average transaction size

---

### Module 3 — Section 188 Checker (`modules/sec188_checker.py`)
**Legal Reference:** Companies Act 2013 — Section 188 read with
Rule 15 of Companies (Meetings of Board and its Powers) Rules, 2014

**Applicability:** All companies (listed and unlisted)

**Section 188 Threshold Table (defined in config.py):**

| Transaction Nature | Threshold for Board Resolution | Threshold for Ordinary Resolution (Shareholder) |
|---|---|---|
| Sale / Purchase / Supply of Goods | Lower of 10% of turnover OR ₹100 crore | Transactions at non-arm's length requiring shareholder approval |
| Sale / Purchase / Lease of Property | Lower of 10% of net worth OR ₹100 crore | Same |
| Availing / Rendering of Services | Lower of 10% of turnover OR ₹100 crore | Same |
| Loans / Guarantees / Security | As per Section 186 limits | Same |
| Appointment to office/place of profit | Monthly remuneration > ₹2.5 lakh | Same |
| Underwriting commission | > 1% of net worth | Same |

**Client Financial Parameters (entered by auditor in UI):**
- Annual Turnover (₹ crores)
- Net Worth (₹ crores)
- Company Type (Listed / Unlisted / Private)

**Logic:**
- For each RP × Transaction Nature combination, compare aggregated
  annual amount against applicable Section 188 threshold
- **Green:** Below threshold — board approval sufficient
- **Orange:** Approaching threshold (> 75% of limit) — warn auditor
- **Red:** Exceeds threshold — shareholder approval required,
  flag as potential non-compliance if approval not documented

**Additional Section 188 Checks:**
- Flag transactions with private companies in which a director is
  a member or director (Section 188(1)(f))
- Flag transactions where interested director voted (Section 188(1) proviso)

**Output:**
- Section 188 compliance table per RP per transaction type
- Breach list with: RP name, transaction nature, amount, threshold,
  excess amount, approval level required

---

### Module 4 — SEBI LODR Checker (`modules/sebi_lodr_checker.py`)
**Legal Reference:** SEBI (Listing Obligations and Disclosure Requirements)
Regulations 2015 — Regulation 23 (as amended by SEBI circular dated
9 November 2021, effective 1 April 2022)

**Applicability:** Listed companies only
Skip this module entirely if client_type = Unlisted or NBFC (show
"Not Applicable" in summary)

**Key SEBI LODR Reg 23 Definitions and Thresholds:**

**Material RPT Definition (post-2022 amendment):**
A transaction is "material" if the transaction(s) to be entered into
individually or taken together with previous transactions during a
financial year exceeds:
- ₹1,000 crore, OR
- 10% of annual consolidated turnover of the listed entity
**Whichever is LOWER**

**Approval Requirements:**
| Transaction Value | Approval Required |
|---|---|
| Any RPT | Audit Committee approval (prior) |
| Material RPT (as above) | Shareholder approval via ordinary resolution |
| RPT with subsidiary | Audit Committee of subsidiary also required |
| Existing material RPT | Annual renewal — audit committee must review |

**Post-2022 Expanded Scope:**
- All transactions between subsidiary and any third party that are
  for the benefit of the listed entity or its related party are now
  treated as RPTs of the listed entity
- Transactions between two subsidiaries of the same listed entity
  are now within scope

**Logic:**
- Accept consolidated turnover from auditor input
- Compute materiality threshold: min(₹1,000 crore, 10% of turnover)
- For each RP, aggregate all transactions for the year
- Flag if aggregate exceeds materiality threshold
- Flag if any individual transaction > ₹100 crore (enhanced disclosure)
- Generate SEBI Reg 23 compliance checklist as a separate sheet

**Output:**
- Material RPT list with: RP, aggregate amount, threshold, excess,
  whether shareholder approval documented (yes/no checkbox for auditor)
- SEBI Reg 23 checklist (14-point compliance checklist)

---

### Module 5 — RBI NBFC Checker (`modules/rbi_checker.py`)
**Legal Reference:**
- RBI Master Direction — Non-Banking Financial Company — Systemically
  Important Non-Deposit taking Company and Deposit taking Company
  (Reserve Bank) Directions, 2016
- RBI Master Direction on NBFCs — Scale Based Regulation (SBR) 2023
- RBI circular on Large Exposure Framework for NBFCs

**Applicability:** NBFCs only
Skip if client_type = Listed (non-NBFC) or Unlisted (non-NBFC)

**Key RBI Norms for NBFCs:**

**Exposure Limits to Related Parties:**
| NBFC Category | Single RP Exposure Limit | Group RP Exposure Limit |
|---|---|---|
| NBFC-UL (Upper Layer) | 20% of Tier I capital | 25% of Tier I capital |
| NBFC-ML (Middle Layer) | 25% of owned funds | 40% of owned funds |
| NBFC-BL (Base Layer) | No specific cap but arm's length required | Same |

**Additional RBI Checks:**
- Loans to directors / relatives of directors — flag all (Section 20A
  of RBI Act read with RBI directions)
- Investments in securities of related parties — flag and quantify
- Guarantees extended to related parties — flag
- Deposits accepted from related parties — flag
- Interest rates on RP loans vs. market rate (arm's length check)

**Client Parameters (auditor inputs in UI):**
- NBFC Category: UL / ML / BL
- Tier I Capital (₹ crores)
- Owned Funds (₹ crores)

**Logic:**
- Compute total outstanding balance (loans + investments + guarantees)
  per related party as % of Tier I capital / owned funds
- Flag if individual RP exposure exceeds limit
- Flag if aggregate group exposure exceeds limit

**Output:**
- RBI exposure table: RP name, exposure type, outstanding amount,
  % of capital, limit, breach status
- Director loan register (Section 20A compliance)

---

### Module 6 — Disclosure Completeness Checker
**(`modules/disclosure_checker.py`)**
**SA Reference:** SA 550.25 — Evaluating RPT disclosures
**Accounting Standard:** Ind AS 24 — Related Party Disclosures

**Purpose:** Cross-check RPTs identified from GL (Input 1) against
RPT disclosures in the financial statements (Input 3) to find:
- Transactions in GL but NOT disclosed in financials (omission risk)
- Transactions disclosed in financials but NOT in GL (fictitious/error)
- Amount mismatches between GL and disclosed amounts

**Logic:**

**Step 1 — GL vs Disclosure Matching:**
- For each RP × Transaction Nature combination found in GL,
  check if it appears in the disclosure file
- Match on: RP name (fuzzy), transaction nature (keyword), period

**Step 2 — Omission Detection:**
- GL transactions with RPs that have NO corresponding disclosure entry
- Flag as: `Disclosure Gap — Possible Omission`
- Compute: undisclosed amount, % of total RPT volume

**Step 3 — Amount Reconciliation:**
- Where GL and disclosure both have the same RP + nature:
  compare aggregated GL amount vs disclosed amount
- Flag variances > ₹1 lakh or > 5% of disclosed amount
  (whichever is lower) as `Amount Mismatch`

**Step 4 — Ind AS 24 Completeness Checklist:**
Check that disclosures include all of the following (per Ind AS 24.18):
```
☐ Name of related party and nature of relationship
☐ Nature of transactions
☐ Amount of transactions during the period
☐ Outstanding balances at period end
☐ Provisions for doubtful debts on outstanding balances
☐ Expense recognised for bad/doubtful debts from RPs
☐ KMP compensation (short-term, post-employment, other long-term,
   termination, share-based) — disclosed in total and by category
☐ Parent company name disclosed even if no transactions
☐ Ultimate controlling entity disclosed
☐ Government-related entity exemptions claimed — justified?
```

**Step 5 — Outstanding Balance Check:**
- Sum all RP ledger closing balances from GL
- Compare against outstanding balances in disclosure file
- Flag mismatches

**Output:**
- Omission list (in GL, not disclosed)
- Amount mismatch list
- Ind AS 24 checklist (ticked/flagged per item)
- Outstanding balance reconciliation

---

### Module 7 — Concentration Analyzer
**(`modules/concentration_analyzer.py`)**
**SA Reference:** SA 550.16 — Evaluating identified RPTs

**Purpose:** Understand the scale, concentration, and trend of
related party activity — audit risk assessment perspective.

**Analyses:**

**1. RPT as % of Key Financial Metrics**
(auditor enters these values manually in UI)
- Total RPT volume / Annual Turnover
- Total RP loans given / Total loan book (for NBFCs)
- Total RP purchases / Total purchases
- Total RP sales / Total sales
- Total KMP remuneration / Total employee cost

**2. Concentration by RP**
- Top 5 RPs by transaction volume (₹)
- Top 5 RPs by transaction count
- Herfindahl-Hirschman Index (HHI) of RPT concentration

**3. Concentration by Transaction Type**
- Breakdown: what % of RPTs are loans vs. goods vs. services vs. assets

**4. Trend Analysis** (if multi-period data uploaded)
- Month-wise RPT volume bar chart
- Flag months with RPT volume > mean + 2 standard deviations

**5. Period-End Concentration**
- RPTs in last 5 days of financial year (cut-off risk)
- RPTs in last month of financial year

**Output:**
- Concentration summary table
- Plotly charts: RP-wise breakdown, month-wise trend
- Risk flags based on concentration thresholds from config.py

---

### Module 8 — Arm's Length Checker
**(`modules/arms_length_checker.py`)**
**SA Reference:** SA 550.17 — Arm's length assertion
**Legal Reference:** Section 188(1) proviso — transactions must be
at arm's length and in ordinary course of business

**Purpose:** Flag transactions that show indicators of non-arm's
length pricing.

**Indicators Checked:**

**1. Round Number Amounts**
- Loan amounts divisible by ₹1 crore (possible negotiated/artificial pricing)
- Interest amounts that are suspiciously round

**2. Interest Rate Reasonableness**
- For RP loans given: compute effective interest rate
  (interest income / average loan balance)
- For RP loans taken: compute effective interest rate
  (interest expense / average loan balance)
- Compare against RBI repo rate ± 300 bps as reasonable range
- Flag if effective rate < repo rate - 300 bps (below-market lending to RP)
- Flag if effective rate > repo rate + 500 bps (above-market borrowing from RP)
- Repo rate: entered by auditor in UI (current: 6.5% as default)

**3. Unusual Transaction Timing**
- Loans given to RPs just before year-end, repaid just after (window dressing)
  — flag loans originated in last 30 days of FY with tenor < 60 days

**4. Repeated Round-Trip Transactions**
- Detect: money paid to RP and returned within 90 days in near-equal amount
  (possible accommodation entries)

**5. Below-Cost Sales / Above-Cost Purchases**
(only if cost/price data available in GL narration)
- Flag narrations containing "at cost", "cost price", "no profit" in RP sales

**Output:**
- Arm's length risk flag list with indicator type and transaction details
- Interest rate comparison table

---

## Excel Workpaper Output Specification

### File Naming Convention
```
KKC_RPT_[ClientName]_[Period]_[DDMMYYYY].xlsx
```
Example: `KKC_RPT_ShriramFinance_Mar2025_15042025.xlsx`

### Workbook Structure (15 sheets)

| # | Sheet Name | Contents |
|---|---|---|
| 1 | Summary Dashboard | Risk table, overall rating, client details |
| 2 | RP Master Used | Related party master as uploaded |
| 3 | All RPTs Identified | Complete list of GL transactions with RPs |
| 4 | Fuzzy Matches | Ledger names requiring auditor confirmation |
| 5 | Unmatched High Value | Top 20 unmatched ledgers for review |
| 6 | RPT by Category | Aggregated by RP × Transaction Nature |
| 7 | Sec 188 Analysis | Section 188 threshold testing results |
| 8 | SEBI LODR Analysis | Reg 23 materiality testing + checklist |
| 9 | RBI NBFC Analysis | Exposure limits testing (NBFCs only) |
| 10 | Disclosure Gaps | Omissions and amount mismatches |
| 11 | Ind AS 24 Checklist | Completeness checklist (ticked/flagged) |
| 12 | Concentration Analysis | RPT concentration metrics and charts |
| 13 | Arms Length Flags | Non-arm's length indicators |
| 14 | Full GL with Flags | Original GL + all flag columns appended |
| 15 | Parameters | Run date, client, inputs, auditor name, thresholds |

### Summary Dashboard Layout (Sheet 1)
```
Row 1:  KKC & Associates LLP — Related Party Transaction Analysis
Row 2:  Client: [Name]  Period: [FY]  Client Type: [Listed/NBFC/etc.]
Row 3:  Prepared By: [Name]  Run Date: [DD Month YYYY]
Row 4:  Annual Turnover: ₹[X] Cr  Net Worth: ₹[X] Cr
Row 5:  [blank]
Row 6:  OVERALL RPT RISK RATING: [HIGH / MEDIUM / LOW]
Row 7:  [blank]
Row 8:  Total RPTs Identified: [N transactions / ₹X crores]
Row 9:  Total RPs Identified: [N parties]
Row 10: [blank]
Row 11: [Table] Module | Finding | Risk | Action Required
Row 12+: One row per module
```

---

## config.py Specification
```python
# ─── Branding ───
KKC_GREEN = "#7CB542"
KKC_GREY = "#808285"
KKC_LIGHT_GREY = "#F2F2F2"
RISK_RED = "#FF0000"
RISK_ORANGE = "#FFA500"
OUTPUT_PREFIX = "KKC_RPT_"
DATE_FORMAT = "%d%m%Y"
DISPLAY_DATE_FORMAT = "%d %B %Y"

# ─── Section 188 Thresholds ───
SEC188_GOODS_SERVICES_PCT = 0.10        # 10% of turnover
SEC188_GOODS_SERVICES_ABS = 100_00_00_000  # ₹100 crore
SEC188_PROPERTY_PCT = 0.10             # 10% of net worth
SEC188_PROPERTY_ABS = 100_00_00_000   # ₹100 crore
SEC188_OFFICE_PROFIT_MONTHLY = 2_50_000  # ₹2.5 lakh/month
SEC188_UNDERWRITING_PCT = 0.01         # 1% of net worth

# ─── SEBI LODR Reg 23 ───
SEBI_MATERIAL_RPT_ABS = 1000_00_00_000  # ₹1,000 crore
SEBI_MATERIAL_RPT_PCT = 0.10            # 10% of consolidated turnover
# Materiality = min(above two) — computed at runtime

# ─── RBI NBFC Exposure Limits ───
RBI_UL_SINGLE_RP_PCT = 0.20    # 20% of Tier I capital
RBI_UL_GROUP_RP_PCT = 0.25     # 25% of Tier I capital
RBI_ML_SINGLE_RP_PCT = 0.25    # 25% of owned funds
RBI_ML_GROUP_RP_PCT = 0.40     # 40% of owned funds

# ─── Arm's Length — Interest Rate ───
RBI_REPO_RATE_DEFAULT = 6.50   # Update each engagement
ARMS_LENGTH_LOWER_BAND = -3.00 # repo - 300 bps
ARMS_LENGTH_UPPER_BAND = +5.00 # repo + 500 bps

# ─── Round-Trip Detection ───
ROUND_TRIP_DAYS = 90           # Flag if repaid within 90 days
ROUND_TRIP_TOLERANCE = 0.05    # 5% amount tolerance for near-match

# ─── Year-End Window Dressing ───
YEAR_END_LOAN_WINDOW_DAYS = 30  # Last 30 days of FY
YEAR_END_REPAY_TENOR_DAYS = 60  # Repaid within 60 days

# ─── Fuzzy Matching ───
FUZZY_MATCH_THRESHOLD = 80     # Similarity score 0-100

# ─── Concentration Risk ───
RPT_TURNOVER_HIGH = 0.20       # RPT > 20% of turnover = High
RPT_TURNOVER_MEDIUM = 0.10     # RPT 10-20% = Medium

# ─── Amount Mismatch Tolerance ───
DISCLOSURE_MISMATCH_ABS = 1_00_000   # ₹1 lakh
DISCLOSURE_MISMATCH_PCT = 0.05       # 5% of disclosed amount

# ─── Period-End RPT ───
PERIOD_END_DAYS = 30           # Last 30 days of FY flagged

# ─── Transaction Nature Keywords ───
TRANSACTION_NATURE_KEYWORDS = {
    "Sale of Goods": ["sales", "sold", "supply of goods"],
    "Purchase of Goods": ["purchase", "bought", "procurement"],
    "Loan Given": ["loan given", "loan disbursed", "loan to"],
    "Loan Taken": ["loan taken", "loan from", "borrowed from"],
    "Rent Paid": ["rent", "lease payment", "tenancy"],
    "Remuneration": ["salary", "remuneration", "managerial",
                     "commission", "sitting fee"],
    "Interest Paid": ["interest paid", "interest on loan"],
    "Interest Received": ["interest received", "interest income"],
    "Guarantee": ["guarantee", "counter guarantee"],
    "Investment": ["investment", "equity", "shares subscribed"],
    "Dividend": ["dividend"],
    "Advance": ["advance", "mobilisation advance"],
    "Reimbursement": ["reimbursement", "reimburse"],
}

# ─── Keyword Flags (auditor review) ───
UNUSUAL_NARRATION_KEYWORDS = [
    "adjustment", "correction", "write-off", "waiver",
    "accommodation", "one-time", "settlement", "compromise",
    "gratuitous", "gift", "donation to director",
]

# ─── Relationship Types (Ind AS 24) ───
RELATIONSHIP_TYPES = [
    "Subsidiary", "Associate", "Joint Venture", "Joint Operation",
    "Parent Company", "Fellow Subsidiary",
    "KMP - Managing Director", "KMP - Whole Time Director",
    "KMP - CFO", "KMP - Company Secretary",
    "KMP - Other Key Managerial Personnel",
    "Relative of KMP", "Entity controlled by KMP",
    "Entity controlled by relative of KMP",
    "Post Employment Benefit Plan", "Other Related Party",
]
```

---

## app.py Specification

### Page Config
```python
st.set_page_config(
    page_title="KKC RPT Analyzer",
    page_icon="🔗",
    layout="wide",
    initial_sidebar_state="expanded"
)
```

### Sidebar Contents
- KKC firm name header
- Client Name (text input)
- Financial Year (text input e.g. "FY 2024-25")
- Period End Date (date picker)
- Prepared By (text input)
- Separator — **Client Type**
- Client Type (dropdown): Listed Company / Unlisted Company /
  NBFC-UL / NBFC-ML / NBFC-BL / Bank
- Separator — **Financial Parameters**
- Annual Consolidated Turnover (₹ crores)
- Net Worth (₹ crores)
- Tier I Capital (₹ crores) — shown only if NBFC selected
- Owned Funds (₹ crores) — shown only if NBFC selected
- Current Repo Rate (%) — default 6.50
- Separator
- Tool version

### Main Area — 5 Tabs

**Tab 1: 📁 Upload Files**
- Upload GL / Ledger Export
- Upload Related Party Master
- Upload FS Disclosures
- Show record counts after each upload
- Column mapping UI for GL file

**Tab 2: ⚙️ Configure & Run**
- Show which modules apply based on client type selected
- Checkboxes to enable/disable individual modules
- "Run Full Analysis" button with progress bar
- Module-by-module status as each completes

**Tab 3: 📊 Results Dashboard**
- Summary table: Module × Finding × Risk
- Overall RPT Risk Rating (large, colour-coded)
- KPIs: Total RPs, Total RPT value, RPTs as % of turnover
- Expander per module with detailed results and charts

**Tab 4: ✅ Disclosure Checker**
- Side-by-side: GL-identified RPTs vs Disclosed RPTs
- Omission list highlighted in red
- Amount mismatches highlighted in orange
- Ind AS 24 checklist (interactive — auditor can tick items)

**Tab 5: 📥 Export**
- Show run parameters summary
- "Download Excel Workpaper" button
- File name preview before download

---

## Standard Module Return Format
Every module must return this standardised dict:
```python
{
    "module_name": str,
    "applicable": bool,           # False if not applicable for client type
    "flagged_df": pd.DataFrame,   # Flagged transactions only
    "summary_df": pd.DataFrame,   # Aggregated summary table
    "flag_count": int,
    "population_count": int,
    "flag_pct": float,
    "risk_rating": str,           # "High", "Medium", "Low", "N/A"
    "key_findings": list,         # List of strings — plain English findings
    "chart": plotly figure or None,
    "checklist": dict or None     # For checklist-based modules
}
```

---

## Testing Requirements
`tests/generate_sample_data.py` must generate three files:

**File 1: sample_gl.xlsx — 3,000 rows**
Planted anomalies:
| Anomaly | Count |
|---|---|
| Exact RP name matches | 400 transactions, 8 RPs |
| Fuzzy matches (slightly different names) | 50 transactions |
| Section 188 breach (goods > ₹100 crore aggregate) | 1 RP |
| SEBI material RPT (> 10% turnover) | 1 RP |
| RP loan with below-market interest rate | 2 loans |
| Round-trip loan (given and repaid within 90 days) | 1 pair |
| Year-end loans (last 30 days, short tenor) | 5 entries |
| Period-end RPTs (last 30 days of FY) | 30 entries |
| Transactions not in disclosure file (omissions) | 3 RPs |
| Unusual narrations (adjustment, waiver) | 10 entries |
| Self-approvals on RP transactions | 5 entries |

**File 2: sample_rp_master.xlsx — 15 related parties**
Mix of: 3 subsidiaries, 2 associates, 4 KMPs, 3 relatives,
2 KMP-controlled entities, 1 group company

**File 3: sample_disclosures.xlsx**
Disclosure table with intentional omissions of 3 RPs
and 2 amount mismatches vs GL

Generator must print ground truth summary so test results
can be validated.

---

## run.bat Specification
```batch
@echo off
echo ─────────────────────────────────────────────────
echo  KKC Related Party Transaction Analyzer
echo  KKC and Associates LLP
echo ─────────────────────────────────────────────────
echo.
echo Starting tool... please wait.
echo.
streamlit run app.py
pause
```

---

## Code Quality Standards
- Every function: docstring with purpose, inputs, outputs
- No hardcoded client data anywhere in code
- All thresholds referenced from config.py only
- Modules must handle gracefully if optional input files
  (RP Master, Disclosures) are not uploaded — degrade gracefully
  with clear "File not uploaded — module skipped" message
- All monetary amounts in Indian format: ₹ #,##,##0.00 (lakhs/crores)
- All dates displayed as DD-MMM-YYYY
- requirements.txt kept in sync with all imports

---

## What This Tool Does NOT Do
- Does NOT auto-confirm fuzzy matches — auditor must review and confirm
- Does NOT determine whether a transaction is at arm's length — it flags
  indicators only; judgment remains with the auditor
- Does NOT replace Form AOC-2 preparation (Section 134(3)(h))
- Does NOT connect to MCA portal or SEBI EDGAR to verify disclosures
- Does NOT store client data between sessions
- Does NOT send data to any external service

---

## ICAI / NFRA Compliance Notes
- Tool output constitutes evidence of SA 550 procedures performed
- Fuzzy match confirmation by auditor creates documented audit trail
- Section 188 breach flags should be followed up with board minutes
  and shareholder resolution verification
- SEBI Reg 23 checklist output can be filed in the audit workpaper directly
- Parameters sheet documents the thresholds and inputs used —
  maintains repeatability for NFRA inspection

---

## Build Sequence for Claude Code
Build in this exact order:
1. Scaffold + config.py + requirements.txt
2. utils/column_mapper.py
3. modules/entity_matcher.py (most critical — everything depends on this)
4. modules/transaction_classifier.py
5. modules/sec188_checker.py
6. modules/sebi_lodr_checker.py
7. modules/rbi_checker.py
8. modules/disclosure_checker.py
9. modules/concentration_analyzer.py
10. modules/arms_length_checker.py
11. utils/excel_exporter.py
12. app.py (wire everything together)
13. tests/generate_sample_data.py
14. README.md + run.bat

---
*This file governs all Claude Code build decisions for this project.
When in doubt, refer back to this file before writing any code.*
```

---

## Now Do This

**1. Create the folder:**
```
C:\KKC\RPT-Analyzer
```

**2. Save the above as `CLAUDE.md`** inside that folder
(same process as before — Notepad → Save As → All Files → CLAUDE.md)

**3. Open Command Prompt and type:**
```
cd C:\KKC\RPT-Analyzer
claude
```

**4. First prompt to Claude Code:**
```
Read CLAUDE.md fully. Summarise the 8 modules, 
3 input files, 15 output sheets, and the regulatory 
frameworks covered. Confirm understanding before 
we begin building.