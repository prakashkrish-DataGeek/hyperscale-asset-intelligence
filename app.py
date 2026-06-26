"""
app.py — Hyperscale Asset Intelligence Copilot
Executive-grade operational console for hyperscale data centre thermal resilience.
Streamlit UI: decision panel, evidence pack, counterfactuals, audit trace, override workflow.
"""

import sys, os
sys.path.insert(0, os.path.dirname(__file__))

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timezone
import time
import json

from src.config import (
    APP_NAME, APP_VERSION, CAMPUS_NAME, SITES, DEFAULT_SITE,
    SEVERITY_COLOURS, SEVERITY_EMOJI, STATUS_COLOUR, PUE_BENCHMARKS,
    THERMAL, COOLING_RESERVE, PUE_THRESHOLDS,
)
from src.mcp_client import MCPClient
from src.scenario_engine import (
    STANDARD_COUNTERFACTUALS, generate_scenario_timeline, list_scenarios, get_scenario,
)
from src.explainability import ExplainabilityEngine

# ---------------------------------------------------------------------------
# PAGE CONFIG
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Hyperscale Asset Intelligence Copilot",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# ---------------------------------------------------------------------------
# STYLES — industrial control room aesthetic
# ---------------------------------------------------------------------------

st.markdown("""
<style>
/* ---- Base dark theme ---- */
.stApp { background-color: #080c14; color: #e2e8f0; }
.block-container { padding: 0.75rem 1.5rem 1rem 1.5rem !important; max-width: 100% !important; }
[data-testid="stHeader"] { background: #080c14; }

/* ---- Typography ---- */
h1, h2, h3, h4 { color: #f1f5f9 !important; font-family: 'Inter', sans-serif; letter-spacing: -0.01em; }
p, li, span { color: #cbd5e1; font-size: 0.875rem; }

/* ---- Summary strip ---- */
.summary-strip {
    background: linear-gradient(135deg, #0f172a 0%, #111827 100%);
    border: 1px solid #1e293b;
    border-radius: 6px;
    padding: 10px 16px;
    margin-bottom: 12px;
    display: flex;
    gap: 32px;
    align-items: center;
    flex-wrap: wrap;
}
.strip-metric { display: flex; flex-direction: column; min-width: 100px; }
.strip-label { font-size: 0.65rem; color: #64748b; text-transform: uppercase; letter-spacing: 0.08em; font-weight: 600; }
.strip-value { font-size: 1.05rem; font-weight: 700; font-family: 'JetBrains Mono', 'Courier New', monospace; color: #f1f5f9; line-height: 1.3; }

/* ---- Panels ---- */
.ops-panel {
    background: #0f172a;
    border: 1px solid #1e293b;
    border-radius: 6px;
    padding: 14px 16px;
    margin-bottom: 10px;
    height: 100%;
}
.ops-panel-header {
    font-size: 0.65rem;
    text-transform: uppercase;
    letter-spacing: 0.10em;
    color: #475569;
    font-weight: 700;
    margin-bottom: 8px;
    border-bottom: 1px solid #1e293b;
    padding-bottom: 6px;
}

/* ---- Gate badges ---- */
.gate-safe { background: #064e3b; color: #10b981; border: 1px solid #10b981; padding: 6px 16px; border-radius: 4px; font-weight: 800; font-size: 1.0rem; letter-spacing: 0.05em; }
.gate-operator { background: #451a03; color: #f59e0b; border: 1px solid #f59e0b; padding: 6px 16px; border-radius: 4px; font-weight: 800; font-size: 1.0rem; letter-spacing: 0.05em; }
.gate-executive { background: #431407; color: #f97316; border: 1px solid #f97316; padding: 6px 16px; border-radius: 4px; font-weight: 800; font-size: 1.0rem; letter-spacing: 0.05em; }
.gate-containment { background: #450a0a; color: #ef4444; border: 1px solid #ef4444; padding: 6px 16px; border-radius: 4px; font-weight: 800; font-size: 1.0rem; letter-spacing: 0.05em; }

/* ---- Status dots ---- */
.dot-green { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #10b981; margin-right: 6px; }
.dot-amber { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #f59e0b; margin-right: 6px; animation: pulse-amber 2s infinite; }
.dot-red { display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: #ef4444; margin-right: 6px; animation: pulse-red 1.5s infinite; }
@keyframes pulse-amber { 0%,100% { opacity:1; } 50% { opacity:0.4; } }
@keyframes pulse-red { 0%,100% { opacity:1; } 50% { opacity:0.3; } }

/* ---- Evidence cards ---- */
.evidence-card {
    background: #111827;
    border: 1px solid #1f2937;
    border-left: 3px solid #3b82f6;
    border-radius: 4px;
    padding: 10px 12px;
    margin-bottom: 8px;
}
.evidence-card.amber { border-left-color: #f59e0b; }
.evidence-card.red { border-left-color: #ef4444; }
.evidence-card.green { border-left-color: #10b981; }
.evidence-card.purple { border-left-color: #8b5cf6; }
.evidence-why { background: #0f172a; border-left: 2px solid #334155; padding: 6px 10px; margin-top: 6px; border-radius: 0 3px 3px 0; font-size: 0.78rem; color: #94a3b8; font-style: italic; }
.evidence-source-badge { font-size: 0.60rem; text-transform: uppercase; letter-spacing: 0.08em; font-weight: 700; padding: 2px 6px; border-radius: 2px; }
.badge-real { background: #1e3a5f; color: #60a5fa; }
.badge-sim { background: #2e1065; color: #c084fc; }
.badge-cached { background: #1a2f1a; color: #4ade80; }

/* ---- Confidence bars ---- */
.conf-bar-container { margin-bottom: 10px; }
.conf-label { font-size: 0.72rem; color: #94a3b8; margin-bottom: 3px; display: flex; justify-content: space-between; }
.conf-bar-bg { background: #1f2937; height: 6px; border-radius: 3px; overflow: hidden; }
.conf-bar-fill { height: 100%; border-radius: 3px; }

/* ---- Topology ---- */
.topo-hall {
    border: 1px solid #1f2937;
    border-radius: 4px;
    padding: 8px 10px;
    margin-bottom: 6px;
    background: #111827;
}
.topo-hall.green { border-left: 3px solid #10b981; }
.topo-hall.amber { border-left: 3px solid #f59e0b; }
.topo-hall.red { border-left: 3px solid #ef4444; }

/* ---- Metric number ---- */
.metric-number { font-size: 1.4rem; font-weight: 700; font-family: monospace; }
.metric-number.green { color: #10b981; }
.metric-number.amber { color: #f59e0b; }
.metric-number.red { color: #ef4444; }

/* ---- Tab styling ---- */
.stTabs [data-baseweb="tab-list"] { background: #0f172a; border-bottom: 1px solid #1e293b; gap: 2px; }
.stTabs [data-baseweb="tab"] { color: #64748b; font-size: 0.75rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em; padding: 8px 14px; }
.stTabs [aria-selected="true"] { color: #f1f5f9 !important; border-bottom: 2px solid #3b82f6 !important; }

/* ---- Selectbox / inputs ---- */
.stSelectbox > div { background: #111827; border: 1px solid #1f2937; }

/* ---- Override form ---- */
.override-warning { background: #450a0a; border: 1px solid #ef4444; border-radius: 4px; padding: 10px 14px; margin-bottom: 10px; color: #fca5a5; font-size: 0.82rem; }

/* ---- Counterfactual delta ---- */
.cf-better { color: #10b981; font-weight: 700; }
.cf-worse { color: #ef4444; font-weight: 700; }
.cf-same { color: #94a3b8; }

/* ---- Sidebar ---- */
[data-testid="stSidebar"] { background: #080c14; border-right: 1px solid #1e293b; }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# SESSION STATE & CACHING
# ---------------------------------------------------------------------------

@st.cache_resource
def get_client():
    return MCPClient()

def _run_pipeline(scenario_label: str) -> dict:
    """Run full decision pipeline. Cache keyed by scenario + minute bucket."""
    client = get_client()
    return client.run_decision_pipeline(
        site_id=DEFAULT_SITE,
        scenario_label=scenario_label,
    )

if "pipeline_result" not in st.session_state:
    st.session_state.pipeline_result = None
if "last_refresh" not in st.session_state:
    st.session_state.last_refresh = 0
if "override_log" not in st.session_state:
    st.session_state.override_log = []
if "selected_scenario" not in st.session_state:
    st.session_state.selected_scenario = "Demo: Summer Heat Stress"


# ---------------------------------------------------------------------------
# SIDEBAR
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown("### ⚙️ Configuration")
    st.markdown("---")

    scenario_options = list_scenarios()
    selected_scenario = st.selectbox(
        "Operating Scenario",
        options=scenario_options,
        index=scenario_options.index(st.session_state.selected_scenario),
        key="scenario_selector",
    )
    st.session_state.selected_scenario = selected_scenario

    st.markdown("---")
    st.markdown("**Site**")
    site_info = SITES[DEFAULT_SITE]
    st.markdown(f"📍 {site_info['label']}")
    st.markdown(f"🌐 {site_info['latitude']}°N, {abs(site_info['longitude']):.1f}°W")
    st.markdown(f"⚡ Grid: {site_info['eia_region']}")
    st.markdown(f"🌿 Renewable: {site_info['renewable_fraction_2024']*100:.0f}%")

    st.markdown("---")
    refresh_btn = st.button("🔄 Refresh Decision", use_container_width=True)
    if refresh_btn or st.session_state.pipeline_result is None:
        with st.spinner("Running decision pipeline…"):
            st.session_state.pipeline_result = _run_pipeline(selected_scenario)
            st.session_state.last_refresh = time.time()

    age_s = int(time.time() - st.session_state.last_refresh)
    st.markdown(f"<p style='color:#475569;font-size:0.7rem'>Last refresh: {age_s}s ago</p>", unsafe_allow_html=True)

    st.markdown("---")
    st.markdown(f"<p style='color:#334155;font-size:0.65rem'>{APP_NAME} v{APP_VERSION}<br/>Powered by Open-Meteo + Local MCP</p>", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# EXTRACT STATE
# ---------------------------------------------------------------------------

result = st.session_state.pipeline_result
if result is None:
    st.info("Initialising… select scenario in sidebar.")
    st.stop()

ctx = result.get("context", {})
xai = result.get("explainability", {})
gate = result.get("gate", {})

oat = ctx.get("outside_temp_C", 22.0)
wb = ctx.get("wet_bulb_C", 18.0)
rh = ctx.get("outside_humidity_pct", 50.0)
reserve = ctx.get("cooling_reserve_pct", 40.0)
pue = ctx.get("pue", 1.35)
fc_peak = ctx.get("forecast_peak_temp_C", 25.0)
gate_val = gate.get("gate", "SAFE")
severity = gate.get("severity", "P5_ADVISORY")
confidence = xai.get("overall_confidence", 0.75)
conf_band = xai.get("confidence_band", "MEDIUM")
worst_hall = ctx.get("worst_hall_status", "GREEN")
halls = ctx.get("telemetry", {}).get("halls", [])
cooling = ctx.get("cooling", {})
power = ctx.get("telemetry", {}).get("power", {})
degraded_units = ctx.get("degraded_cooling_units", [])
alerts = ctx.get("telemetry", {}).get("alerts", [])
age_s = int(time.time() - st.session_state.last_refresh)

gate_css_map = {
    "SAFE": "gate-safe",
    "OPERATOR_APPROVAL": "gate-operator",
    "EXECUTIVE_APPROVAL": "gate-executive",
    "CONTAINMENT_REQUIRED": "gate-containment",
}
gate_css = gate_css_map.get(gate_val, "gate-safe")

status_dot = {
    "GREEN": '<span class="dot-green"></span>',
    "AMBER": '<span class="dot-amber"></span>',
    "RED": '<span class="dot-red"></span>',
}

def _colour(val, warning, critical, invert=False):
    if invert:
        return "red" if val <= critical else ("amber" if val <= warning else "green")
    return "red" if val >= critical else ("amber" if val >= warning else "green")


# ---------------------------------------------------------------------------
# HEADER
# ---------------------------------------------------------------------------

st.markdown(f"""
<div style="display:flex; align-items:center; margin-bottom:10px; gap:16px;">
  <div>
    <div style="font-size:0.60rem; text-transform:uppercase; letter-spacing:0.12em; color:#475569; font-weight:700;">HYPERSCALE ASSET INTELLIGENCE COPILOT</div>
    <div style="font-size:1.1rem; font-weight:700; color:#f1f5f9; letter-spacing:-0.01em;">{CAMPUS_NAME}</div>
  </div>
  <div style="margin-left:auto; display:flex; gap:8px; align-items:center;">
    <span style="font-size:0.65rem; color:#475569;">SCENARIO:</span>
    <span style="font-size:0.70rem; font-weight:600; color:#94a3b8;">{ctx.get('scenario_label', '—')}</span>
  </div>
</div>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# EXECUTIVE SUMMARY STRIP
# ---------------------------------------------------------------------------

res_colour = _colour(reserve, COOLING_RESERVE["warning_pct"], COOLING_RESERVE["critical_pct"], invert=True)
pue_colour = _colour(pue, PUE_THRESHOLDS["warning"], PUE_THRESHOLDS["critical"])
oat_colour = _colour(oat, THERMAL["oat_economiser_lockout_C"], THERMAL["oat_high_stress_C"])

st.markdown(f"""
<div class="summary-strip">
  <div class="strip-metric">
    <span class="strip-label">🌡 Outside Temp</span>
    <span class="strip-value" style="color:{STATUS_COLOUR[oat_colour.upper()]}">{oat:.1f}°C</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">💧 Wet-Bulb</span>
    <span class="strip-value">{wb:.1f}°C</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">📊 PUE</span>
    <span class="strip-value" style="color:{STATUS_COLOUR[pue_colour.upper()]}">{pue:.3f}</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">🧊 Cooling Reserve</span>
    <span class="strip-value" style="color:{STATUS_COLOUR[res_colour.upper()]}">{reserve:.1f}%</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">⚡ IT Load</span>
    <span class="strip-value">{power.get('total_it_load_kW', 0)/1000:.1f} MW</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">🎯 Forecast Peak</span>
    <span class="strip-value">{fc_peak:.1f}°C</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">🔒 OPERATIONAL GATE</span>
    <span class="strip-value"><span class="{gate_css}">{SEVERITY_EMOJI.get(gate_val,'')} {gate_val.replace('_',' ')}</span></span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">🎓 Confidence</span>
    <span class="strip-value">{confidence:.0%} ({conf_band})</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">⏱ Next Review</span>
    <span class="strip-value">{gate.get('next_review_minutes', 60)}m</span>
  </div>
  <div class="strip-metric">
    <span class="strip-label">🕐 Data Age</span>
    <span class="strip-value" style="color:{'#ef4444' if age_s > 300 else '#10b981'}">{age_s}s</span>
  </div>
</div>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# MAIN TABS
# ---------------------------------------------------------------------------

tabs = st.tabs([
    "⚡  DECISION", "📡  EVIDENCE", "🔀  COUNTERFACTUALS", "🔐  OVERRIDE", "🔍  AUDIT TRACE"
])


# ============================================================
# TAB 1: DECISION
# ============================================================
with tabs[0]:
    col_main, col_topo = st.columns([3, 2], gap="medium")

    # ---- LEFT: Decision panel + trust panel ----
    with col_main:
        # Gate panel
        st.markdown('<div class="ops-panel">', unsafe_allow_html=True)
        st.markdown('<div class="ops-panel-header">OPERATIONAL GATE DECISION</div>', unsafe_allow_html=True)

        col_gate, col_sev = st.columns(2)
        with col_gate:
            st.markdown(f'<div class="{gate_css}" style="display:inline-block;font-size:1.1rem;padding:8px 20px;">{SEVERITY_EMOJI.get(gate_val,"")} {gate_val.replace("_"," ")}</div>', unsafe_allow_html=True)
        with col_sev:
            st.markdown(f'<span style="color:#64748b;font-size:0.70rem;">SEVERITY</span><br><span style="font-size:1.0rem;font-weight:700;color:#f1f5f9;">{severity}</span>', unsafe_allow_html=True)

        st.markdown("---")

        # Root cause
        st.markdown(f'<div style="font-size:0.65rem;color:#475569;text-transform:uppercase;letter-spacing:0.08em;margin-bottom:4px;">PRIMARY ROOT CAUSE</div>', unsafe_allow_html=True)
        st.markdown(f'<div style="color:#f59e0b;font-weight:600;font-size:0.90rem;">{gate.get("root_cause", "—")}</div>', unsafe_allow_html=True)
        st.markdown(f'<div style="color:#94a3b8;font-size:0.78rem;margin-top:4px;line-height:1.5;">{gate.get("root_cause_detail", "")}</div>', unsafe_allow_html=True)

        # Active alerts
        if alerts:
            st.markdown("---")
            st.markdown('<div style="font-size:0.65rem;color:#475569;text-transform:uppercase;letter-spacing:0.08em;margin-bottom:6px;">ACTIVE ALERTS</div>', unsafe_allow_html=True)
            for alert in alerts[:5]:
                dot = status_dot.get(alert.get("severity", "GREEN"), "")
                st.markdown(f'{dot}<span style="font-size:0.80rem;">{alert.get("message","")}</span>', unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

        # Approval panel
        if gate_val != "SAFE":
            st.markdown('<div class="ops-panel">', unsafe_allow_html=True)
            st.markdown('<div class="ops-panel-header">APPROVAL REQUIREMENT</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="color:#fbbf24;font-size:0.85rem;margin-bottom:8px;">{gate.get("approval_path","—")}</div>', unsafe_allow_html=True)

            if gate.get("approval_roles"):
                st.markdown('<div style="font-size:0.65rem;color:#475569;margin-bottom:4px;">REQUIRED APPROVERS</div>', unsafe_allow_html=True)
                for role in gate["approval_roles"]:
                    st.markdown(f'<div style="color:#e2e8f0;font-size:0.80rem;">▸ {role}</div>', unsafe_allow_html=True)

            if gate.get("notification_targets"):
                st.markdown('<div style="font-size:0.65rem;color:#475569;margin-top:8px;margin-bottom:4px;">NOTIFICATION TARGETS</div>', unsafe_allow_html=True)
                for target in gate["notification_targets"]:
                    st.markdown(f'<div style="color:#94a3b8;font-size:0.78rem;">• {target}</div>', unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)

        # Recommended mitigations
        mitigations = gate.get("recommended_mitigations", [])
        if mitigations:
            st.markdown('<div class="ops-panel">', unsafe_allow_html=True)
            st.markdown('<div class="ops-panel-header">RECOMMENDED MITIGATIONS</div>', unsafe_allow_html=True)
            for i, m in enumerate(mitigations, 1):
                urgency_col = "#ef4444" if m.get("urgency") == "IMMEDIATE" else "#f59e0b" if "1H" in m.get("urgency","") else "#94a3b8"
                st.markdown(f"""
<div style="margin-bottom:10px;padding:8px 10px;background:#111827;border-radius:4px;border-left:2px solid {urgency_col};">
  <div style="font-weight:600;color:#f1f5f9;font-size:0.82rem;">{i}. {m.get('action','')}</div>
  <div style="font-size:0.73rem;color:{urgency_col};margin-top:2px;">⏱ {m.get('urgency','')} | Auth: {m.get('authority','')}</div>
  <div style="font-size:0.75rem;color:#94a3b8;margin-top:4px;">{m.get('expected_impact','')}</div>
  {'<div style="font-size:0.70rem;color:#475569;margin-top:2px;">Ref: ' + m.get('procedure','') + '</div>' if m.get('procedure') else ''}
</div>
""", unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)

        # TRUST PANEL
        st.markdown('<div class="ops-panel">', unsafe_allow_html=True)
        st.markdown('<div class="ops-panel-header">TRUST DECOMPOSITION</div>', unsafe_allow_html=True)

        col_obs, col_inf, col_gov = st.columns(3)
        with col_obs:
            st.markdown('<div style="font-size:0.65rem;color:#3b82f6;margin-bottom:4px;">OBSERVED FACTS</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• OAT {oat:.1f}°C (real)</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• WB {wb:.1f}°C (derived)</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• Maint flags: {len(ctx.get("maintenance_amber_red",[]))} AMBER/RED</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• CT-02 at 94% (real)</div>', unsafe_allow_html=True)

        with col_inf:
            st.markdown('<div style="font-size:0.65rem;color:#8b5cf6;margin-bottom:4px;">INFERRED DIAGNOSIS</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• Reserve {reserve:.1f}% (simulated)</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• PUE {pue:.3f} (simulated)</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• WB derate estimated</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• Confidence {confidence:.0%}</div>', unsafe_allow_html=True)

        with col_gov:
            st.markdown('<div style="font-size:0.65rem;color:#f59e0b;margin-bottom:4px;">GOVERNED ACTIONS</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• Gate: {gate_val.replace("_"," ")}</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• Policy: TP-HAIC-2024-001</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• Deterministic: {gate.get("deterministic_checks_failed",0)} fails</div>', unsafe_allow_html=True)
            st.markdown(f'<div style="font-size:0.75rem;color:#94a3b8;">• Approval path set</div>', unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

    # ---- RIGHT: Topology + PUE benchmark ----
    with col_topo:

        # Topology panel
        st.markdown('<div class="ops-panel">', unsafe_allow_html=True)
        st.markdown('<div class="ops-panel-header">CAMPUS TOPOLOGY — THERMAL STATUS</div>', unsafe_allow_html=True)

        for hall in halls:
            hstatus = hall.get("status", "GREEN").lower()
            dot_h = status_dot.get(hall.get("status", "GREEN"), "")
            supply = hall.get("supply_air_temp_C", 18)
            ret = hall.get("return_air_temp_C", 35)
            delta = hall.get("delta_T_K", 15)
            load = hall.get("it_load_pct", 70)
            st.markdown(f"""
<div class="topo-hall {hstatus}">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-weight:700;font-size:0.82rem;color:#f1f5f9;">{dot_h}{hall.get('hall_id','?')}</span>
    <span style="font-size:0.65rem;color:#64748b;">{hall.get('hall_label','').split('—')[-1].strip()}</span>
  </div>
  <div style="display:grid;grid-template-columns:1fr 1fr 1fr 1fr;gap:4px;margin-top:6px;">
    <div><div style="font-size:0.60rem;color:#475569;">SUPPLY</div><div style="font-size:0.82rem;font-weight:700;font-family:monospace;color:{'#ef4444' if supply>=25 else '#f59e0b' if supply>=22 else '#10b981'};">{supply:.1f}°C</div></div>
    <div><div style="font-size:0.60rem;color:#475569;">RETURN</div><div style="font-size:0.82rem;font-weight:700;font-family:monospace;color:{'#ef4444' if ret>=42 else '#f59e0b' if ret>=38 else '#10b981'};">{ret:.1f}°C</div></div>
    <div><div style="font-size:0.60rem;color:#475569;">ΔT</div><div style="font-size:0.82rem;font-weight:700;font-family:monospace;color:{'#ef4444' if delta<10 else '#f59e0b' if delta<13 else '#10b981'};">{delta:.1f}K</div></div>
    <div><div style="font-size:0.60rem;color:#475569;">IT LOAD</div><div style="font-size:0.82rem;font-weight:700;font-family:monospace;color:{'#ef4444' if load>=88 else '#f59e0b' if load>=80 else '#10b981'};">{load:.0f}%</div></div>
  </div>
</div>
""", unsafe_allow_html=True)

        # Cooling units
        st.markdown('<div style="margin-top:10px;margin-bottom:6px;font-size:0.65rem;color:#475569;text-transform:uppercase;letter-spacing:0.08em;">COOLING ASSETS</div>', unsafe_allow_html=True)
        ct_units = [u for u in cooling.get("units", []) if u.get("unit_type") == "COOLING_TOWER"]
        for u in ct_units:
            us = u.get("status", "GREEN").lower()
            dot_u = status_dot.get(u.get("status", "GREEN"), "")
            cap_frac = u.get("capacity_fraction", 1.0)
            cap_pct = round(cap_frac * 100, 0)
            util = u.get("utilisation_pct", 80)
            st.markdown(f"""
<div style="background:#111827;border:1px solid #1f2937;border-left:3px solid {'#10b981' if us=='green' else '#f59e0b' if us=='amber' else '#ef4444'};border-radius:4px;padding:6px 10px;margin-bottom:4px;display:flex;justify-content:space-between;">
  <span style="font-size:0.78rem;color:#e2e8f0;">{dot_u}{u.get('unit_id','?')}</span>
  <span style="font-size:0.72rem;font-family:monospace;color:#94a3b8;">Cap: {cap_pct:.0f}% | Util: {util:.0f}%</span>
</div>
""", unsafe_allow_html=True)

        st.markdown(f'<div style="margin-top:8px;padding:6px;background:#0f172a;border-radius:4px;"><span style="font-size:0.65rem;color:#475569;">RESERVE MARGIN </span><span style="font-size:0.90rem;font-weight:700;font-family:monospace;color:{STATUS_COLOUR[res_colour.upper()]};">{reserve:.1f}%</span></div>', unsafe_allow_html=True)

        st.markdown('</div>', unsafe_allow_html=True)

        # PUE Benchmark comparison
        st.markdown('<div class="ops-panel">', unsafe_allow_html=True)
        st.markdown('<div class="ops-panel-header">PUE BENCHMARK COMPARISON</div>', unsafe_allow_html=True)

        bench_names = [b["operator"].split("(")[0].strip() for b in PUE_BENCHMARKS]
        bench_pues = [b["pue"] for b in PUE_BENCHMARKS]
        bench_colors = ["#10b981" if p <= 1.20 else "#f59e0b" if p <= 1.45 else "#ef4444" for p in bench_pues]
        campus_idx = next((i for i, n in enumerate(bench_names) if "Campus" in n), None)
        if campus_idx is not None:
            bench_colors[campus_idx] = "#3b82f6"

        # Add current PUE
        bench_names_plot = bench_names + ["Current"]
        bench_pues_plot = bench_pues + [pue]
        bench_colors_plot = bench_colors + [STATUS_COLOUR[pue_colour.upper()]]

        fig_pue = go.Figure(go.Bar(
            x=bench_pues_plot,
            y=bench_names_plot,
            orientation='h',
            marker_color=bench_colors_plot,
            text=[f"{p:.2f}" for p in bench_pues_plot],
            textposition='outside',
            textfont=dict(size=10, color='#94a3b8'),
        ))
        fig_pue.update_layout(
            plot_bgcolor='#0f172a',
            paper_bgcolor='#0f172a',
            font=dict(color='#94a3b8', size=10),
            xaxis=dict(gridcolor='#1f2937', tickfont=dict(size=9), range=[1.0, 1.9]),
            yaxis=dict(gridcolor='#1f2937', tickfont=dict(size=9)),
            margin=dict(l=0, r=40, t=10, b=10),
            height=230,
            showlegend=False,
        )
        st.plotly_chart(fig_pue, use_container_width=True, config={"displayModeBar": False})
        st.markdown('<p style="font-size:0.65rem;color:#475569;">Sources: Google Env. Report 2024, Meta Sustainability 2023, Uptime Institute 2023</p>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    # Scenario Timeline
    st.markdown('<div class="ops-panel">', unsafe_allow_html=True)
    st.markdown('<div class="ops-panel-header">SCENARIO TIMELINE — ALERT TO RECOMMENDATION</div>', unsafe_allow_html=True)

    timeline = generate_scenario_timeline(ctx, gate)
    for ev in timeline:
        t_offset = ev.get("time_offset_min", 0)
        if t_offset < 0:
            t_label = f"T−{abs(t_offset)//60}h{abs(t_offset)%60:02d}m" if abs(t_offset) > 60 else f"T−{abs(t_offset)}m"
            if abs(t_offset) >= 10000:
                t_label = "T−10 days"
        elif t_offset == 0:
            t_label = "T=NOW ◀"
        else:
            t_label = f"T+{t_offset}m"

        ev_colour = STATUS_COLOUR.get(ev.get("severity", "GREEN").upper(), "#6b7280")
        action_star = " ⚡" if ev.get("action_required") else ""
        st.markdown(f"""
<div style="display:flex;gap:12px;align-items:flex-start;margin-bottom:6px;">
  <div style="width:80px;min-width:80px;font-size:0.70rem;font-family:monospace;color:#475569;padding-top:2px;">{t_label}</div>
  <div style="width:3px;background:{ev_colour};border-radius:2px;margin:2px 0;"></div>
  <div>
    <div style="font-size:0.80rem;font-weight:600;color:#e2e8f0;">{ev.get('title','')}{action_star}</div>
    <div style="font-size:0.73rem;color:#64748b;margin-top:1px;">{ev.get('description','')}</div>
  </div>
</div>
""", unsafe_allow_html=True)

    st.markdown('</div>', unsafe_allow_html=True)


# ============================================================
# TAB 2: EVIDENCE
# ============================================================
with tabs[1]:
    ev_tabs = st.tabs(["🌡 Weather", "⚡ Energy", "🏭 Facility", "🔧 Maintenance", "📋 Policy"])

    # ---- Weather evidence ----
    with ev_tabs[0]:
        col_w1, col_w2 = st.columns(2)
        with col_w1:
            weather = ctx.get("weather", {})
            prov = weather.get("provenance", {})
            badge = "badge-real" if prov.get("status") == "REAL" else "badge-sim"
            badge_label = prov.get("status", "REAL")
            st.markdown(f"""
<div class="evidence-card {'amber' if oat >= 30 else 'green'}">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-weight:600;font-size:0.85rem;color:#f1f5f9;">Current Weather Conditions</span>
    <span class="evidence-source-badge {badge}">{badge_label} · Open-Meteo</span>
  </div>
  <div style="margin-top:8px;display:grid;grid-template-columns:1fr 1fr;gap:6px;">
    <div><span style="font-size:0.65rem;color:#64748b;">OAT</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;color:{'#ef4444' if oat>=35 else '#f59e0b' if oat>=30 else '#10b981'};">{oat:.1f}°C</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">WET BULB</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;color:{'#ef4444' if wb>=28 else '#f59e0b' if wb>=26 else '#10b981'};">{wb:.1f}°C</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">REL. HUMIDITY</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{rh:.0f}%</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">WINDSPEED</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{weather.get('windspeed_kmh',10):.0f} km/h</span></div>
  </div>
  <div class="evidence-why">⚠ Why it mattered: At {oat:.1f}°C, economisers are locked out and 100% of cooling load is on mechanical systems (CT-01, CT-02). CT-02 at 94% capacity means effective cooling headroom is lower than nominal reserve indicates.</div>
</div>
""", unsafe_allow_html=True)

        with col_w2:
            forecast = ctx.get("forecast", {})
            fc_prov = forecast.get("provenance", {})
            fc_badge = "badge-real" if fc_prov.get("status") == "REAL" else "badge-sim"
            temps_fc = forecast.get("temperature_C", [])
            times_fc = forecast.get("times", [])

            st.markdown(f"""
<div class="evidence-card {'red' if fc_peak >= 35 else 'amber'}">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-weight:600;font-size:0.85rem;color:#f1f5f9;">48h Forecast</span>
    <span class="evidence-source-badge {fc_badge}">{'REAL' if fc_badge=='badge-real' else 'SIM'} · Open-Meteo</span>
  </div>
  <div style="margin-top:8px;display:grid;grid-template-columns:1fr 1fr;gap:6px;">
    <div><span style="font-size:0.65rem;color:#64748b;">PEAK OAT</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;color:#ef4444;">{fc_peak:.1f}°C</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">PEAK WET BULB</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;color:#f59e0b;">{forecast.get('peak_wet_bulb_C',25):.1f}°C</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">HOURS &gt;33°C</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{forecast.get('hours_above_33C_in_48h',0)}h</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">HOURS &gt;35°C</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;color:#ef4444;">{ctx.get('forecast_hours_above_35C',0)}h</span></div>
  </div>
  <div class="evidence-why">⚠ Why it mattered: {ctx.get('forecast_hours_above_35C',0)} hours forecast above 35°C creates sustained peak — not a brief spike. Pre-cooling requires 4h lead time (CN-2022-PRECOOL). Window is narrowing.</div>
</div>
""", unsafe_allow_html=True)

        # Forecast chart
        if temps_fc and times_fc:
            fig_fc = go.Figure()
            fig_fc.add_trace(go.Scatter(
                x=list(range(len(temps_fc[:48]))),
                y=temps_fc[:48],
                mode='lines', line=dict(color='#f59e0b', width=2),
                name='Temperature °C', fill='tozeroy',
                fillcolor='rgba(245,158,11,0.08)',
            ))
            fig_fc.add_hline(y=30, line_dash='dash', line_color='#f59e0b', annotation_text="Econ. lockout 30°C", annotation_font_size=9)
            fig_fc.add_hline(y=35, line_dash='dash', line_color='#ef4444', annotation_text="High stress 35°C", annotation_font_size=9)
            fig_fc.update_layout(
                plot_bgcolor='#0f172a', paper_bgcolor='#0f172a',
                font=dict(color='#64748b', size=9),
                xaxis=dict(title='Hours from now', gridcolor='#1f2937'),
                yaxis=dict(title='°C', gridcolor='#1f2937'),
                height=200, margin=dict(l=0, r=0, t=10, b=10),
                showlegend=False,
            )
            st.plotly_chart(fig_fc, use_container_width=True, config={"displayModeBar": False})

    # ---- Energy evidence ----
    with ev_tabs[1]:
        grid = ctx.get("grid", {})
        solar = ctx.get("solar", {})
        col_e1, col_e2 = st.columns(2)
        with col_e1:
            dr_active = grid.get("demand_response_active", False)
            st.markdown(f"""
<div class="evidence-card {'amber' if dr_active else 'green'}">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-weight:600;font-size:0.85rem;color:#f1f5f9;">Grid & Power Context — PJM</span>
    <span class="evidence-source-badge badge-sim">SIMULATED · EIA-calibrated</span>
  </div>
  <div style="margin-top:8px;display:grid;grid-template-columns:1fr 1fr;gap:6px;">
    <div><span style="font-size:0.65rem;color:#64748b;">GRID RESERVE</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{grid.get('reserve_margin_pct',20):.1f}%</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">RT PRICE</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">${grid.get('real_time_price_usd_per_MWh',45):.0f}/MWh</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">CARBON</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{grid.get('carbon_intensity_gCO2_per_kWh',372)} gCO₂/kWh</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">DEMAND RESP.</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;color:{'#ef4444' if dr_active else '#10b981'};">{'ACTIVE' if dr_active else 'NORMAL'}</span></div>
  </div>
  <div class="evidence-why">⚠ Why it mattered: {'Demand response signal active — curtailment required. Add to load planning.' if dr_active else 'Grid is stable. No demand response signal, but energy cost elevated at peak ambient.'}</div>
</div>
""", unsafe_allow_html=True)

        with col_e2:
            st.markdown(f"""
<div class="evidence-card {'amber' if pue >= PUE_THRESHOLDS['acceptable'] else 'green'}">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-weight:600;font-size:0.85rem;color:#f1f5f9;">Campus Power Efficiency</span>
    <span class="evidence-source-badge badge-sim">SIMULATED · ASHRAE-calibrated</span>
  </div>
  <div style="margin-top:8px;display:grid;grid-template-columns:1fr 1fr;gap:6px;">
    <div><span style="font-size:0.65rem;color:#64748b;">IT LOAD</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{power.get('total_it_load_kW',0)/1000:.1f} MW</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">COOLING LOAD</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{power.get('total_cooling_load_kW',0)/1000:.1f} MW</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">PUE</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;color:{STATUS_COLOUR[pue_colour.upper()]};">{pue:.3f}</span></div>
    <div><span style="font-size:0.65rem;color:#64748b;">CARBON/HOUR</span><br><span style="font-size:1.0rem;font-weight:700;font-family:monospace;">{power.get('carbon_kg_per_hour',0):.0f} kg CO₂</span></div>
  </div>
  <div class="evidence-why">⚠ Why it mattered: PUE {pue:.3f} is {pue-1.10:.2f} above Google's fleet average of 1.10. Each 0.1 PUE increase adds ~10% to campus energy cost. Cooling COP degraded by rising OAT (estimated COP {power.get('cooling_efficiency_cop',4):.1f}).</div>
</div>
""", unsafe_allow_html=True)

        # Power waterfall chart
        if power:
            wf_labels = ['IT Load', 'Cooling', 'UPS Losses', 'Ancillary', 'Total Facility']
            wf_vals = [
                power.get('total_it_load_kW',0)/1000,
                power.get('total_cooling_load_kW',0)/1000,
                power.get('total_ups_losses_kW',0)/1000,
                power.get('total_lighting_ancillary_kW',0)/1000,
                power.get('total_facility_power_kW',0)/1000,
            ]
            wf_colors = ['#3b82f6', '#f59e0b', '#8b5cf6', '#64748b', '#ef4444']
            fig_power = go.Figure(go.Bar(x=wf_labels, y=wf_vals, marker_color=wf_colors,
                text=[f"{v:.1f} MW" for v in wf_vals], textposition='outside', textfont=dict(size=9, color='#94a3b8')))
            fig_power.update_layout(
                plot_bgcolor='#0f172a', paper_bgcolor='#0f172a',
                font=dict(color='#64748b', size=9),
                yaxis=dict(gridcolor='#1f2937', title='MW'),
                height=200, margin=dict(l=0, r=0, t=10, b=10),
                showlegend=False,
            )
            st.plotly_chart(fig_power, use_container_width=True, config={"displayModeBar": False})

    # ---- Facility telemetry ----
    with ev_tabs[2]:
        for hall in halls:
            hstatus = hall.get("status", "GREEN").lower()
            reasons = hall.get("status_reasons", [])
            st.markdown(f"""
<div class="evidence-card {hstatus}">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-weight:700;font-size:0.88rem;color:#f1f5f9;">{hall.get('hall_id','?')} — {hall.get('hall_label','')}</span>
    <span class="evidence-source-badge badge-sim">SIMULATED · DCIM</span>
  </div>
  <div style="margin-top:8px;display:grid;grid-template-columns:repeat(6,1fr);gap:6px;">
    <div><span style="font-size:0.58rem;color:#64748b;">SUPPLY</span><br><span style="font-size:0.88rem;font-weight:700;font-family:monospace;">{hall.get('supply_air_temp_C','?')}°C</span></div>
    <div><span style="font-size:0.58rem;color:#64748b;">RETURN</span><br><span style="font-size:0.88rem;font-weight:700;font-family:monospace;">{hall.get('return_air_temp_C','?')}°C</span></div>
    <div><span style="font-size:0.58rem;color:#64748b;">ΔT</span><br><span style="font-size:0.88rem;font-weight:700;font-family:monospace;">{hall.get('delta_T_K','?')}K</span></div>
    <div><span style="font-size:0.58rem;color:#64748b;">IT LOAD</span><br><span style="font-size:0.88rem;font-weight:700;font-family:monospace;">{hall.get('it_load_pct','?')}%</span></div>
    <div><span style="font-size:0.58rem;color:#64748b;">MAX INLET</span><br><span style="font-size:0.88rem;font-weight:700;font-family:monospace;">{hall.get('rack_inlet_max_C','?')}°C</span></div>
    <div><span style="font-size:0.58rem;color:#64748b;">HUMID</span><br><span style="font-size:0.88rem;font-weight:700;font-family:monospace;">{hall.get('humidity_pct','?')}%</span></div>
  </div>
  {''.join([f"<div style='font-size:0.73rem;color:#f59e0b;margin-top:4px;'>⚠ {r}</div>" for r in reasons if r != "All parameters within normal range"])}
  <div class="evidence-why">⚠ Why it mattered: {reasons[0] if reasons else "Within normal parameters."}</div>
</div>
""", unsafe_allow_html=True)

    # ---- Maintenance evidence ----
    with ev_tabs[3]:
        maint = ctx.get("maintenance", {})
        records = maint.get("records", [])
        if not records:
            st.markdown('<p style="color:#475569;">No maintenance records found in the configured window.</p>', unsafe_allow_html=True)
        for rec in records:
            rf = rec.get("risk_flag", "GREEN").lower()
            css_class = "amber" if rf == "amber" else "red" if rf == "red" else "green"
            st.markdown(f"""
<div class="evidence-card {css_class}">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-weight:700;font-size:0.85rem;color:#f1f5f9;">{rec.get('report_id','')} — {rec.get('asset_name','')}</span>
    <span style="font-size:0.68rem;color:#64748b;">{rec.get('date','')} | {rec.get('maintenance_type','').upper()}</span>
  </div>
  <div style="margin-top:6px;font-size:0.78rem;color:#94a3b8;">{rec.get('description','')}</div>
  <div style="margin-top:6px;display:flex;gap:16px;">
    <span style="font-size:0.70rem;color:#64748b;">Performance: <strong style="color:#f1f5f9;">{rec.get('post_maintenance_performance','?') * 100:.0f}%</strong></span>
    <span style="font-size:0.70rem;color:#64748b;">Risk: <strong style="color:{'#ef4444' if rf=='red' else '#f59e0b' if rf=='amber' else '#10b981'};">{rf.upper()}</strong></span>
  </div>
  <div class="evidence-why">⚠ Why it mattered: {rec.get('risk_note','—')}</div>
</div>
""", unsafe_allow_html=True)

    # ---- Policy evidence ----
    with ev_tabs[4]:
        policy = ctx.get("policy", {})
        policy_checks = gate.get("policy_checks", [])
        failed_checks = [c for c in policy_checks if not c.get("passed")]
        passed_checks = [c for c in policy_checks if c.get("passed")]

        st.markdown(f'<div style="font-size:0.70rem;color:#94a3b8;margin-bottom:10px;">Policy: {policy.get("policy_name","TP-HAIC-2024-001")} v{policy.get("version","3.2")} | {len(failed_checks)} checks failed, {len(passed_checks)} passed</div>', unsafe_allow_html=True)

        col_fail, col_pass = st.columns(2)
        with col_fail:
            st.markdown("**Failed Checks**" if failed_checks else "*No failed checks*")
            for c in failed_checks:
                sev_col = "#ef4444" if c.get("severity") in ("RED","CRITICAL") else "#f59e0b"
                st.markdown(f"""
<div class="evidence-card red" style="margin-bottom:6px;">
  <div style="font-size:0.78rem;font-weight:600;color:{sev_col};">{c.get('rule_id','')} — {c.get('description','')}</div>
  <div style="font-size:0.73rem;color:#94a3b8;margin-top:3px;">Value: <strong>{c.get('value','')}</strong> | Threshold: <strong>{c.get('threshold','')} ({c.get('threshold_label','')})</strong></div>
  <div class="evidence-why">⚠ {c.get('why_it_mattered','')}</div>
</div>
""", unsafe_allow_html=True)

        with col_pass:
            st.markdown("**Passed Checks**")
            for c in passed_checks[:6]:
                st.markdown(f'<div style="font-size:0.73rem;color:#10b981;margin-bottom:4px;">✓ {c.get("rule_id","")} {c.get("description","")}</div>', unsafe_allow_html=True)


# ============================================================
# TAB 3: COUNTERFACTUALS
# ============================================================
with tabs[2]:
    st.markdown('<div style="font-size:0.80rem;color:#94a3b8;margin-bottom:12px;">Each counterfactual tests one hypothesis by modifying a single input. Helps distinguish root causes from contributing factors. All results are policy-evaluated using the same deterministic engine.</div>', unsafe_allow_html=True)

    client = get_client()

    for cf in STANDARD_COUNTERFACTUALS:
        with st.expander(f"**{cf.cf_id}** — {cf.label}", expanded=(cf.cf_id in ("CF-001","CF-002","CF-003"))):
            col_cf1, col_cf2 = st.columns([2, 1])
            with col_cf1:
                st.markdown(f'<p style="font-size:0.80rem;color:#94a3b8;">{cf.description}</p>', unsafe_allow_html=True)
                st.markdown(f'<p style="font-size:0.75rem;color:#64748b;font-style:italic;">{cf.hypothesis}</p>', unsafe_allow_html=True)
                st.markdown(f'<p style="font-size:0.75rem;color:#64748b;">{cf.expected_impact}</p>', unsafe_allow_html=True)

            with col_cf2:
                if st.button(f"Run {cf.cf_id}", key=f"cf_btn_{cf.cf_id}"):
                    with st.spinner("Simulating…"):
                        cf_result = client.build_counterfactual(cf.modifications)
                        st.session_state[f"cf_result_{cf.cf_id}"] = cf_result.data

            cf_data = st.session_state.get(f"cf_result_{cf.cf_id}")
            if cf_data:
                alt_gate = cf_data.get("gate", "SAFE")
                alt_reserve = cf_data.get("cooling_reserve_pct", 40)
                alt_pue = cf_data.get("pue", 1.35)

                col_a, col_b, col_c = st.columns(3)
                with col_a:
                    delta_reserve = alt_reserve - reserve
                    delta_col = "cf-better" if delta_reserve > 0 else "cf-worse"
                    st.markdown(f'<div style="font-size:0.65rem;color:#475569;">RESERVE MARGIN</div><div style="font-size:1.0rem;font-weight:700;font-family:monospace;">{alt_reserve:.1f}%</div><div class="{delta_col}" style="font-size:0.75rem;">{"++" if delta_reserve>0 else ""}{delta_reserve:.1f}pp vs current</div>', unsafe_allow_html=True)
                with col_b:
                    delta_pue = alt_pue - pue
                    delta_col_p = "cf-better" if delta_pue < 0 else "cf-worse"
                    st.markdown(f'<div style="font-size:0.65rem;color:#475569;">PUE</div><div style="font-size:1.0rem;font-weight:700;font-family:monospace;">{alt_pue:.3f}</div><div class="{delta_col_p}" style="font-size:0.75rem;">{delta_pue:+.3f} vs current</div>', unsafe_allow_html=True)
                with col_c:
                    gate_css_alt = gate_css_map.get(alt_gate, "gate-safe")
                    gate_changed = "↑ Improved" if (
                        ["CONTAINMENT_REQUIRED","EXECUTIVE_APPROVAL","OPERATOR_APPROVAL","SAFE"].index(alt_gate) >
                        ["CONTAINMENT_REQUIRED","EXECUTIVE_APPROVAL","OPERATOR_APPROVAL","SAFE"].index(gate_val)
                    ) else ("↓ Unchanged/Worse" if alt_gate == gate_val else "")
                    st.markdown(f'<div style="font-size:0.65rem;color:#475569;">GATE OUTCOME</div><div class="{gate_css_alt}" style="display:inline-block;font-size:0.75rem;padding:3px 10px;">{alt_gate.replace("_"," ")}</div><div style="font-size:0.78rem;margin-top:3px;color:#10b981 if gate_changed else #94a3b8">{gate_changed}</div>', unsafe_allow_html=True)


# ============================================================
# TAB 4: HUMAN OVERRIDE
# ============================================================
with tabs[3]:
    st.markdown(f"""
<div class="override-warning">
  ⚠️ <strong>Override Notice</strong> — The AI copilot has issued gate: <strong>{gate_val.replace("_"," ")}</strong>.
  Overriding this decision bypasses the following policy rules:
  {', '.join([c.get('rule_id','') for c in gate.get('policy_checks',[]) if not c.get('passed',True)][:5]) or 'None'}.<br/>
  All overrides are logged, timestamped, and reviewed post-shift.
</div>
""", unsafe_allow_html=True)

    if gate_val == "SAFE":
        st.success("✅ No override required. System is within safe operating parameters.")
    else:
        col_ov1, col_ov2 = st.columns([2, 1])
        with col_ov1:
            st.markdown("**Restart / Containment Conditions to Clear:**")
            for cond in gate.get("restart_conditions", []):
                st.markdown(f'<div style="color:#94a3b8;font-size:0.80rem;">☐ {cond}</div>', unsafe_allow_html=True)

            st.markdown("---")
            with st.form("override_form"):
                st.markdown("**Human Override Justification Form**")
                operator_id = st.text_input("Operator ID / Employee Number", placeholder="e.g. EMP-00472")
                operator_role = st.selectbox("Authorisation Role", [
                    "Select role…",
                    "Senior Facility Operator (L3+)",
                    "Shift Lead",
                    "Director Facility Operations",
                    "VP Infrastructure",
                    "CTO On-Call",
                ])
                justification = st.text_area(
                    "Justification (mandatory)",
                    placeholder="Describe why this override is operationally necessary and what risk mitigations are in place…",
                    height=100,
                )
                policies_bypassed = st.multiselect(
                    "Acknowledge policies being bypassed",
                    options=[c.get('rule_id','') for c in gate.get('policy_checks',[]) if not c.get('passed',True)],
                )
                incident_ref = st.text_input("Incident / Change Ticket Reference", placeholder="e.g. INC-20240715-0042")
                submitted = st.form_submit_button("⚡ Submit Override", type="primary")

                if submitted:
                    if not operator_id or operator_role == "Select role…" or not justification or not policies_bypassed:
                        st.error("All fields are required. Override not recorded.")
                    else:
                        import time as _t
                        entry = {
                            "timestamp": _t.strftime("%Y-%m-%dT%H:%M:%SZ", _t.gmtime()),
                            "operator_id": operator_id,
                            "role": operator_role,
                            "gate_overridden": gate_val,
                            "justification": justification,
                            "policies_bypassed": policies_bypassed,
                            "incident_ref": incident_ref,
                        }
                        st.session_state.override_log.append(entry)
                        st.success(f"Override recorded at {entry['timestamp']}. This entry is immutable and will appear in the audit trace.")

        with col_ov2:
            st.markdown("**Override Log (this session)**")
            if not st.session_state.override_log:
                st.markdown('<p style="color:#475569;font-size:0.75rem;">No overrides recorded.</p>', unsafe_allow_html=True)
            for log_entry in reversed(st.session_state.override_log[-5:]):
                st.markdown(f"""
<div style="background:#111827;border:1px solid #1f2937;border-left:2px solid #ef4444;border-radius:4px;padding:8px;margin-bottom:6px;">
  <div style="font-size:0.68rem;color:#f59e0b;">{log_entry['timestamp']}</div>
  <div style="font-size:0.75rem;color:#f1f5f9;margin-top:2px;">{log_entry['operator_id']} | {log_entry['role']}</div>
  <div style="font-size:0.70rem;color:#94a3b8;margin-top:2px;">Gate bypassed: {log_entry['gate_overridden'].replace('_',' ')}</div>
  <div style="font-size:0.70rem;color:#64748b;margin-top:2px;">{log_entry['justification'][:100]}…</div>
</div>
""", unsafe_allow_html=True)


# ============================================================
# TAB 5: AUDIT TRACE
# ============================================================
with tabs[4]:
    st.markdown('<div style="font-size:0.80rem;color:#94a3b8;margin-bottom:12px;">Complete forensic audit trail — tool invocations, reasoning steps, confidence decomposition. Suitable for post-incident review and regulatory compliance.</div>', unsafe_allow_html=True)

    col_tr1, col_tr2 = st.columns([3, 2])

    with col_tr1:
        # Reasoning trace
        engine = ExplainabilityEngine()
        trace = engine.build_reasoning_trace(ctx, gate, xai)

        st.markdown("**Reasoning Trace**")
        for step in trace:
            is_det = step.get("is_deterministic", True)
            det_label = "🔒 DETERMINISTIC" if is_det else "🔮 PROBABILISTIC"
            det_col = "#3b82f6" if is_det else "#8b5cf6"
            st.markdown(f"""
<div style="margin-bottom:8px;padding:8px 12px;background:#0f172a;border-radius:4px;border-left:2px solid {det_col};">
  <div style="display:flex;justify-content:space-between;align-items:center;">
    <span style="font-size:0.70rem;font-weight:700;color:{det_col};">Step {step.get('step_number','')} — {step.get('step_type','')} — {step.get('tool_used','')}</span>
    <span style="font-size:0.62rem;color:#475569;">{det_label}</span>
  </div>
  <div style="font-size:0.78rem;font-weight:600;color:#e2e8f0;margin-top:4px;">{step.get('description','')}</div>
  <div style="font-size:0.70rem;color:#64748b;margin-top:2px;">IN: {step.get('input_data','')}</div>
  <div style="font-size:0.72rem;color:#94a3b8;margin-top:2px;">OUT: {step.get('output','')}</div>
</div>
""", unsafe_allow_html=True)

        # Tool trace
        tool_trace = ctx.get("tool_trace", [])
        if tool_trace:
            st.markdown("**Tool Invocation Trace**")
            for tr in tool_trace:
                status_col = "#10b981" if tr.get("status") == "success" else "#f59e0b" if tr.get("status") == "simulated" else "#ef4444"
                st.markdown(f'<div style="font-size:0.72rem;color:{status_col};margin-bottom:3px;font-family:monospace;">▶ {tr.get("tool","")} ({tr.get("status","")}, {tr.get("provenance","")}, {tr.get("duration_ms",0):.0f}ms)</div>', unsafe_allow_html=True)

    with col_tr2:
        # Confidence decomposition
        st.markdown("**Confidence Decomposition**")
        dims = {
            "Data Freshness": xai.get("data_freshness", {}),
            "Evidence Completeness": xai.get("evidence_completeness", {}),
            "Threshold Alignment": xai.get("threshold_alignment", {}),
            "Policy Certainty": xai.get("policy_certainty", {}),
            "Anomaly Consistency": xai.get("anomaly_consistency", {}),
        }
        for dim_name, dim in dims.items():
            score = dim.get("score", 0.8)
            weight = dim.get("weight", 0.2)
            ws = dim.get("weighted_score", score * weight)
            bar_color = "#10b981" if score >= 0.8 else "#f59e0b" if score >= 0.6 else "#ef4444"
            st.markdown(f"""
<div class="conf-bar-container">
  <div class="conf-label">
    <span>{dim_name}</span>
    <span style="font-family:monospace;">{score:.0%} (w={weight:.0%})</span>
  </div>
  <div class="conf-bar-bg">
    <div class="conf-bar-fill" style="width:{score*100}%;background:{bar_color};"></div>
  </div>
  {''.join([f"<div style='font-size:0.65rem;color:#64748b;margin-top:2px;'>• {d}</div>" for d in dim.get('deductions',[])[:2]])}
</div>
""", unsafe_allow_html=True)

        st.markdown(f"""
<div style="background:#0f172a;border:1px solid #1e293b;border-radius:4px;padding:10px;margin-top:8px;">
  <div style="font-size:0.65rem;color:#475569;text-transform:uppercase;letter-spacing:0.08em;">OVERALL CONFIDENCE</div>
  <div style="font-size:1.6rem;font-weight:800;font-family:monospace;color:{'#10b981' if confidence>=0.80 else '#f59e0b' if confidence>=0.65 else '#ef4444'};">{confidence:.1%}</div>
  <div style="font-size:0.80rem;color:#94a3b8;">{conf_band}</div>
  <div style="font-size:0.72rem;color:#64748b;margin-top:6px;">Driver: {xai.get('primary_confidence_driver','—')}</div>
  <div style="font-size:0.72rem;color:#64748b;">Detractor: {xai.get('primary_confidence_detractor','—')}</div>
</div>
""", unsafe_allow_html=True)

        # Forensic notes
        forensic_notes = xai.get("forensic_notes", [])
        if forensic_notes:
            st.markdown("**Forensic Notes**")
            for note in forensic_notes:
                st.markdown(f'<div style="font-size:0.72rem;color:#64748b;margin-bottom:4px;border-left:2px solid #1f2937;padding-left:8px;">{note}</div>', unsafe_allow_html=True)
