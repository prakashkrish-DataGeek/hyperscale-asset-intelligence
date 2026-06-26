"""
mcp_server.py — Hyperscale Asset Intelligence Copilot
Local MCP-style server implementing all registered tools.
Each tool is a pure function that can be upgraded to real APIs without
changing the client interface.
"""

from __future__ import annotations
import json
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.mcp_protocol import ToolResult, ToolStatus, DataProvenance, TOOL_REGISTRY, RESOURCE_REGISTRY
from src.config import SITES, DEFAULT_SITE
from src.data_ingestion import fetch_current_weather, fetch_weather_forecast, fetch_solar_context, fetch_grid_context
from src.data_generator import (
    generate_telemetry_snapshot, generate_cooling_health,
    ScenarioConditions, DEMO_SCENARIO, BASELINE_SCENARIO,
)

ROOT = Path(__file__).parent.parent


def _load_resource(name: str) -> Dict:
    res = RESOURCE_REGISTRY.get(name)
    if not res:
        return {}
    path = ROOT / res.source_path
    if path.exists():
        return json.loads(path.read_text())
    return {}


def _scenario_from_label(label: Optional[str]) -> ScenarioConditions:
    if label and "baseline" in label.lower():
        return BASELINE_SCENARIO
    return DEMO_SCENARIO


# ---------------------------------------------------------------------------
# TOOL IMPLEMENTATIONS
# ---------------------------------------------------------------------------

def _get_live_weather_context(site_id: str = DEFAULT_SITE) -> ToolResult:
    t0 = time.time()
    site = SITES.get(site_id, SITES[DEFAULT_SITE])
    data = fetch_current_weather(site["latitude"], site["longitude"], site_id)
    ms = (time.time() - t0) * 1000
    prov = DataProvenance.REAL if not data.get("_from_fallback") else DataProvenance.FALLBACK
    return ToolResult(
        tool_name="get_live_weather_context",
        status=ToolStatus.SUCCESS,
        data=data,
        provenance=prov,
        execution_time_ms=ms,
        metadata={"site": site["label"], "lat": site["latitude"], "lon": site["longitude"]},
    )


def _get_weather_forecast(site_id: str = DEFAULT_SITE, hours: int = 48) -> ToolResult:
    t0 = time.time()
    site = SITES.get(site_id, SITES[DEFAULT_SITE])
    data = fetch_weather_forecast(site["latitude"], site["longitude"], site_id, hours)
    ms = (time.time() - t0) * 1000
    prov = DataProvenance.REAL if not data.get("_from_fallback") else DataProvenance.FALLBACK
    return ToolResult(
        tool_name="get_weather_forecast",
        status=ToolStatus.SUCCESS,
        data=data,
        provenance=prov,
        execution_time_ms=ms,
    )


def _get_solar_context(site_id: str = DEFAULT_SITE) -> ToolResult:
    t0 = time.time()
    site = SITES.get(site_id, SITES[DEFAULT_SITE])
    data = fetch_solar_context(site["latitude"], site["longitude"], site_id)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="get_solar_context",
        status=ToolStatus.SUCCESS,
        data=data,
        provenance=DataProvenance.REAL,
        execution_time_ms=ms,
    )


def _get_grid_or_price_context(region: str = "PJM") -> ToolResult:
    t0 = time.time()
    data = fetch_grid_context(region)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="get_grid_or_price_context",
        status=ToolStatus.SUCCESS,
        data=data,
        provenance=DataProvenance.SIMULATED,
        execution_time_ms=ms,
        warnings=["EIA data is simulated. Connect EIA API key for live grid data."],
    )


def _query_internal_telemetry(scenario_label: Optional[str] = None) -> ToolResult:
    t0 = time.time()
    scenario = _scenario_from_label(scenario_label)
    data = generate_telemetry_snapshot(scenario)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="query_internal_telemetry",
        status=ToolStatus.SIMULATED,
        data=data,
        provenance=DataProvenance.SIMULATED,
        execution_time_ms=ms,
        warnings=["Telemetry is simulated. Replace with DCIM API for production use."],
    )


