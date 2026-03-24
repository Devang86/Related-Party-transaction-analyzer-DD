# KKC Related Party Transaction Analyzer
### KKC & Associates LLP — Chartered Accountants

---

## What This Tool Does

The KKC RPT Analyzer is a fully offline audit tool that automates the SA 550 related party transaction review process. It reads a client's General Ledger export, matches every ledger entry against an auditor-prepared Related Party Master using exact, alias, and fuzzy matching, and then runs eight analytical modules covering entity identification, transaction classification, regulatory threshold testing, and disclosure completeness verification. All processing happens locally on the auditor's machine — no data is sent to any external service or cloud storage.

The tool produces a structured Excel workpaper (`KKC_RPT_[Client]_[Period]_[Date].xlsx`) across 15 sheets that constitutes documented evidence of SA 550 procedures performed. It tests compliance with Companies Act 2013 Section 188, SEBI LODR Regulation 23 (as amended April 2022), RBI NBFC Scale-Based Regulation norms, and Ind AS 24 disclosure completeness — giving the engagement team a single, repeatable output suitable for NFRA inspection and peer review.

---

## Regulatory Frameworks Covered

| Standard | Coverage |
|---|---|
| SA 550 | Related party identification, transaction evaluation, disclosure assessment |
| Ind AS 24 | Disclosure completeness — 10-point checklist |
| Companies Act 2013 — Sec 188 | Threshold testing: board vs. shareholder approval |
| Companies Act 2013 — Sec 189 | Register of contracts with related parties |
| SEBI LODR Reg 23 (2022 amendment) | Materiality testing for listed entities |
| RBI NBFC SBR 2023 | Exposure limits for NBFC-UL / ML / BL |

---

## The Three Input Files

### Input 1 — GL / Ledger Export (Required)
The client's General Ledger or sub-ledger export for the financial year.

**Accepted formats:** `.xlsx`, `.xls`, `.csv`

**Minimum columns required:**

| Column | Common Names Accepted |
|---|---|
| Transaction Date | Date, Voucher Date, Posting Date, Transaction Date |
| Ledger / Party Name | Ledger Name, Account Name, Party Name, Counterparty |
| Debit Amount | Debit, Dr Amount, Debit Amount |
| Credit Amount | Credit, Cr Amount, Credit Amount |

**Optional but recommended:** Voucher No, Narration, Voucher Type, Ledger Code

The tool auto-detects column names using fuzzy matching. A column mapping UI is shown after upload so the auditor can confirm or override any mapping.

---

### Input 2 — Related Party Master (Required)
The auditor-prepared or client-provided list of all related parties for the engagement year.

**Accepted formats:** `.xlsx`, `.csv`

**Use the template:** `INPUT_TEMPLATES/rp_master_template.xlsx`

**Required columns:**

| Column | Description |
|---|---|
| `rp_name` | Full legal name of the related party |
| `rp_aliases` | Other known names / abbreviations, pipe-separated: `ABC Ltd\|ABC\|A.B.C` |
| `relationship_type` | From the standard list below |
| `entity_type` | Company / Individual / HUF / Partnership / LLP / Trust |
| `client_type` | Listed / Unlisted / NBFC / Bank |

**Optional:** `pan`, `din`, `rp_group`

**Standard relationship types (Ind AS 24):**
Subsidiary, Associate, Joint Venture, Joint Operation, Parent Company, Fellow Subsidiary, KMP - Managing Director, KMP - Whole Time Director, KMP - CFO, KMP - Company Secretary, KMP - Other Key Managerial Personnel, Relative of KMP, Entity controlled by KMP, Entity controlled by relative of KMP, Post Employment Benefit Plan, Other Related Party

---

### Input 3 — FS RPT Disclosures (Optional but recommended)
The RPT disclosure table from the financial statements (Notes to Accounts — Ind AS 24 note). Used by Module 6 to test disclosure completeness.

**Accepted formats:** `.xlsx`, `.csv`

**Use the template:** `INPUT_TEMPLATES/disclosures_template.xlsx`

**Required columns:**

