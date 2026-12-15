#!/usr/bin/env python3
"""Stage 1: Download IBTrACS and filter typhoons near Macau."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from typhoon_pipeline.config import ensure_dirs, load_config, resolve_path
from typhoon_pipeline.ibtracs import (
    download_ibtracs,
    filter_storms_near_region,
    load_ibtracs_tracks,
    optional_cma_crosscheck,
)


def _to_iso(series: pd.Series) -> pd.Series:
    ts = pd.to_datetime(series, utc=True, errors="coerce")
    return ts.map(lambda x: x.isoformat() if pd.notna(x) else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to config.yaml (default: project config.yaml)",
    )
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Re-download IBTrACS even if cached under data/raw/",
    )
    parser.add_argument(
        "--mode",
        choices=("auto", "catalog", "ibtracs_filter"),
        default="auto",
        help="auto reads storm_inventory.mode from config.yaml",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_dirs(cfg)

    mode = args.mode
    if mode == "auto":
        mode = cfg.get("storm_inventory", {}).get("mode", "ibtracs_filter")
    if mode == "catalog":
        import build_signal_events as bse

        bse.main()
        return
    raw_dir = resolve_path(cfg, "raw_dir")
    out_path = resolve_path(cfg, "typhoon_events")

    ibtracs_path = download_ibtracs(cfg, raw_dir, force=args.force_download)
    tracks = load_ibtracs_tracks(ibtracs_path, cfg["intensity"]["wind_columns"])
    print(f"Loaded {len(tracks):,} IBTrACS track points from {ibtracs_path.name}")

    events = filter_storms_near_region(tracks, cfg)
    events = optional_cma_crosscheck(cfg, events)

    # Stable CSV timestamps
    for col in ("closest_approach_time", "landfall_time"):
        if col in events.columns:
            events[col] = _to_iso(events[col])

    events.to_csv(out_path, index=False)
    print(f"Wrote {len(events)} events → {out_path}")
    if len(events):
        print(events[["storm_id", "name", "year", "closest_approach_distance_km"]].head(10))


if __name__ == "__main__":
    main()
