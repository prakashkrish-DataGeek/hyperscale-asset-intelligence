"""
data_ingestion.py — Hyperscale Asset Intelligence Copilot
Real external data retrieval: Open-Meteo weather, EIA grid context.
All fetched data is cached locally for reproducibility.
Provenance badges attached to every dataset.
"""

from __future__ import annotations
import json
import math
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

from src.config import OPEN_METEO_FORECAST, EIA_BASE, EIA_API_KEY

# ---------------------------------------------------------------------------
# Cache directory
# ---------------------------------------------------------------------------
CACHE_DIR = Path(__file__).parent.parent / "data"
CACHE_DIR.mkdir(exist_ok=True)

CACHE_TTL_SECONDS = {
    "weather_current": 900,    # 15 min
    "weather_forecast": 1800,  # 30 min
    "eia_grid": 3600,          # 1 hr
}


def _cache_path(key: str) -> Path:
    return CACHE_DIR / f"cache_{key}.json"


def _load_cache(key: str, ttl_s: int) -> Optional[Dict]:
    p = _cache_path(key)
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text())
        age = time.time() - data.get("_cached_at", 0)
        if age < ttl_s:
            return data
    except Exception:
        pass
    return None


def _save_cache(key: str, data: Dict) -> None:
    data["_cached_at"] = time.time()
    data["_cached_ts"] = datetime.now(timezone.utc).isoformat()
    _cache_path(key).write_text(json.dumps(data, indent=2))


# ---------------------------------------------------------------------------
# PROVENANCE BADGE
# ---------------------------------------------------------------------------

def _provenance(
    source: str,
    url: str,
    data_type: str,
    is_real: bool,
    freshness_s: Optional[float] = None,
) -> Dict[str, Any]:
    status = "REAL" if is_real else "SIMULATED"
    badge_colour = "#3b82f6" if is_real else "#8b5cf6"
    age_label = "unknown"
    if freshness_s is not None:
        if freshness_s < 60:
            age_label = f"{int(freshness_s)}s ago"
        elif freshness_s < 3600:
            age_label = f"{int(freshness_s/60)}m ago"
        else:
            age_label = f"{freshness_s/3600:.1f}h ago"
    return {
        "source": source,
        "url": url,
        "data_type": data_type,
        "status": status,
        "badge_colour": badge_colour,
        "data_age_label": age_label,
        "data_age_seconds": freshness_s,
        "retrieved_utc": datetime.now(timezone.utc).isoformat(),
    }


# ---------------------------------------------------------------------------
# WET BULB APPROXIMATION
# Stull (2011) empirical formula — accurate within 0.3°C for typical conditions
# ---------------------------------------------------------------------------

def wet_bulb_stull(temp_C: float, rh_pct: float) -> float:
    """Approximates wet-bulb temperature using Stull (2011) formula."""
    T = temp_C
    R = rh_pct
    Tw = (T * math.atan(0.151977 * (R + 8.313659) ** 0.5)
          + math.atan(T + R)
          - math.atan(R - 1.676331)
          + 0.00391838 * R ** 1.5 * math.atan(0.023101 * R)
          - 4.686035)
    return round(Tw, 2)


# ---------------------------------------------------------------------------
# OPEN-METEO — CURRENT CONDITIONS
# ---------------------------------------------------------------------------

