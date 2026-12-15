#!/usr/bin/env python3
"""Stage 2: Extract post-landfall wind observations for matched events."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from typhoon_pipeline.config import PROJECT_ROOT, ensure_dirs, load_config, resolve_path
from typhoon_pipeline.wind import fetch_wind_for_events


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument(
        "--events",
        type=Path,
        default=None,
        help="Override typhoon events CSV (default: paths.typhoon_events)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Override wind observations CSV",
    )
    parser.add_argument(
        "--exclude-storm-ids",
        nargs="*",
        default=None,
        help="Storm IDs to skip (used by holdout pipeline)",
    )
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_dirs(cfg)

    events_path = args.events or resolve_path(cfg, "typhoon_events")
    out_path = args.output or resolve_path(cfg, "wind_observations")
    qc_path = resolve_path(cfg, "wind_qc_report")
    raw_dir = resolve_path(cfg, "raw_dir")

    if not events_path.exists():
        raise SystemExit(f"Missing {events_path}. Run fetch_tracks.py first.")

    events = pd.read_csv(events_path)
    if args.exclude_storm_ids:
        events = events[~events["storm_id"].astype(str).isin(args.exclude_storm_ids)]
    if events.empty:
        raise SystemExit("No events left after filtering.")

    wind, qc = fetch_wind_for_events(events, cfg, PROJECT_ROOT, raw_dir)
    wind.to_csv(out_path, index=False)
    qc.to_csv(qc_path, index=False)
    print(f"Wrote {len(wind)} wind rows → {out_path}")
    print(f"QC summary → {qc_path}")
    if len(qc):
        print(qc.to_string(index=False))


if __name__ == "__main__":
    main()
