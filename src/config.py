"""
config.py — Hyperscale Asset Intelligence Copilot
Central configuration: sites, API endpoints, thresholds, benchmarks.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Any
import os

# ---------------------------------------------------------------------------
# SITE REGISTRY
# ---------------------------------------------------------------------------

SITES: Dict[str, Dict[str, Any]] = {
    "Ashburn-VA": {
        "label": "Ashburn, Northern Virginia (US-East)",
        "latitude": 39.0438,
        "longitude": -77.4874,
        "eia_region": "PJM",
        "timezone": "America/New_York",
        "climate_zone": "4A — Mixed Humid",
        "design_wet_bulb_C": 26.1,
        "design_dry_bulb_C": 35.5,
        "annual_cooling_degree_days": 1280,
        "grid_carbon_gCO2_per_kWh": 372,
        "renewable_fraction_2024": 0.28,
        "halls": ["Hall-A", "Hall-B", "Hall-C"],
        "cooling_trains": ["CT-01", "CT-02"],
        "active": True,
    },
    "Phoenix-AZ": {
        "label": "Phoenix, Arizona (US-West)",
        "latitude": 33.4484,
        "longitude": -112.0740,
        "eia_region": "WECC",
        "timezone": "America/Phoenix",
        "climate_zone": "2B — Hot Dry",
        "design_wet_bulb_C": 24.4,
        "design_dry_bulb_C": 43.3,
        "annual_cooling_degree_days": 3800,
        "grid_carbon_gCO2_per_kWh": 415,
        "renewable_fraction_2024": 0.35,
        "halls": ["Hall-A", "Hall-B"],
        "cooling_trains": ["CT-01", "CT-02", "CT-03"],
        "active": False,
    },
    "Dublin-IE": {
        "label": "Dublin, Ireland (EU-West)",
        "latitude": 53.3498,
        "longitude": -6.2603,
        "eia_region": None,
        "timezone": "Europe/Dublin",
        "climate_zone": "5C — Cool Marine",
        "design_wet_bulb_C": 18.0,
        "design_dry_bulb_C": 26.0,
        "annual_cooling_degree_days": 240,
        "grid_carbon_gCO2_per_kWh": 196,
        "renewable_fraction_2024": 0.42,
        "halls": ["Hall-A", "Hall-B"],
        "cooling_trains": ["CT-01"],
        "active": False,
    },
}

DEFAULT_SITE = "Ashburn-VA"

# ---------------------------------------------------------------------------
# FACILITY DESIGN PARAMETERS  (Ashburn Campus — Hall-specific)
# ---------------------------------------------------------------------------

HALL_DESIGN: Dict[str, Dict[str, Any]] = {
    "Hall-A": {
        "label": "Hall A — Standard Compute",
        "rack_count": 640,
        "design_power_kW_per_rack": 8,
        "it_design_load_kW": 5120,
        "cooling_type": "CRAC",
        "primary_use": "General compute, storage",
        "tier": "Standard",
    },
    "Hall-B": {
        "label": "Hall B — Mixed Compute",
        "rack_count": 720,
        "design_power_kW_per_rack": 12,
        "it_design_load_kW": 8640,
        "cooling_type": "CRAC + Row cooling",
        "primary_use": "Mixed workload, databases",
        "tier": "Standard",
    },
    "Hall-C": {
        "label": "Hall C — AI/GPU Cluster [HIGH DENSITY]",
        "rack_count": 880,
        "design_power_kW_per_rack": 25,
        "it_design_load_kW": 22000,
        "cooling_type": "Rear-door HX + Precision cooling",
        "primary_use": "AI training, GPU inference, HPC",
        "tier": "High Density",
        "special_risks": [
            "4x power density vs standard compute",
            "GPU duty-cycle thermal spikes",
            "Rear-door HX sensitive to CW flow restriction",
        ],
    },
}

TOTAL_CAMPUS_IT_CAPACITY_KW = sum(h["it_design_load_kW"] for h in HALL_DESIGN.values())
TOTAL_COOLING_CAPACITY_KW = 38_000  # Mechanical + economiser design

# ---------------------------------------------------------------------------
# THERMAL THRESHOLDS  (mirrored here for fast in-code access; authoritative
# source remains thermal_policy.json)
# ---------------------------------------------------------------------------

THERMAL = {
    "supply_air_target_C": 18.0,
    "supply_air_warning_C": 22.0,
    "supply_air_critical_C": 25.0,
    "supply_air_containment_C": 27.0,
    "return_air_target_C": 35.0,
    "return_air_warning_C": 38.0,
    "return_air_critical_C": 42.0,
    "delta_T_min_K": 10.0,
    "delta_T_target_K": 17.0,
    "oat_economiser_lockout_C": 30.0,
    "oat_high_stress_C": 35.0,
    "wet_bulb_derate_C": 26.0,
    "wet_bulb_critical_C": 28.0,
    "humidity_low_warning_pct": 20.0,
    "humidity_high_warning_pct": 70.0,
}

COOLING_RESERVE = {
    "target_pct": 40.0,
    "warning_pct": 30.0,
    "critical_pct": 20.0,
    "containment_pct": 12.0,
}

PUE_THRESHOLDS = {
    "excellent": 1.20,
    "good": 1.30,
    "baseline": 1.35,   # Campus baseline PUE
    "acceptable": 1.45,
    "warning": 1.55,
    "critical": 1.70,
}

IT_LOAD = {
    "target_pct": 70.0,
    "warning_pct": 80.0,
    "critical_pct": 88.0,
    "shedding_threshold_pct": 92.0,
}

# ---------------------------------------------------------------------------
# PUE BENCHMARKS (public data — credibility anchors)
# ---------------------------------------------------------------------------

PUE_BENCHMARKS: List[Dict[str, Any]] = [
    {
        "operator": "Google (global fleet)",
        "pue": 1.10,
        "year": 2023,
        "source": "Google Environmental Report 2024",
        "url": "https://sustainability.google/reports/google-2024-environmental-report/",
        "notes": "12-month trailing average across all data centres globally.",
    },
    {
        "operator": "Meta (global fleet)",
        "pue": 1.10,
        "year": 2023,
        "source": "Meta Sustainability Report 2023",
        "url": "https://sustainability.fb.com/",
        "notes": "Custom OCP-compliant infrastructure; predominantly air-cooled.",
    },
    {
        "operator": "Microsoft Azure (global)",
        "pue": 1.18,
        "year": 2023,
        "source": "Microsoft Sustainability Report 2023",
        "url": "https://www.microsoft.com/en-us/sustainability",
        "notes": "Includes legacy facilities. New builds target 1.12.",
    },
    {
        "operator": "AWS (global average, estimated)",
        "pue": 1.15,
        "year": 2022,
        "source": "Uptime Institute Global Report 2023",
        "url": "https://uptimeinstitute.com/",
        "notes": "AWS does not publish PUE directly. Industry estimate.",
    },
    {
        "operator": "Industry average (hyperscale)",
        "pue": 1.58,
        "year": 2023,
        "source": "Uptime Institute Annual Global Data Centre Survey 2023",
        "url": "https://uptimeinstitute.com/",
        "notes": "Average across >800 responding data centres globally.",
    },
    {
        "operator": "This Campus (target)",
        "pue": 1.35,
        "year": 2024,
        "source": "Internal SLA — Facility Design Specification 2021",
        "url": None,
        "notes": "Contractual PUE commitment. Summer peak allowance: +0.10.",
    },
]

# ---------------------------------------------------------------------------
# API ENDPOINTS
# ---------------------------------------------------------------------------

OPEN_METEO_BASE = "https://api.open-meteo.com/v1"
OPEN_METEO_FORECAST = f"{OPEN_METEO_BASE}/forecast"
OPEN_METEO_HISTORICAL = f"{OPEN_METEO_BASE}/era5"  # Historical reanalysis

EIA_BASE = "https://api.eia.gov/v2"
EIA_API_KEY = os.environ.get("EIA_API_KEY", "")  # Optional; demo works without

# ---------------------------------------------------------------------------
# DATA FRESHNESS
# ---------------------------------------------------------------------------

DATA_FRESHNESS = {
    "telemetry_max_age_s": 300,
    "weather_max_age_s": 1800,
    "maintenance_max_age_days": 30,
    "policy_max_age_days": 365,
}

# ---------------------------------------------------------------------------
# DISPLAY / UI
# ---------------------------------------------------------------------------

SEVERITY_COLOURS = {
    "SAFE": "#10b981",
    "OPERATOR_APPROVAL": "#f59e0b",
    "EXECUTIVE_APPROVAL": "#f97316",
    "CONTAINMENT_REQUIRED": "#ef4444",
    "UNKNOWN": "#6b7280",
}

SEVERITY_EMOJI = {
    "SAFE": "🟢",
    "OPERATOR_APPROVAL": "🟡",
    "EXECUTIVE_APPROVAL": "🟠",
    "CONTAINMENT_REQUIRED": "🔴",
    "UNKNOWN": "⚫",
}

STATUS_COLOUR = {
    "GREEN": "#10b981",
    "AMBER": "#f59e0b",
    "RED": "#ef4444",
    "GREY": "#6b7280",
}

APP_VERSION = "1.0.0-beta"
APP_NAME = "Hyperscale Asset Intelligence Copilot"
CAMPUS_NAME = "Ashburn-VA Campus 1"
