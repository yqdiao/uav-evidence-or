#!/usr/bin/env python3
"""Stage 5: Holdout-event ground-truth scenarios from observed wind only."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from typhoon_pipeline.config import PROJECT_ROOT, ensure_dirs, load_config, resolve_path
from typhoon_pipeline.flight_time import (
    build_scenario_flight_times,
    load_drones,
    load_points_csv,
)
from typhoon_pipeline.scenarios import empirical_scenarios_from_series
from typhoon_pipeline.wind import fetch_wind_for_events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_dirs(cfg)

    holdout_path = resolve_path(cfg, "holdout_events")
    events_path = resolve_path(cfg, "typhoon_events")
    wind_all_path = resolve_path(cfg, "wind_observations")
    out_wind = resolve_path(cfg, "holdout_wind")
    out_scen = resolve_path(cfg, "holdout_scenarios")
    out_ft = resolve_path(cfg, "holdout_flight_times")
    stations_path = resolve_path(cfg, "stations")
    targets_path = resolve_path(cfg, "targets")
    raw_dir = resolve_path(cfg, "raw_dir")

    if holdout_path.exists():
        holdout = pd.read_csv(holdout_path)
    elif events_path.exists():
        events = pd.read_csv(events_path)
        events["closest_approach_time"] = pd.to_datetime(
            events["closest_approach_time"], utc=True, errors="coerce"
        )
        n_hold = int(cfg["holdout"]["n_recent_events"])
        holdout = events.sort_values("closest_approach_time").tail(n_hold)
        holdout.to_csv(holdout_path, index=False)
        print(f"Created holdout list → {holdout_path}")
    else:
        raise SystemExit("Need holdout_events.csv or typhoon_events.csv")

    if holdout.empty:
        raise SystemExit("Holdout event list is empty.")

    holdout_ids = holdout["storm_id"].astype(str).tolist()
    print(f"Holdout storms: {holdout_ids}")

    if wind_all_path.exists():
        wind_all = pd.read_csv(wind_all_path)
        wind = wind_all[wind_all["storm_id"].astype(str).isin(holdout_ids)].copy()
        if wind.empty:
            print("No holdout rows in wind_observations.csv; re-fetching…")
            wind, _qc = fetch_wind_for_events(holdout, cfg, PROJECT_ROOT, raw_dir)
    else:
        wind, _qc = fetch_wind_for_events(holdout, cfg, PROJECT_ROOT, raw_dir)

    wind.to_csv(out_wind, index=False)
    print(f"Holdout wind → {out_wind} ({len(wind)} rows)")

    scen_frames = []
    ft_frames = []
    stations = load_points_csv(stations_path, "stations")
    targets = load_points_csv(targets_path, "targets")
    drones = load_drones(cfg, PROJECT_ROOT)

    for sid in holdout_ids:
        sub = wind[wind["storm_id"].astype(str) == sid]
        if sub.empty:
            print(f"[WARN] No wind for holdout storm {sid}; skipping")
            continue
        scen = empirical_scenarios_from_series(sub, cfg, prefix=f"{sid}_")
        scen.insert(1, "storm_id", sid)
        scen_frames.append(scen)
        ft = build_scenario_flight_times(
            scen.drop(columns=["storm_id"], errors="ignore"),
            stations,
            targets,
            drones=drones,
            g_min=float(cfg["drone"].get("g_min_ms", 1e-3)),
        )
        ft.insert(1, "storm_id", sid)
        ft_frames.append(ft)

    if not scen_frames:
        raise SystemExit("Could not build any holdout scenarios.")

    scenarios = pd.concat(scen_frames, ignore_index=True)
    flight = pd.concat(ft_frames, ignore_index=True)
    scenarios.to_csv(out_scen, index=False)
    flight.to_csv(out_ft, index=False)
    n_inf = int((~flight["feasible"]).sum()) if "feasible" in flight.columns else 0
    print(f"Holdout scenarios → {out_scen}")
    print(f"Holdout flight times → {out_ft} ({n_inf} infeasible under eq.3)")
    print(
        "Ground-truth scenarios for validating CVaR / recourse — "
        "observed wind only (no Stage-3 fit)."
    )


if __name__ == "__main__":
    main()
