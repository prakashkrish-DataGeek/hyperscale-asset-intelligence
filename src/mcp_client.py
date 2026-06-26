"""
mcp_client.py — Hyperscale Asset Intelligence Copilot
Unified client interface to the MCP server.
Orchestrates all tool calls, aggregates context, drives the reasoning pipeline.
"""

from __future__ import annotations
import time
from typing import Any, Dict, List, Optional

from src.mcp_server import MCPServer
from src.mcp_protocol import ToolResult
from src.config import DEFAULT_SITE


class MCPClient:
    """
    Orchestrates tool invocations and builds the aggregated evidence context
    that feeds policy evaluation and explainability.
    """

    def __init__(self, server: Optional[MCPServer] = None):
        self._server = server or MCPServer()
        self._tool_trace: List[Dict] = []

    def call(self, tool_name: str, **kwargs) -> ToolResult:
        t0 = time.time()
        result = self._server.call_tool(tool_name, **kwargs)
        self._tool_trace.append({
            "tool": tool_name,
            "kwargs": kwargs,
            "status": result.status.value,
            "provenance": result.provenance.value,
            "duration_ms": round((time.time() - t0) * 1000, 1),
            "error": result.error,
        })
        return result

    def get_tool_trace(self) -> List[Dict]:
        return list(self._tool_trace)

    def clear_trace(self) -> None:
        self._tool_trace.clear()

    # ------------------------------------------------------------------
    # FULL CONTEXT BUILDER
    # Executes all data-gathering tools and returns aggregated context.
    # ------------------------------------------------------------------

    def build_full_context(
        self,
        site_id: str = DEFAULT_SITE,
        scenario_label: Optional[str] = None,
        include_forecast: bool = True,
    ) -> Dict[str, Any]:
        """
        Orchestrate all MCP tool calls and return a unified evidence context.
        This is the primary input for policy evaluation and explainability.
        """
        self.clear_trace()
        t_start = time.time()

        # 1. Live weather
        weather_r = self.call("get_live_weather_context", site_id=site_id)
        weather = weather_r.data or {}

        # 2. Forecast
        forecast = {}
        if include_forecast:
            forecast_r = self.call("get_weather_forecast", site_id=site_id, hours=48)
            forecast = forecast_r.data or {}

        # 3. Solar
        solar_r = self.call("get_solar_context", site_id=site_id)
        solar = solar_r.data or {}

        # 4. Grid context
        grid_r = self.call("get_grid_or_price_context", region="PJM")
        grid = grid_r.data or {}

        # 5. Internal telemetry
        telem_r = self.call("query_internal_telemetry", scenario_label=scenario_label)
        telemetry = telem_r.data or {}

        # 6. Cooling health
        cooling_r = self.call("query_cooling_health", scenario_label=scenario_label)
        cooling = cooling_r.data or {}

        # 7. Maintenance events (AMBER/RED flags only)
        maint_r = self.call("list_maintenance_events", risk_flag=None, days_back=60)
        maintenance = maint_r.data or {}

        # 8. Policy
        policy_r = self.call("read_operating_policy", policy_section="thermal")
        policy = policy_r.data or {}

        approval_r = self.call("read_operating_policy", policy_section="approval")
        approval_policy = approval_r.data or {}

        # 9. Relevant legacy docs — search for cooling and thermal context
        legacy_r = self.call(
            "search_legacy_ops_documents",
            query="cooling thermal heat stress maintenance",
            doc_type=None,
        )
        legacy_docs = legacy_r.data or {}

        # ------------------------------------------------------------------
        # Assemble context
        # ------------------------------------------------------------------

        # When running a named scenario, override weather signals from the
        # scenario conditions so policy checks are consistent with telemetry.
        # This ensures the demo scenario's 34.2°C is used, not today's real OAT.
        from src.scenario_engine import get_scenario
        from src.data_ingestion import wet_bulb_stull as _wb

        if scenario_label:
            sc = get_scenario(scenario_label)
            oat_now = sc.outside_temp_C
            rh_now = sc.outside_humidity_pct
            wb_now = _wb(oat_now, rh_now)
            # Patch weather dict for display consistency
            weather["temperature_C"] = oat_now
            weather["relative_humidity_pct"] = rh_now
            weather["wet_bulb_C"] = wb_now
            weather.setdefault("provenance", {})["status"] = "SIMULATED"
            weather["_scenario_override"] = True
        else:
            oat_now = weather.get("temperature_C", 22.0)
            rh_now = weather.get("relative_humidity_pct", 50.0)
            wb_now = weather.get("wet_bulb_C", _wb(oat_now, rh_now))

        # Calibrate forecast signals from current OAT when using fallback forecast.
        if forecast.get("_from_fallback") or scenario_label:
            fc_peak = round(min(oat_now + 3.5, 44.0), 1)
            fc_35h = max(0, int((fc_peak - 35) * 2.5)) if fc_peak > 35 else 0
        else:
            fc_peak = forecast.get("peak_temperature_C", round(oat_now + 2, 1))
            fc_35h = forecast.get("hours_above_35C_in_48h", 0)

        context: Dict[str, Any] = {
            "site_id": site_id,
            "scenario_label": scenario_label,
            "context_built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "build_duration_ms": round((time.time() - t_start) * 1000, 1),

            # --- Evidence packs ---
            "weather": weather,
            "forecast": forecast,
            "solar": solar,
            "grid": grid,
            "telemetry": telemetry,
            "cooling": cooling,
            "maintenance": maintenance,
            "policy": policy,
            "approval_policy": approval_policy,
            "legacy_docs": legacy_docs,

            # --- Derived signals (quick extractions for policy engine) ---
            "outside_temp_C": oat_now,
            "outside_humidity_pct": rh_now,
            "wet_bulb_C": wb_now,
            "forecast_peak_temp_C": fc_peak,
            "forecast_hours_above_35C": fc_35h,
            "cooling_reserve_pct": cooling.get("reserve_margin_pct", 40.0),
            "pue": telemetry.get("power", {}).get("pue", 1.35),
            "worst_hall_status": telemetry.get("worst_hall_status", "GREEN"),
            "active_alert_count": telemetry.get("active_alert_count", 0),
            "degraded_cooling_units": cooling.get("degraded_units", []),
            "maintenance_amber_red": [
                r for r in maintenance.get("records", [])
                if r.get("risk_flag") in ("AMBER", "RED")
            ],
            "demand_response_active": grid.get("demand_response_active", False),

            # --- Tool trace ---
            "tool_trace": self.get_tool_trace(),
        }

        # Quickly determine if there are confirmed maintenance concerns
        context["has_maintenance_concerns"] = len(context["maintenance_amber_red"]) > 0
        context["has_degraded_cooling"] = len(context["degraded_cooling_units"]) > 0

        return context

    # ------------------------------------------------------------------
    # COUNTERFACTUAL CONTEXT
    # ------------------------------------------------------------------

    def build_counterfactual(self, modifications: Dict[str, Any]) -> ToolResult:
        return self.call("simulate_counterfactual", modifications=modifications)

    # ------------------------------------------------------------------
    # EXPLAINABILITY
    # ------------------------------------------------------------------

    def compute_explainability(self, context: Dict[str, Any]) -> ToolResult:
        return self.call("compute_explainability_score", context=context)

    # ------------------------------------------------------------------
    # GATE ISSUANCE
    # ------------------------------------------------------------------

    def issue_gate(self, context: Dict[str, Any]) -> ToolResult:
        return self.call("issue_operational_gate", context=context)

    # ------------------------------------------------------------------
    # COMPLETE DECISION RUN
    # ------------------------------------------------------------------

    def run_decision_pipeline(
        self,
        site_id: str = DEFAULT_SITE,
        scenario_label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Full pipeline:
        1. Build context from all tools
        2. Compute explainability score
        3. Issue operational gate
        Returns everything needed to render the UI.
        """
        context = self.build_full_context(site_id=site_id, scenario_label=scenario_label)
        xai_result = self.compute_explainability(context)
        gate_result = self.issue_gate(context)

        return {
            "context": context,
            "explainability": xai_result.data or {},
            "gate": gate_result.data or {},
            "pipeline_tool_trace": self.get_tool_trace(),
            "pipeline_ok": xai_result.is_ok() and gate_result.is_ok(),
        }
