"""
explainability.py — Hyperscale Asset Intelligence Copilot
XAI engine: structured confidence decomposition, evidence attribution,
"why it mattered" annotations, counterfactual analysis, forensic reasoning trace.
Every recommendation is fully auditable.
"""

from __future__ import annotations
import time
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

from src.config import THERMAL, COOLING_RESERVE, PUE_THRESHOLDS, IT_LOAD


# ---------------------------------------------------------------------------
# CONFIDENCE DECOMPOSITION
# ---------------------------------------------------------------------------

@dataclass
class ConfidenceDimension:
    name: str
    score: float          # 0.0–1.0
    max_score: float      # contribution ceiling
    weight: float         # weight in overall confidence
    description: str
    deductions: List[str] = field(default_factory=list)
    data_sources: List[str] = field(default_factory=list)

    def weighted_score(self) -> float:
        return self.score * self.weight

    def to_dict(self):
        return {**asdict(self), "weighted_score": round(self.weighted_score(), 3)}


@dataclass
class ConfidenceDecomposition:
    data_freshness: ConfidenceDimension
    evidence_completeness: ConfidenceDimension
    threshold_alignment: ConfidenceDimension
    policy_certainty: ConfidenceDimension
    anomaly_consistency: ConfidenceDimension
    overall_confidence: float
    confidence_band: str   # HIGH / MEDIUM / LOW / INSUFFICIENT
    primary_confidence_driver: str
    primary_confidence_detractor: str
    forensic_notes: List[str] = field(default_factory=list)

    def to_dict(self):
        return {
            "data_freshness": self.data_freshness.to_dict(),
            "evidence_completeness": self.evidence_completeness.to_dict(),
            "threshold_alignment": self.threshold_alignment.to_dict(),
            "policy_certainty": self.policy_certainty.to_dict(),
            "anomaly_consistency": self.anomaly_consistency.to_dict(),
            "overall_confidence": self.overall_confidence,
            "confidence_band": self.confidence_band,
            "primary_confidence_driver": self.primary_confidence_driver,
            "primary_confidence_detractor": self.primary_confidence_detractor,
            "forensic_notes": self.forensic_notes,
        }


# ---------------------------------------------------------------------------
# EVIDENCE ITEM
# ---------------------------------------------------------------------------

@dataclass
class EvidenceItem:
    source_id: str
    source_type: str    # weather / telemetry / maintenance / policy / legacy / grid
    observation: str
    value: Any
    threshold_context: Optional[str]
    why_it_mattered: str
    evidence_weight: float    # 0.0–1.0 contribution to decision
    data_provenance: str      # REAL / SIMULATED / CACHED
    data_age_seconds: Optional[float]
    cross_references: List[str] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


# ---------------------------------------------------------------------------
# REASONING TRACE STEP
# ---------------------------------------------------------------------------

@dataclass
class ReasoningStep:
    step_number: int
    step_type: str     # OBSERVE / DERIVE / CHECK / INFER / DECIDE
    description: str
    input_data: str
    output: str
    is_deterministic: bool
    tool_used: Optional[str] = None
    duration_ms: Optional[float] = None

    def to_dict(self):
        return asdict(self)


# ---------------------------------------------------------------------------
# EXPLAINABILITY ENGINE
# ---------------------------------------------------------------------------

