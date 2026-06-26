"""
scenario_engine.py — Hyperscale Asset Intelligence Copilot
Scenario management: prebuilt demo scenarios, analyst interactive mode,
counterfactual simulation, event timeline generation.
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional, Tuple

from src.data_generator import ScenarioConditions, DEMO_SCENARIO, BASELINE_SCENARIO
from src.config import THERMAL, COOLING_RESERVE


# ---------------------------------------------------------------------------
# COUNTERFACTUAL DEFINITION
# ---------------------------------------------------------------------------

@dataclass
class Counterfactual:
    cf_id: str
    label: str
    description: str
    modifications: Dict[str, Any]
    hypothesis: str
    expected_impact: str


STANDARD_COUNTERFACTUALS: List[Counterfactual] = [
    Counterfactual(
        cf_id="CF-001",
        label="OAT 3°C Lower",
        description="Outside air temperature reduced by 3°C (e.g., cloud cover or earlier onset of sea breeze)",
        modifications={"outside_temp_C": 31.2},  # 34.2 - 3
        hypothesis="If ambient were 31°C instead of 34°C, would the gate change?",
        expected_impact="Cooling tower capacity increases ~5%. Economiser lockout threshold not reached. Reserve margin improves ~4-5 percentage points.",
    ),
    Counterfactual(
        cf_id="CF-002",
        label="CT-02 at Full Capacity",
        description="Cooling Tower 2 at 100% design capacity (no bearing degradation)",
        modifications={"ct02_performance_fraction": 1.00},
        hypothesis="If CT-02 had not needed the bearing replacement, would campus reserve be adequate?",
        expected_impact="Campus cooling capacity increases by ~288 kW. Reserve margin improves 3-4 percentage points.",
    ),
    Counterfactual(
        cf_id="CF-003",
        label="Hall C Load at 70% (Load Shifted)",
        description="Hall C AI cluster workload reduced to 70% by shifting batch jobs to Hall A",
        modifications={"hall_c_it_load_fraction": 0.70, "hall_a_it_load_fraction": 0.75},
        hypothesis="If non-critical AI batch workloads were shifted out of Hall C now, does the gate improve?",
        expected_impact="Cooling demand from Hall C drops ~4 MW. Campus reserve margin improves ~8-10 percentage points. PUE improves ~0.05.",
    ),
    Counterfactual(
        cf_id="CF-004",
        label="Pre-Cooling Active",
        description="Pre-cooling protocol OP-THERMAL-001 already activated 4 hours ago",
        modifications={"precooling_active": True},
        hypothesis="If pre-cooling had been activated at the 4-hour mark, what would the current state be?",
        expected_impact="Supply air temp in Hall C drops 2-2.5°C. PUE increases slightly during pre-cool phase. Gate likely improves.",
    ),
    Counterfactual(
        cf_id="CF-005",
        label="Combined Best Case",
        description="All mitigations in place: CT-02 healthy, Hall C at 70%, pre-cooling active",
        modifications={
            "ct02_performance_fraction": 1.00,
            "hall_c_it_load_fraction": 0.70,
            "hall_a_it_load_fraction": 0.72,
            "precooling_active": True,
        },
        hypothesis="If all available mitigations were applied, would the system be fully safe?",
        expected_impact="Expected gate: SAFE. Reserve margin ~35-40%. Validates that interventions are sufficient if executed promptly.",
    ),
    Counterfactual(
        cf_id="CF-006",
        label="Worst Case: CT-01 Also Degraded",
        description="Hypothetical: both cooling towers at 90% capacity during peak",
        modifications={
            "ct01_performance_fraction": 0.90,
            "ct02_performance_fraction": 0.94,
            "outside_temp_C": 37.5,  # Higher ambient
        },
        hypothesis="What if CT-01 had also shown degradation symptoms? How close to TI-2023-0812 conditions?",
        expected_impact="Expected gate: CONTAINMENT_REQUIRED. Models the exact conditions of TI-2023-0812. Used for contingency planning.",
    ),
]


# ---------------------------------------------------------------------------
# TIMELINE EVENT
# ---------------------------------------------------------------------------

@dataclass
class TimelineEvent:
    time_offset_min: int    # Minutes relative to T0 (current time)
    event_type: str         # ALERT / TRIGGER / ACTION / MILESTONE / FORECAST
    title: str
    description: str
    severity: str           # GREEN / AMBER / RED
    evidence_ref: Optional[str] = None
    action_required: bool = False

    def to_dict(self):
        return asdict(self)


def generate_scenario_timeline(context: Dict[str, Any], gate: Dict[str, Any]) -> List[Dict]:
    """
    Generate a temporal scenario timeline showing how the agent moved
    from data ingestion to recommendation.
    """
    events: List[TimelineEvent] = []
    oat = context.get("outside_temp_C", 22.0)
    reserve = context.get("cooling_reserve_pct", 40.0)
    fc_peak = context.get("forecast_peak_temp_C", 30.0)
    fc_35h = context.get("forecast_hours_above_35C", 0)
    gate_val = gate.get("gate", "SAFE")

    # T-240 min: Maintenance flag created
    events.append(TimelineEvent(
        time_offset_min=-14400,   # 10 days ago (display: "10 days prior")
        event_type="MILESTONE",
        title="CT-02 Bearing Replacement Completed",
        description="MR-2024-0614: Bearing replaced, performance at 94%. Follow-up inspection scheduled 2024-07-14. AMBER risk flag raised.",
        severity="AMBER",
        evidence_ref="EV-006",
    ))

    # T-120 min: Pre-cooling trigger window opened
    events.append(TimelineEvent(
        time_offset_min=-120,
        event_type="TRIGGER",
        title="Pre-Cooling Activation Window Opened",
        description=f"48h forecast first showed peak temperature {fc_peak:.1f}°C — above 33°C trigger for OP-THERMAL-001. 4-hour lead time window now active.",
        severity="AMBER",
        action_required=True,
        evidence_ref="EV-003",
    ))

    # T-60 min: AI cluster load reached critical
    events.append(TimelineEvent(
        time_offset_min=-60,
        event_type="ALERT",
        title="Hall C IT Load Reached Warning Threshold",
        description="Hall C AI GPU cluster crossed 80% IT load utilisation. Thermal flux increasing. No action taken.",
        severity="AMBER",
        evidence_ref="EV-007",
    ))

    # T-30 min: Cooling reserve warning
    if reserve < COOLING_RESERVE["warning_pct"]:
        events.append(TimelineEvent(
            time_offset_min=-30,
            event_type="ALERT",
            title="Cooling Reserve Below Warning Threshold",
            description=f"Campus cooling reserve fell below 30% (current: {reserve:.1f}%). N+1 redundancy margin breached.",
            severity="AMBER",
            action_required=True,
            evidence_ref="EV-004",
        ))

    # T=0: Current assessment
    severity_map = {
        "SAFE": "GREEN",
        "OPERATOR_APPROVAL": "AMBER",
        "EXECUTIVE_APPROVAL": "RED",
        "CONTAINMENT_REQUIRED": "RED",
    }
    events.append(TimelineEvent(
        time_offset_min=0,
        event_type="MILESTONE",
        title=f"AI Copilot Assessment — Gate: {gate_val}",
        description=(
            f"Full evidence context evaluated. {gate.get('deterministic_checks_failed', 0)} policy checks failed. "
            f"Root cause: {gate.get('root_cause', 'N/A')}. "
            f"Confidence: {gate.get('confidence', 0):.0%}."
        ),
        severity=severity_map.get(gate_val, "AMBER"),
        evidence_ref=None,
        action_required=gate_val != "SAFE",
    ))

    # T+30 min: Forecast temperature rising
    events.append(TimelineEvent(
        time_offset_min=30,
        event_type="FORECAST",
        title="OAT Forecast to Continue Rising",
        description=f"Temperature projected to reach {min(fc_peak, oat + 2):.1f}°C in next 30 minutes. Wet-bulb rising concurrently.",
        severity="AMBER",
        evidence_ref="EV-003",
    ))

    # T+60 min: Critical window if no action
    if gate_val in ("OPERATOR_APPROVAL", "EXECUTIVE_APPROVAL", "CONTAINMENT_REQUIRED"):
        events.append(TimelineEvent(
            time_offset_min=60,
            event_type="TRIGGER",
            title="Critical Decision Window: Pre-Cooling Effectiveness Deadline",
            description="Pre-cooling activated now achieves 75% of maximum effectiveness. Delay beyond this point reduces supply air temperature improvement to <1°C.",
            severity="RED",
            action_required=True,
            evidence_ref="EV-003",
        ))

    # T+120 min: Peak OAT expected
    events.append(TimelineEvent(
        time_offset_min=120,
        event_type="FORECAST",
        title=f"Forecast Peak: {fc_peak:.1f}°C Expected",
        description=f"Maximum ambient temperature window. Cooling tower capacity at minimum. All {fc_35h} high-stress hours centred around this period.",
        severity="RED" if fc_peak >= 35 else "AMBER",
        evidence_ref="EV-003",
        action_required=False,
    ))

    # T+180 min: System resolution or escalation
    events.append(TimelineEvent(
        time_offset_min=180,
        event_type="MILESTONE",
        title="Next Scheduled Review Checkpoint",
        description=f"System reassessment required. If mitigations applied, reserve expected to recover to ~{min(reserve + 8, 40):.0f}%. Gate re-evaluated.",
        severity="GREEN" if gate_val == "SAFE" else "AMBER",
        action_required=False,
    ))

    return [e.to_dict() for e in sorted(events, key=lambda x: x.time_offset_min)]


# ---------------------------------------------------------------------------
# SCENARIO REGISTRY
# ---------------------------------------------------------------------------

SCENARIO_REGISTRY: Dict[str, ScenarioConditions] = {
    "Demo: Summer Heat Stress": DEMO_SCENARIO,
    "Baseline: Normal Operations": BASELINE_SCENARIO,
    "Moderate Risk": ScenarioConditions(
        outside_temp_C=30.0, outside_humidity_pct=55.0,
        ct02_performance_fraction=0.97, ct01_performance_fraction=1.00,
        hall_c_it_load_fraction=0.78, hall_b_it_load_fraction=0.65,
        hall_a_it_load_fraction=0.55, ups_c_capacity_fraction=1.00,
        label="Moderate Risk", description="Warm day, CT-02 slightly degraded, moderate AI load.",
    ),
    "Peak Stress + Precooling": ScenarioConditions(
        outside_temp_C=37.0, outside_humidity_pct=65.0,
        ct02_performance_fraction=0.94, ct01_performance_fraction=1.00,
        hall_c_it_load_fraction=0.88, hall_b_it_load_fraction=0.72,
        hall_a_it_load_fraction=0.58, ups_c_capacity_fraction=0.875,
        precooling_active=True,
        label="Peak Stress + Precooling", description="Worst-case ambient with pre-cooling already active.",
    ),
    "Near-TI-2023-0812 Conditions": ScenarioConditions(
        outside_temp_C=37.8, outside_humidity_pct=68.0,
        ct02_performance_fraction=0.80, ct01_performance_fraction=1.00,
        hall_c_it_load_fraction=0.91, hall_b_it_load_fraction=0.75,
        hall_a_it_load_fraction=0.60, ups_c_capacity_fraction=0.875,
        label="Near-TI-2023-0812 Conditions",
        description="Replication of 2023-08-12 incident conditions. CT-02 severely degraded. High AI load.",
    ),
}


def get_scenario(label: str) -> ScenarioConditions:
    """Look up a scenario by label or return demo scenario."""
    return SCENARIO_REGISTRY.get(label, DEMO_SCENARIO)


def list_scenarios() -> List[str]:
    return list(SCENARIO_REGISTRY.keys())
