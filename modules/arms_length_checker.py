"""
modules/arms_length_checker.py — KKC RPT Analyzer
Module 8: Arm's Length Checker  (SA 550.17 / Section 188(1) proviso)
Flags: round numbers, off-market interest rates, window-dressing loans,
round-trip transactions, below-cost sale narrations.
"""
import re
import pandas as pd
import numpy as np
import plotly.express as px
from typing import Optional
import config
from modules.entity_matcher         import COL_MATCHED_NAME, COL_IS_RP, COL_RELATIONSHIP
from modules.transaction_classifier import COL_TXN_NATURE

LOAN_NATURES     = {"Loans Given","Loans Taken","Advances Given","Advances Received"}
INTEREST_GIVEN   = {"Interest Received on Loans"}
INTEREST_TAKEN   = {"Interest Paid on Loans"}
BELOW_COST_WORDS = ["at cost","cost price","no profit","at par","face value","without profit"]
ROUND_CRORE      = 1_00_00_000   # Rs.1 crore


def run(
    classified_df: pd.DataFrame,
    repo_rate_pct: float = config.RBI_REPO_RATE_DEFAULT,
    fy_end_date=None,
) -> dict:
    if classified_df is None or classified_df.empty:
        return _na("No classified RPT data.")

    net_col = "_net_amount"
    df = classified_df.copy()
    if net_col not in df.columns:
        df[net_col] = (df.get("debit_amount", pd.Series(0)).fillna(0)
                       + df.get("credit_amount", pd.Series(0)).fillna(0))

    flags = []

    # ── Flag 1: Round-number amounts (divisible by Rs.1 crore) ──
    for _, r in df[df[COL_TXN_NATURE].isin(LOAN_NATURES)].iterrows():
        amt = float(r[net_col] or 0)
        if amt >= ROUND_CRORE and amt % ROUND_CRORE == 0:
            flags.append(_flag(r, "Round Number Amount",
                f"Amount Rs.{amt/1e7:.0f} Cr is exactly divisible by Rs.1 Cr — "
                "possible negotiated/artificial pricing"))

    # ── Flag 2: Interest rate reasonableness ──
    lower_bound = repo_rate_pct + config.ARMS_LENGTH_LOWER_BAND
    upper_bound = repo_rate_pct + config.ARMS_LENGTH_UPPER_BAND

    loan_df = df[df[COL_TXN_NATURE].isin(LOAN_NATURES)]
    int_rcvd = df[df[COL_TXN_NATURE].isin(INTEREST_GIVEN)]
    int_paid = df[df[COL_TXN_NATURE].isin(INTEREST_TAKEN)]

    for rp in loan_df[COL_MATCHED_NAME].unique():
        loan_bal = loan_df[loan_df[COL_MATCHED_NAME]==rp][net_col].sum()
        if loan_bal <= 0:
            continue
        # Loans given — check interest received
        int_r = int_rcvd[int_rcvd[COL_MATCHED_NAME]==rp][net_col].sum()
        if int_r > 0 and loan_bal > 0:
            eff_rate = int_r / loan_bal * 100
            if eff_rate < lower_bound:
                row0 = loan_df[loan_df[COL_MATCHED_NAME]==rp].iloc[0]
                flags.append(_flag(row0, "Below-Market Interest Rate",
                    f"Effective rate {eff_rate:.1f}% < lower bound {lower_bound:.1f}% "
                    f"(Repo {repo_rate_pct:.1f}% - 300 bps) — possible subsidised lending to RP"))

    # ── Flag 3: Year-end window-dressing loans ──
    if fy_end_date is not None and "voucher_date" in df.columns:
        import datetime
        pe = pd.Timestamp(fy_end_date)
        window_start = pe - pd.Timedelta(days=config.YEAR_END_LOAN_WINDOW_DAYS)
        yr_end_loans = df[
            (df[COL_TXN_NATURE].isin(LOAN_NATURES))
            & (pd.to_datetime(df["voucher_date"], errors="coerce") >= window_start)
        ]
        for _, r in yr_end_loans.iterrows():
            flags.append(_flag(r, "Year-End Loan (Window Dressing Risk)",
                f"Loan originated within last {config.YEAR_END_LOAN_WINDOW_DAYS} days of FY — "
                "verify if repaid shortly after year-end"))

    # ── Flag 4: Round-trip transactions ──
    if "voucher_date" in df.columns:
        loan_rows = df[df[COL_TXN_NATURE].isin({"Loans Given"})].copy()
        loan_rows["_date"] = pd.to_datetime(loan_rows["voucher_date"], errors="coerce")
        repay_rows = df[df[COL_TXN_NATURE].isin({"Loans Taken"})].copy()
        repay_rows["_date"] = pd.to_datetime(repay_rows["voucher_date"], errors="coerce")

        for rp in loan_rows[COL_MATCHED_NAME].unique():
            rp_loans  = loan_rows[loan_rows[COL_MATCHED_NAME]==rp]
            rp_repays = repay_rows[repay_rows[COL_MATCHED_NAME]==rp]
            for _, ln in rp_loans.iterrows():
                for _, rp_ in rp_repays.iterrows():
                    if pd.isna(ln["_date"]) or pd.isna(rp_["_date"]):
                        continue
                    days = (rp_["_date"] - ln["_date"]).days
                    if 0 <= days <= config.ROUND_TRIP_DAYS:
                        tol = config.ROUND_TRIP_TOLERANCE
                        _ln_v = ln[net_col]; _rp_v = rp_[net_col]
                        la = float(_ln_v) if pd.notna(_ln_v) else 0.0
                        ra = float(_rp_v) if pd.notna(_rp_v) else 0.0
                        if la > 0 and abs(la-ra)/la <= tol:
                            flags.append(_flag(ln, "Round-Trip Transaction",
                                f"Loan of Rs.{la/1e7:.2f} Cr given and Rs.{ra/1e7:.2f} Cr "
                                f"returned within {days} days — possible accommodation entry"))

    # ── Flag 5: Below-cost sale narrations ──
    if "narration" in df.columns:
        sale_df = df[df[COL_TXN_NATURE].str.contains("Sale", na=False)]
        for _, r in sale_df.iterrows():
            narr = str(r.get("narration","")).lower()
            if any(kw in narr for kw in BELOW_COST_WORDS):
                flags.append(_flag(r, "Below-Cost Sale Indicator",
                    f"Narration contains '{narr[:60]}' — possible below-market pricing"))

    flagged_df = pd.DataFrame(flags) if flags else pd.DataFrame()
    flag_count = len(flags)
    risk = "High" if flag_count >= 5 else ("Medium" if flag_count >= 2 else ("Low" if flag_count else "Low"))

    summary_df = pd.DataFrame()
    if not flagged_df.empty and "flag_type" in flagged_df.columns:
        summary_df = flagged_df["flag_type"].value_counts().reset_index()
        summary_df.columns = ["Flag Type", "Count"]

    chart = None
    if not summary_df.empty:
        chart = px.bar(summary_df, x="Count", y="Flag Type", orientation="h",
                       title="Arm's Length Flags by Type",
                       color_discrete_sequence=[config.RISK_ORANGE])
        chart.update_layout(plot_bgcolor="white")

    key_findings = [f"{flag_count} arm's length risk indicator(s) flagged."]
    if not flagged_df.empty and "flag_type" in flagged_df.columns:
        for ft, cnt in flagged_df["flag_type"].value_counts().items():
            key_findings.append(f"  {ft}: {cnt} instance(s).")

    return {
        "module_name":      "Arms Length Checker",
        "applicable":       True,
        "flagged_df":       flagged_df,
        "summary_df":       summary_df,
        "flag_count":       flag_count,
        "population_count": len(df),
        "flag_pct":         round(flag_count/len(df)*100,1) if len(df) else 0,
        "risk_rating":      risk,
        "key_findings":     key_findings,
        "chart":            chart,
        "checklist":        None,
    }


def _flag(row, flag_type: str, detail: str) -> dict:
    return {
        "rp_name":    row.get(COL_MATCHED_NAME,""),
        "relationship":row.get(COL_RELATIONSHIP,""),
        "flag_type":  flag_type,
        "detail":     detail,
        "voucher_date":row.get("voucher_date",""),
        "voucher_no": row.get("voucher_no",""),
        "narration":  row.get("narration",""),
        "amount_rs":  float(row.get("_net_amount",0) or 0),
    }


def _na(reason):
    return {"module_name":"Arms Length Checker","applicable":False,
            "flagged_df":pd.DataFrame(),"summary_df":pd.DataFrame(),
            "flag_count":0,"population_count":0,"flag_pct":0.0,
            "risk_rating":"N/A","key_findings":[reason],"chart":None,"checklist":None}