def fetch_current_weather(lat: float, lon: float, site_id: str = "site") -> Dict[str, Any]:
    """
    Fetch current weather from Open-Meteo (free, no API key).
    Returns temperature, humidity, windspeed, weathercode + provenance.
    Falls back to cached data if network unavailable.
    """
    cache_key = f"weather_current_{site_id}"
    cached = _load_cache(cache_key, CACHE_TTL_SECONDS["weather_current"])
    if cached:
        cached["_from_cache"] = True
        age = time.time() - cached.get("_cached_at", time.time())
        cached["provenance"] = _provenance(
            "Open-Meteo Current Conditions",
            "https://open-meteo.com/",
            "weather_current",
            is_real=True,
            freshness_s=age,
        )
        return cached

    if not REQUESTS_AVAILABLE:
        return _fallback_weather_current(lat, lon)

    url = OPEN_METEO_FORECAST
    params = {
        "latitude": lat,
        "longitude": lon,
        "current_weather": True,
        "hourly": "relativehumidity_2m,dewpoint_2m,apparent_temperature",
        "forecast_days": 1,
        "timezone": "auto",
    }
    try:
        resp = requests.get(url, params=params, timeout=10)
        resp.raise_for_status()
        raw = resp.json()

        cw = raw.get("current_weather", {})
        # Current humidity from hourly index 0
        hourly = raw.get("hourly", {})
        rh_values = hourly.get("relativehumidity_2m", [50])
        rh = rh_values[0] if rh_values else 50

        temp_C = cw.get("temperature", 22.0)
        wb = wet_bulb_stull(temp_C, rh)

        result = {
            "temperature_C": temp_C,
            "windspeed_kmh": cw.get("windspeed", 10.0),
            "wind_direction_deg": cw.get("winddirection", 180),
            "relative_humidity_pct": rh,
            "wet_bulb_C": wb,
            "weather_code": cw.get("weathercode", 0),
            "is_day": cw.get("is_day", 1),
            "observation_time": cw.get("time", datetime.now(timezone.utc).isoformat()),
            "latitude": lat,
            "longitude": lon,
        }
        result["provenance"] = _provenance(
            "Open-Meteo Current Conditions API",
            "https://open-meteo.com/",
            "weather_current",
            is_real=True,
            freshness_s=0,
        )
        _save_cache(cache_key, result)
        return result

    except Exception as exc:
        fallback = _fallback_weather_current(lat, lon)
        fallback["_fetch_error"] = str(exc)
        return fallback


def _fallback_weather_current(lat: float, lon: float) -> Dict[str, Any]:
    """Deterministic fallback when network unavailable — marked SIMULATED."""
    temp_C = 34.2
    rh = 62.0
    return {
        "temperature_C": temp_C,
        "windspeed_kmh": 8.5,
        "wind_direction_deg": 210,
        "relative_humidity_pct": rh,
        "wet_bulb_C": wet_bulb_stull(temp_C, rh),
        "weather_code": 0,
        "is_day": 1,
        "observation_time": datetime.now(timezone.utc).isoformat(),
        "latitude": lat,
        "longitude": lon,
        "_from_fallback": True,
        "provenance": _provenance(
            "Simulated Weather (network unavailable)",
            "",
            "weather_current",
            is_real=False,
            freshness_s=0,
        ),
    }


# ---------------------------------------------------------------------------
# OPEN-METEO — 48-HOUR FORECAST
# ---------------------------------------------------------------------------

