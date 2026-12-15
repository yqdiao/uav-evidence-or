"""Local wind extraction for matched typhoon events (ERA5 or local CSV)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

KT_TO_MS = 0.514444


def event_reference_time(row: pd.Series) -> pd.Timestamp:
    """Prefer landfall_time; fall back to closest_approach_time."""
    lf = row.get("landfall_time")
    if pd.notna(lf):
        return pd.Timestamp(lf)
    return pd.Timestamp(row["closest_approach_time"])


def response_window(
    ref: pd.Timestamp, start_h: float, end_h: float
) -> tuple[pd.Timestamp, pd.Timestamp]:
    ref = pd.Timestamp(ref)
    if ref.tzinfo is None:
        ref = ref.tz_localize("UTC")
    else:
        ref = ref.tz_convert("UTC")
    return ref + pd.Timedelta(hours=start_h), ref + pd.Timedelta(hours=end_h)


def qc_wind(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Flag / drop erroneous wind readings.

    Returns (clean_long_table, per-event QC summary).
    """
    if df.empty:
        summary = pd.DataFrame(
            columns=[
                "storm_id",
                "n_raw",
                "n_flagged",
                "n_kept",
                "missing_fraction",
                "flag_notes",
            ]
        )
        return df.copy(), summary

    out = df.copy()
    out["timestamp"] = pd.to_datetime(out["timestamp"], utc=True, errors="coerce")
    out["wind_speed_ms"] = pd.to_numeric(out["wind_speed_ms"], errors="coerce")
    out["wind_dir_deg"] = pd.to_numeric(out["wind_dir_deg"], errors="coerce")

    bad_speed = out["wind_speed_ms"].isna() | (out["wind_speed_ms"] < 0) | (
        out["wind_speed_ms"] > 80
    )
    bad_dir = out["wind_dir_deg"].isna() | (out["wind_dir_deg"] < 0) | (
        out["wind_dir_deg"] >= 360
    )
    bad_time = out["timestamp"].isna()
    flagged = bad_speed | bad_dir | bad_time
    out["qc_flag"] = np.where(flagged, "drop", "ok")

    summaries = []
    for sid, g in out.groupby("storm_id", sort=False):
        n_raw = len(g)
        n_flagged = int((g["qc_flag"] == "drop").sum())
        n_kept = n_raw - n_flagged
        summaries.append(
            {
                "storm_id": sid,
                "n_raw": n_raw,
                "n_flagged": n_flagged,
                "n_kept": n_kept,
                "missing_fraction": (n_flagged / n_raw) if n_raw else 1.0,
                "flag_notes": "speed<0|>80, dir∉[0,360), bad timestamp",
            }
        )
    clean = out.loc[out["qc_flag"] == "ok"].drop(columns=["qc_flag"]).reset_index(drop=True)
    return clean, pd.DataFrame(summaries)