def _query_cooling_health(scenario_label: Optional[str] = None) -> ToolResult:
    t0 = time.time()
    scenario = _scenario_from_label(scenario_label)
    data = generate_cooling_health(scenario)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="query_cooling_health",
        status=ToolStatus.SIMULATED,
        data=data,
        provenance=DataProvenance.SIMULATED,
        execution_time_ms=ms,
    )


def _list_maintenance_events(
    asset_id: Optional[str] = None,
    risk_flag: Optional[str] = None,
    days_back: int = 90,
) -> ToolResult:
    t0 = time.time()
    doc = _load_resource("maintenance_reports")
    records = doc.get("records", [])

    # Filter
    from datetime import datetime, timedelta
    cutoff = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    filtered = [
        r for r in records
        if r.get("date", "2020-01-01") >= cutoff
        and (not asset_id or r.get("asset_id") == asset_id)
        and (not risk_flag or r.get("risk_flag") == risk_flag)
    ]

    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="list_maintenance_events",
        status=ToolStatus.SUCCESS,
        data={"records": filtered, "total_matching": len(filtered), "facility": doc.get("facility")},
        provenance=DataProvenance.REAL,
        execution_time_ms=ms,
    )


def _search_legacy_ops_documents(query: str, doc_type: Optional[str] = None) -> ToolResult:
    """Simple keyword search across legacy docs."""
    t0 = time.time()
    query_lower = query.lower()
    results = []

    resource_names = {
        "incidents": "thermal_incidents",
        "procedures": "operating_procedures",
        "commissioning": "commissioning_notes",
        None: None,
    }

    to_search = []
    if doc_type and doc_type in resource_names:
        to_search = [resource_names[doc_type]]
    else:
        to_search = ["thermal_incidents", "operating_procedures", "commissioning_notes", "maintenance_reports"]

    for res_name in to_search:
        doc = _load_resource(res_name)
        doc_str = json.dumps(doc).lower()

        # Simple keyword relevance
        query_words = query_lower.split()
        hits = sum(1 for w in query_words if w in doc_str)
        if hits == 0:
            continue

        # Extract relevant records
        records = (
            doc.get("incidents") or doc.get("procedures") or
            doc.get("notes") or doc.get("records") or []
        )
        for rec in records:
            rec_str = json.dumps(rec).lower()
            rec_hits = sum(1 for w in query_words if w in rec_str)
            if rec_hits > 0:
                results.append({
                    "source": res_name,
                    "record_id": rec.get("incident_id") or rec.get("proc_id") or rec.get("note_id") or rec.get("report_id", "?"),
                    "title": rec.get("title") or rec.get("subject") or rec.get("asset_name", ""),
                    "date": rec.get("date", ""),
                    "relevance_score": rec_hits / len(query_words),
                    "excerpt": {k: v for k, v in list(rec.items())[:6]},
                })

    # Sort by relevance
    results.sort(key=lambda x: x["relevance_score"], reverse=True)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="search_legacy_ops_documents",
        status=ToolStatus.SUCCESS,
        data={"query": query, "results": results[:10], "total_found": len(results)},
        provenance=DataProvenance.REAL,
        execution_time_ms=ms,
    )


def _read_operating_policy(policy_section: str = "thermal") -> ToolResult:
    t0 = time.time()
    section_map = {
        "thermal": "thermal_policy",
        "approval": "approval_matrix",
        "escalation": "escalation_policy",
    }
    res_name = section_map.get(policy_section.lower(), "thermal_policy")
    data = _load_resource(res_name)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="read_operating_policy",
        status=ToolStatus.SUCCESS,
        data=data,
        provenance=DataProvenance.REAL,
        execution_time_ms=ms,
    )


