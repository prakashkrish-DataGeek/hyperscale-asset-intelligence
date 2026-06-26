"""
data_generator.py — Hyperscale Asset Intelligence Copilot
Simulated facility telemetry: hall temperatures, cooling health, power metrics.
All values are SIMULATED but calibrated to published ASHRAE and industry data.
Scenario injection allows the demo heat-stress event to be replicated.
"""

from __future__ import annotations
import math
import random
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from src.config import HALL_DESIGN, THERMAL, COOLING_RESERVE, IT_LOAD, PUE_THRESHOLDS


# ---------------------------------------------------------------------------
# SCENARIO PARAMETERS  (injected at runtime for demo mode)
# ---------------------------------------------------------------------------

@dataclass
class ScenarioConditions:
    """Conditions injected into the telemetry generator to simulate a scenario."""
    # Outside environment
    outside_temp_C: float = 34.2
    outside_humidity_pct: float = 62.0
    # Cooling system health
    ct02_performance_fraction: float = 0.94   # CT-02 at 94% (post-maintenance)
    ct01_performance_fraction: float = 1.00
    precooling_active: bool = False
    # Workload
    hall_c_it_load_fraction: float = 0.88     # Hall C AI cluster at 88%
    hall_b_it_load_fraction: float = 0.72
    hall_a_it_load_fraction: float = 0.58
    # UPS
    ups_c_capacity_fraction: float = 0.875    # Battery string C3 isolated
    # Scenario label
    label: str = "Demo: Summer Heat Stress"
    description: str = (
        "Northern Virginia campus during July heat wave. OAT 34°C and rising. "
        "CT-02 at 94% post-maintenance. Hall C AI cluster at 88% load. "
        "UPS-C at 87.5% capacity. Cooling reserve deteriorating."
    )


# Default demo scenario
DEMO_SCENARIO = ScenarioConditions()

# Baseline (normal operations)
BASELINE_SCENARIO = ScenarioConditions(
    outside_temp_C=22.0,
    outside_humidity_pct=45.0,
    ct02_performance_fraction=1.00,
    ct01_performance_fraction=1.00,
    hall_c_it_load_fraction=0.70,
    hall_b_it_load_fraction=0.60,
    hall_a_it_load_fraction=0.55,
    ups_c_capacity_fraction=1.00,
    label="Baseline: Normal Operations",
    description="All systems nominal. Mild ambient. Loads within target range.",
)


# ---------------------------------------------------------------------------
# HALL TELEMETRY
# ---------------------------------------------------------------------------

@dataclass
class HallTelemetry:
    hall_id: str
    hall_label: str
    it_load_kW: float
    it_load_pct: float
    supply_air_temp_C: float
    return_air_temp_C: float
    delta_T_K: float
    rack_inlet_max_C: float
    rack_inlet_avg_C: float
    humidity_pct: float
    airflow_efficiency_pct: float
    hot_aisle_containment_integrity_pct: float
    data_freshness_s: float
    status: str   # GREEN / AMBER / RED
    status_reasons: List[str] = field(default_factory=list)
    simulated: bool = True

    def to_dict(self) -> Dict:
        return asdict(self)


def _hall_supply_temp(oat: float, it_load_frac: float, cooling_reserve_frac: float,
                      precooling: bool) -> float:
    """
    Estimate supply air temperature.
    Higher OAT -> less economiser benefit -> higher supply temp.
    Higher load -> more heat to remove -> pressure on supply temp.
    Lower reserve -> less headroom -> supply temp rises.
    """
    # Base supply temp rises with OAT above economiser lockout (30C)
    oat_penalty = max(0, (oat - 22) * 0.12)
    # Load penalty
    load_penalty = max(0, (it_load_frac - 0.70) * 12.0)
    # Reserve penalty
    reserve_penalty = max(0, (0.40 - cooling_reserve_frac) * 15.0)
    # Pre-cooling benefit
    precool_benefit = 2.0 if precooling else 0.0

    supply = 18.0 + oat_penalty + load_penalty + reserve_penalty - precool_benefit
    return round(max(15.0, supply), 1)