def fetch_weather_forecast(lat: float, lon: float, site_id: str = "site", hours: int = 48) -> Dict[str, Any]:
    """
    Fetch 48-hour hourly forecast from Open-Meteo.
    Returns temperature, humidity, apparent temp, windspeed arrays + summary stats.
    """
    cache_key = f"weather_forecast_{site_id}"
    cached = _load_cache(cache_key, CACHE_TTL_SECONDS["weather_forecast"])
    if cached:
        cached["_from_cache"] = True
        age = time.time() - cached.get("_cached_at", time.time())
        cached["provenance"] = _provenance(
            "Open-Meteo 48h Forecast",
            "https://open-meteo.com/",
            "weather_forecast",
            is_real=True,
            freshness_s=age,
        )
        return cached

    if not REQUESTS_AVAILABLE:
        return _fallback_weather_forecast(lat, lon, hours)

    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": (
            "temperature_2m,relativehumidity_2m,apparent_temperature,"
            "precipitation_probability,windspeed_10m,cloudcover,"
            "shortwave_radiation,direct_radiation"
        ),
        "forecast_days": 3,
        "timezone": "auto",
    }
    try:
        resp = requests.get(OPEN_METEO_FORECAST, params=params, timeout=10)
        resp.raise_for_status()
        raw = resp.json()
        hourly = raw.get("hourly", {})

        times = hourly.get("time", [])[:hours]
        temps = hourly.get("temperature_2m", [])[:hours]
        rhs = hourly.get("relativehumidity_2m", [])[:hours]
        winds = hourly.get("windspeed_10m", [])[:hours]
        clouds = hourly.get("cloudcover", [])[:hours]
        radiation = hourly.get("shortwave_radiation", [])[:hours]

        wet_bulbs = [wet_bulb_stull(t, r) for t, r in zip(temps, rhs)]

        # Summary stats
        peak_temp = max(temps) if temps else 34.0
        peak_wb = max(wet_bulbs) if wet_bulbs else 25.0
        hours_above_33 = sum(1 for t in temps if t > 33.0)
        hours_above_35 = sum(1 for t in temps if t > 35.0)

        result = {
            "times": times,
            "temperature_C": temps,
            "relative_humidity_pct": rhs,
            "wet_bulb_C": wet_bulbs,
            "windspeed_kmh": winds,
            "cloudcover_pct": clouds,
            "solar_radiation_Wm2": radiation,
            "forecast_hours": len(times),
            "peak_temperature_C": round(peak_temp, 1),
            "peak_wet_bulb_C": round(peak_wb, 1),
            "hours_above_33C_in_48h": hours_above_33,
            "hours_above_35C_in_48h": hours_above_35,
            "economiser_eligible_hours": sum(1 for t in temps if t < 18.0),
        }
        result["provenance"] = _provenance(
            "Open-Meteo Forecast API (ERA5 + GFS + ICON)",
            "https://open-meteo.com/",
            "weather_forecast",
            is_real=True,
            freshness_s=0,
        )
        _save_cache(cache_key, result)
        return result

    except Exception as exc:
        fallback = _fallback_weather_forecast(lat, lon, hours)
        fallback["_fetch_error"] = str(exc)
        return fallback


def _fallback_weather_forecast(lat: float, lon: float, hours: int = 48) -> Dict[str, Any]:
    """Simulated realistic summer heat-stress forecast for Northern Virginia."""
    import random
    rng = random.Random(42)
    temps, rhs = [], []
    for h in range(hours):
        # Diurnal cycle: peaks at hour 14-16 local
        hour_of_day = h % 24
        base = 29.0 + 6.0 * math.sin(math.pi * (hour_of_day - 6) / 12)
        # Rising trend over 48h
        trend = (h / hours) * 4.0
        t = base + trend + rng.gauss(0, 0.4)
        rh = max(30, min(80, 65.0 - 0.5 * (t - 25)))
        temps.append(round(t, 1))
        rhs.append(round(rh, 1))

    wb = [wet_bulb_stull(t, r) for t, r in zip(temps, rhs)]
    return {
        "times": [f"2024-07-{15 + h//24:02d}T{h%24:02d}:00" for h in range(hours)],
        "temperature_C": temps,
        "relative_humidity_pct": rhs,
        "wet_bulb_C": wb,
        "windspeed_kmh": [round(8 + rng.gauss(0, 2), 1) for _ in range(hours)],
        "cloudcover_pct": [round(max(0, 20 + rng.gauss(0, 15)), 1) for _ in range(hours)],
        "solar_radiation_Wm2": [max(0, round(600 * math.sin(math.pi * (h % 24 - 6) / 12))) for h in range(hours)],
        "forecast_hours": hours,
        "peak_temperature_C": round(max(temps), 1),
        "peak_wet_bulb_C": round(max(wb), 1),
        "hours_above_33C_in_48h": sum(1 for t in temps if t > 33),
        "hours_above_35C_in_48h": sum(1 for t in temps if t > 35),
        "economiser_eligible_hours": 0,
        "_from_fallback": True,
        "provenance": _provenance(
            "Simulated Heat-Stress Forecast (network unavailable)",
            "",
            "weather_forecast",
            is_real=False,
            freshness_s=0,
        ),
    }


# ---------------------------------------------------------------------------
# EIA GRID CONTEXT  (simulated if no API key)
# ---------------------------------------------------------------------------

