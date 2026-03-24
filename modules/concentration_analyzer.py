"""
modules/concentration_analyzer.py — KKC RPT Analyzer
Module 7: Concentration Analyzer  (SA 550.16)
Computes RPT scale, HHI concentration, month-wise trend, period-end clustering.
"""
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from typing import Optional
import config
from modules.entity_matcher         import COL_MATCHED_NAME, COL_IS_RP
from modules.transaction_classifier import COL_TXN_NATURE, COL_PERIOD


def run(
    gl_flagged_df: pd.DataFrame,
    turnover_rs: float = 0,
    period_end_date=None,
) -> dict:
    if gl_flagged_df is None or gl_flagged_df.empty:
        return _na("No GL data.")
    if COL_IS_RP not in gl_flagged_df.columns:
        return _na("Run Module 1 first.")

    rpt = gl_flagged_df[gl_flagged_df[COL_IS_RP] == True].copy()
    if rpt.empty:
        return _na("No RPTs identified.")

    net_col = "_net_amount"
    if net_col not in rpt.columns:
        rpt[net_col] = (rpt.get("debit_amount", pd.Series(0)).fillna(0)
                        + rpt.get("credit_amount", pd.Series(0)).fillna(0))

    total_rpt   = rpt[net_col].sum()
    rp_count    = rpt[COL_MATCHED_NAME].nunique() if COL_MATCHED_NAME in rpt.columns else 0

    # ── Top-5 RPs ──
    top5 = (rpt.groupby(COL_MATCHED_NAME)[net_col]
              .sum().nlargest(5).reset_index())
    top5.columns = ["Related Party", "Total Amount (Rs)"]

    # ── HHI ──
    rp_shares = (rpt.groupby(COL_MATCHED_NAME)[net_col].sum() / total_rpt * 100
                 if total_rpt > 0 else pd.Series(dtype=float))
    hhi = float((rp_shares ** 2).sum()) if not rp_shares.empty else 0.0

    # ── Month-wise trend ──
    trend_chart = None
    if "voucher_date" in rpt.columns:
        rpt["_month"] = pd.to_datetime(rpt["voucher_date"], errors="coerce").dt.to_period("M")
        monthly = rpt.groupby("_month")[net_col].sum().reset_index()
        monthly["_month"] = monthly["_month"].astype(str)
        mean_v  = monthly[net_col].mean()
        std_v   = monthly[net_col].std(ddof=0)
        monthly["_flag"] = monthly[net_col] > (mean_v + 2 * std_v)
        colours = [config.RISK_RED if f else config.KKC_GREEN for f in monthly["_flag"]]
        trend_chart = go.Figure(go.Bar(
            x=monthly["_month"], y=monthly[net_col] / 1e7,
            marker_color=colours, name="Monthly RPT Volume",
        ))
        trend_chart.add_hline(y=(mean_v + 2*std_v)/1e7, line_dash="dash",
                              line_color=config.RISK_ORANGE,
                              annotation_text="Mean + 2SD")
        trend_chart.update_layout(
            title="Month-wise RPT Volume (Rs. Crore)",
            xaxis_title="Month", yaxis_title="Amount (Rs. Cr)",
            plot_bgcolor="white")

    # ── Period-end concentration ──
    period_end_count = 0
    if "voucher_date" in rpt.columns and period_end_date is not None:
        import datetime
        pe = pd.Timestamp(period_end_date)
        window_start = pe - pd.Timedelta(days=config.PERIOD_END_DAYS)
        period_end_count = int(
            (pd.to_datetime(rpt["voucher_date"], errors="coerce") >= window_start).sum()
        )

    # ── RPT as % of turnover ──
    rpt_pct = total_rpt / turnover_rs * 100 if turnover_rs > 0 else 0.0
    if rpt_pct >= config.RPT_TURNOVER_HIGH * 100:
        risk = "High"
    elif rpt_pct >= config.RPT_TURNOVER_MEDIUM * 100:
        risk = "Medium"
    else:
        risk = "Low"

    summary = pd.DataFrame([
        {"Metric": "Total RPT Volume",            "Value": f"Rs. {total_rpt/1e7:,.2f} Cr"},
        {"Metric": "Total Related Parties",        "Value": str(rp_count)},
        {"Metric": "RPT as % of Turnover",         "Value": f"{rpt_pct:.1f}%" if turnover_rs else "—"},
        {"Metric": "HHI Concentration Index",      "Value": f"{hhi:,.0f}"},
        {"Metric": "HHI Interpretation",           "Value": "High Concentration" if hhi>2500 else ("Moderate" if hhi>1500 else "Diversified")},
        {"Metric": f"RPTs in Last {config.PERIOD_END_DAYS} Days", "Value": str(period_end_count)},
        {"Metric": "risk_rating",                  "Value": risk},
    ])

    key_findings = [
        f"Total RPT volume: Rs. {total_rpt/1e7:,.2f} Cr across {rp_count} related parties.",
        f"HHI concentration index: {hhi:,.0f} ({'High' if hhi>2500 else ('Moderate' if hhi>1500 else 'Diversified')}).",
    ]
    if rpt_pct > 0:
        key_findings.append(f"RPTs represent {rpt_pct:.1f}% of annual turnover.")
    if period_end_count > 0:
        key_findings.append(f"{period_end_count} RPTs in last {config.PERIOD_END_DAYS} days of FY — review for cut-off risk.")

    return {
        "module_name":      "Concentration Analyzer",
        "applicable":       True,
        "flagged_df":       rpt[rpt.get("_flag", pd.Series(False, index=rpt.index))] if "_flag" in rpt.columns else pd.DataFrame(),
        "summary_df":       summary,
        "flag_count":       period_end_count,
        "population_count": len(rpt),
        "flag_pct":         round(period_end_count/len(rpt)*100, 1) if len(rpt) else 0,
        "risk_rating":      risk,
        "key_findings":     key_findings,
        "chart":            trend_chart,
        "checklist":        None,
        "top5_df":          top5,
        "hhi":              hhi,
        "total_rpt_rs":     total_rpt,
        "rp_count":         rp_count,
        "rpt_pct_turnover": rpt_pct,
        "period_end_count": period_end_count,
    }


def _na(reason):
    return {"module_name":"Concentration Analyzer","applicable":False,
            "flagged_df":pd.DataFrame(),"summary_df":pd.DataFrame(),
            "flag_count":0,"population_count":0,"flag_pct":0.0,
            "risk_rating":"N/A","key_findings":[reason],
            "chart":None,"checklist":None,
            "top5_df":pd.DataFrame(),"hhi":0,"total_rpt_rs":0,
            "rp_count":0,"rpt_pct_turnover":0,"period_end_count":0}