def _compute_hall_status(supply_C: float, delta_T: float, it_load_pct: float) -> Tuple[str, List[str]]:
    reasons = []
    worst = "GREEN"
    if supply_C >= THERMAL["supply_air_containment_C"]:
        reasons.append(f"Supply air {supply_C:.1f}°C ≥ containment threshold {THERMAL['supply_air_containment_C']}°C")
        worst = "RED"
    elif supply_C >= THERMAL["supply_air_critical_C"]:
        reasons.append(f"Supply air {supply_C:.1f}°C ≥ critical threshold {THERMAL['supply_air_critical_C']}°C")
        worst = "RED"
    elif supply_C >= THERMAL["supply_air_warning_C"]:
        reasons.append(f"Supply air {supply_C:.1f}°C ≥ warning threshold {THERMAL['supply_air_warning_C']}°C")
        worst = "AMBER"
    if delta_T < THERMAL["delta_T_min_K"]:
        reasons.append(f"ΔT {delta_T:.1f}K < minimum {THERMAL['delta_T_min_K']}K — possible air bypass or mixing")
        worst = "RED" if worst != "RED" else "RED"
    elif delta_T < 12.0:
        reasons.append(f"ΔT {delta_T:.1f}K below healthy target range")
        if worst == "GREEN":
            worst = "AMBER"
    if it_load_pct >= IT_LOAD["critical_pct"]:
        reasons.append(f"IT load {it_load_pct:.0f}% ≥ critical threshold {IT_LOAD['critical_pct']}%")
        if worst == "GREEN":
            worst = "AMBER"
    if not reasons:
        reasons.append("All parameters within normal range")
    return worst, reasons