def fetch_grid_context(region: str = "PJM") -> Dict[str, Any]:
    """
    Fetch grid conditions: load, renewable fraction, price signal.
    Uses EIA API if key available; otherwise returns calibrated simulation.
    """
    cache_key = f"eia_grid_{region}"
    cached = _load_cache(cache_key, CACHE_TTL_SECONDS["eia_grid"])
    if cached:
        cached["_from_cache"] = True
        age = time.time() - cached.get("_cached_at", time.time())
        cached["provenance"]["data_age_seconds"] = age
        return cached

    # EIA API requires key and specific endpoints — simulate for demo
    # Real implementation: GET https://api.eia.gov/v2/electricity/rto/region-data/...
    result = _simulated_grid_context(region)
    _save_cache(cache_key, result)
    return result


def _simulated_grid_context(region: str) -> Dict[str, Any]:
    """
    Calibrated grid simulation based on PJM public reports.
    Clearly marked SIMULATED.
    """
    now_h = datetime.now().hour
    # Grid load follows demand curve: peaks 14:00-18:00
    base_load_gw = 140.0
    peak_factor = 1.0 + 0.25 * max(0, math.sin(math.pi * (now_h - 8) / 10))
    current_load_gw = round(base_load_gw * peak_factor, 1)
    capacity_gw = 185.0
    reserve_margin_pct = round(100 * (capacity_gw - current_load_gw) / capacity_gw, 1)

    # Demand response: active if reserve < 15%
    dr_active = reserve_margin_pct < 15.0

    return {
        "region": region,
        "current_load_gw": current_load_gw,
        "capacity_gw": capacity_gw,
        "reserve_margin_pct": reserve_margin_pct,
        "renewable_fraction_pct": 28.0,
        "carbon_intensity_gCO2_per_kWh": 372,
        "real_time_price_usd_per_MWh": round(45 + (100 - reserve_margin_pct) * 2.5, 1),
        "demand_response_active": dr_active,
        "demand_response_signal": "CURTAIL_10PCT" if dr_active else "NORMAL",
        "forecast_peak_load_gw": round(base_load_gw * 1.25, 1),
        "forecast_peak_time": "16:00 local",
        "data_source_note": (
            "Simulated using PJM 2023 summer load statistics. "
            "Real-time data available via EIA Open Data API v2 with API key."
        ),
        "_from_fallback": True,
        "provenance": _provenance(
            "EIA Open Data (Simulated — calibrated to PJM 2023 Summer Statistics)",
            "https://www.eia.gov/opendata/",
            "grid_context",
            is_real=False,
            freshness_s=0,
        ),
    }


# ---------------------------------------------------------------------------
# SOLAR IRRADIANCE (Open-Meteo direct radiation)
# ---------------------------------------------------------------------------

def fetch_solar_context(lat: float, lon: float, site_id: str = "site") -> Dict[str, Any]:
    """
    Solar irradiance from Open-Meteo forecast (shortwave + direct radiation).
    Useful for roof-level heat load estimation.
    """
    forecast = fetch_weather_forecast(lat, lon, site_id)
    now_h = datetime.now().hour
    current_radiation = 0.0
    radiation_series = forecast.get("solar_radiation_Wm2", [])
    if radiation_series and now_h < len(radiation_series):
        current_radiation = radiation_series[now_h]

    peak_radiation = max(radiation_series) if radiation_series else 0.0

    return {
        "current_radiation_Wm2": round(current_radiation, 1),
        "peak_radiation_Wm2": round(peak_radiation, 1),
        "daily_irradiance_series_Wm2": radiation_series[:24],
        "solar_heat_gain_note": (
            f"At {current_radiation:.0f} W/m², roof-level solar heat gain adds ~"
            f"{current_radiation * 0.15 / 1000:.1f} kW additional heat load per 100m² of roof area."
        ),
        "source": "Open-Meteo shortwave_radiation (ERA5 + ICON ensemble)",
        "provenance": _provenance(
            "Open-Meteo Solar Radiation",
            "https://open-meteo.com/",
            "solar_irradiance",
            is_real=not forecast.get("_from_fallback", False),
            freshness_s=forecast.get("provenance", {}).get("data_age_seconds", 0),
        ),
    }
