#!/usr/bin/env python3
"""
Stage 1 (catalog mode): build typhoon_events.csv from Macau wind-signal inventory.

Replaces the legacy 200 km IBTrACS auto-filter (36 storms, 2000–2025) with the
curated 800 km / wind-signal event list (2017–2025) supplied by the user.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from typing import Any

import pandas as pd

from typhoon_pipeline.config import PROJECT_ROOT, ensure_dirs, load_config, resolve_path
from typhoon_pipeline.geo import haversine_km_vec
from typhoon_pipeline.ibtracs import download_ibtracs, load_ibtracs_tracks


def _norm_name(name: str) -> str:
    s = str(name or "").strip().upper()
    s = re.sub(r"[^A-Z0-9]", "", s)
    return s


NAME_ALIASES: dict[str, set[str]] = {
    "ROK": {"ROK", "ROKE"},
    "SONTAM": {"SONTAM", "SONTINH"},
    "SON-TAM": {"SONTAM", "SONTINH"},
    "MON": {"MON", "MUN"},
    "MINDULLE": {"MINDULLE", "MITAG"},
    "WUTIP": {"WUTIP", "BUTTERFLY"},
    "FUNGWONG": {"FUNGWONG", "FUNG-WONG", "FENGPHOENIX"},
    "MAON": {"MAON"},
    "MANYI": {"MANYI"},
}


def _aliases_for(name_en: str) -> set[str]:
    target = _norm_name(name_en)
    aliases = {target}
    for key, group in NAME_ALIASES.items():
        if target == _norm_name(key) or target in {_norm_name(x) for x in group}:
            aliases |= {_norm_name(x) for x in group}
    if target in {"MAON", "MA-ON"}:
        aliases.add("MAON")
    if target in {"MANYI", "MAN-YI"}:
        aliases.add("MANYI")
    return aliases


def _to_iso(series: pd.Series) -> pd.Series:
    ts = pd.to_datetime(series, utc=True, errors="coerce")
    return ts.map(lambda x: x.isoformat() if pd.notna(x) else "")


def _match_catalog_row(
    row: pd.Series,
    tracks: pd.DataFrame,
    center_lat: float,
    center_lon: float,
    radius_km: float,
) -> dict[str, Any] | None:
    year = int(row["year"])
    start = pd.Timestamp(row["date_start"], tz="UTC")
    end = pd.Timestamp(row["date_end"], tz="UTC") + pd.Timedelta(days=1) - pd.Timedelta(hours=1)
    name_en = row.get("name_en")
    if pd.isna(name_en):
        name_en = ""
    else:
        name_en = str(name_en).strip()

    pts = tracks[tracks["year"] == year].copy()
    if pts.empty:
        return None

    pts["dist_km"] = haversine_km_vec(
        pts["LAT"].to_numpy(),
        pts["LON"].to_numpy(),
        center_lat,
        center_lon,
    )

    candidates: list[tuple[str, pd.DataFrame]] = []
    if name_en:
        aliases = _aliases_for(name_en)
        for sid, g in pts.groupby("SID", sort=False):
            storm_name = _norm_name(g["NAME"].iloc[0])
            if storm_name in aliases:
                candidates.append((sid, g))
    else:
        # Unnamed TD: closest active storm during Macau impact window (no distance cutoff)
        for sid, g in pts.groupby("SID", sort=False):
            in_window = g[(g["ISO_TIME"] >= start) & (g["ISO_TIME"] <= end)]
            if not in_window.empty:
                candidates.append((sid, g))

    if not candidates and name_en:
        # Fallback: any same-year name match regardless of distance
        aliases = _aliases_for(name_en)
        for sid, g in pts.groupby("SID", sort=False):
            if _norm_name(g["NAME"].iloc[0]) in aliases:
                candidates.append((sid, g))

    if not candidates:
        return None

    best_sid = None
    best_g = None
    best_score = float("inf")
    for sid, g in candidates:
        in_window = g[(g["ISO_TIME"] >= start) & (g["ISO_TIME"] <= end)]
        use = in_window if not in_window.empty else g
        score = float(use["dist_km"].min())
        if score < best_score:
            best_score = score
            best_sid = sid
            best_g = g

    assert best_g is not None and best_sid is not None
    in_window = best_g[(best_g["ISO_TIME"] >= start) & (best_g["ISO_TIME"] <= end)]
    ref = in_window if not in_window.empty else best_g
    idx = ref["dist_km"].idxmin()
    closest = ref.loc[idx]
    wind_at = closest["wind_kt"]
    if pd.isna(wind_at):
        wind_at = ref["wind_kt"].max()

    coastal_km = min(50.0, radius_km)
    coastal = best_g[best_g["dist_km"] <= coastal_km].sort_values("ISO_TIME")
    landfall_time = coastal["ISO_TIME"].iloc[0] if len(coastal) else pd.NaT

    ib_name = str(closest["NAME"]).strip() if pd.notna(closest["NAME"]) else name_en
    return {
        "storm_id": best_sid,
        "name": ib_name or name_en or row["name_zh"],
        "year": year,
        "closest_approach_time": closest["ISO_TIME"],
        "closest_approach_distance_km": float(closest["dist_km"]),
        "max_wind_kt_at_approach": float(wind_at) if pd.notna(wind_at) else float("nan"),
        "landfall_time": landfall_time,
        "catalog_event_id": row["event_id"],
        "catalog_name_zh": row["name_zh"],
        "catalog_max_signal": row["max_signal"],
        "catalog_signal_hours_h": row["signal_hours_h"],
        "catalog_storm_surge": row.get("storm_surge", ""),
        "catalog_impact_note": row.get("impact_note", ""),
        "catalog_date_start": row["date_start"],
        "catalog_date_end": row["date_end"],
    }


def build_from_catalog(cfg: dict[str, Any], catalog_path: Path, force_download: bool = False) -> pd.DataFrame:
    inv = cfg.get("storm_inventory", {})
    radius_km = float(inv.get("match_radius_km", 800))
    center_lat = float(cfg["region"]["center_lat"])
    center_lon = float(cfg["region"]["center_lon"])

    raw_dir = resolve_path(cfg, "raw_dir")
    ibtracs_path = download_ibtracs(cfg, raw_dir, force=force_download)
    tracks = load_ibtracs_tracks(ibtracs_path, cfg["intensity"]["wind_columns"])
    print(f"Loaded {len(tracks):,} IBTrACS track points from {ibtracs_path.name}")

    catalog = pd.read_csv(catalog_path)
    required = {"event_id", "year", "name_zh", "date_start", "date_end", "max_signal", "signal_hours_h"}
    missing = required - set(catalog.columns)
    if missing:
        raise ValueError(f"Catalog missing columns: {sorted(missing)}")

    rows: list[dict[str, Any]] = []
    unmatched: list[str] = []
    for _, row in catalog.iterrows():
        matched = _match_catalog_row(row, tracks, center_lat, center_lon, radius_km)
        if matched is None:
            unmatched.append(str(row["event_id"]))
            continue
        rows.append(matched)

    if unmatched:
        print(f"WARNING: {len(unmatched)} catalog events not matched to IBTrACS:")
        for eid in unmatched:
            print(f"  - {eid}")

    out = pd.DataFrame(rows)
    if out.empty:
        return out

    out = out.sort_values(["year", "closest_approach_time"]).reset_index(drop=True)
    out["cma_crosscheck"] = "catalog_macau_wind_signal"
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument(
        "--catalog",
        type=Path,
        default=None,
        help="Macau wind-signal catalog CSV (default: storm_inventory.catalog_path)",
    )
    parser.add_argument("--force-download", action="store_true")
    args = parser.parse_args()

    cfg = load_config(args.config)
    ensure_dirs(cfg)
    inv = cfg.get("storm_inventory", {})
    catalog_rel = inv.get("catalog_path", "data/macau_wind_signal_catalog.csv")
    catalog_path = args.catalog or (PROJECT_ROOT / catalog_rel)
    out_path = resolve_path(cfg, "typhoon_events")

    if not catalog_path.exists():
        raise SystemExit(f"Missing catalog: {catalog_path}")

    events = build_from_catalog(cfg, catalog_path, force_download=args.force_download)
    for col in ("closest_approach_time", "landfall_time"):
        if col in events.columns:
            events[col] = _to_iso(events[col])

    events.to_csv(out_path, index=False)
    print(f"Wrote {len(events)} events → {out_path}")
    if len(events):
        print(
            events[
                ["storm_id", "name", "year", "closest_approach_distance_km", "catalog_event_id"]
            ].head(12).to_string(index=False)
        )


if __name__ == "__main__":
    main()
