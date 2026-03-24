"""
app.py — KKC RPT Analyzer
Main Streamlit application — fully wired to all 8 modules and Excel exporter.
KKC & Associates LLP | SA 550 Related Party Transaction Analysis
"""

import io
import pandas as pd
import streamlit as st
from datetime import date, datetime

import config

# ─── Page Configuration ──────────────────────────────────────────────────────
st.set_page_config(
    page_title="KKC RPT Analyzer",
    page_icon="🔗",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── KKC Branding — inject CSS ───────────────────────────────────────────────
st.markdown(
    f"""
    <style>
        [data-testid="stSidebar"] {{
            background-color: {config.KKC_LIGHT_GREY};
        }}
        h1, h2, h3 {{
            color: {config.KKC_GREEN};
        }}
        .kkc-header {{
            color: {config.KKC_GREEN};
            font-weight: 700;
            font-size: 1.1rem;
        }}
        .risk-high   {{ color: #FF0000; font-weight: 700; font-size: 1.6rem; }}
        .risk-medium {{ color: #FFA500; font-weight: 700; font-size: 1.6rem; }}
        .risk-low    {{ color: {config.KKC_GREEN}; font-weight: 700; font-size: 1.6rem; }}
        .risk-na     {{ color: {config.KKC_GREY};  font-weight: 700; font-size: 1.6rem; }}
        .badge-high   {{ background:#FF0000; color:#fff; padding:2px 8px; border-radius:4px; font-size:0.8rem; }}
        .badge-medium {{ background:#FFA500; color:#fff; padding:2px 8px; border-radius:4px; font-size:0.8rem; }}
        .badge-low    {{ background:{config.KKC_GREEN}; color:#fff; padding:2px 8px; border-radius:4px; font-size:0.8rem; }}
        .badge-na     {{ background:{config.KKC_GREY}; color:#fff; padding:2px 8px; border-radius:4px; font-size:0.8rem; }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _risk_badge(rating: str) -> str:
    cls = {
        "High": "badge-high",
        "Medium": "badge-medium",
        "Low": "badge-low",
    }.get(rating, "badge-na")
    return f'<span class="{cls}">{rating}</span>'


def _risk_class(rating: str) -> str:
    return {
        "High": "risk-high",
        "Medium": "risk-medium",
        "Low": "risk-low",
    }.get(rating, "risk-na")


def _fmt_cr(rs: float) -> str:
    if rs == 0:
        return "—"
    return f"Rs. {rs / 1e7:,.2f} Cr"


def _read_uploaded(f, file_type_hint: str = "") -> pd.DataFrame | None:
    """Read an uploaded Streamlit file object into a DataFrame."""
    if f is None:
        return None
    try:
        name = f.name.lower()
        if name.endswith(".csv"):
            return pd.read_csv(f)
        else:
            return pd.read_excel(f)
    except Exception as e:
        st.error(f"Error reading {file_type_hint} file: {e}")
        return None


def _overall_risk(results: dict) -> str:
    """Compute overall risk from module results."""
    order = {"High": 3, "Medium": 2, "Low": 1, "N/A": 0}
    top = 0
    for res in results.values():
        if isinstance(res, dict):
            r = res.get("risk_rating", "N/A")
            top = max(top, order.get(r, 0))
    return {3: "High", 2: "Medium", 1: "Low", 0: "N/A"}.get(top, "N/A")


def _highlight_omission(row):
    """Pandas styler for omission/mismatch rows."""
    status = str(row.get("status", "")).lower()
    if "omission" in status:
        return ["background-color: #ffcccc"] * len(row)
    if "mismatch" in status:
        return ["background-color: #fff3cc"] * len(row)
    return [""] * len(row)


# ─── Sidebar ──────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown(
        '<div class="kkc-header">KKC & Associates LLP</div>',
        unsafe_allow_html=True,
    )
    st.markdown("**Chartered Accountants**")
    st.markdown("---")

    st.subheader("Engagement Details")
    client_name    = st.text_input("Client Name",      placeholder="e.g. Shriram Finance Ltd")
    financial_year = st.text_input("Financial Year",   placeholder="e.g. FY 2024-25")
    period_end     = st.date_input("Period End Date",  value=date(2025, 3, 31))
    prepared_by    = st.text_input("Prepared By",      placeholder="Auditor name")

    st.markdown("---")
    st.subheader("Client Type")
    client_type = st.selectbox("Select Client Type", options=config.CLIENT_TYPES, index=0)

    st.markdown("---")
    st.subheader("Financial Parameters")
    annual_turnover = st.number_input("Annual Consolidated Turnover (₹ crores)",
                                      min_value=0.0, value=0.0, step=1.0, format="%.2f")
    net_worth       = st.number_input("Net Worth (₹ crores)",
                                      min_value=0.0, value=0.0, step=1.0, format="%.2f")

    is_nbfc   = client_type in ("NBFC-UL", "NBFC-ML", "NBFC-BL")
    is_listed = client_type == "Listed Company"

    tier1_capital = None
    owned_funds   = None
    if is_nbfc:
        tier1_capital = st.number_input("Tier I Capital (₹ crores)",
                                        min_value=0.0, value=0.0, step=1.0, format="%.2f")
        owned_funds   = st.number_input("Owned Funds (₹ crores)",
                                        min_value=0.0, value=0.0, step=1.0, format="%.2f")

    repo_rate = st.number_input("Current Repo Rate (%)",
                                min_value=0.0, max_value=20.0,
                                value=float(config.RBI_REPO_RATE_DEFAULT),
                                step=0.25, format="%.2f")

    st.markdown("---")
    st.caption("KKC RPT Analyzer v1.0.0")

# ─── Persist sidebar values ───────────────────────────────────────────────────
st.session_state.update({
    "client_name":     client_name,
    "financial_year":  financial_year,
    "period_end":      period_end,
    "prepared_by":     prepared_by,
    "client_type":     client_type,
    "annual_turnover": annual_turnover,
    "net_worth":       net_worth,
    "tier1_capital":   tier1_capital,
    "owned_funds":     owned_funds,
    "repo_rate":       repo_rate,
    "is_nbfc":         is_nbfc,
    "is_listed":       is_listed,
})

# ─── Main Header ──────────────────────────────────────────────────────────────
st.markdown(
    f'<h2 style="color:{config.KKC_GREEN};">🔗 KKC Related Party Transaction Analyzer</h2>',
    unsafe_allow_html=True,
)
if client_name:
    st.markdown(
        f"**Client:** {client_name} &nbsp;|&nbsp; "
        f"**Period:** {financial_year} &nbsp;|&nbsp; **Type:** {client_type}"
    )
st.markdown("---")

# ─── Tabs ─────────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📁 Upload Files",
    "⚙️ Configure & Run",
    "📊 Results Dashboard",
    "✅ Disclosure Checker",
    "📥 Export",
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Upload Files
# ══════════════════════════════════════════════════════════════════════════════
with tab1:
    st.header("Upload Input Files")
    st.info(
        "All three files enable the full analysis. "
        "The RP Master and FS Disclosures are optional — modules degrade gracefully if absent."
    )

    col1, col2, col3 = st.columns(3)

    # ── GL Upload ──
    with col1:
        st.subheader("1. GL / Ledger Export")
        st.caption("Accepted: .xlsx, .xls, .csv")
        uploaded_gl = st.file_uploader(
            "Upload GL file", type=["xlsx", "xls", "csv"],
            key="gl_upload", label_visibility="collapsed",
        )
        if uploaded_gl is not None:
            gl_raw = _read_uploaded(uploaded_gl, "GL")
            if gl_raw is not None:
                st.session_state["gl_raw"] = gl_raw
                st.success(f"Uploaded: **{uploaded_gl.name}** — {len(gl_raw):,} rows")

                # Column mapper UI
                st.markdown("---")
                st.subheader("Column Mapping")
                try:
                    from utils.column_mapper import render_column_mapper, apply_mapping
                    mapped_df, final_mapping = render_column_mapper(gl_raw, key_prefix="gl")
                    if mapped_df is not None:
                        st.session_state["gl_df"]      = mapped_df
                        st.session_state["gl_mapping"] = final_mapping
                except Exception as e:
                    st.warning(f"Column mapper error: {e}. Using raw column names.")
                    st.session_state["gl_df"] = gl_raw
        else:
            # Clear stale data if file removed
            for k in ("gl_raw", "gl_df", "gl_mapping"):
                st.session_state.pop(k, None)

    # ── RP Master Upload ──
    with col2:
        st.subheader("2. Related Party Master")
        st.caption("Accepted: .xlsx, .csv")
        uploaded_rp = st.file_uploader(
            "Upload RP Master", type=["xlsx", "csv"],
            key="rp_upload", label_visibility="collapsed",
        )
        if uploaded_rp is not None:
            rp_df = _read_uploaded(uploaded_rp, "RP Master")
            if rp_df is not None:
                st.session_state["rp_df"] = rp_df
                st.success(f"Uploaded: **{uploaded_rp.name}** — {len(rp_df):,} parties")
                st.dataframe(rp_df.head(5), use_container_width=True, hide_index=True)
        else:
            st.session_state.pop("rp_df", None)

    # ── Disclosures Upload ──
    with col3:
        st.subheader("3. FS RPT Disclosures")
        st.caption("Accepted: .xlsx, .csv")
        uploaded_disc = st.file_uploader(
            "Upload Disclosures file", type=["xlsx", "csv"],
            key="disc_upload", label_visibility="collapsed",
        )
        if uploaded_disc is not None:
            disc_df = _read_uploaded(uploaded_disc, "Disclosures")
            if disc_df is not None:
                st.session_state["disc_df"] = disc_df
                st.success(f"Uploaded: **{uploaded_disc.name}** — {len(disc_df):,} rows")
                st.dataframe(disc_df.head(5), use_container_width=True, hide_index=True)
        else:
            st.session_state.pop("disc_df", None)

    # Upload status summary
    st.markdown("---")
    c1, c2, c3 = st.columns(3)
    c1.metric("GL Rows Loaded",     f"{len(st.session_state.get('gl_df', pd.DataFrame())):,}" if "gl_df" in st.session_state else "—")
    c2.metric("RP Master Parties",  f"{len(st.session_state.get('rp_df', pd.DataFrame())):,}" if "rp_df" in st.session_state else "—")
    c3.metric("Disclosure Entries", f"{len(st.session_state.get('disc_df', pd.DataFrame())):,}" if "disc_df" in st.session_state else "—")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Configure & Run
# ══════════════════════════════════════════════════════════════════════════════
with tab2:
    st.header("Configure Analysis Modules")
    st.info(
        "Modules are pre-selected based on the client type chosen in the sidebar. "
        "Disable individual modules if not required."
    )

    col_a, col_b = st.columns(2)
    with col_a:
        run_m1 = st.checkbox("Module 1 — Entity Matcher",          value=True)
        run_m2 = st.checkbox("Module 2 — Transaction Classifier",  value=True)
        run_m3 = st.checkbox("Module 3 — Section 188 Checker",     value=True)
        run_m4 = st.checkbox(
            "Module 4 — SEBI LODR Reg 23",
            value=is_listed, disabled=not is_listed,
            help="Applicable to Listed Companies only",
        )
    with col_b:
        run_m5 = st.checkbox(
            "Module 5 — RBI NBFC Checker",
            value=is_nbfc, disabled=not is_nbfc,
            help="Applicable to NBFCs only",
        )
        run_m6 = st.checkbox("Module 6 — Disclosure Completeness", value=True)
        run_m7 = st.checkbox("Module 7 — Concentration Analyzer",  value=True)
        run_m8 = st.checkbox("Module 8 — Arm's Length Checker",    value=True)

    st.markdown("---")
    st.subheader("Run Analysis")

    gl_ready = "gl_df" in st.session_state
    if not gl_ready:
        st.warning("GL file not yet uploaded. Go to Upload Files tab first.")

    if st.button("▶  Run Full Analysis", type="primary",
                 use_container_width=True, disabled=not gl_ready):
        if not client_name:
            st.error("Please enter the Client Name in the sidebar before running.")
            st.stop()

        # ── Gather inputs ──
        gl_df   = st.session_state["gl_df"]
        rp_df   = st.session_state.get("rp_df")
        disc_df = st.session_state.get("disc_df")

        turnover_rs  = annual_turnover * 1e7
        net_worth_rs = net_worth * 1e7
        tier1_rs     = (tier1_capital or 0) * 1e7
        owned_rs     = (owned_funds or 0) * 1e7

        client_params = {
            "client_name":    client_name,
            "financial_year": financial_year,
            "period_end":     str(period_end),
            "prepared_by":    prepared_by,
            "client_type":    client_type,
            "turnover_rs":    turnover_rs,
            "net_worth_rs":   net_worth_rs,
            "tier1_capital":  tier1_rs,
            "owned_funds":    owned_rs,
            "repo_rate":      repo_rate,
            "run_date":       datetime.today().strftime(config.DISPLAY_DATE_FORMAT),
        }

        TOTAL_STEPS = 8
        prog    = st.progress(0, text="Starting analysis…")
        status  = st.empty()
        results = {}
        gl_flagged_df    = None
        classified_df    = None

        def _step(n, label):
            prog.progress(int(n / TOTAL_STEPS * 100), text=f"Running: {label}")
            status.info(f"Running Module {n}: {label}…")

        # ── Module 1: Entity Matcher ──────────────────────────────────────────
        if run_m1:
            _step(1, "Entity Matcher")
            try:
                from modules.entity_matcher import run as run_m1_fn
                r1 = run_m1_fn(gl_df, rp_df)
                results["entity_matcher"] = r1
                gl_flagged_df = r1.get("gl_flagged_df", gl_df)
            except Exception as e:
                st.error(f"Module 1 error: {e}")
                results["entity_matcher"] = {"module_name": "Entity Matcher",
                    "applicable": False, "flag_count": 0, "population_count": len(gl_df),
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}
                gl_flagged_df = gl_df
        else:
            gl_flagged_df = gl_df

        # ── Module 2: Transaction Classifier ─────────────────────────────────
        if run_m2 and gl_flagged_df is not None:
            _step(2, "Transaction Classifier")
            try:
                from modules.transaction_classifier import run as run_m2_fn
                r2 = run_m2_fn(gl_flagged_df)
                results["classifier"] = r2
                classified_df = r2.get("classified_df", gl_flagged_df)
            except Exception as e:
                st.error(f"Module 2 error: {e}")
                results["classifier"] = {"module_name": "Transaction Classifier",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}
                classified_df = gl_flagged_df
        else:
            classified_df = gl_flagged_df

        # ── Module 3: Section 188 ─────────────────────────────────────────────
        if run_m3 and classified_df is not None:
            _step(3, "Section 188 Checker")
            try:
                from modules.sec188_checker import run as run_m3_fn
                results["sec188"] = run_m3_fn(classified_df, turnover_rs, net_worth_rs)
            except Exception as e:
                st.error(f"Module 3 error: {e}")
                results["sec188"] = {"module_name": "Section 188 Checker",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}

        # ── Module 4: SEBI LODR ───────────────────────────────────────────────
        if run_m4 and classified_df is not None:
            _step(4, "SEBI LODR Reg 23")
            try:
                from modules.sebi_lodr_checker import run as run_m4_fn
                results["sebi_lodr"] = run_m4_fn(classified_df, client_type, turnover_rs)
            except Exception as e:
                st.error(f"Module 4 error: {e}")
                results["sebi_lodr"] = {"module_name": "SEBI LODR Checker",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}
        else:
            if not run_m4:
                results["sebi_lodr"] = {"module_name": "SEBI LODR Checker",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A",
                    "key_findings": ["Not applicable for this client type."],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}

        # ── Module 5: RBI NBFC ────────────────────────────────────────────────
        if run_m5 and classified_df is not None:
            _step(5, "RBI NBFC Checker")
            try:
                from modules.rbi_checker import run as run_m5_fn
                results["rbi_nbfc"] = run_m5_fn(
                    classified_df, rp_df, client_type, tier1_rs, owned_rs
                )
            except Exception as e:
                st.error(f"Module 5 error: {e}")
                results["rbi_nbfc"] = {"module_name": "RBI NBFC Checker",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}
        else:
            if not run_m5:
                results["rbi_nbfc"] = {"module_name": "RBI NBFC Checker",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A",
                    "key_findings": ["Not applicable for this client type."],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}

        # ── Module 6: Disclosure Completeness ─────────────────────────────────
        if run_m6 and classified_df is not None:
            _step(6, "Disclosure Completeness")
            try:
                from modules.disclosure_checker import run as run_m6_fn
                results["disclosure"] = run_m6_fn(classified_df, disc_df)
            except Exception as e:
                st.error(f"Module 6 error: {e}")
                results["disclosure"] = {"module_name": "Disclosure Checker",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}

        # ── Module 7: Concentration Analyzer ──────────────────────────────────
        if run_m7 and gl_flagged_df is not None:
            _step(7, "Concentration Analyzer")
            try:
                from modules.concentration_analyzer import run as run_m7_fn
                results["concentration"] = run_m7_fn(
                    gl_flagged_df, turnover_rs, period_end
                )
            except Exception as e:
                st.error(f"Module 7 error: {e}")
                results["concentration"] = {"module_name": "Concentration Analyzer",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}

        # ── Module 8: Arm's Length ─────────────────────────────────────────────
        if run_m8 and classified_df is not None:
            _step(8, "Arm's Length Checker")
            try:
                from modules.arms_length_checker import run as run_m8_fn
                results["arms_length"] = run_m8_fn(classified_df, repo_rate, period_end)
            except Exception as e:
                st.error(f"Module 8 error: {e}")
                results["arms_length"] = {"module_name": "Arms Length Checker",
                    "applicable": False, "flag_count": 0, "population_count": 0,
                    "flag_pct": 0, "risk_rating": "N/A", "key_findings": [str(e)],
                    "flagged_df": pd.DataFrame(), "summary_df": pd.DataFrame(),
                    "chart": None, "checklist": None}

        # ── Done ──────────────────────────────────────────────────────────────
        prog.progress(100, text="Analysis complete.")
        status.empty()

        st.session_state["analysis_results"] = results
        st.session_state["client_params"]    = client_params
        st.session_state["gl_flagged_df"]    = gl_flagged_df
        st.session_state["classified_df"]    = classified_df

        overall = _overall_risk(results)
        risk_cls = _risk_class(overall)
        st.markdown(
            f'<p>Overall RPT Risk Rating: <span class="{risk_cls}">{overall}</span></p>',
            unsafe_allow_html=True,
        )
        st.success("Analysis complete. View detailed results in the Results Dashboard tab.")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Results Dashboard
# ══════════════════════════════════════════════════════════════════════════════
with tab3:
    st.header("Results Dashboard")

    results = st.session_state.get("analysis_results")
    if not results:
        st.info("Run the analysis in the Configure & Run tab to see results here.")
        st.stop()

    overall = _overall_risk(results)

    # ── KPIs ─────────────────────────────────────────────────────────────────
    conc   = results.get("concentration", {})
    rp_cnt = conc.get("rp_count", "—")
    tot_rs = conc.get("total_rpt_rs", 0)
    rpt_pct= conc.get("rpt_pct_turnover", 0)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total RPs Identified",
              str(rp_cnt) if isinstance(rp_cnt, int) else "—")
    k2.metric("Total RPT Value",
              _fmt_cr(tot_rs) if tot_rs else "—")
    k3.metric("RPT as % of Turnover",
              f"{rpt_pct:.1f}%" if rpt_pct else "—")
    k4.metric("Overall Risk Rating", overall)

    st.markdown("---")

    # ── Overall risk (large colour-coded) ────────────────────────────────────
    risk_cls = _risk_class(overall)
    st.markdown(
        f'<p style="margin-bottom:0">OVERALL RPT RISK RATING: '
        f'<span class="{risk_cls}">{overall}</span></p>',
        unsafe_allow_html=True,
    )
    st.markdown("---")

    # ── Module summary table ──────────────────────────────────────────────────
    st.subheader("Module-wise Summary")
    MODULE_ORDER = [
        ("entity_matcher", "Module 1 — Entity Matcher"),
        ("classifier",     "Module 2 — Transaction Classifier"),
        ("sec188",         "Module 3 — Section 188 Checker"),
        ("sebi_lodr",      "Module 4 — SEBI LODR Reg 23"),
        ("rbi_nbfc",       "Module 5 — RBI NBFC Checker"),
        ("disclosure",     "Module 6 — Disclosure Completeness"),
        ("concentration",  "Module 7 — Concentration Analyzer"),
        ("arms_length",    "Module 8 — Arm's Length Checker"),
    ]

    summary_rows = []
    for key, label in MODULE_ORDER:
        r = results.get(key, {})
        summary_rows.append({
            "Module": label,
            "Applicable": "Yes" if r.get("applicable", True) else "No",
            "Flags": r.get("flag_count", 0),
            "Population": r.get("population_count", 0),
            "Flag %": f"{r.get('flag_pct', 0):.1f}%",
            "Risk Rating": r.get("risk_rating", "N/A"),
        })
    sum_df = pd.DataFrame(summary_rows)
    st.dataframe(sum_df, use_container_width=True, hide_index=True)

    st.markdown("---")

    # ── Per-module expanders ───────────────────────────────────────────────────
    for key, label in MODULE_ORDER:
        r = results.get(key, {})
        if not r:
            continue
        risk = r.get("risk_rating", "N/A")
        with st.expander(f"{label} — {_risk_badge(risk)}", expanded=False):
            if not r.get("applicable", True):
                st.caption(r.get("key_findings", ["Not applicable."])[0])
                continue

            # Key findings
            for finding in r.get("key_findings", []):
                st.markdown(f"- {finding}")

            # Summary table
            sdf = r.get("summary_df")
            if sdf is not None and not sdf.empty:
                st.subheader("Summary")
                st.dataframe(sdf, use_container_width=True, hide_index=True)

            # Flagged transactions
            fdf = r.get("flagged_df")
            if fdf is not None and not fdf.empty:
                st.subheader(f"Flagged Items ({len(fdf):,})")
                st.dataframe(fdf, use_container_width=True, hide_index=True)

            # Extras for specific modules
            if key == "entity_matcher":
                fuzz_df = r.get("fuzzy_review_df")
                if fuzz_df is not None and not fuzz_df.empty:
                    st.subheader("Fuzzy Matches — Require Auditor Confirmation")
                    st.dataframe(fuzz_df, use_container_width=True, hide_index=True)
                top_df = r.get("top_unmatched_df")
                if top_df is not None and not top_df.empty:
                    st.subheader("Top Unmatched High-Value Ledgers")
                    st.dataframe(top_df, use_container_width=True, hide_index=True)

            if key == "concentration":
                top5 = r.get("top5_df")
                if top5 is not None and not top5.empty:
                    st.subheader("Top 5 Related Parties by Volume")
                    st.dataframe(top5, use_container_width=True, hide_index=True)
                hhi = r.get("hhi", 0)
                if hhi:
                    interp = ("High Concentration" if hhi > 2500
                              else ("Moderate" if hhi > 1500 else "Diversified"))
                    st.metric("HHI Concentration Index", f"{hhi:,.0f}", delta=interp,
                              delta_color="off")

            if key == "rbi_nbfc":
                dir_df = r.get("director_loan_df")
                if dir_df is not None and not dir_df.empty:
                    st.subheader("Director Loan Register (Section 20A)")
                    st.dataframe(dir_df, use_container_width=True, hide_index=True)

            # Chart
            chart = r.get("chart")
            if chart is not None:
                st.plotly_chart(chart, use_container_width=True)

    # Re-render unsafe HTML in expanders (badges)
    st.markdown("", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 4 — Disclosure Checker
# ══════════════════════════════════════════════════════════════════════════════
with tab4:
    st.header("Disclosure Completeness Checker")

    results = st.session_state.get("analysis_results")
    disc_res = results.get("disclosure", {}) if results else {}

    if not results:
        st.info("Run the analysis first to see disclosure results.")
    else:
        # ── Side-by-side ─────────────────────────────────────────────────────
        col_left, col_right = st.columns(2)

        classified_df = st.session_state.get("classified_df", pd.DataFrame())
        disc_df       = st.session_state.get("disc_df", pd.DataFrame())

        with col_left:
            st.subheader("GL-Identified RPTs")
            if not classified_df.empty:
                from modules.entity_matcher import COL_IS_RP, COL_MATCHED_NAME
                rpt_sub = classified_df[classified_df.get(COL_IS_RP, pd.Series(False)) == True] \
                    if COL_IS_RP in classified_df.columns else classified_df
                display_cols = [c for c in
                    [COL_MATCHED_NAME, "transaction_nature", "voucher_date",
                     "debit_amount", "credit_amount", "narration"]
                    if c in rpt_sub.columns]
                st.dataframe(rpt_sub[display_cols] if display_cols else rpt_sub,
                             use_container_width=True, hide_index=True)
                st.caption(f"{len(rpt_sub):,} RPTs identified in GL.")
            else:
                st.caption("No GL data available.")

        with col_right:
            st.subheader("FS Disclosed RPTs")
            if disc_df is not None and not disc_df.empty:
                st.dataframe(disc_df, use_container_width=True, hide_index=True)
                st.caption(f"{len(disc_df):,} entries in FS disclosures.")
            else:
                st.caption("No disclosure file uploaded.")

        st.markdown("---")

        # ── Omissions & Mismatches ────────────────────────────────────────────
        st.subheader("Disclosure Gaps")
        flagged_df = disc_res.get("flagged_df", pd.DataFrame())
        if not flagged_df.empty:
            st.markdown(
                "**Red** = Omission (in GL, not disclosed) &nbsp;|&nbsp; "
                "**Orange** = Amount Mismatch",
                unsafe_allow_html=True,
            )
            try:
                styled = flagged_df.style.apply(_highlight_omission, axis=1)
                st.dataframe(styled, use_container_width=True, hide_index=True)
            except Exception:
                st.dataframe(flagged_df, use_container_width=True, hide_index=True)
            st.caption(f"{len(flagged_df):,} disclosure gaps identified.")
        else:
            if disc_res.get("applicable", False):
                st.success("No disclosure gaps identified.")
            else:
                st.info("Disclosure check not run or disclosure file not uploaded.")

        # Outstanding balance reconciliation
        bal_df = disc_res.get("balance_recon_df")
        if bal_df is not None and not bal_df.empty:
            st.subheader("Outstanding Balance Reconciliation")
            st.dataframe(bal_df, use_container_width=True, hide_index=True)

        st.markdown("---")

        # ── Ind AS 24 Checklist ───────────────────────────────────────────────
        st.subheader("Ind AS 24 Completeness Checklist")
        st.caption("Tick items as you verify them. Status is saved for this session only.")

        checklist_data = disc_res.get("checklist", {})
        for i, item in enumerate(config.INDAS24_CHECKLIST):
            default_val = False
            if isinstance(checklist_data, dict):
                for k, v in checklist_data.items():
                    if item[:20].lower() in k.lower():
                        default_val = (v == "Verified")
                        break
            st.checkbox(item, value=default_val, key=f"indas24_{i}")

        # ── SEBI Reg 23 Checklist (if applicable) ─────────────────────────────
        sebi_res = results.get("sebi_lodr", {}) if results else {}
        sebi_cl  = sebi_res.get("checklist")
        if isinstance(sebi_cl, (list, dict)) and sebi_cl:
            st.markdown("---")
            st.subheader("SEBI Reg 23 Compliance Checklist")
            if isinstance(sebi_cl, list):
                for j, item_dict in enumerate(sebi_cl):
                    label  = item_dict.get("item", str(item_dict))
                    status = item_dict.get("status", "")
                    na     = status == "Not Applicable"
                    st.checkbox(
                        f"{label} {'*(N/A)*' if na else ''}",
                        value=(status == "Compliant"),
                        disabled=na,
                        key=f"sebi_cl_{j}",
                    )
            elif isinstance(sebi_cl, dict):
                for j, (k, v) in enumerate(sebi_cl.items()):
                    st.checkbox(k, value=(v == "Compliant"), key=f"sebi_cl_{j}")


# ══════════════════════════════════════════════════════════════════════════════
# TAB 5 — Export
# ══════════════════════════════════════════════════════════════════════════════
with tab5:
    st.header("Export Excel Workpaper")

    results      = st.session_state.get("analysis_results")
    client_params= st.session_state.get("client_params", {})
    analysis_done= results is not None

    if not analysis_done:
        st.info("Run the full analysis first. The workpaper will contain all 15 sheets.")

    # ── Run parameters table ──────────────────────────────────────────────────
    st.subheader("Run Parameters")
    params_rows = [
        ("Client Name",               client_name or "—"),
        ("Financial Year",            financial_year or "—"),
        ("Period End",                str(period_end)),
        ("Prepared By",               prepared_by or "—"),
        ("Client Type",               client_type),
        ("Annual Turnover (₹ Cr)",    f"{annual_turnover:,.2f}" if annual_turnover else "—"),
        ("Net Worth (₹ Cr)",          f"{net_worth:,.2f}" if net_worth else "—"),
        ("Repo Rate (%)",             f"{repo_rate:.2f}"),
    ]
    if is_nbfc:
        params_rows += [
            ("Tier I Capital (₹ Cr)", f"{tier1_capital:,.2f}" if tier1_capital else "—"),
            ("Owned Funds (₹ Cr)",    f"{owned_funds:,.2f}" if owned_funds else "—"),
        ]
    st.dataframe(
        pd.DataFrame(params_rows, columns=["Parameter", "Value"]),
        use_container_width=True, hide_index=True,
    )

    # ── File name preview ─────────────────────────────────────────────────────
    st.markdown("---")
    run_date    = datetime.today().strftime(config.DATE_FORMAT)
    safe_client = (client_name or "Client").replace(" ", "").replace("/", "-")[:20]
    safe_fy     = (financial_year or "FY").replace(" ", "").replace("/", "-")[:10]
    file_name   = f"{config.OUTPUT_PREFIX}{safe_client}_{safe_fy}_{run_date}.xlsx"
    st.caption(f"Output file will be named: **{file_name}**")

    # ── Download button ───────────────────────────────────────────────────────
    if analysis_done:
        try:
            from utils.excel_exporter import generate_workpaper
            with st.spinner("Building Excel workpaper…"):
                wb_bytes = generate_workpaper(results, client_params)

            st.download_button(
                label="📥  Download Excel Workpaper",
                data=wb_bytes,
                file_name=file_name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                type="primary",
                use_container_width=True,
            )
            st.success(
                f"Workpaper ready — {len(wb_bytes)/1024:.0f} KB. "
                "Click the button above to download."
            )
        except Exception as e:
            st.error(f"Error generating workpaper: {e}")
            st.exception(e)
    else:
        st.button(
            "📥  Download Excel Workpaper",
            type="primary",
            use_container_width=True,
            disabled=True,
            help="Run the full analysis first to enable download.",
        )
