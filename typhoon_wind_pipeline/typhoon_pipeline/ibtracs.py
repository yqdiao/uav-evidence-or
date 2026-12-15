"""IBTrACS download, parse, and Macau-region storm filtering."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

from .geo import haversine_km_vec

# IBTrACS CSV has two header rows: column names then units.
IBTRACS_SKIPROWS = [1]


def download_ibtracs(cfg: dict[str, Any], raw_dir: Path, force: bool = False) -> Path:
    """Download IBTrACS WP CSV into data/raw/, with fallback URL if needed."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    primary = raw_dir / cfg["ibtracs"]["filename"]
    if primary.exists() and not force:
        return primary

    urls = [
        (cfg["ibtracs"]["url"], cfg["ibtracs"]["filename"]),
        (cfg["ibtracs"]["fallback_url"], cfg["ibtracs"]["fallback_filename"]),
    ]
    last_err: Exception | None = None
    for url, fname in urls:
        dest = raw_dir / fname
        if dest.exists() and not force:
            return dest
        try:
            print(f"Downloading IBTrACS: {url}")
            with requests.get(url, stream=True, timeout=120) as resp:
                resp.raise_for_status()
                with dest.open("wb") as f:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        if chunk:
                            f.write(chunk)
            print(f"Saved {dest} ({dest.stat().st_size / 1e6:.1f} MB)")
            return dest
        except Exception as exc:  # noqa: BLE001 — try fallback
            last_err = exc
            print(f"Failed ({exc}); trying fallback if available…")
            if dest.exists():
                dest.unlink(missing_ok=True)
    raise RuntimeError(f"Could not download IBTrACS: {last_err}")


def _pick_wind_series(df: pd.DataFrame, wind_columns: list[str]) -> pd.Series:
    wind = pd.Series(np.nan, index=df.index, dtype=float)
    for col in wind_columns:
        if col not in df.columns:
            continue
        vals = pd.to_numeric(df[col], errors="coerce")
        wind = wind.fillna(vals)
    return wind


def load_ibtracs_tracks(path: Path, wind_columns: list[str]) -> pd.DataFrame:
    """Load IBTrACS best-track points with a coalesced wind column."""
    # Peek header to select a slim column subset (IBTrACS is very wide).
    header = pd.read_csv(path, nrows=0)
    header.columns = [str(c).strip() for c in header.columns]
    required = ["SID", "NAME", "ISO_TIME", "LAT", "LON"]
    optional = ["SEASON"] + [c for c in wind_columns if c in header.columns]
    usecols = [c for c in required + optional if c in header.columns]
    missing = set(required) - set(header.columns)
    if missing:
        raise ValueError(f"IBTrACS file missing columns: {sorted(missing)}")

    df = pd.read_csv(
        path,
        skiprows=IBTRACS_SKIPROWS,
        usecols=usecols,
        low_memory=False,
        na_values=[" ", ""],
    )
    df.columns = [str(c).strip() for c in df.columns]

    out = pd.DataFrame(
        {
            "SID": df["SID"],
            "NAME": df["NAME"],
            "ISO_TIME": pd.to_datetime(df["ISO_TIME"], utc=True, errors="coerce"),
            "LAT": pd.to_numeric(df["LAT"], errors="coerce"),
            "LON": pd.to_numeric(df["LON"], errors="coerce"),
            "wind_kt": _pick_wind_series(df, wind_columns),
        }
    )
    if "SEASON" in df.columns:
        out["year"] = pd.to_numeric(df["SEASON"], errors="coerce").astype("Int64")
    else:
        out["year"] = out["ISO_TIME"].dt.year.astype("Int64")
    out["month"] = out["ISO_TIME"].dt.month
    return out.dropna(subset=["SID", "ISO_TIME", "LAT", "LON"])


def _in_bbox(lat: float, lon: float, bbox: dict[str, float]) -> bool:
    return (
        bbox["lat_min"] <= lat <= bbox["lat_max"]
        and bbox["lon_min"] <= lon <= bbox["lon_max"]
    )