| Column | Description |
|---|---|
| `rp_name` | Related party name as disclosed in the financial statements |
| `relationship` | Relationship as disclosed |
| `transaction_nature` | Nature of transaction (sale of goods, loan given, etc.) |
| `disclosed_amount` | Amount disclosed (in rupees) |
| `outstanding_balance` | Closing balance disclosed (in rupees) |
| `period` | Financial year, e.g. `FY 2024-25` |

If this file is not uploaded, Module 6 (Disclosure Checker) is skipped and all GL-identified RPTs are flagged as potential omissions.

---

## Installation

### Prerequisites
- Python 3.11 or higher
- pip (comes with Python)

### One-time setup

**Step 1 — Install Python dependencies**
```
pip install -r requirements.txt
```

**Step 2 — Verify installation**
```
python -c "import streamlit, pandas, openpyxl, rapidfuzz, plotly; print('All dependencies OK')"
```

---

## How to Run

### Option A — Double-click launcher (recommended)
Double-click `run.bat` in Windows Explorer. A browser tab will open automatically at `http://localhost:8501`.

### Option B — Command line
```
streamlit run app.py
```

---

## Step-by-Step Usage

1. **Fill in the Sidebar** — Enter Client Name, Financial Year, Period End Date, Prepared By, and Client Type (Listed / Unlisted / NBFC-UL / NBFC-ML / NBFC-BL / Bank). Enter Annual Turnover and Net Worth. For NBFCs, also enter Tier I Capital and Owned Funds.

2. **Tab 1 — Upload Files** — Upload the GL export, RP Master, and FS Disclosures. Record counts are shown after each upload. The tool displays a column mapping table for the GL — review and confirm.

3. **Tab 2 — Configure & Run** — Modules are pre-selected based on client type (e.g., SEBI module is only active for Listed; RBI module only for NBFCs). Click **Run Full Analysis**.

4. **Tab 3 — Results Dashboard** — View the overall RPT risk rating, KPI cards (total RPT value, % of turnover, RP count), and per-module findings with detail tables and charts. Fuzzy matches requiring auditor confirmation are shown here.

5. **Tab 4 — Disclosure Checker** — Side-by-side comparison of GL-identified RPTs vs. FS disclosures. Omissions are highlighted in red, amount mismatches in orange. The interactive Ind AS 24 checklist and SEBI Reg 23 checklist are also here.

6. **Tab 5 — Export** — Review run parameters and click **Download Excel Workpaper** to save the full 15-sheet workpaper.

---

## The 8 Modules

### Module 1 — Entity Matcher
**SA 550.13** — Matches every GL ledger name against the RP Master using four passes: (1) exact match, (2) alias match, (3) fuzzy match using rapidfuzz token_sort_ratio with an 80% similarity threshold, and (4) keyword pattern match. Unmatched high-value ledgers (top 20 by amount) are surfaced for auditor review as potentially unidentified related parties. Fuzzy matches are never auto-confirmed — the auditor must review each one.

### Module 2 — Transaction Classifier
**SA 550.15** — Classifies each confirmed RPT into one of 25 standard transaction natures (Sale of Goods, Loans Given, Remuneration to KMP, etc.) using narration keyword analysis and voucher type. Aggregates by RP × Nature × Period. Flags transactions with poor-quality narrations (generic terms only) that require follow-up documentation.

### Module 3 — Section 188 Checker
**Companies Act 2013 Sec 188 / Rule 15** — Tests each RP × transaction category combination against the applicable Section 188 approval threshold (lower of 10% of turnover or Rs. 100 crore for goods/services; lower of 10% of net worth or Rs. 100 crore for property). Flags breaches (shareholder ordinary resolution required) in red and warnings (75-100% of limit) in orange.

### Module 4 — SEBI LODR Checker
**SEBI LODR Reg 23 (amended 2022)** — Applicable to Listed companies only. Tests each RP's aggregate annual transaction value against the materiality threshold (lower of Rs. 1,000 crore or 10% of consolidated turnover). Material RPTs require shareholder approval via ordinary resolution. Generates a 14-point SEBI Reg 23 compliance checklist.

