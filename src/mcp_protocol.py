"""
mcp_protocol.py — Hyperscale Asset Intelligence Copilot
MCP-style tool/resource protocol definitions.
Provides typed schemas, result envelopes, and the tool registry.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional


# ---------------------------------------------------------------------------
# ENUMS
# ---------------------------------------------------------------------------

class ToolStatus(str, Enum):
    SUCCESS = "success"
    ERROR = "error"
    PARTIAL = "partial"
    CACHED = "cached"
    SIMULATED = "simulated"


class DataProvenance(str, Enum):
    REAL = "real"
    SIMULATED = "simulated"
    CACHED = "cached"
    FALLBACK = "fallback"


# ---------------------------------------------------------------------------
# RESULT ENVELOPE
# ---------------------------------------------------------------------------

@dataclass
class ToolResult:
    tool_name: str
    status: ToolStatus
    data: Any
    provenance: DataProvenance
    execution_time_ms: float = 0.0
    error: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def is_ok(self) -> bool:
        return self.status != ToolStatus.ERROR

    def to_dict(self) -> Dict:
        return {
            "tool_name": self.tool_name,
            "status": self.status.value,
            "data": self.data,
            "provenance": self.provenance.value,
            "execution_time_ms": round(self.execution_time_ms, 1),
            "error": self.error,
            "warnings": self.warnings,
            "metadata": self.metadata,
        }


# ---------------------------------------------------------------------------
# TOOL SCHEMA
# ---------------------------------------------------------------------------

@dataclass
class ToolSchema:
    name: str
    description: str
    parameters: Dict[str, Any]
    returns: str
    category: str           # weather / facility / policy / analysis / gate
    data_source: str        # real / simulated / mixed
    requires_approval: bool = False

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "returns": self.returns,
            "category": self.category,
            "data_source": self.data_source,
            "requires_approval": self.requires_approval,
        }


# ---------------------------------------------------------------------------
# RESOURCE SCHEMA
# ---------------------------------------------------------------------------

@dataclass
class ResourceSchema:
    name: str
    description: str
    content_type: str
    source_path: str
    provenance: str


# ---------------------------------------------------------------------------
# TOOL REGISTRY
# ---------------------------------------------------------------------------

ALL_TOOLS: List[ToolSchema] = [
    ToolSchema(
        name="get_live_weather_context",
        description="Retrieve current outside air conditions: temperature, humidity, wet-bulb, windspeed. Uses Open-Meteo API (real data). Cached 15 min.",
        parameters={"site_id": "str — site identifier from SITES registry"},
        returns="Dict with temperature_C, relative_humidity_pct, wet_bulb_C, windspeed_kmh, provenance",
        category="weather",
        data_source="real",
    ),
    ToolSchema(
        name="get_weather_forecast",
        description="Retrieve 48-hour hourly forecast: temperature array, wet-bulb, peak values, hours above stress thresholds. Uses Open-Meteo API.",
        parameters={"site_id": "str", "hours": "int (default 48)"},
        returns="Dict with forecast arrays, peak_temperature_C, hours_above_33C, hours_above_35C",
        category="weather",
        data_source="real",
    ),
    ToolSchema(
        name="get_solar_context",
        description="Solar irradiance context from Open-Meteo. Estimates additional roof-level heat load on cooling plant.",
        parameters={"site_id": "str"},
        returns="Dict with current_radiation_Wm2, peak_radiation_Wm2, heat_gain_estimate",
        category="weather",
        data_source="real",
    ),
    ToolSchema(
        name="get_grid_or_price_context",
        description="Electricity grid conditions: reserve margin, demand response signals, carbon intensity, real-time price estimate. Simulated (EIA-calibrated).",
        parameters={"region": "str — e.g. PJM, WECC"},
        returns="Dict with reserve_margin_pct, demand_response_signal, carbon_intensity, price_usd_per_MWh",
        category="energy",
        data_source="simulated",
    ),
    ToolSchema(
        name="query_internal_telemetry",
        description="Query internal DCIM telemetry: per-hall supply/return temps, IT load, PUE, airflow efficiency. SIMULATED — replace with real DCIM API in production.",
        parameters={"scenario_label": "str (optional) — scenario to simulate"},
        returns="Dict with halls[], power metrics, alerts, worst status",
        category="facility",
        data_source="simulated",
    ),
    ToolSchema(
        name="query_cooling_health",
        description="Query status of all cooling assets: cooling towers, chillers, CRAC units. Returns capacity, utilisation, reserve margin, degraded units.",
        parameters={"scenario_label": "str (optional)"},
        returns="Dict with cooling units[], reserve_margin_pct, degraded_units, overall_status",
        category="facility",
        data_source="simulated",
    ),
    ToolSchema(
        name="list_maintenance_events",
        description="List recent maintenance events from the local maintenance repository. Returns events with risk flags and follow-up status.",
        parameters={"asset_id": "str (optional)", "risk_flag": "str (optional) — GREEN/AMBER/RED", "days_back": "int (default 90)"},
        returns="List of maintenance records with asset, date, type, risk_flag, performance impact",
        category="facility",
        data_source="real",  # Local documents
    ),
    ToolSchema(
        name="search_legacy_ops_documents",
        description="Search local legacy knowledge base: thermal incidents, operating procedures, commissioning notes.",
        parameters={"query": "str — search terms", "doc_type": "str (optional) — incidents/procedures/commissioning"},
        returns="List of matching document excerpts with relevance scores",
        category="facility",
        data_source="real",
    ),
    ToolSchema(
        name="read_operating_policy",
        description="Retrieve thermal policy thresholds, approval matrix rules, or escalation procedures by policy section.",
        parameters={"policy_section": "str — thermal/approval/escalation"},
        returns="Policy document section with thresholds and rules",
        category="policy",
        data_source="real",
    ),
    ToolSchema(
        name="simulate_counterfactual",
        description="Simulate an alternative scenario: e.g., OAT 3°C lower, cooling reserve 15% higher, CT-02 healthy. Returns alternative gate and confidence.",
        parameters={"modifications": "Dict — scenario parameter overrides"},
        returns="Dict with alternative gate, confidence, delta vs current, reasoning",
        category="analysis",
        data_source="simulated",
    ),
    ToolSchema(
        name="compute_explainability_score",
        description="Compute structured confidence decomposition: data freshness, evidence completeness, threshold alignment, policy certainty, anomaly consistency.",
        parameters={"context": "Dict — aggregated evidence context"},
        returns="ConfidenceDecomposition with sub-scores, overall confidence, and data quality flags",
        category="analysis",
        data_source="simulated",
    ),
    ToolSchema(
        name="issue_operational_gate",
        description="Issue the final binary operational gate decision based on all evidence. Requires policy compliance. Produces structured decision object.",
        parameters={"context": "Dict — full evidence context from all prior tools"},
        returns="OperationalGate with severity, gate, root_cause, mitigations, approval_path, restart_conditions",
        category="gate",
        data_source="mixed",
        requires_approval=True,
    ),
]

ALL_RESOURCES: List[ResourceSchema] = [
    ResourceSchema(
        name="thermal_policy",
        description="Thermal thresholds, PUE limits, restart conditions, stale data rules",
        content_type="application/json",
        source_path="policies/thermal_policy.json",
        provenance="Internal — Facility Operations Policy",
    ),
    ResourceSchema(
        name="approval_matrix",
        description="Operational gate rules, approval roles, notification targets",
        content_type="application/json",
        source_path="policies/approval_matrix.json",
        provenance="Internal — VP Infrastructure",
    ),
    ResourceSchema(
        name="escalation_policy",
        description="Severity levels, escalation paths, regulatory context",
        content_type="application/json",
        source_path="policies/escalation_policy.json",
        provenance="Internal — Director Facility Operations",
    ),
    ResourceSchema(
        name="maintenance_reports",
        description="Recent maintenance records with risk flags",
        content_type="application/json",
        source_path="legacy_docs/maintenance_reports.json",
        provenance="Internal — Facility Maintenance System",
    ),
    ResourceSchema(
        name="thermal_incidents",
        description="Historical thermal incident records with lessons learned",
        content_type="application/json",
        source_path="legacy_docs/thermal_incidents.json",
        provenance="Internal — Incident Management System",
    ),
    ResourceSchema(
        name="operating_procedures",
        description="Pre-cooling, thermal containment, PUE optimisation procedures",
        content_type="application/json",
        source_path="legacy_docs/operating_procedures.json",
        provenance="Internal — Standard Operating Procedures",
    ),
    ResourceSchema(
        name="commissioning_notes",
        description="Original commissioning data: design capacities, performance benchmarks",
        content_type="application/json",
        source_path="legacy_docs/commissioning_notes.json",
        provenance="Internal — Commissioning Engineer Records",
    ),
]

TOOL_REGISTRY: Dict[str, ToolSchema] = {t.name: t for t in ALL_TOOLS}
RESOURCE_REGISTRY: Dict[str, ResourceSchema] = {r.name: r for r in ALL_RESOURCES}
