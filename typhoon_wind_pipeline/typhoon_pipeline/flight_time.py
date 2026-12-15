"""Paper eqs. (1)–(6): wind-adjusted ground speed and sortie durations."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd

from .geo import bearing_deg, great_circle_distance_m


def load_points_csv(path: Path, kind: str) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"Missing {kind} file: {path}. "
            f"Provide columns id,lat,lon (see data/{kind}.csv template)."
        )
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    required = {"id", "lat", "lon"}
    if not required.issubset(df.columns):
        raise ValueError(f"{path} must have columns id, lat, lon")
    if df.empty or df["id"].isna().all():
        raise ValueError(
            f"{path} has no coordinate rows yet. "
            "Fill in real station/target locations before Stage 4."
        )
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    if df[["lat", "lon"]].isna().any().any():
        raise ValueError(f"{path} contains invalid lat/lon values")
    return df


def load_drones(cfg: dict[str, Any], project_root: Path | None = None) -> pd.DataFrame:
    """
    Load heterogeneous drone fleet.

    Prefer data/drones.csv if present (id, v_ms, t_f_minutes, t_turn_minutes);
    otherwise use config.drone defaults / fleets list.
    """
    drone_cfg = cfg.get("drone", {})
    drones_path = None
    if project_root is not None and "drones" in cfg.get("paths", {}):
        drones_path = project_root / cfg["paths"]["drones"]
    elif project_root is not None:
        cand = project_root / "data" / "drones.csv"
        if cand.exists():
            drones_path = cand

    if drones_path is not None and drones_path.exists():
        df = pd.read_csv(drones_path)
        df.columns = [c.strip().lower() for c in df.columns]
        rename = {
            "v": "v_ms",
            "nominal_airspeed_ms": "v_ms",
            "t_f": "t_f_minutes",
            "t_f_k": "t_f_minutes",
            "hover_minutes": "t_f_minutes",
            "t_turn": "t_turn_minutes",
            "t_turn_k": "t_turn_minutes",
            "turnaround_minutes": "t_turn_minutes",
        }
        df = df.rename(columns={k: v for k, v in rename.items() if k in df.columns})
        need = {"id", "v_ms", "t_f_minutes", "t_turn_minutes"}
        if not need.issubset(df.columns):
            raise ValueError(
                f"{drones_path} needs columns id,v_ms,t_f_minutes,t_turn_minutes"
            )
        return df

    fleets = drone_cfg.get("fleets")
    if fleets:
        rows = []
        for f in fleets:
            rows.append(
                {
                    "id": f.get("id", "D1"),
                    "v_ms": float(f.get("nominal_airspeed_ms", f.get("v_ms", 15.0))),
                    "t_f_minutes": float(
                        f.get("t_f_minutes", f.get("hover_minutes", 2.0))
                    ),
                    "t_turn_minutes": float(
                        f.get("t_turn_minutes", f.get("turnaround_minutes", 5.0))
                    ),
                }
            )
        return pd.DataFrame(rows)

    return pd.DataFrame(
        [
            {
                "id": str(drone_cfg.get("default_id", "D1")),
                "v_ms": float(drone_cfg.get("nominal_airspeed_ms", 15.0)),
                "t_f_minutes": float(drone_cfg.get("t_f_minutes", 2.0)),
                "t_turn_minutes": float(drone_cfg.get("t_turn_minutes", 5.0)),
            }
        ]
    )


def wind_vector_direction_deg(psi_met_deg: float) -> float:
    """Eq. (1): ψ = ψ_met + 180° (direction toward which the wind blows)."""
    return (float(psi_met_deg) + 180.0) % 360.0


def ground_speed_ms(
    v: float,
    w: float,
    psi_vec_deg: float,
    theta_deg: float,
    g_min: float = 1e-3,
) -> tuple[float, bool]:
    """
    Eq. (2)–(3): effective ground speed along bearing θ.

    g(θ,ξ) = sqrt(v² - w² sin²(ψ-θ)) + w cos(ψ-θ)

    Returns (g, feasible). If the radicand is negative or g ≤ 0, feasible=False
    and g is set to nan (caller should treat the sortie as infeasible).
    """
    v = float(v)
    w = float(w)
    delta = np.deg2rad(psi_vec_deg - theta_deg)
    radicand = v * v - (w * w) * (np.sin(delta) ** 2)
    if radicand < 0:
        return float("nan"), False
    g = float(np.sqrt(radicand) + w * np.cos(delta))
    if not np.isfinite(g) or g <= g_min:
        return float("nan"), False
    return g, True


def one_way_minutes(distance_m: float, g_ms: float) -> float:
    """Eq. (4)/(5): d / (60 g) with d in metres, g in m/s → minutes."""
    if not np.isfinite(g_ms) or g_ms <= 0:
        return float("nan")
    return (distance_m / g_ms) / 60.0


def calm_air_one_way_minutes(distance_m: float, v_ms: float) -> float:
    """Eq. (7): t^0 = d / (60 v)."""
    return (distance_m / v_ms) / 60.0


def build_scenario_flight_times(
    scenarios: pd.DataFrame,
    stations: pd.DataFrame,
    targets: pd.DataFrame,
    drones: pd.DataFrame | None = None,
    *,
    v: float | None = None,
    t_f_minutes: float = 2.0,
    t_turn_minutes: float = 5.0,
    drone_id: str = "D1",
    g_min: float = 1e-3,
    # Kept for call-site compatibility; unused under paper model
    eta_min: float | None = None,
    eta_max: float | None = None,
) -> pd.DataFrame:
    """
    Build scenario × base × target × drone flight-time table per eqs. (1)–(6).

    Output columns include:
      scenario_id, station_id, target_id, drone_id,
      wind_speed_ms (w^m), wind_dir_met_deg (ψ_met), wind_dir_vector_deg (ψ),
      distance_m (d_ij), bearing_deg (θ_ij),
      g_out_ms, g_in_ms,
      t_tilde_out_minutes (4), t_tilde_in_minutes (5),
      t_f_minutes, t_turn_minutes,
      tau_ij_minutes (6),
      t_ij0_minutes (7), tau_ij0_minutes (8),
      feasible
    """
    if drones is None:
        drones = pd.DataFrame(
            [
                {
                    "id": drone_id,
                    "v_ms": float(v if v is not None else 15.0),
                    "t_f_minutes": float(t_f_minutes),
                    "t_turn_minutes": float(t_turn_minutes),
                }
            ]
        )

    # Precompute geometry for all station–target pairs
    pairs: list[dict[str, Any]] = []
    for _, st in stations.iterrows():
        for _, tg in targets.iterrows():
            dist_m = great_circle_distance_m(
                float(st["lat"]),
                float(st["lon"]),
                float(tg["lat"]),
                float(tg["lon"]),
            )
            theta_ij = bearing_deg(
                float(st["lat"]),
                float(st["lon"]),
                float(tg["lat"]),
                float(tg["lon"]),
            )
            pairs.append(
                {
                    "station_id": st["id"],
                    "target_id": tg["id"],
                    "distance_m": dist_m,
                    "bearing_deg": theta_ij,
                }
            )

    rows: list[dict[str, Any]] = []
    for _, sc in scenarios.iterrows():
        w = float(sc["wind_speed_ms"])
        psi_met = float(sc["wind_dir_deg"])
        psi_vec = wind_vector_direction_deg(psi_met)
        for pair in pairs:
            theta = float(pair["bearing_deg"])
            dist = float(pair["distance_m"])
            for _, dr in drones.iterrows():
                vk = float(dr["v_ms"])
                tf = float(dr["t_f_minutes"])
                tt = float(dr["t_turn_minutes"])
                g_out, ok_out = ground_speed_ms(vk, w, psi_vec, theta, g_min=g_min)
                g_in, ok_in = ground_speed_ms(
                    vk, w, psi_vec, (theta + 180.0) % 360.0, g_min=g_min
                )
                feasible = bool(ok_out and ok_in)
                t_out = one_way_minutes(dist, g_out) if ok_out else float("nan")
                t_in = one_way_minutes(dist, g_in) if ok_in else float("nan")
                t0 = calm_air_one_way_minutes(dist, vk)
                if feasible:
                    tau = t_out + t_in + tf + tt
                    tau0 = 2.0 * t0 + tf + tt
                else:
                    tau = float("nan")
                    tau0 = 2.0 * t0 + tf + tt
                rows.append(
                    {
                        "scenario_id": sc["scenario_id"],
                        "station_id": pair["station_id"],
                        "target_id": pair["target_id"],
                        "drone_id": dr["id"],
                        "wind_speed_ms": w,
                        "wind_dir_met_deg": psi_met,
                        "wind_dir_vector_deg": psi_vec,
                        "distance_m": dist,
                        "bearing_deg": theta,
                        "v_k_ms": vk,
                        "g_out_ms": g_out,
                        "g_in_ms": g_in,
                        "t_tilde_out_minutes": t_out,
                        "t_tilde_in_minutes": t_in,
                        "t_f_minutes": tf,
                        "t_turn_minutes": tt,
                        "tau_ij_minutes": tau,
                        "t_ij0_minutes": t0,
                        "tau_ij0_minutes": tau0,
                        "feasible": feasible,
                    }
                )
    return pd.DataFrame(rows)


# Backward-compatible alias name used nowhere critical; keep eta helper removed
# from the public Stage-4 path.