### Module 5 — RBI NBFC Checker
**RBI NBFC SBR 2023** — Applicable to NBFC-UL, NBFC-ML, and NBFC-BL only. Tests loan, investment, and guarantee exposures to each related party and group against RBI limits (NBFC-UL: 20% / 25% of Tier I capital; NBFC-ML: 25% / 40% of owned funds). Builds a director loan register for Section 20A compliance.

### Module 6 — Disclosure Completeness Checker
**SA 550.25 / Ind AS 24** — Cross-checks GL-identified RPTs against the FS disclosure note. Detects omissions (in GL but not disclosed), amount mismatches (variance > Rs. 1 lakh or > 5% of disclosed amount), and outstanding balance variances. Produces the Ind AS 24 10-point completeness checklist.

### Module 7 — Concentration Analyzer
**SA 550.16** — Quantifies RPT concentration using HHI (Herfindahl-Hirschman Index), month-wise trend analysis with statistical outlier flagging (mean + 2 standard deviations), and RPT volume as a percentage of key financial metrics. Flags period-end clustering (RPTs in last 30 days of FY) as a cut-off and window-dressing risk indicator.

### Module 8 — Arm's Length Checker
**SA 550.17 / Sec 188(1) proviso** — Flags non-arm's length indicators: round-number loan amounts (divisible by Rs. 1 crore), below-market interest rates (outside repo rate +/- 300/500 bps), year-end short-tenor loans (originated in last 30 days, repaid within 60 days), round-trip transactions (loan given and returned in near-equal amount within 90 days), and below-cost sale narrations.

---

## Excel Workpaper — 15 Sheets

| # | Sheet | Contents |
|---|---|---|
| 1 | Summary Dashboard | Risk table, overall rating, client and run details |
| 2 | RP Master Used | Related party master as uploaded |
| 3 | All RPTs Identified | Complete list of GL transactions with matched RPs |
| 4 | Fuzzy Matches | Ledger names requiring auditor confirmation |
| 5 | Unmatched High Value | Top 20 unmatched ledgers for review |
| 6 | RPT by Category | Aggregated by RP x Transaction Nature |
| 7 | Sec 188 Analysis | Section 188 threshold testing results |
| 8 | SEBI LODR Analysis | Reg 23 materiality testing + checklist |
| 9 | RBI NBFC Analysis | Exposure limits testing (NBFCs only) |
| 10 | Disclosure Gaps | Omissions and amount mismatches |
| 11 | Ind AS 24 Checklist | Completeness checklist |
| 12 | Concentration Analysis | RPT concentration metrics |
| 13 | Arms Length Flags | Non-arm's length indicators |
| 14 | Full GL with Flags | Original GL + all flag columns |
| 15 | Parameters | Run date, client, inputs, thresholds used |

---

## Testing

Sample test files with planted anomalies are in `tests/`:
- `tests/sample_gl.xlsx` — 3,000-row GL with all anomaly types planted
- `tests/sample_rp_master.xlsx` — 15 related parties
- `tests/sample_disclosures.xlsx` — FS disclosures with intentional omissions and mismatches

To regenerate the test files and run a full end-to-end validation:
```
python -m tests.generate_sample_data
```

Expected result: **11/11 anomaly checks PASSED**

---

## Important Limitations

- **Fuzzy matches are never auto-confirmed.** The auditor must review each fuzzy match in the UI or workpaper before treating it as a confirmed related party transaction.
- **Arm's length indicators are flags only.** The tool does not determine whether a transaction is at arm's length — that judgment rests with the auditor.
- **This tool does not replace Form AOC-2** (required under Section 134(3)(h)).
- **No MCA / SEBI EDGAR connectivity.** Disclosures are verified only against the uploaded FS disclosure file.
- **No data is stored between sessions.** Upload fresh files each time.

---

## File Naming Convention

Output workpapers are saved as:
```
KKC_RPT_[ClientName]_[Period]_[DDMMYYYY].xlsx
```
Example: `KKC_RPT_ShriramFinance_Mar2025_15042025.xlsx`

---

*KKC & Associates LLP — Confidential and for internal audit use only.*
*Tool Version 1.0.0 — Built for Python 3.11+*
