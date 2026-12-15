# Typhoon wind calibration pipeline (Macau)

Reusable Python pipeline to calibrate stochastic drone flight-time scenarios for a **post-typhoon urban flooding inspection** setting in **Macau SAR**.

Stages:

1. `fetch_tracks.py` — IBTrACS typhoon tracks near Macau  
2. `fetch_wind.py` — post-landfall / closest-approach wind window  
3. `fit_distributions.py` — Weibull + von Mises (+ bootstrap)  
4. `generate_scenarios.py` — Monte Carlo → scenario reduction → ηᵢⱼ  
5. `backtest_holdout.py` — holdout-event ground-truth scenarios  

## Setup

```bash
cd 05_风力情景管道/typhoon_wind_pipeline
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### ERA5 (default wind source)

1. Register at the [Copernicus CDS](https://cds.climate.copernicus.eu/).  
2. Create `~/.cdsapirc` with your URL + API key (see CDS docs).  
3. Accept the ERA5 dataset licence in the CDS web UI.

If you already have station AWS exports, set in `config.yaml`:

```yaml
wind:
  source: local_csv
```

and place a long table at `data/raw/local_wind.csv` with columns  
`timestamp,wind_speed_ms,wind_dir_deg[,storm_id]`.

**Do not scrape** the CMA site (`tcdata.typhoon.org.cn`) unless robots.txt / terms allow it. To cross-check, drop published bulk files under `data/raw/cma/` and set `cma.enabled: true`.

## Configure

Edit `config.yaml`:

| Key | Current default (Macau) | Notes |
|-----|-------------------------|-------|
| `region.center_*` / `bbox` | Macau SAR | Geographic region filter |
| `region.pass_radius_km` | **200** | Confirmed |
| `season.months` | **6–11** | June–November |
| `season.year_min` / `year_max` | **2000–2025** | Study period |
| `intensity.min_max_wind_kt` | 34 | Tropical storm+ |
| `response_window` | +6h … +30h | Post-landfall window |
| `drone.nominal_airspeed_ms` | 15 | DJI Matrice-class default |
| `monte_carlo.n_candidates` | 3000 | 2000–5000 typical |
| `monte_carlo.n_reduced` | 75 | Target S ∈ 50–100 |
| `monte_carlo.sampling_mode` | **bootstrap** | Empirical paired resample |
| `monte_carlo.reduction_method` | `forward_selection` or `kmeans` | |
| `holdout.n_recent_events` | **2** | TAPAH, RAGASA held out |
| `wind.source` | **era5** | Extract at SMG Taipa Grande |

### Station / target coordinates

- `data/stations.csv` — 11 SMG AWS sites with official lat/lon from the SMG CLI Yearbook 2012 (see `data/STATIONS_SOURCES.md`).
- `data/targets.csv` — 9 Macau flood-prone inspection landmarks (Inner Harbour, Areia Preta, etc.; see `data/TARGETS_SOURCES.md`). Replace with survey GPS waypoints if you have them.

## End-to-end run

```bash
python fetch_tracks.py
python fetch_wind.py
python fit_distributions.py          # also writes data/holdout_events.csv
python generate_scenarios.py         # needs stations.csv + targets.csv filled
python backtest_holdout.py
```

Raw downloads are cached under `data/raw/` (IBTrACS CSV, ERA5 NetCDF). Re-runs reuse the cache unless you pass `--force-download` to Stage 1.

## Output files

| File | Stage | Contents |
|------|-------|----------|
| `data/typhoon_events.csv` | 1 | `storm_id, name, year, closest_approach_time, closest_approach_distance_km, max_wind_kt_at_approach, landfall_time` |
| `data/wind_observations.csv` | 2 | Long table: `storm_id, timestamp, wind_speed_ms, wind_dir_deg, source` |
| `data/wind_qc_report.csv` | 2 | Per-event missing / flagged fractions |
| `data/wind_distribution_params.json` | 3 | Weibull + von Mises params, KS stats, holdout IDs |
| `figures/wind_speed_weibull.png` | 3 | Histogram + fitted PDF |
| `figures/wind_direction_rose.png` | 3 | Direction rose |
| `data/reduced_scenarios.csv` | 4 | `scenario_id, wind_speed_ms, wind_dir_met_deg, wind_dir_vector_deg, probability_weight` |
| `data/scenario_flight_times.csv` | 4 | Paper eqs.(4)–(6): `t_tilde_out/in_minutes`, `tau_ij_minutes`, `feasible`, … |
| `data/holdout_*.csv` | 5 | Ground-truth scenarios from holdout wind only |

## Flight-time model (paper eqs. 1–6)

ERA5 / scenario wind direction is meteorological \(\psi_{\mathrm{met}}\)
(direction **from** which the wind blows). Stage 4 converts to the paper's
wind-vector direction and ground speed:

\[
\psi^m=\psi_{\mathrm{met}}^m+\pi,
\qquad
g_k(\theta,\xi^m)
=
\sqrt{v_k^2-(w^m)^2\sin^2(\psi^m-\theta)}
+w^m\cos(\psi^m-\theta).
\]

Outbound / inbound / complete sortie durations (minutes):

\[
\tilde t_{ij,+}^{km}=\frac{d_{ij}}{60\,g_k(\theta_{ij},\xi^m)},
\quad
\tilde t_{ij,-}^{km}=\frac{d_{ij}}{60\,g_k(\theta_{ij}+\pi,\xi^m)},
\quad
\tau_{ij}^{km}=\tilde t_{+}+\tilde t_{-}+t_{f,k}+t_{\mathrm{turn},k}.
\]

These are written to `data/scenario_flight_times.csv` (`t_tilde_out_minutes`,
`t_tilde_in_minutes`, `tau_ij_minutes`, plus calm-air `t_ij0` / `tau_ij0`).
Rows with `feasible=False` violate eq. (3) and should be treated as
inadmissible in the TSSP.

## Exact solver (Gurobi) and heuristic bridge

Operational parameters live in [`data/ops_params.yaml`](data/ops_params.yaml)
(\(h_i,l_i,p,C_j,B_k,T_k,H,R_{\max},\alpha,\lambda,\ldots\)).

**Graded instances M01–M15** (replacing legacy F1–F15 for experiments):
see [`docs/macau_instances.md`](docs/macau_instances.md) and
`data/instances/`. Master reduced set is **S=150** (bootstrap + forward selection).

### Gurobi (D-FLAS-SEC)

```bash
cd typhoon_wind_pipeline
pip install gurobipy   # requires a valid Gurobi license
# Size-limited license smoke test:
python -m exact_solver.solve --data-dir data --tiny --out results/gurobi_smoke
# Small graded instance:
python -m exact_solver.solve --data-dir data/instances/M01_N4_M4_K2_S20 --out results/M01
# Full Macau (needs unrestricted academic/commercial license):
python -m exact_solver.solve --data-dir data --s-use 75 --time-limit 600 --out results/gurobi_macau
```

Outputs: `first_stage_bases.csv`, `first_stage_deployments.csv`,
`first_stage_assignments.csv`, `per_scenario.csv`, `objective.json`.

### Heuristic bridge (`drone_scheduling_refactored`)

Paper-level FSS → SAA → CVaR-TSSP on \(\tau\) scenarios (no distance noise):

```bash
python drone_scheduling_refactored/run_typhoon_experiment.py \
  --data-dir typhoon_wind_pipeline/data/instances/M03_N5_M5_K3_S30 \
  --quick
```

See [`drone_scheduling_refactored/docs/typhoon_heuristics.md`](../drone_scheduling_refactored/docs/typhoon_heuristics.md).

## Package layout

```
typhoon_wind_pipeline/
  config.yaml
  fetch_tracks.py
  fetch_wind.py
  fit_distributions.py
  generate_scenarios.py
  backtest_holdout.py
  exact_solver/              # Gurobi D-FLAS-SEC
  typhoon_pipeline/          # shared library
  data/
    instances/               # M01–M15 graded Macau packs
    master/                  # S=150 scenarios + expanded τ
  docs/
  figures/
  scripts/generate_macau_instances.py
  scripts/convert_f_instance.py
```

## Notes for Macau

- Region filter uses a **radius around Macau centre** (default **200 km**). Macau’s land bbox alone is too small for 6-hourly IBTrACS points.  
- Default wind extract point is **SMG Taipa Grande** via **ERA5 10 m** u/v.  
- Landfall time is a **coastal proximity proxy** (first track point within 50 km); if absent, Stage 2 uses closest-approach time.
- Exact and heuristic solvers share the same \(\tau\) table from Stage 4.