def filter_storms_near_region(tracks: pd.DataFrame, cfg: dict[str, Any]) -> pd.DataFrame:
    """
    Return one row per storm that passes season / intensity / proximity filters.

    Columns: storm_id, name, year, closest_approach_time,
    closest_approach_distance_km, max_wind_kt_at_approach, landfall_time
    """
    region = cfg["region"]
    season = cfg["season"]
    intensity = cfg["intensity"]
    center_lat = float(region["center_lat"])
    center_lon = float(region["center_lon"])
    radius_km = float(region["pass_radius_km"])
    months = set(int(m) for m in season["months"])
    min_wind = float(intensity["min_max_wind_kt"])
    year_min = season.get("year_min")
    year_max = season.get("year_max")
    require_bbox = bool(region.get("require_bbox_hit", False))
    bbox = region["bbox"]

    # Pre-filter by month / year on track points to cut work
    mask = tracks["month"].isin(months)
    if year_min is not None:
        mask &= tracks["year"] >= int(year_min)
    if year_max is not None:
        mask &= tracks["year"] <= int(year_max)
    pts = tracks.loc[mask].copy()
    if pts.empty:
        return pd.DataFrame(
            columns=[
                "storm_id",
                "name",
                "year",
                "closest_approach_time",
                "closest_approach_distance_km",
                "max_wind_kt_at_approach",
                "landfall_time",
            ]
        )

    pts["dist_km"] = haversine_km_vec(
        pts["LAT"].to_numpy(),
        pts["LON"].to_numpy(),
        center_lat,
        center_lon,
    )

    rows: list[dict[str, Any]] = []
    for sid, g in pts.groupby("SID", sort=False):
        near = g[g["dist_km"] <= radius_km]
        if near.empty:
            continue
        if require_bbox and not any(
            _in_bbox(float(r.LAT), float(r.LON), bbox) for r in near.itertuples()
        ):
            continue

        # Closest approach among in-season points within radius
        idx = near["dist_km"].idxmin()
        closest = near.loc[idx]
        wind_at = closest["wind_kt"]
        if pd.isna(wind_at):
            wind_at = near["wind_kt"].max()
        # Intensity: max sustained wind at closest approach ≥ tropical-storm threshold
        if pd.isna(wind_at) or float(wind_at) < min_wind:
            continue

        # Landfall proxy: first time the track enters a tighter coastal radius
        coastal_km = min(50.0, radius_km)
        coastal = g[g["dist_km"] <= coastal_km].sort_values("ISO_TIME")
        landfall_time = coastal["ISO_TIME"].iloc[0] if len(coastal) else pd.NaT

        name = str(closest["NAME"]).strip() if pd.notna(closest["NAME"]) else ""
        year = (
            int(closest["year"])
            if pd.notna(closest["year"])
            else int(pd.Timestamp(closest["ISO_TIME"]).year)
        )
        rows.append(
            {
                "storm_id": sid,
                "name": name,
                "year": year,
                "closest_approach_time": closest["ISO_TIME"],
                "closest_approach_distance_km": float(closest["dist_km"]),
                "max_wind_kt_at_approach": float(wind_at),
                "landfall_time": landfall_time,
            }
        )

    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.sort_values(["year", "closest_approach_time"]).reset_index(drop=True)
    return out


def optional_cma_crosscheck(cfg: dict[str, Any], events: pd.DataFrame) -> pd.DataFrame:
    """
    If CMA bulk files are present under data/raw/cma/, annotate events with a
    cma_match flag. Does not scrape the CMA website.
    """
    if not cfg.get("cma", {}).get("enabled", False):
        events = events.copy()
        events["cma_crosscheck"] = "disabled"
        return events

    from pathlib import Path as _Path

    raw = _Path(cfg["_project_root"]) / cfg["cma"]["raw_dir"]
    if not raw.exists() or not any(raw.iterdir()):
        events = events.copy()
        events["cma_crosscheck"] = "no_local_files"
        return events

    # Minimal support: any .txt/.csv listing storm names/years for overlap note
    names = set()
    for fp in raw.glob("*"):
        if fp.suffix.lower() not in {".txt", ".csv", ".dat"}:
            continue
        try:
            text = fp.read_text(encoding="utf-8", errors="ignore")
            names.update(line.strip().upper() for line in text.splitlines() if line.strip())
        except OSError:
            continue
    events = events.copy()
    events["cma_crosscheck"] = events["name"].str.upper().isin(names).map(
        {True: "name_listed_in_local_cma", False: "not_found_in_local_cma"}
    )
    return events