def _uv_to_speed_dir(u: np.ndarray, v: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """ERA5 meteorological wind: u eastward, v northward → speed & from-direction."""
    speed = np.sqrt(u**2 + v**2)
    # Direction FROM which the wind blows, degrees clockwise from north
    direction = (180.0 + np.degrees(np.arctan2(u, v))) % 360.0
    return speed, direction


def fetch_wind_local_csv(
    events: pd.DataFrame, cfg: dict[str, Any], project_root: Path
) -> pd.DataFrame:
    path = project_root / cfg["wind"]["local_csv"]["path"]
    if not path.exists():
        raise FileNotFoundError(
            f"local_csv source selected but file missing: {path}. "
            "Provide timestamp,wind_speed_ms,wind_dir_deg[,storm_id]."
        )
    raw = pd.read_csv(path)
    raw.columns = [c.strip().lower() for c in raw.columns]
    required = {"timestamp", "wind_speed_ms", "wind_dir_deg"}
    if not required.issubset(raw.columns):
        raise ValueError(f"local_csv must include columns {sorted(required)}")
    raw["timestamp"] = pd.to_datetime(raw["timestamp"], utc=True, errors="coerce")

    start_h = float(cfg["response_window"]["start_offset_hours"])
    end_h = float(cfg["response_window"]["end_offset_hours"])
    frames: list[pd.DataFrame] = []
    has_sid = "storm_id" in raw.columns
    for _, ev in events.iterrows():
        t0, t1 = response_window(event_reference_time(ev), start_h, end_h)
        if has_sid:
            sub = raw[raw["storm_id"].astype(str) == str(ev["storm_id"])].copy()
            sub = sub[(sub["timestamp"] >= t0) & (sub["timestamp"] <= t1)]
        else:
            sub = raw[(raw["timestamp"] >= t0) & (raw["timestamp"] <= t1)].copy()
        if sub.empty:
            continue
        sub["storm_id"] = ev["storm_id"]
        sub["source"] = "local_csv"
        frames.append(sub[["storm_id", "timestamp", "wind_speed_ms", "wind_dir_deg", "source"]])
    if not frames:
        return pd.DataFrame(
            columns=["storm_id", "timestamp", "wind_speed_ms", "wind_dir_deg", "source"]
        )
    return pd.concat(frames, ignore_index=True)


def _era5_request_one_window(
    cds,
    dataset: str,
    t0: pd.Timestamp,
    t1: pd.Timestamp,
    lat: float,
    lon: float,
    out_nc: Path,
    use_100m: bool,
) -> Path:
    """Request a small ERA5 extract; cache NetCDF under data/raw/."""
    if out_nc.exists():
        return out_nc

    hours = [f"{h:02d}:00" for h in range(24)]
    dates = pd.date_range(t0.floor("D"), t1.ceil("D"), freq="D")
    years = sorted({d.strftime("%Y") for d in dates})
    months = sorted({d.strftime("%m") for d in dates})
    days = sorted({d.strftime("%d") for d in dates})

    variables = [
        "10m_u_component_of_wind",
        "10m_v_component_of_wind",
    ]
    if use_100m:
        variables += [
            "100m_u_component_of_wind",
            "100m_v_component_of_wind",
        ]

    # Small bbox around the extraction point (~0.25°)
    area = [lat + 0.25, lon - 0.25, lat - 0.25, lon + 0.25]
    request = {
        "product_type": "reanalysis",
        "variable": variables,
        "year": years,
        "month": months,
        "day": days,
        "time": hours,
        "format": "netcdf",
        "area": area,
    }
    out_nc.parent.mkdir(parents=True, exist_ok=True)
    print(f"ERA5 request → {out_nc.name} ({t0} … {t1})")
    cds.retrieve(dataset, request, str(out_nc))
    return out_nc


def _read_era5_nc(
    nc_path: Path, lat: float, lon: float, t0: pd.Timestamp, t1: pd.Timestamp
) -> pd.DataFrame:
    import xarray as xr

    ds = xr.open_dataset(nc_path)
    # Variable name variants across CDS products
    u_name = next((n for n in ("u10", "U10", "10u") if n in ds), None)
    v_name = next((n for n in ("v10", "V10", "10v") if n in ds), None)
    if u_name is None or v_name is None:
        # Try data_vars containing 'u'/'v'
        for n in ds.data_vars:
            low = n.lower()
            if u_name is None and ("u10" in low or low.endswith("u")):
                u_name = n
            if v_name is None and ("v10" in low or (low.endswith("v") and "u" not in low)):
                v_name = n
    if u_name is None or v_name is None:
        ds.close()
        raise ValueError(f"Could not find 10m u/v in {nc_path}: {list(ds.data_vars)}")

    # Nearest grid point
    lat_name = "latitude" if "latitude" in ds.coords else "lat"
    lon_name = "longitude" if "longitude" in ds.coords else "lon"
    point = ds.sel({lat_name: lat, lon_name: lon}, method="nearest")
    time_name = "time" if "time" in point.coords else "valid_time"
    times = pd.to_datetime(point[time_name].values, utc=True)
    u = np.asarray(point[u_name].values, dtype=float).reshape(-1)
    v = np.asarray(point[v_name].values, dtype=float).reshape(-1)
    # Align lengths if squeeze left a scalar dim oddity
    n = min(len(times), len(u), len(v))
    times, u, v = times[:n], u[:n], v[:n]
    speed, direction = _uv_to_speed_dir(u, v)
    df = pd.DataFrame(
        {
            "timestamp": times,
            "wind_speed_ms": speed,
            "wind_dir_deg": direction,
        }
    )
    ds.close()
    mask = (df["timestamp"] >= t0) & (df["timestamp"] <= t1)
    return df.loc[mask].reset_index(drop=True)


def fetch_wind_era5(
    events: pd.DataFrame, cfg: dict[str, Any], raw_dir: Path
) -> pd.DataFrame:
    try:
        import cdsapi
    except ImportError as exc:
        raise ImportError(
            "cdsapi is required for ERA5. Install requirements and configure ~/.cdsapirc"
        ) from exc

    cds = cdsapi.Client()
    lat = float(cfg["wind"]["extract_lat"])
    lon = float(cfg["wind"]["extract_lon"])
    dataset = cfg["wind"]["era5"]["dataset"]
    use_100m = bool(cfg["wind"]["era5"].get("use_100m", False))
    start_h = float(cfg["response_window"]["start_offset_hours"])
    end_h = float(cfg["response_window"]["end_offset_hours"])

    frames: list[pd.DataFrame] = []
    meta_path = raw_dir / "era5_requests.jsonl"
    for _, ev in events.iterrows():
        sid = str(ev["storm_id"])
        t0, t1 = response_window(event_reference_time(ev), start_h, end_h)
        nc_name = f"era5_{sid}_{t0.strftime('%Y%m%d%H')}_{t1.strftime('%Y%m%d%H')}.nc"
        nc_path = raw_dir / "era5" / nc_name
        try:
            _era5_request_one_window(
                cds, dataset, t0, t1, lat, lon, nc_path, use_100m
            )
            sub = _read_era5_nc(nc_path, lat, lon, t0, t1)
        except Exception as exc:  # noqa: BLE001
            print(f"[WARN] ERA5 failed for {sid}: {exc}")
            with meta_path.open("a", encoding="utf-8") as f:
                f.write(
                    json.dumps(
                        {"storm_id": sid, "error": str(exc), "t0": str(t0), "t1": str(t1)}
                    )
                    + "\n"
                )
            continue
        if sub.empty:
            continue
        sub["storm_id"] = sid
        sub["source"] = "era5_10m"
        frames.append(
            sub[["storm_id", "timestamp", "wind_speed_ms", "wind_dir_deg", "source"]]
        )
    if not frames:
        return pd.DataFrame(
            columns=["storm_id", "timestamp", "wind_speed_ms", "wind_dir_deg", "source"]
        )
    return pd.concat(frames, ignore_index=True)


def fetch_wind_for_events(
    events: pd.DataFrame, cfg: dict[str, Any], project_root: Path, raw_dir: Path
) -> tuple[pd.DataFrame, pd.DataFrame]:
    source = str(cfg["wind"]["source"]).lower()
    if source == "era5":
        raw = fetch_wind_era5(events, cfg, raw_dir)
    elif source == "local_csv":
        raw = fetch_wind_local_csv(events, cfg, project_root)
    else:
        raise ValueError(
            f"Unsupported wind.source={source!r}. Use 'era5' or 'local_csv'. "
            "For Macau SMG / other AWS, export a local CSV and set source: local_csv."
        )
    return qc_wind(raw)