def _simulate_counterfactual(modifications: Dict[str, Any]) -> ToolResult:
    """
    Simulate alternative scenario by modifying ScenarioConditions fields.
    Returns alternative gate and comparison to current.
    """
    from src.policy_engine import PolicyEngine
    from src.explainability import ExplainabilityEngine

    t0 = time.time()

    # Build modified scenario from demo baseline
    base = ScenarioConditions()
    for k, v in modifications.items():
        if hasattr(base, k):
            setattr(base, k, v)

    base.label = "Counterfactual: " + "; ".join(f"{k}={v}" for k, v in modifications.items())

    # Generate telemetry for modified scenario
    snap = generate_telemetry_snapshot(base)
    cooling = snap["cooling"]
    power = snap["power"]

    # Quick policy check
    pe = PolicyEngine()
    gate = pe.compute_operational_gate_from_snapshot(snap, outside_temp_C=base.outside_temp_C)

    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="simulate_counterfactual",
        status=ToolStatus.SIMULATED,
        data={
            "modifications": modifications,
            "scenario_label": base.label,
            "gate": gate["gate"],
            "severity": gate["severity"],
            "cooling_reserve_pct": cooling["reserve_margin_pct"],
            "pue": power["pue"],
            "worst_hall_status": snap["worst_hall_status"],
            "alert_count": snap["active_alert_count"],
            "gate_reasoning": gate.get("primary_triggers", []),
        },
        provenance=DataProvenance.SIMULATED,
        execution_time_ms=ms,
    )


def _compute_explainability_score(context: Dict[str, Any]) -> ToolResult:
    from src.explainability import ExplainabilityEngine
    t0 = time.time()
    engine = ExplainabilityEngine()
    result = engine.compute_confidence_decomposition(context)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="compute_explainability_score",
        status=ToolStatus.SUCCESS,
        data=result,
        provenance=DataProvenance.SIMULATED,
        execution_time_ms=ms,
    )


def _issue_operational_gate(context: Dict[str, Any]) -> ToolResult:
    from src.policy_engine import PolicyEngine
    t0 = time.time()
    pe = PolicyEngine()
    gate = pe.evaluate_full_context(context)
    ms = (time.time() - t0) * 1000
    return ToolResult(
        tool_name="issue_operational_gate",
        status=ToolStatus.SUCCESS,
        data=gate,
        provenance=DataProvenance.REAL,
        execution_time_ms=ms,
        metadata={"gate": gate.get("gate"), "severity": gate.get("severity")},
    )


# ---------------------------------------------------------------------------
# SERVER DISPATCH
# ---------------------------------------------------------------------------

_TOOL_DISPATCH = {
    "get_live_weather_context": _get_live_weather_context,
    "get_weather_forecast": _get_weather_forecast,
    "get_solar_context": _get_solar_context,
    "get_grid_or_price_context": _get_grid_or_price_context,
    "query_internal_telemetry": _query_internal_telemetry,
    "query_cooling_health": _query_cooling_health,
    "list_maintenance_events": _list_maintenance_events,
    "search_legacy_ops_documents": _search_legacy_ops_documents,
    "read_operating_policy": _read_operating_policy,
    "simulate_counterfactual": _simulate_counterfactual,
    "compute_explainability_score": _compute_explainability_score,
    "issue_operational_gate": _issue_operational_gate,
}


class MCPServer:
    """Local MCP-style server. Dispatches tool calls to registered implementations."""

    def call_tool(self, tool_name: str, **kwargs) -> ToolResult:
        if tool_name not in _TOOL_DISPATCH:
            return ToolResult(
                tool_name=tool_name,
                status=ToolStatus.ERROR,
                data=None,
                provenance=DataProvenance.FALLBACK,
                error=f"Tool '{tool_name}' not registered.",
            )
        try:
            return _TOOL_DISPATCH[tool_name](**kwargs)
        except Exception as exc:
            return ToolResult(
                tool_name=tool_name,
                status=ToolStatus.ERROR,
                data=None,
                provenance=DataProvenance.FALLBACK,
                error=str(exc),
            )

    def get_resource(self, name: str) -> Dict:
        return _load_resource(name)

    def list_tools(self) -> List[str]:
        return list(_TOOL_DISPATCH.keys())