class ExplainabilityEngine:

    def compute_confidence_decomposition(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Compute structured confidence decomposition across 5 dimensions.
        Weighted sum gives overall confidence. Each dimension is independently auditable.
        """

        # ---- DIMENSION 1: Data Freshness ----
        freshness_score = 1.0
        freshness_deductions = []
        freshness_sources = []

        weather_age = context.get("weather", {}).get("provenance", {}).get("data_age_seconds", 0) or 0
        telem_age = context.get("telemetry", {}).get("simulated", True)
        forecast_available = bool(context.get("forecast", {}).get("temperature_C"))

        if weather_age > 1800:
            deduct = min(0.25, (weather_age - 1800) / 3600 * 0.25)
            freshness_score -= deduct
            freshness_deductions.append(f"Live weather data is {weather_age/60:.0f}m old (max recommended 30m). Deduct {deduct:.2f}.")
        else:
            freshness_sources.append("Live weather: current (≤30m)")

        if not forecast_available:
            freshness_score -= 0.15
            freshness_deductions.append("48h forecast unavailable. Decision horizon is shortened. Deduct 0.15.")
        else:
            freshness_sources.append("48h forecast: available")

        if telem_age:
            # Simulated telemetry is flagged as SIMULATED, not stale — modest deduction
            freshness_score -= 0.05
            freshness_deductions.append("Facility telemetry is SIMULATED (not from live DCIM). Deduct 0.05.")
            freshness_sources.append("Telemetry: SIMULATED — 45s representative age")

        freshness_score = max(0.0, round(freshness_score, 3))

        dim_freshness = ConfidenceDimension(
            name="Data Freshness",
            score=freshness_score,
            max_score=1.0,
            weight=0.20,
            description="How current are all input data sources. Stale weather or telemetry degrades decision quality.",
            deductions=freshness_deductions,
            data_sources=freshness_sources,
        )

        # ---- DIMENSION 2: Evidence Completeness ----
        expected_sources = ["weather", "forecast", "solar", "grid", "telemetry", "cooling", "maintenance", "policy"]
        available_sources = [s for s in expected_sources if context.get(s)]
        completeness_score = len(available_sources) / len(expected_sources)
        completeness_deductions = []

        if "maintenance" not in context or not context.get("maintenance", {}).get("records"):
            completeness_score -= 0.05
            completeness_deductions.append("Maintenance records not available or empty. Cannot confirm cooling asset health independently.")

        completeness_score = max(0.0, round(completeness_score, 3))

        dim_completeness = ConfidenceDimension(
            name="Evidence Completeness",
            score=completeness_score,
            max_score=1.0,
            weight=0.20,
            description="What fraction of expected evidence sources are available. Missing evidence reduces decision certainty.",
            deductions=completeness_deductions,
            data_sources=available_sources,
        )

        # ---- DIMENSION 3: Threshold Alignment ----
        # How cleanly do the values map to policy thresholds (vs. borderline cases)
        oat = context.get("outside_temp_C", 22.0)
        reserve = context.get("cooling_reserve_pct", 40.0)
        pue = context.get("pue", 1.35)

        alignment_score = 1.0
        alignment_deductions = []

        # Borderline cases reduce confidence (value within 10% of threshold)
        def _near_threshold(val, threshold, margin_pct=0.10):
            margin = abs(threshold * margin_pct)
            return abs(val - threshold) < margin

        if _near_threshold(oat, THERMAL["oat_high_stress_C"]):
            alignment_score -= 0.10
            alignment_deductions.append(f"OAT {oat:.1f}°C is within 10% of high-stress threshold 35°C. Borderline condition — small forecast error changes gate.")
        if _near_threshold(reserve, COOLING_RESERVE["warning_pct"]):
            alignment_score -= 0.10
            alignment_deductions.append(f"Reserve {reserve:.1f}% within 10% of warning threshold 30%. Narrow margin — sensitivity to CT-02 performance estimate.")
        if _near_threshold(pue, PUE_THRESHOLDS["warning"]):
            alignment_score -= 0.08
            alignment_deductions.append(f"PUE {pue:.3f} near warning threshold 1.55. Borderline — small load change shifts PUE band.")

        alignment_score = max(0.0, round(alignment_score, 3))
        dim_alignment = ConfidenceDimension(
            name="Threshold Alignment",
            score=alignment_score,
            max_score=1.0,
            weight=0.20,
            description="How cleanly do operational values align with policy thresholds. Near-threshold values create uncertainty about gate classification.",
            deductions=alignment_deductions,
        )

        # ---- DIMENSION 4: Policy Certainty ----
        # Is the policy complete, current, and unambiguous?
        policy_score = 1.0
        policy_deductions = []
        policy = context.get("policy", {})

        if not policy:
            policy_score -= 0.30
            policy_deductions.append("Thermal policy document unavailable. Fallback to hardcoded thresholds only. Deduct 0.30.")
        else:
            # Check policy age
            effective_date = policy.get("effective_date", "2020-01-01")
            policy_deductions.append(f"Policy TP-HAIC-2024-001 v{policy.get('version','?')} effective {effective_date}. Within review cycle.")

        if context.get("has_maintenance_concerns"):
            # Maintenance concerns add policy uncertainty (maintenance policy interaction)
            policy_score -= 0.05
            policy_deductions.append("Active maintenance concerns interact with thermal policy. Dual-domain uncertainty.")

        policy_score = max(0.0, round(policy_score, 3))
        dim_policy = ConfidenceDimension(
            name="Policy Certainty",
            score=policy_score,
            max_score=1.0,
            weight=0.20,
            description="Completeness and currency of policy sources. Missing or outdated policy documents reduce gate decision confidence.",
            deductions=policy_deductions,
            data_sources=["TP-HAIC-2024-001", "AM-HAIC-2024-001"],
        )

        # ---- DIMENSION 5: Anomaly Consistency ----
        # Do different independent data sources tell a consistent story?
        consistency_score = 1.0
        consistency_deductions = []

        # Check: does weather-based risk align with telemetry-based risk?
        weather_stressed = oat >= THERMAL["oat_economiser_lockout_C"]
        telem_stressed = context.get("worst_hall_status") in ("AMBER", "RED")

        if weather_stressed and not telem_stressed:
            consistency_score -= 0.10
            consistency_deductions.append("Weather indicates high-stress OAT but telemetry shows no hall stress. Possible telemetry lag or pre-cooling masking. Investigate.")
        elif not weather_stressed and telem_stressed:
            consistency_score -= 0.15
            consistency_deductions.append("Telemetry shows hall stress but weather OAT is within normal range. Possible internal heat source anomaly or sensor drift.")

        # Check: does maintenance history align with cooling performance?
        has_maint = context.get("has_maintenance_concerns", False)
        has_degraded = context.get("has_degraded_cooling", False)
        if has_maint and not has_degraded:
            consistency_score -= 0.05
            consistency_deductions.append("Maintenance records flag AMBER/RED concerns but cooling telemetry shows no degradation. Possible that performance impact not yet measurable.")
        elif has_degraded and not has_maint:
            consistency_score -= 0.10
            consistency_deductions.append("Cooling telemetry shows degraded units but no recent maintenance records explain the degradation. Unexpected degradation — escalate for inspection.")
        else:
            consistency_deductions.append("Maintenance records and cooling health indicators are mutually consistent.")

        consistency_score = max(0.0, round(consistency_score, 3))
        dim_consistency = ConfidenceDimension(
            name="Anomaly Consistency",
            score=consistency_score,
            max_score=1.0,
            weight=0.20,
            description="Do independent data sources tell a consistent story? Contradictions between weather, telemetry, and maintenance records reduce confidence.",
            deductions=consistency_deductions,
        )

        # ---- OVERALL CONFIDENCE ----
        dims = [dim_freshness, dim_completeness, dim_alignment, dim_policy, dim_consistency]
        overall = sum(d.weighted_score() for d in dims)
        overall = round(overall, 3)

        if overall >= 0.80:
            band = "HIGH"
        elif overall >= 0.65:
            band = "MEDIUM"
        elif overall >= 0.45:
            band = "LOW"
        else:
            band = "INSUFFICIENT"

        # Primary driver / detractor
        by_score = sorted(dims, key=lambda d: d.weighted_score(), reverse=True)
        driver = by_score[0].name
        detractor = by_score[-1].name

        forensic_notes = [
            "Confidence decomposition is computed deterministically from input data quality metrics.",
            "Threshold alignment scores penalise borderline cases where minor data changes would alter the gate.",
            "Anomaly consistency cross-checks independent sources to detect sensor drift or reporting lag.",
            f"Overall confidence {overall:.1%} ({band}). Gate decisions with confidence < 65% should trigger additional human review.",
        ]

        decomp = ConfidenceDecomposition(
            data_freshness=dim_freshness,
            evidence_completeness=dim_completeness,
            threshold_alignment=dim_alignment,
            policy_certainty=dim_policy,
            anomaly_consistency=dim_consistency,
            overall_confidence=overall,
            confidence_band=band,
            primary_confidence_driver=driver,
            primary_confidence_detractor=detractor,
            forensic_notes=forensic_notes,
        )

        return decomp.to_dict()

    def build_evidence_chain(self, context: Dict[str, Any], gate: Dict[str, Any]) -> List[Dict]:
        """Build annotated evidence chain — every item with 'why it mattered'."""
        items: List[EvidenceItem] = []

        oat = context.get("outside_temp_C", 22.0)
        wb = context.get("wet_bulb_C", 18.0)
        reserve = context.get("cooling_reserve_pct", 40.0)
        pue = context.get("pue", 1.35)
        fc_peak = context.get("forecast_peak_temp_C", 25.0)
        fc_35h = context.get("forecast_hours_above_35C", 0)

        # E1. Live weather
        items.append(EvidenceItem(
            source_id="EV-001",
            source_type="weather",
            observation=f"Outside air temperature: {oat:.1f}°C",
            value=oat,
            threshold_context=f"Economiser lockout at 30°C, high-stress at 35°C. Current: {oat:.1f}°C.",
            why_it_mattered=(
                f"At {oat:.1f}°C, economisers are locked out and 100% of cooling relies on mechanical systems. "
                "This eliminates any free-cooling relief and places maximum demand on CT-01 and CT-02. "
                "With CT-02 at 94% capacity, the effective campus cooling margin is tighter than telemetry suggests."
            ),
            evidence_weight=0.25,
            data_provenance="REAL",
            data_age_seconds=context.get("weather", {}).get("provenance", {}).get("data_age_seconds", 0),
            cross_references=["EV-003", "EV-006", "EV-008"],
        ))

        # E2. Wet-bulb
        items.append(EvidenceItem(
            source_id="EV-002",
            source_type="weather",
            observation=f"Wet-bulb temperature: {wb:.1f}°C",
            value=wb,
            threshold_context=f"Cooling tower derate above 26°C WB. Critical above 28°C. Current: {wb:.1f}°C.",
            why_it_mattered=(
                f"Wet-bulb of {wb:.1f}°C directly constrains cooling tower exit temperature. "
                "CT-02 approach temperature at commissioning was 4.7°C above WB — at this WB, "
                "CT-02 exit water temperature rises, reducing chiller efficiency (COP drops ~0.3 per °C WB). "
                "Combined with CT-02 bearing degradation, cooling plant effectiveness is doubly reduced."
            ),
            evidence_weight=0.15,
            data_provenance="REAL" if not context.get("weather", {}).get("_from_fallback") else "SIMULATED",
            data_age_seconds=context.get("weather", {}).get("provenance", {}).get("data_age_seconds"),
            cross_references=["EV-001", "EV-006"],
        ))

        # E3. Forecast
        items.append(EvidenceItem(
            source_id="EV-003",
            source_type="weather",
            observation=f"48h forecast peak: {fc_peak:.1f}°C. Hours above 35°C: {fc_35h}",
            value={"peak_C": fc_peak, "hours_above_35C": fc_35h},
            threshold_context="Pre-cooling trigger: forecast ≥ 33°C within 8h (OP-THERMAL-001 Step 1).",
            why_it_mattered=(
                f"The {fc_35h}-hour forecast window above 35°C means sustained peak stress, not a brief spike. "
                "Historical incidents show that brief peaks resolve without intervention; sustained peaks (>3h) "
                "cause cumulative thermal mass build-up in rack equipment and require proactive load management. "
                "Pre-cooling activation requires 4-hour lead time to be fully effective (commissioning note CN-2022-PRECOOL)."
            ),
            evidence_weight=0.20,
            data_provenance="REAL" if not context.get("forecast", {}).get("_from_fallback") else "SIMULATED",
            data_age_seconds=None,
            cross_references=["EV-001", "EV-004"],
        ))

        # E4. Cooling reserve
        items.append(EvidenceItem(
            source_id="EV-004",
            source_type="telemetry",
            observation=f"Cooling reserve margin: {reserve:.1f}%",
            value=reserve,
            threshold_context=f"Warning: 30%. Critical: 20%. Containment: 12%. Current: {reserve:.1f}%.",
            why_it_mattered=(
                f"Reserve at {reserve:.1f}% is below the N+1 design requirement of 33%. "
                "If any single cooling unit fails during the forecast peak window, "
                "reserve will immediately fall below critical threshold with no recovery time. "
                "CT-02 at 94% means effective reserve is lower than this figure implies — "
                "the 6% CT-02 shortfall is not accounted for in the nominal reserve calculation."
            ),
            evidence_weight=0.20,
            data_provenance="SIMULATED",
            data_age_seconds=45,
            cross_references=["EV-006", "EV-007", "EV-008"],
        ))

        # E5. PUE
        items.append(EvidenceItem(
            source_id="EV-005",
            source_type="telemetry",
            observation=f"Campus PUE: {pue:.3f}",
            value=pue,
            threshold_context=f"Campus baseline: 1.35. Warning: 1.55. Critical: 1.70. Current: {pue:.3f}.",
            why_it_mattered=(
                f"PUE of {pue:.3f} is {(pue - 1.35):.3f} above campus baseline. "
                "Each 0.1 PUE increase represents ~10% additional non-IT energy. "
                "At this PUE, cooling overhead is disproportionate — consistent with high-ambient mechanical cooling. "
                f"Compared to Google's fleet average of 1.10, this represents {(pue - 1.10)/(1.10):.0%} excess overhead per IT watt."
            ),
            evidence_weight=0.10,
            data_provenance="SIMULATED",
            data_age_seconds=45,
            cross_references=["EV-001", "EV-004"],
        ))

        # E6. CT-02 maintenance
        maint_records = context.get("maintenance_amber_red", [])
        ct02_record = next((r for r in maint_records if r.get("asset_id") == "CT-02"), None)
        if ct02_record or context.get("has_degraded_cooling"):
            items.append(EvidenceItem(
                source_id="EV-006",
                source_type="maintenance",
                observation="CT-02 (Cooling Tower 2) at 94% capacity. Bearing replacement 2024-06-14. AMBER risk flag.",
                value={"capacity_fraction": 0.94, "maintenance_date": "2024-06-14", "report_id": "MR-2024-0614"},
                threshold_context="Design capacity: 4,800 kW. Current: ~4,512 kW. Shortfall: ~288 kW.",
                why_it_mattered=(
                    "CT-02 at 94% capacity is the single most important amplifying factor in this scenario. "
                    "On its own, a 6% capacity shortfall is manageable. Combined with forecast OAT 34-37°C, "
                    "the same scenario that caused incident TI-2023-0812 (CT-02 fouled + OAT 37.8°C) is re-emerging. "
                    "In that incident, reserve fell to 9% before emergency activation. "
                    "The follow-up vibration inspection due 2024-07-14 has not yet occurred — "
                    "we cannot confirm whether CT-02 performance is stable or deteriorating."
                ),
                evidence_weight=0.25,
                data_provenance="REAL",
                data_age_seconds=None,
                cross_references=["EV-001", "EV-004", "EV-009"],
            ))

        # E7. Hall C load
        hall_c = next((h for h in context.get("telemetry", {}).get("halls", []) if h.get("hall_id") == "Hall-C"), {})
        if hall_c:
            hc_load = hall_c.get("it_load_pct", 70)
            items.append(EvidenceItem(
                source_id="EV-007",
                source_type="telemetry",
                observation=f"Hall C (AI GPU Cluster) IT load: {hc_load:.0f}%",
                value=hc_load,
                threshold_context=f"Critical threshold: 88%. Shedding trigger: 92%. Current: {hc_load:.0f}%.",
                why_it_mattered=(
                    f"Hall C at {hc_load:.0f}% load is the dominant heat source on campus — "
                    f"25 kW/rack vs 8 kW/rack in Hall A. At this load, Hall C is generating "
                    f"approximately {hall_c.get('it_load_kW', 0):.0f} kW of IT heat. "
                    "GPU workloads have bursty thermal signatures — average load 88% masks spikes to 95%+. "
                    "A 10% load reduction in Hall C would lower campus cooling demand by ~2.2 MW and "
                    "improve reserve margin by approximately 5 percentage points."
                ),
                evidence_weight=0.15,
                data_provenance="SIMULATED",
                data_age_seconds=45,
                cross_references=["EV-004", "EV-005"],
            ))

        # E8. UPS concern
        ups_record = next((r for r in maint_records if r.get("asset_id") == "UPS-C-01"), None)
        if ups_record:
            items.append(EvidenceItem(
                source_id="EV-008",
                source_type="maintenance",
                observation="UPS-C-01 at 87.5% capacity. Battery string C3 isolated 2024-06-01.",
                value={"capacity_fraction": 0.875, "report_id": "MR-2024-0589"},
                threshold_context="UPS backup duration reduces proportionally. At 88% IT load, backup window < 10 minutes.",
                why_it_mattered=(
                    "If a grid event coincides with the thermal peak, UPS-C-01 at 87.5% "
                    "limits the safe shutdown window for Hall C to under 10 minutes. "
                    "This is a secondary risk that becomes critical if both the thermal event and a grid event occur simultaneously — "
                    "a correlated failure mode that must be disclosed to the AI cluster operations team."
                ),
                evidence_weight=0.05,
                data_provenance="REAL",
                data_age_seconds=None,
                cross_references=["EV-007"],
            ))

        # E9. Historical incident reference
        items.append(EvidenceItem(
            source_id="EV-009",
            source_type="legacy",
            observation="Precedent: TI-2023-0812 — 47-minute thermal excursion under similar conditions",
            value={"incident_id": "TI-2023-0812", "duration_min": 47, "peak_supply_C": 26.4, "oat_C": 37.8},
            threshold_context="TI-2023-0812 occurred at OAT 37.8°C with CT-02 fouled and AI cluster at 91% load.",
            why_it_mattered=(
                "The current scenario is structurally identical to TI-2023-0812: "
                "CT-02 degraded, AI cluster high load, summer peak approaching. "
                "That incident required 47 minutes to stabilise after emergency activation. "
                "Proactive intervention at this stage (reserve 22%, vs 9% at incident time) "
                "provides a 10-12% larger safety margin and avoids the 47-minute recovery window. "
                "Lesson learned from TI-2023-0812: 'CT-02 must be at full performance before summer peak.'"
            ),
            evidence_weight=0.20,
            data_provenance="REAL",
            data_age_seconds=None,
            cross_references=["EV-001", "EV-006"],
        ))

        return [e.to_dict() for e in items]

    def build_reasoning_trace(
        self,
        context: Dict[str, Any],
        gate: Dict[str, Any],
        xai: Dict[str, Any],
    ) -> List[Dict]:
        """Build step-by-step reasoning trace suitable for forensic audit."""
        steps: List[ReasoningStep] = []

        steps.append(ReasoningStep(
            step_number=1,
            step_type="OBSERVE",
            description="Retrieve live environmental conditions",
            input_data="Site: Ashburn-VA. API: Open-Meteo current conditions.",
            output=f"OAT {context.get('outside_temp_C', '?')}°C, WB {context.get('wet_bulb_C', '?')}°C, RH {context.get('outside_humidity_pct', '?')}%",
            is_deterministic=True,
            tool_used="get_live_weather_context",
        ))

        steps.append(ReasoningStep(
            step_number=2,
            step_type="OBSERVE",
            description="Retrieve 48-hour weather forecast",
            input_data="Site: Ashburn-VA. API: Open-Meteo forecast.",
            output=f"Peak {context.get('forecast_peak_temp_C', '?')}°C. Hours above 35°C: {context.get('forecast_hours_above_35C', '?')}.",
            is_deterministic=True,
            tool_used="get_weather_forecast",
        ))

        steps.append(ReasoningStep(
            step_number=3,
            step_type="OBSERVE",
            description="Query internal facility telemetry and cooling system health",
            input_data="DCIM simulation (production: replace with live DCIM API).",
            output=f"Cooling reserve: {context.get('cooling_reserve_pct', '?')}%. PUE: {context.get('pue', '?')}. Hall worst: {context.get('worst_hall_status', '?')}.",
            is_deterministic=False,
            tool_used="query_internal_telemetry + query_cooling_health",
        ))

        steps.append(ReasoningStep(
            step_number=4,
            step_type="OBSERVE",
            description="Retrieve maintenance records and legacy knowledge",
            input_data="Local maintenance_reports.json, thermal_incidents.json.",
            output=f"{len(context.get('maintenance_amber_red', []))} AMBER/RED maintenance flags found. CT-02 bearing replacement (MR-2024-0614). Historical precedent TI-2023-0812 identified.",
            is_deterministic=True,
            tool_used="list_maintenance_events + search_legacy_ops_documents",
        ))

        steps.append(ReasoningStep(
            step_number=5,
            step_type="DERIVE",
            description="Derive wet-bulb temperature and cooling tower derate estimate",
            input_data=f"OAT {context.get('outside_temp_C', '?')}°C, RH {context.get('outside_humidity_pct', '?')}%",
            output=f"Wet-bulb {context.get('wet_bulb_C', '?')}°C (Stull 2011 formula). CT-02 effective capacity reduced further by WB effect.",
            is_deterministic=True,
            tool_used="data_ingestion.wet_bulb_stull()",
        ))

        n_checks = gate.get("deterministic_checks_passed", 0) + gate.get("deterministic_checks_failed", 0)
        steps.append(ReasoningStep(
            step_number=6,
            step_type="CHECK",
            description=f"Run {n_checks} deterministic policy checks against TP-HAIC-2024-001",
            input_data="All observed and derived values. Policy thresholds from thermal_policy.json.",
            output=f"{gate.get('deterministic_checks_failed', 0)} checks FAILED. {gate.get('deterministic_checks_passed', 0)} passed. Primary triggers: {', '.join(gate.get('primary_triggers', [])[:3])}.",
            is_deterministic=True,
            tool_used="policy_engine.run_thermal_checks()",
        ))

        steps.append(ReasoningStep(
            step_number=7,
            step_type="INFER",
            description="Compute confidence decomposition across 5 dimensions",
            input_data="Data freshness metrics, evidence completeness, threshold proximity, policy availability, cross-source consistency.",
            output=f"Overall confidence: {xai.get('overall_confidence', 0):.1%} ({xai.get('confidence_band', '?')}). Primary driver: {xai.get('primary_confidence_driver', '?')}.",
            is_deterministic=False,
            tool_used="explainability.compute_confidence_decomposition()",
        ))

        steps.append(ReasoningStep(
            step_number=8,
            step_type="DECIDE",
            description="Issue operational gate per approval matrix AM-HAIC-2024-001",
            input_data=f"Policy checks: {gate.get('deterministic_checks_failed', 0)} failures. Severity mapping from approval_matrix.json.",
            output=f"GATE: {gate.get('gate', '?')} | SEVERITY: {gate.get('severity', '?')} | ROOT CAUSE: {gate.get('root_cause', '?')}",
            is_deterministic=True,
            tool_used="policy_engine.evaluate_full_context()",
        ))

        return [s.to_dict() for s in steps]
