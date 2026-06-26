# Hyperscale Asset Intelligence Copilot

**Production-grade AI decision-support system for hyperscale data centre thermal resilience, power efficiency, and operational governance.**

> A direct architectural evolution of [Asset-Intelligence](https://github.com/prakashkrish-DataGeek/Asset-Intelligence) — the same thesis (telemetry + legacy knowledge + policy + explainability) applied to AI-era infrastructure operations.

---

## What It Does

The copilot monitors a hyperscale campus facing a summer heat-stress event and determines — with full evidence traceability — whether the current operating mode is safe, whether pre-cooling or workload shifting is needed, and whether a human approval gate must be invoked.

**This is not a dashboard. It is a governed AI recommendation engine with an audit trail.**

---

## Architecture

```
app.py                          Streamlit console (executive operational UI)
src/
  config.py                     Site registry, thresholds, PUE benchmarks
  data_ingestion.py             Open-Meteo API (real weather), EIA (simulated)
  data_generator.py             Facility telemetry (ASHRAE-calibrated simulation)
  mcp_protocol.py               Tool/Resource protocol definitions
  mcp_server.py                 12 tool implementations (local MCP-style server)
  mcp_client.py                 Orchestration client — builds full evidence context
  policy_engine.py              Deterministic threshold checks, gate computation
  explainability.py             Confidence decomposition, evidence chain, trace
  scenario_engine.py            Counterfactual simulation, timeline, scenario registry
data/                           Cached API responses (auto-populated at runtime)
legacy_docs/                    Maintenance reports, thermal incidents, procedures
policies/                       Thermal policy, approval matrix, escalation policy
```

---

## Decision Logic

The agent reasons over 13 deterministic policy checks:

| Check | Threshold | Source |
|---|---|---|
| Outside Air Temperature vs Economiser Lockout | 30°C | TP-HAIC-2024-001 |
| Outside Air Temperature vs High Stress | 35°C | TP-HAIC-2024-001 |
| Wet-Bulb Temperature vs CT Derate | 26°C | TP-HAIC-2024-001 |
| Wet-Bulb Temperature vs CT Critical | 28°C | TP-HAIC-2024-001 |
| Cooling Reserve Warning | < 30% | TP-HAIC-2024-001 |
| Cooling Reserve Critical | < 20% | TP-HAIC-2024-001 |
| Cooling Reserve Containment | < 12% | TP-HAIC-2024-001 |
| PUE Warning | ≥ 1.55 | TP-HAIC-2024-001 |
| PUE Critical | ≥ 1.70 | TP-HAIC-2024-001 |
| Per-Hall Supply Air Warning | ≥ 22°C | TP-HAIC-2024-001 |
| Per-Hall Supply Air Critical | ≥ 25°C | TP-HAIC-2024-001 |
| Forecast Peak Temperature | ≥ 35°C | TP-HAIC-2024-001 |
| Forecast Hours Above 35°C | ≥ 3h | TP-HAIC-2024-001 |

The gate output is binary and policy-bound:

| Gate | Trigger |
|---|---|
| `SAFE` | All checks pass |
| `OPERATOR_APPROVAL` | 1–2 AMBER failures or AMBER + maintenance concern |
| `EXECUTIVE_APPROVAL` | RED failure + multiple degraded cooling units |
| `CONTAINMENT_REQUIRED` | CRITICAL failure or ≥2 RED failures |

---

## Explainability

Every recommendation is decomposed into 5 confidence dimensions:

- **Data Freshness** — How current are all input sources?
- **Evidence Completeness** — Are all expected sources available?
- **Threshold Alignment** — Are values clearly in or out of threshold, or borderline?
- **Policy Certainty** — Are the policies complete and unambiguous?
- **Anomaly Consistency** — Do independent sources tell a consistent story?

Every evidence item carries a **"Why it mattered"** annotation and cross-references to related evidence.

---

## Data Sources

| Source | Type | API | Why Chosen |
|---|---|---|---|
| Open-Meteo | **REAL** | `api.open-meteo.com` | Free, no API key, 15-min resolution, WMO-aligned ERA5 + ICON + GFS ensemble. Best free option for operational weather. |
| EIA Open Data | **SIMULATED** | `api.eia.gov/v2` | Real EIA requires API key. Simulation calibrated to PJM 2023 summer statistics. Connect key in `config.py` for live data. |
| Internal DCIM | **SIMULATED** | Internal | No live DCIM available. Simulation calibrated to ASHRAE 90.4-2019 thermal and power guidance. Replace with Schneider EcoStruxure / Vertiv Trellis in production. |
| Maintenance Records | **REAL** | Local JSON | `legacy_docs/maintenance_reports.json` — reflects realistic post-maintenance performance shortfalls. |
| Thermal Incidents | **REAL** | Local JSON | `legacy_docs/thermal_incidents.json` — historical precedent drives scenario recognition. |
| ASHRAE A1 Standards | **REAL** | Industry standard | IT equipment class, inlet temperature limits, humidity ranges all per ASHRAE 90.4-2019. |
| PUE Benchmarks | **REAL** | Google/Meta/Uptime Institute | Published annual sustainability reports 2023–2024. |

---

## Installation

```bash
# 1. Clone
git clone <this-repo>
cd hyperscale-asset-intelligence

# 2. Install
pip install -r requirements.txt

# 3. Run
streamlit run app.py
```

No API keys required. Open-Meteo is free with no authentication.
To enable live EIA grid data: set `EIA_API_KEY` environment variable.

---

## Demo Scenario

The prebuilt demo scenario replicates a July heat-stress event at Ashburn, VA:

- Outside temperature: 34.2°C rising to 37°C forecast peak
- CT-02 (Cooling Tower 2) at 94% capacity post-bearing replacement
- Hall C AI GPU cluster at 88% IT load
- UPS-C at 87.5% capacity (isolated battery string)
- Cooling reserve at ~22% — below 30% warning threshold

**Expected gate: OPERATOR_APPROVAL (severity P3_ELEVATED)**

This scenario is structurally identical to the historical incident TI-2023-0812 (47-minute thermal excursion, 2023-08-12). The system recognises the pattern and surfaces the precedent as evidence.

---

## Governance Notes

- All AI recommendations require human approval at OPERATOR_APPROVAL and above
- Overrides are logged with operator ID, role, justification, and bypassed policy rules
- Restart of contained workloads is prohibited until all 6 restart conditions are satisfied
- Confidence < 65% triggers additional human review requirement
- This system emphasises **governed AI recommendation with human accountability** — not autonomous action

---

## Positioning

This prototype is the bridge between the existing `Asset-Intelligence` repository (oil & gas asset integrity) and a broader AI governance platform for mission-critical infrastructure. The architectural thesis is unchanged: **telemetry + legacy engineering knowledge + compliance policy + explicit evidence traceability + explainable recommendation**.

The domain shift (oil & gas → hyperscale data centres) reflects the operational reality of AI-era infrastructure: denser workloads, higher thermal flux, stricter governance, and greater consequences of unmanaged failure.

---

*Built by Prakash Krishnamachari | Chief AI Officer | AI Decision Support*
