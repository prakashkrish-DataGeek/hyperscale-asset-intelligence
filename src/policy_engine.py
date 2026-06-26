"""
policy_engine.py — Hyperscale Asset Intelligence Copilot
Deterministic policy engine: threshold checks, gate computation, approval matrix,
escalation classification. All logic is auditable and traceable.
No probabilistic inference here — this is the governed layer.
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

from src.config import THERMAL, COOLING_RESERVE, PUE_THRESHOLDS, IT_LOAD


# ---------------------------------------------------------------------------
# POLICY CHECK RESULT
# ---------------------------------------------------------------------------

@dataclass
class PolicyCheck:
    rule_id: str
    description: str
    value: Any
    threshold: Any
    threshold_label: str
    passed: bool
    severity: str    # GREEN / AMBER / RED / CRITICAL
    policy_source: str
    why_it_matters: str

    def to_dict(self):
        return asdict(self)


# ---------------------------------------------------------------------------
# GATE DECISION
# ---------------------------------------------------------------------------

@dataclass
class GateDecision:
    gate: str             # SAFE / OPERATOR_APPROVAL / EXECUTIVE_APPROVAL / CONTAINMENT_REQUIRED
    severity: str         # P5_ADVISORY to P1_EMERGENCY
    confidence: float     # 0.0–1.0
    primary_triggers: List[str]
    root_cause: str
    root_cause_detail: str
    recommended_mitigations: List[Dict[str, str]]
    alternatives_considered: List[Dict[str, str]]
    approval_path: Optional[str]
    approval_roles: List[str]
    restart_conditions: List[str]
    policy_checks: List[PolicyCheck]
    deterministic_checks_passed: int
    deterministic_checks_failed: int
    escalation_level: str
    notification_targets: List[str]
    next_review_minutes: int
    decision_timestamp: str

    def to_dict(self):
        d = asdict(self)
        return d


# ---------------------------------------------------------------------------
# POLICY ENGINE
# ---------------------------------------------------------------------------

class PolicyEngine:
    """
    Deterministic policy evaluation.
    All threshold comparisons are rule-based — no ML, no probability.
    The probabilistic confidence layer is handled by explainability.py.
    """

    def _check(
        self, rule_id: str, description: str, value: float, threshold: float,
        threshold_label: str, fail_severity: str, policy_source: str,
        why_it_matters: str, invert: bool = False,
    ) -> PolicyCheck:
        """invert=False means 'value >= threshold is a FAIL'. invert=True means 'value <= threshold is a FAIL'."""
        passed = (value < threshold) if not invert else (value > threshold)
        return PolicyCheck(
            rule_id=rule_id,
            description=description,
            value=value,
            threshold=threshold,
            threshold_label=threshold_label,
            passed=passed,
            severity=fail_severity if not passed else "GREEN",
            policy_source=policy_source,
            why_it_matters=why_it_matters,
        )

    def run_thermal_checks(self, context: Dict[str, Any]) -> List[PolicyCheck]:
        """All deterministic thermal threshold checks."""
        checks = []
        oat = context.get("outside_temp_C", 22.0)
        wb = context.get("wet_bulb_C", 18.0)
        reserve = context.get("cooling_reserve_pct", 40.0)
        pue = context.get("pue", 1.35)
        halls = context.get("telemetry", {}).get("halls", [])
        fc_peak = context.get("forecast_peak_temp_C", 25.0)
        fc_35h = context.get("forecast_hours_above_35C", 0)

        # 1. Outside air temperature
        checks.append(self._check(
            "TC-001", "Outside Air Temperature vs Economiser Lockout",
            oat, THERMAL["oat_economiser_lockout_C"], "Economiser lockout 30°C",
            "AMBER", "TP-HAIC-2024-001 §thresholds.outside_air_temperature",
            "Above 30°C, 100% of cooling load is on mechanical systems. No economiser relief. "
            "Reserve margin is under full pressure. Cost and carbon intensity spike.",
        ))
        checks.append(self._check(
            "TC-002", "Outside Air Temperature vs High Stress Threshold",
            oat, THERMAL["oat_high_stress_C"], "High stress 35°C",
            "RED", "TP-HAIC-2024-001 §thresholds.outside_air_temperature",
            "Above 35°C, cooling tower capacity degrades 20-35% (wet-bulb effect). "
            "Historical incidents TI-2023-0812 occurred at 37.8°C OAT with CT-02 degraded.",
        ))

        # 2. Wet-bulb temperature
        checks.append(self._check(
            "TC-003", "Wet-Bulb Temperature vs Cooling Tower Derate",
            wb, THERMAL["wet_bulb_derate_C"], "WB derate threshold 26°C",
            "AMBER", "TP-HAIC-2024-001 §thresholds.wet_bulb_temperature",
            "Cooling tower efficiency is a direct function of wet-bulb temperature. "
            "Above 26°C WB, tower approach temperature increases and effective capacity falls below design.",
        ))
        checks.append(self._check(
            "TC-004", "Wet-Bulb Temperature vs Critical Threshold",
            wb, THERMAL["wet_bulb_critical_C"], "WB critical 28°C",
            "RED", "TP-HAIC-2024-001 §thresholds.wet_bulb_temperature",
            "Above 28°C WB, cooling tower capacity falls 20-35% below design. "
            "Combined with CT-02 at 94%, total cooling capacity is critically compromised.",
        ))

        # 3. Cooling reserve margin  (invert=True: FAIL when reserve < threshold)
        checks.append(self._check(
            "TC-005", "Cooling Reserve Margin vs Warning Threshold",
            reserve, COOLING_RESERVE["warning_pct"], "Reserve warning 30%",
            "AMBER", "TP-HAIC-2024-001 §thresholds.cooling_reserve_margin",
            "Below 30% reserve, N+1 cooling redundancy is compromised. A single unit failure "
            "would push reserve below critical threshold immediately.",
            invert=True,
        ))
        checks.append(self._check(
            "TC-006", "Cooling Reserve Margin vs Critical Threshold",
            reserve, COOLING_RESERVE["critical_pct"], "Reserve critical 20%",
            "RED", "TP-HAIC-2024-001 §thresholds.cooling_reserve_margin",
            "Below 20% reserve, any single unit failure causes unmanaged thermal excursion. "
            "Incident TI-2023-0812 reached 9% reserve before emergency activation.",
            invert=True,
        ))
        checks.append(self._check(
            "TC-007", "Cooling Reserve Margin vs Containment Threshold",
            reserve, COOLING_RESERVE["containment_pct"], "Reserve containment 12%",
            "CRITICAL", "TP-HAIC-2024-001 §thresholds.cooling_reserve_margin",
            "Containment protocol mandatory. Workload restart prohibited.",
            invert=True,
        ))

        # 4. PUE
        checks.append(self._check(
            "TC-008", "Campus PUE vs Warning Threshold",
            pue, PUE_THRESHOLDS["warning"], "PUE warning 1.55",
            "AMBER", "TP-HAIC-2024-001 §thresholds.pue",
            "PUE above 1.55 indicates significant cooling inefficiency. "
            "Each 0.1 PUE increase adds ~10% to energy cost and carbon footprint.",
        ))
        checks.append(self._check(
            "TC-009", "Campus PUE vs Critical Threshold",
            pue, PUE_THRESHOLDS["critical"], "PUE critical 1.70",
            "RED", "TP-HAIC-2024-001 §thresholds.pue",
            "PUE above 1.70 indicates systemic cooling failure or severe inefficiency. "
            "Regulatory and SLA implications.",
        ))

        # 5. Per-hall supply air temperature
        for hall in halls:
            s = hall.get("supply_air_temp_C", 18.0)
            hid = hall.get("hall_id", "?")
            checks.append(self._check(
                f"TC-010-{hid}", f"{hid} Supply Air vs Warning",
                s, THERMAL["supply_air_warning_C"], "Supply warning 22°C",
                "AMBER", "TP-HAIC-2024-001 §thresholds.supply_air_temperature",
                f"ASHRAE A1 equipment rated for 15-32°C inlet. {hid} supply at {s:.1f}°C. "
                "Above 22°C, reliability risk begins to accumulate on dense AI GPU racks.",
            ))
            checks.append(self._check(
                f"TC-011-{hid}", f"{hid} Supply Air vs Critical",
                s, THERMAL["supply_air_critical_C"], "Supply critical 25°C",
                "RED", "TP-HAIC-2024-001 §thresholds.supply_air_temperature",
                f"{hid} supply {s:.1f}°C at or above critical threshold. "
                "OEM thermal derating of GPU servers begins above 25°C inlet. Hard-stop required.",
            ))

        # 6. Forecast peak check
        checks.append(self._check(
            "TC-012", "Forecast Peak Temp vs High Stress",
            fc_peak, THERMAL["oat_high_stress_C"], "Forecast peak stress 35°C",
            "AMBER", "TP-HAIC-2024-001",
            f"48-hour forecast peak of {fc_peak:.1f}°C will reach high-stress territory. "
            "Pre-cooling activation should be considered at least 4 hours before peak.",
        ))
        checks.append(self._check(
            "TC-013", "Forecast Hours Above 35°C (48h window)",
            fc_35h, 3, "≥3 hours above 35°C",
            "RED", "TP-HAIC-2024-001",
            f"{fc_35h} hours forecast above 35°C in the next 48h. "
            "Sustained high ambient is more damaging than brief peaks — cooling plant has less recovery time.",
        ))

        return checks

    def compute_operational_gate_from_snapshot(
        self,
        snap: Dict[str, Any],
        outside_temp_C: float = 22.0,
    ) -> Dict[str, Any]:
        """Lightweight gate check for counterfactual simulations."""
        fake_context = {
            "outside_temp_C": outside_temp_C,
            "wet_bulb_C": 18.0,
            "cooling_reserve_pct": snap.get("cooling", {}).get("reserve_margin_pct", 40.0),
            "pue": snap.get("power", {}).get("pue", 1.35),
            "forecast_peak_temp_C": outside_temp_C + 2,
            "forecast_hours_above_35C": 0,
            "telemetry": snap,
        }
        checks = self.run_thermal_checks(fake_context)
        gate, severity = self._determine_gate(checks, fake_context)
        return {"gate": gate, "severity": severity, "primary_triggers": [c.rule_id for c in checks if not c.passed]}

    def _determine_gate(
        self, checks: List[PolicyCheck], context: Dict[str, Any]
    ) -> Tuple[str, str]:
        """Map policy check results to operational gate."""
        critical_count = sum(1 for c in checks if c.severity == "CRITICAL" and not c.passed)
        red_count = sum(1 for c in checks if c.severity == "RED" and not c.passed)
        amber_count = sum(1 for c in checks if c.severity == "AMBER" and not c.passed)

        has_maintenance_concern = context.get("has_maintenance_concerns", False)
        has_degraded_cooling = context.get("has_degraded_cooling", False)
        degraded_count = len(context.get("degraded_cooling_units", []))

        if critical_count > 0 or red_count >= 3:
            return "CONTAINMENT_REQUIRED", "P1_EMERGENCY"
        elif red_count >= 2 or (red_count >= 1 and degraded_count >= 2):
            return "EXECUTIVE_APPROVAL", "P2_CRITICAL"
        elif red_count >= 1 or (amber_count >= 3 and has_degraded_cooling):
            return "OPERATOR_APPROVAL", "P3_ELEVATED"
        elif amber_count >= 2 or (amber_count >= 1 and (has_maintenance_concern or has_degraded_cooling)):
            return "OPERATOR_APPROVAL", "P4_WARNING"
        elif amber_count >= 1:
            return "OPERATOR_APPROVAL", "P4_WARNING"
        else:
            return "SAFE", "P5_ADVISORY"

    def _build_mitigations(self, gate: str, checks: List[PolicyCheck], context: Dict[str, Any]) -> List[Dict]:
        mitigations = []
        reserve = context.get("cooling_reserve_pct", 40.0)
        oat = context.get("outside_temp_C", 22.0)
        fc_peak = context.get("forecast_peak_temp_C", 30.0)

        if reserve < COOLING_RESERVE["warning_pct"]:
            mitigations.append({
                "action": "Activate pre-cooling protocol",
                "procedure": "OP-THERMAL-001",
                "urgency": "IMMEDIATE" if fc_peak >= 35 else "WITHIN_2H",
                "expected_impact": "Lowers supply air temp 2-2.5°C if activated ≥4h before peak. Reduces reserve consumption rate.",
                "authority": "Senior Facility Operator (L3+)",
            })

        if any(not c.passed and "Hall-C" in c.rule_id for c in checks):
            mitigations.append({
                "action": "Shift non-critical AI batch workloads from Hall C to Hall A",
                "procedure": "Coordinate with AI Cluster Operations",
                "urgency": "WITHIN_1H",
                "expected_impact": "Reduces Hall C IT load by 15-20%. Supply temp drops ~1.5°C. Reserve improves 3-5%.",
                "authority": "AI Cluster Operations Manager",
            })

        if context.get("has_degraded_cooling"):
            mitigations.append({
                "action": "Issue maintenance hold on CT-02 follow-up inspection",
                "procedure": "MR-2024-0614 follow-up action",
                "urgency": "WITHIN_4H",
                "expected_impact": "Confirm CT-02 capacity and vibration signature. If deteriorating, invoke standby cooling plan.",
                "authority": "Senior HVAC Technician + Shift Lead",
            })

        if context.get("demand_response_active"):
            mitigations.append({
                "action": "Activate demand response load reduction plan",
                "procedure": "OP-ENERGY-001",
                "urgency": "WITHIN_30M",
                "expected_impact": "10% overall energy reduction. Reduces grid stress and cost. No thermal impact if cooling load maintained.",
                "authority": "Duty Operator",
            })

        if oat >= THERMAL["oat_high_stress_C"]:
            mitigations.append({
                "action": "Increase DCIM monitoring frequency to 2-minute refresh",
                "procedure": "OP-THERMAL-001 Step 5",
                "urgency": "IMMEDIATE",
                "expected_impact": "Earlier detection of supply temperature drift. Reduces time-to-response by 3-5 minutes.",
                "authority": "Duty Operator",
            })

        return mitigations

    def _build_alternatives(self, gate: str, context: Dict[str, Any]) -> List[Dict]:
        """Alternative hypotheses considered and rejected."""
        alts = []

        if gate != "SAFE":
            alts.append({
                "hypothesis": "The thermal risk will self-resolve as ambient cools overnight",
                "rejected_because": (
                    f"Forecast shows {context.get('forecast_hours_above_35C', 0)} hours above 35°C in the next 48h. "
                    "Historical TI-2023-0812 shows that waiting for natural cooling resulted in 47-minute thermal excursion. "
                    "ASHRAE best practice requires proactive intervention at reserve < 30%."
                ),
            })

        if gate in ("OPERATOR_APPROVAL", "EXECUTIVE_APPROVAL", "CONTAINMENT_REQUIRED"):
            alts.append({
                "hypothesis": "The cooling reserve shortfall is within acceptable operational variance",
                "rejected_because": (
                    f"Reserve at {context.get('cooling_reserve_pct', 40):.1f}% is below policy-mandated warning of "
                    f"{COOLING_RESERVE['warning_pct']}%. N+1 design requires {COOLING_RESERVE['target_pct']}% minimum. "
                    "CT-02 at 94% capacity means reserve is effectively lower than telemetry indicates."
                ),
            })

        alts.append({
            "hypothesis": "CT-02 maintenance performance shortfall is within normal commissioning variation",
            "rejected_because": (
                "CT-02 originally commissioned at 98.2% (within ±5% tolerance). Current 94% is the result of "
                "post-maintenance bearing replacement, not commissioning variation. MR-2024-0614 notes 6% shortfall "
                "as a known deficiency requiring follow-up. Under 35°C OAT, this translates to 3-4% lower campus reserve margin."
            ),
        })

        return alts

    def evaluate_full_context(self, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Full deterministic policy evaluation.
        Returns complete GateDecision as dict.
        """
        import time as _time

        checks = self.run_thermal_checks(context)
        gate, severity = self._determine_gate(checks, context)

        failed_checks = [c for c in checks if not c.passed]
        passed_checks = [c for c in checks if c.passed]

        # Root cause determination
        if not failed_checks:
            root_cause = "No policy violations detected"
            root_cause_detail = "All thermal, cooling reserve, and PUE thresholds within normal operating range."
        else:
            # Primary root cause = highest-severity failed check
            severity_order = {"CRITICAL": 4, "RED": 3, "AMBER": 2, "GREEN": 1}
            top_check = max(failed_checks, key=lambda c: severity_order.get(c.severity, 0))
            root_cause = top_check.description
            root_cause_detail = top_check.why_it_matters

        # Approval path
        approval_map = {
            "SAFE": None,
            "OPERATOR_APPROVAL": "Senior Facility Operator (L3+) sign-off required within 15 minutes",
            "EXECUTIVE_APPROVAL": "VP Infrastructure or Director Facility Ops dual sign-off required within 10 minutes",
            "CONTAINMENT_REQUIRED": "Director Facility Ops + VP Infrastructure joint sign-off. No restart until all conditions cleared.",
        }
        roles_map = {
            "SAFE": [],
            "OPERATOR_APPROVAL": ["Senior Facility Operator (L3+)", "Shift Lead"],
            "EXECUTIVE_APPROVAL": ["VP Infrastructure", "Director Facility Operations", "Risk Management"],
            "CONTAINMENT_REQUIRED": ["Director Facility Operations", "VP Infrastructure", "CTO On-Call", "All Tier-1 On-Call"],
        }
        notifications_map = {
            "SAFE": ["Ops Duty Manager"],
            "OPERATOR_APPROVAL": ["Ops Duty Manager", "Shift Lead", "Thermal Engineer On-Call"],
            "EXECUTIVE_APPROVAL": ["VP Infrastructure", "Director Facilities", "CTO On-Call", "Risk Management"],
            "CONTAINMENT_REQUIRED": ["All Tier-1 On-Call", "Executive Team", "Colocation Customer Notifications"],
        }

        # Restart conditions
        restart_conditions = []
        if gate in ("OPERATOR_APPROVAL", "EXECUTIVE_APPROVAL", "CONTAINMENT_REQUIRED"):
            restart_conditions = [
                "Supply air temperature below critical threshold (25°C)",
                "Cooling reserve above warning threshold (30%)",
                "All cooling trains operational or formally bypassed with documented risk acceptance",
                "PUE below warning threshold (1.55)",
                "Operator sign-off obtained from authorised approver",
                "Maintenance holds reviewed and cleared or formally risk-accepted",
            ]

        review_map = {
            "SAFE": 60,
            "OPERATOR_APPROVAL": 15,
            "EXECUTIVE_APPROVAL": 10,
            "CONTAINMENT_REQUIRED": 5,
        }

        # Confidence estimate (deterministic component only — full confidence in explainability.py)
        n_checks = len(checks)
        n_failed = len(failed_checks)
        det_confidence = 1.0 - (n_failed / n_checks * 0.3) if n_checks > 0 else 0.7

        mitigations = self._build_mitigations(gate, checks, context)
        alternatives = self._build_alternatives(gate, context)

        decision = GateDecision(
            gate=gate,
            severity=severity,
            confidence=round(det_confidence, 3),
            primary_triggers=[c.rule_id for c in failed_checks],
            root_cause=root_cause,
            root_cause_detail=root_cause_detail,
            recommended_mitigations=mitigations,
            alternatives_considered=alternatives,
            approval_path=approval_map.get(gate),
            approval_roles=roles_map.get(gate, []),
            restart_conditions=restart_conditions,
            policy_checks=checks,
            deterministic_checks_passed=len(passed_checks),
            deterministic_checks_failed=len(failed_checks),
            escalation_level=severity,
            notification_targets=notifications_map.get(gate, []),
            next_review_minutes=review_map.get(gate, 30),
            decision_timestamp=_time.strftime("%Y-%m-%dT%H:%M:%SZ", _time.gmtime()),
        )

        result = decision.to_dict()
        # Convert PolicyCheck dataclasses to dicts inside list
        result["policy_checks"] = [c.to_dict() for c in checks]
        return result