def generate_hall_telemetry(
    scenario: ScenarioConditions,
    cooling_reserve_fraction: float = 0.35,
) -> List[HallTelemetry]:
    """
    Generate per-hall telemetry calibrated to the active scenario.
    All values SIMULATED.
    """
    rng = random.Random(int(time.time()) // 60)  # Changes every minute for realism
    halls = []

    hall_params = {
        "Hall-A": {
            "load_frac": scenario.hall_a_it_load_fraction,
            "design": HALL_DESIGN["Hall-A"],
            "supply_offset": 0.0,    # Best-cooled hall
        },
        "Hall-B": {
            "load_frac": scenario.hall_b_it_load_fraction,
            "design": HALL_DESIGN["Hall-B"],
            "supply_offset": 0.5,
        },
        "Hall-C": {
            "load_frac": scenario.hall_c_it_load_fraction,
            "design": HALL_DESIGN["Hall-C"],
            "supply_offset": 1.8,    # Hottest: highest density, worst position in cooling chain
        },
    }

    for hall_id, params in hall_params.items():
        d = params["design"]
        load_frac = params["load_frac"]
        it_kW = round(d["it_design_load_kW"] * load_frac, 0)
        it_pct = round(load_frac * 100, 1)

        supply = _hall_supply_temp(
            scenario.outside_temp_C, load_frac,
            cooling_reserve_fraction, scenario.precooling_active
        ) + params["supply_offset"] + rng.gauss(0, 0.2)

        # Return temp depends on load and supply
        design_delta = 17.0 if hall_id == "Hall-C" else 15.0
        # Under stress, delta narrows (hot and cold aisle mixing)
        stress_factor = max(0, (load_frac - 0.70) * 0.5)
        effective_delta = max(8.0, design_delta - stress_factor * 8.0 - rng.gauss(0, 0.3))
        ret = supply + effective_delta
        ret = round(ret + rng.gauss(0, 0.3), 1)
        supply = round(supply, 1)

        rack_inlet_avg = supply + rng.gauss(1.5, 0.3)
        rack_inlet_max = rack_inlet_avg + rng.uniform(2.5, 5.0)  # Hot spots

        humidity = max(25, min(75, scenario.outside_humidity_pct - 10 + rng.gauss(0, 3)))

        # Airflow efficiency degrades under high load
        airflow_eff = max(65, 95 - (load_frac - 0.50) * 40 + rng.gauss(0, 2))
        containment_pct = max(80, 98 - (supply - 18) * 1.5 + rng.gauss(0, 1))

        delta_T = ret - supply
        status, reasons = _compute_hall_status(supply, delta_T, it_pct)

        halls.append(HallTelemetry(
            hall_id=hall_id,
            hall_label=d["label"],
            it_load_kW=it_kW,
            it_load_pct=it_pct,
            supply_air_temp_C=supply,
            return_air_temp_C=round(ret, 1),
            delta_T_K=round(delta_T, 1),
            rack_inlet_max_C=round(rack_inlet_max, 1),
            rack_inlet_avg_C=round(rack_inlet_avg, 1),
            humidity_pct=round(humidity, 1),
            airflow_efficiency_pct=round(airflow_eff, 1),
            hot_aisle_containment_integrity_pct=round(containment_pct, 1),
            data_freshness_s=round(rng.uniform(15, 90), 0),
            status=status,
            status_reasons=reasons,
            simulated=True,
        ))

    return halls


# ---------------------------------------------------------------------------
# COOLING SYSTEM HEALTH
# ---------------------------------------------------------------------------

@dataclass
class CoolingHealth:
    unit_id: str
    unit_name: str
    unit_type: str   # CT / CRAC / CHILLER / AHU
    operational: bool
    capacity_fraction: float
    capacity_kW: float
    current_output_kW: float
    utilisation_pct: float
    inlet_temp_C: float
    outlet_temp_C: float
    status: str      # GREEN / AMBER / RED
    status_reason: str
    maintenance_flag: bool
    last_maintenance_date: Optional[str]
    maintenance_note: str
    simulated: bool = True

    def to_dict(self) -> Dict:
        return asdict(self)


def generate_cooling_health(scenario: ScenarioConditions) -> Dict[str, Any]:
    """
    Generate cooling system health for all major cooling assets.
    """
    rng = random.Random(int(time.time()) // 120)

    total_capacity_kW = 0.0
    total_output_kW = 0.0
    units = []

    # Cooling Tower 1
    ct01_cap = 4800 * scenario.ct01_performance_fraction
    ct01_out = ct01_cap * (0.85 + rng.gauss(0, 0.02))
    units.append(CoolingHealth(
        unit_id="CT-01", unit_name="Cooling Tower 1 — Block A",
        unit_type="COOLING_TOWER",
        operational=True, capacity_fraction=scenario.ct01_performance_fraction,
        capacity_kW=round(ct01_cap, 0), current_output_kW=round(ct01_out, 0),
        utilisation_pct=round(ct01_out / ct01_cap * 100, 1),
        inlet_temp_C=round(scenario.outside_temp_C + 0.3 + rng.gauss(0, 0.2), 1),
        outlet_temp_C=round(scenario.outside_temp_C - 4.2 + rng.gauss(0, 0.2), 1),
        status="GREEN", status_reason="Fully operational. PM completed 2024-06-20.",
        maintenance_flag=False, last_maintenance_date="2024-06-20",
        maintenance_note="Annual PM complete. Fill, fan, nozzles all cleared.",
    ))

    # Cooling Tower 2 — with maintenance-flagged degradation
    ct02_cap = 4800 * scenario.ct02_performance_fraction
    ct02_out = ct02_cap * (0.90 + rng.gauss(0, 0.02))
    ct02_status = "GREEN" if scenario.ct02_performance_fraction >= 0.99 else "AMBER"
    ct02_reason = (
        "DEGRADED: Bearing replacement 2024-06-14. Current capacity 94% of design. "
        "Under OAT > 35°C, reserve margin reduced by 3-4 percentage points."
        if scenario.ct02_performance_fraction < 0.99
        else "Fully operational."
    )
    units.append(CoolingHealth(
        unit_id="CT-02", unit_name="Cooling Tower 2 — Block B",
        unit_type="COOLING_TOWER",
        operational=True, capacity_fraction=scenario.ct02_performance_fraction,
        capacity_kW=round(ct02_cap, 0), current_output_kW=round(ct02_out, 0),
        utilisation_pct=round(ct02_out / ct02_cap * 100, 1),
        inlet_temp_C=round(scenario.outside_temp_C + 0.4 + rng.gauss(0, 0.2), 1),
        outlet_temp_C=round(scenario.outside_temp_C - 3.8 + rng.gauss(0, 0.3), 1),
        status=ct02_status, status_reason=ct02_reason,
        maintenance_flag=(scenario.ct02_performance_fraction < 0.99),
        last_maintenance_date="2024-06-14",
        maintenance_note="MR-2024-0614: Bearing replaced. Performance at 94%. Follow-up vibration check due 2024-07-14.",
    ))

    # Primary Chiller
    ch01_cap = 12000
    ch01_out = ch01_cap * (0.88 + rng.gauss(0, 0.02))
    units.append(CoolingHealth(
        unit_id="CH-01", unit_name="Chiller Plant 1 — Primary",
        unit_type="CHILLER",
        operational=True, capacity_fraction=1.0,
        capacity_kW=ch01_cap, current_output_kW=round(ch01_out, 0),
        utilisation_pct=round(ch01_out / ch01_cap * 100, 1),
        inlet_temp_C=round(12.0 + rng.gauss(0, 0.1), 1),
        outlet_temp_C=round(7.0 + rng.gauss(0, 0.1), 1),
        status="GREEN", status_reason="Annual inspection 2024-06-03. All metrics within spec.",
        maintenance_flag=False, last_maintenance_date="2024-06-03",
        maintenance_note="Manufacturer inspection clear. Water treatment review pending by 2024-06-30.",
    ))

    # CRAC units summary (Hall-level aggregates)
    for hall_id, hall_label, crac_cap in [
        ("CRAC-A", "CRAC Bank — Hall A", 6000),
        ("CRAC-B", "CRAC Bank — Hall B", 9000),
        ("CRAC-C", "CRAC + RDHx — Hall C", 26000),
    ]:
        # Hall C has supplemental pre-cooling
        if hall_id == "CRAC-C":
            effective_cap = crac_cap + (1200 if scenario.precooling_active else 0)
        else:
            effective_cap = crac_cap
        # Load fraction for hall
        if "Hall-A" in hall_label or hall_id == "CRAC-A":
            it_frac = scenario.hall_a_it_load_fraction
        elif "Hall-B" in hall_label or hall_id == "CRAC-B":
            it_frac = scenario.hall_b_it_load_fraction
        else:
            it_frac = scenario.hall_c_it_load_fraction

        out = effective_cap * it_frac * (1 + (scenario.outside_temp_C - 22) * 0.008)
        out = min(out, effective_cap)
        util = round(out / effective_cap * 100, 1)
        status = "RED" if util > 92 else ("AMBER" if util > 82 else "GREEN")

        units.append(CoolingHealth(
            unit_id=hall_id, unit_name=hall_label,
            unit_type="CRAC/RDHx",
            operational=True, capacity_fraction=1.0 if hall_id != "CRAC-C" else effective_cap / crac_cap,
            capacity_kW=round(effective_cap), current_output_kW=round(out),
            utilisation_pct=util,
            inlet_temp_C=round(scenario.outside_temp_C + 2 + rng.gauss(0, 0.3), 1),
            outlet_temp_C=round(7.5 + rng.gauss(0, 0.2), 1),
            status=status,
            status_reason=f"Utilisation {util:.0f}%. {'Precooling ACTIVE.' if scenario.precooling_active and hall_id == 'CRAC-C' else ''}",
            maintenance_flag=False,
            last_maintenance_date="2024-05-28" if hall_id == "CRAC-B" else None,
            maintenance_note="",
        ))
        total_capacity_kW += effective_cap
        total_output_kW += out

    # Reserve margin
    campus_cooling_cap_kW = (
        ct01_cap + ct02_cap + ch01_cap + 6000 + 9000 + 26000
    )
    campus_cooling_demand_kW = total_output_kW
    reserve_margin_pct = round(
        100 * (campus_cooling_cap_kW - campus_cooling_demand_kW) / campus_cooling_cap_kW, 1
    )
    reserve_margin_pct = max(0, reserve_margin_pct)

    # Determine overall cooling status
    degraded_units = [u for u in units if u.status in ("AMBER", "RED")]
    if any(u.status == "RED" for u in units) or reserve_margin_pct < COOLING_RESERVE["critical_pct"]:
        overall_status = "RED"
    elif degraded_units or reserve_margin_pct < COOLING_RESERVE["warning_pct"]:
        overall_status = "AMBER"
    else:
        overall_status = "GREEN"

    return {
        "units": [u.to_dict() for u in units],
        "campus_cooling_capacity_kW": round(campus_cooling_cap_kW),
        "campus_cooling_demand_kW": round(campus_cooling_demand_kW),
        "reserve_margin_pct": reserve_margin_pct,
        "reserve_status": (
            "CRITICAL" if reserve_margin_pct < COOLING_RESERVE["critical_pct"]
            else "WARNING" if reserve_margin_pct < COOLING_RESERVE["warning_pct"]
            else "NORMAL"
        ),
        "degraded_unit_count": len(degraded_units),
        "degraded_units": [u.unit_id for u in degraded_units],
        "overall_status": overall_status,
        "precooling_active": scenario.precooling_active,
        "simulated": True,
        "data_freshness_s": 45,
    }


# ---------------------------------------------------------------------------
# POWER METRICS & PUE
# ---------------------------------------------------------------------------

@dataclass
class PowerMetrics:
    total_it_load_kW: float
    total_cooling_load_kW: float
    total_lighting_ancillary_kW: float
    total_ups_losses_kW: float
    total_facility_power_kW: float
    pue: float
    pue_status: str     # GREEN / AMBER / RED
    pue_vs_baseline: float   # delta vs campus baseline 1.35
    pue_vs_google: float     # delta vs Google 1.10
    hall_breakdown: Dict[str, float]
    cooling_efficiency_cop: float
    carbon_kg_per_hour: float
    simulated: bool = True

    def to_dict(self) -> Dict:
        return asdict(self)


def generate_power_metrics(
    scenario: ScenarioConditions,
    hall_telemetry: List[HallTelemetry],
    cooling_health: Dict[str, Any],
) -> PowerMetrics:
    """Compute power and PUE from hall telemetry + cooling health."""
    total_it = sum(h.it_load_kW for h in hall_telemetry)

    # Cooling load: IT load / COP
    # COP degrades at higher OAT. Typical chiller COP 5.0 at 20C ambient,
    # falls to ~3.5 at 35C — industry published values.
    cop = max(2.5, 5.0 - (scenario.outside_temp_C - 20) * 0.10)
    cooling_load = total_it / cop

    # Lighting + ancillary: typically 1-2% of IT load
    ancillary = total_it * 0.015

    # UPS losses: typically 3-5% of IT load
    ups_losses = total_it * 0.04

    facility_total = total_it + cooling_load + ancillary + ups_losses
    pue = round(facility_total / total_it, 3) if total_it > 0 else 1.0

    # PUE status
    if pue >= PUE_THRESHOLDS["critical"]:
        pue_status = "RED"
    elif pue >= PUE_THRESHOLDS["warning"]:
        pue_status = "AMBER"
    else:
        pue_status = "GREEN"

    # COP of cooling plant
    cooling_cop = round(cop, 2)

    # Carbon
    campus_carbon_gCO2_per_kWh = 372  # PJM grid
    carbon_kg_h = round(facility_total * campus_carbon_gCO2_per_kWh / 1e6, 1)

    hall_breakdown = {h.hall_id: round(h.it_load_kW, 1) for h in hall_telemetry}

    return PowerMetrics(
        total_it_load_kW=round(total_it, 1),
        total_cooling_load_kW=round(cooling_load, 1),
        total_lighting_ancillary_kW=round(ancillary, 1),
        total_ups_losses_kW=round(ups_losses, 1),
        total_facility_power_kW=round(facility_total, 1),
        pue=pue,
        pue_status=pue_status,
        pue_vs_baseline=round(pue - PUE_THRESHOLDS["baseline"], 3),
        pue_vs_google=round(pue - 1.10, 3),
        hall_breakdown=hall_breakdown,
        cooling_efficiency_cop=cooling_cop,
        carbon_kg_per_hour=carbon_kg_h,
        simulated=True,
    )


# ---------------------------------------------------------------------------
# CONSOLIDATED TELEMETRY SNAPSHOT
# ---------------------------------------------------------------------------

def generate_telemetry_snapshot(
    scenario: Optional[ScenarioConditions] = None,
) -> Dict[str, Any]:
    """
    Returns a complete facility telemetry snapshot for the given scenario.
    This is the primary entry point for the MCP server.
    """
    if scenario is None:
        scenario = DEMO_SCENARIO

    # Compute cooling reserve fraction for hall telemetry
    # (approximate before detailed cooling health — iterative below)
    halls = generate_hall_telemetry(scenario, cooling_reserve_fraction=0.30)
    cooling = generate_cooling_health(scenario)
    reserve_frac = cooling["reserve_margin_pct"] / 100.0

    # Re-generate halls with accurate reserve fraction
    halls = generate_hall_telemetry(scenario, cooling_reserve_fraction=reserve_frac)
    power = generate_power_metrics(scenario, halls, cooling)

    # Maintenance flags from cooling health
    maintenance_flags = [
        u for u in cooling["units"] if u.get("maintenance_flag")
    ]

    # Worst hall status
    worst = "GREEN"
    for h in halls:
        if h.status == "RED":
            worst = "RED"
            break
        elif h.status == "AMBER":
            worst = "AMBER"

    # Alert conditions
    alerts = []
    for h in halls:
        if h.status in ("AMBER", "RED"):
            for r in h.status_reasons:
                alerts.append({"hall": h.hall_id, "severity": h.status, "message": r})

    if cooling["reserve_margin_pct"] < COOLING_RESERVE["warning_pct"]:
        alerts.append({
            "hall": "CAMPUS",
            "severity": "AMBER" if cooling["reserve_margin_pct"] >= COOLING_RESERVE["critical_pct"] else "RED",
            "message": f"Cooling reserve {cooling['reserve_margin_pct']:.1f}% below warning threshold {COOLING_RESERVE['warning_pct']}%",
        })

    if power.pue >= PUE_THRESHOLDS["warning"]:
        alerts.append({"hall": "CAMPUS", "severity": "AMBER", "message": f"PUE {power.pue:.3f} above warning threshold {PUE_THRESHOLDS['warning']}"})

    return {
        "snapshot_timestamp": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario.label,
        "halls": [h.to_dict() for h in halls],
        "cooling": cooling,
        "power": power.to_dict(),
        "maintenance_flags": maintenance_flags,
        "alerts": alerts,
        "worst_hall_status": worst,
        "active_alert_count": len(alerts),
        "simulated": True,
        "provenance": {
            "source": "Internal DCIM Simulation (calibrated to ASHRAE 90.4-2019 and industry benchmarks)",
            "status": "SIMULATED",
            "badge_colour": "#8b5cf6",
            "data_age_seconds": 45,
            "note": (
                "All telemetry is simulated. In production, replace with real DCIM API calls "
                "(e.g. Schneider EcoStruxure, Vertiv Trellis, Nlyte). "
                "Thermal values calibrated to ASHRAE A1-class equipment guidance."
            ),
        },
    }
