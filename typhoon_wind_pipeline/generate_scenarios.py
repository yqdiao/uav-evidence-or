#!/usr/bin/env python3
"""Stage 4: Monte Carlo → reduced scenarios → paper eqs. (1)–(6) flight times."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from typhoon_pipeline.config import PROJECT_ROOT, ensure_dirs, load_config, resolve_path
from typhoon_pipeline.distributions import load_params
from typhoon_pipeline.flight_time import (
    build_scenario_flight_times,
    load_drones,
    load_points_csv,
)
from typhoon_pipeline.scenarios import generate_candidates, reduce_scenarios


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_dirs(cfg)

    params_path = resolve_path(cfg, "distribution_params")
    wind_path = resolve_path(cfg, "wind_observations")
    stations_path = resolve_path(cfg, "stations")
    targets_path = resolve_path(cfg, "targets")
    out_scen = resolve_path(cfg, "reduced_scenarios")
    out_ft = resolve_path(cfg, "scenario_flight_times")

    if not params_path.exists():
        raise SystemExit(f"Missing {params_path}. Run fit_distributions.py first.")
    if not wind_path.exists():
        raise SystemExit(f"Missing {wind_path}. Run fetch_wind.py first.")

    params = load_params(params_path)
    wind = pd.read_csv(wind_path)
    holdout_ids = set(params.get("holdout_storm_ids") or [])
    if holdout_ids:
        wind = wind[~wind["storm_id"].astype(str).isin(holdout_ids)]

    speed, direction = generate_candidates(params, wind, cfg)
    print(
        f"Drew {len(speed)} candidates "
        f"(mode={cfg['monte_carlo']['sampling_mode']})"
    )
    scenarios = reduce_scenarios(speed, direction, cfg)
    # Clarify meteorological convention in the scenario file
    scenarios = scenarios.rename(columns={"wind_dir_deg": "wind_dir_met_deg"})
    scenarios["wind_dir_vector_deg"] = (scenarios["wind_dir_met_deg"] + 180.0) % 360.0
    # Keep wind_dir_deg alias for downstream code that still expects it
    scenarios["wind_dir_deg"] = scenarios["wind_dir_met_deg"]
    scenarios.to_csv(out_scen, index=False)
    print(
        f"Reduced to {len(scenarios)} scenarios via "
        f"{cfg['monte_carlo']['reduction_method']} → {out_scen}"
    )

    stations = load_points_csv(stations_path, "stations")
    targets = load_points_csv(targets_path, "targets")
    drones = load_drones(cfg, PROJECT_ROOT)
    print(f"Drones: {drones['id'].tolist()} (paper eqs. 1–6)")

    flight = build_scenario_flight_times(
        scenarios,
        stations,
        targets,
        drones=drones,
        g_min=float(cfg["drone"].get("g_min_ms", 1e-3)),
    )
    flight.to_csv(out_ft, index=False)
    n_inf = int((~flight["feasible"]).sum())
    print(
        f"Wrote flight-time table ({len(flight)} rows, {n_inf} infeasible) → {out_ft}"
    )
    print(
        "Columns: t_tilde_out/in (eqs.4–5), tau_ij_minutes (eq.6), "
        "t_ij0 / tau_ij0 (eqs.7–8)."
    )


if __name__ == "__main__":
    main()
