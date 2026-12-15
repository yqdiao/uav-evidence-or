#!/usr/bin/env python3
"""Stage 3: Fit Weibull / von Mises (and bootstrap) to training wind observations."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from typhoon_pipeline.config import ensure_dirs, load_config, resolve_path
from typhoon_pipeline.distributions import fit_all, plot_diagnostics, save_params


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument(
        "--wind",
        type=Path,
        default=None,
        help="Wind observations CSV (should already exclude holdout events)",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_dirs(cfg)

    wind_path = args.wind or resolve_path(cfg, "wind_observations")
    params_path = resolve_path(cfg, "distribution_params")
    figures_dir = resolve_path(cfg, "figures_dir")
    events_path = resolve_path(cfg, "typhoon_events")
    holdout_path = resolve_path(cfg, "holdout_events")

    if not wind_path.exists():
        raise SystemExit(f"Missing {wind_path}. Run fetch_wind.py first.")

    wind = pd.read_csv(wind_path)
    wind["timestamp"] = pd.to_datetime(wind["timestamp"], utc=True, errors="coerce")

    # Hold out the N most recent matched events from fitting
    n_hold = int(cfg["holdout"]["n_recent_events"])
    holdout_ids: list[str] = []
    if events_path.exists() and n_hold > 0:
        events = pd.read_csv(events_path)
        events["closest_approach_time"] = pd.to_datetime(
            events["closest_approach_time"], utc=True, errors="coerce"
        )
        events = events.sort_values("closest_approach_time")
        holdout = events.tail(n_hold).copy()
        holdout_ids = holdout["storm_id"].astype(str).tolist()
        holdout.to_csv(holdout_path, index=False)
        before = len(wind)
        wind = wind[~wind["storm_id"].astype(str).isin(holdout_ids)].copy()
        print(
            f"Holdout {n_hold} event(s) {holdout_ids}: "
            f"removed {before - len(wind)} wind rows from fitting set"
        )
        print(f"Holdout event table → {holdout_path}")

    if wind.empty:
        raise SystemExit("No wind observations left for fitting after holdout.")

    params, _resampler = fit_all(wind, cfg)
    params["holdout_storm_ids"] = holdout_ids
    params["training_storm_ids"] = sorted(wind["storm_id"].astype(str).unique().tolist())
    save_params(params, params_path)
    paths = plot_diagnostics(wind, params, figures_dir)

    print(f"Saved parameters → {params_path}")
    for p in paths:
        print(f"Figure → {p}")
    w = params["weibull_speed"]
    v = params["vonmises_direction"]
    print(
        f"Weibull: shape={w.get('shape')}, scale={w.get('scale')}, "
        f"KS p={w.get('ks_pvalue')}"
    )
    print(
        f"von Mises: kappa={v.get('kappa')}, loc_deg={v.get('loc_deg')}, "
        f"KS p={v.get('ks_pvalue')}"
    )
    if params["recommend_bootstrap"]:
        print(
            f"NOTE: n={params['n_observations']} < "
            f"{params['min_samples_parametric']}; consider "
            "monte_carlo.sampling_mode: bootstrap"
        )


if __name__ == "__main__":
    main()
