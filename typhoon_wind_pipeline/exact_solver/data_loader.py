"""Load Macau typhoon CSVs + ops_params into typed tensors for Gurobi / heuristics."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml


@dataclass
class ModelData:
    """Indexed instance for D-FLAS-SEC."""

    # IDs
    targets: list[str]
    stations: list[str]
    drones: list[str]
    scenarios: list[str]
    R: list[int]  # 1..R_max

    # Maps
    target_idx: dict[str, int] = field(default_factory=dict)
    station_idx: dict[str, int] = field(default_factory=dict)
    drone_idx: dict[str, int] = field(default_factory=dict)
    scenario_idx: dict[str, int] = field(default_factory=dict)

    # Geometry / flight tensors: shapes [S, M, N, K]
    tau: np.ndarray = field(default_factory=lambda: np.zeros(0))
    t_out: np.ndarray = field(default_factory=lambda: np.zeros(0))  # t_tilde_+
    t0: np.ndarray = field(default_factory=lambda: np.zeros(0))  # calm one-way
    tau0: np.ndarray = field(default_factory=lambda: np.zeros(0))  # calm sortie
    distance_m: np.ndarray = field(default_factory=lambda: np.zeros(0))
    feasible: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=bool))
    E_tilde: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [S,M,N,K] wind energy

    # Scenario weights (renormalized for S_use)
    pi: np.ndarray = field(default_factory=lambda: np.zeros(0))

    # Ops
    h: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [M]
    l: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [M]
    C: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [N]
    p: int = 5
    H: float = 180.0
    R_max: int = 3

    B: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]
    beta: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]
    T: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]
    t_f: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]
    t_turn: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]
    p_O: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]
    p_D: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]
    v: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [K]

    kappa_C: float = 0.5
    eta_L: float = 1.0
    alpha: float = 0.9
    lambda_risk: float = 0.5

    # Derived big-M style constants [K] / [M,N,K]
    bar_tau0: np.ndarray = field(default_factory=lambda: np.zeros(0))
    bar_tau: np.ndarray = field(default_factory=lambda: np.zeros(0))
    H_k: np.ndarray = field(default_factory=lambda: np.zeros(0))
    M_O: np.ndarray = field(default_factory=lambda: np.zeros(0))
    M_H: np.ndarray = field(default_factory=lambda: np.zeros(0))
    M_D: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [M,N,K]
    M_L: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [M,N,K]
    bar_E: np.ndarray = field(default_factory=lambda: np.zeros(0))  # [M,N,K]

    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def M(self) -> int:
        return len(self.targets)

    @property
    def N(self) -> int:
        return len(self.stations)

    @property
    def K(self) -> int:
        return len(self.drones)

    @property
    def S(self) -> int:
        return len(self.scenarios)


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_model_data(
    data_dir: str | Path,
    *,
    s_use: int | None = None,
    ops_path: str | Path | None = None,
    equal_weights: bool = True,
    max_targets: int | None = None,
    max_stations: int | None = None,
    max_drones: int | None = None,
    r_max: int | None = None,
) -> ModelData:
    """
    Load typhoon pipeline outputs + ops_params into ModelData.

    Parameters
    ----------
    data_dir : path to typhoon_wind_pipeline/data
    s_use : number of scenarios to keep (None = use ops default / all)
    equal_weights : if True, use 1/S in the SAA objective (paper default);
        calibrated pi is still stored in meta.
    """
    data_dir = Path(data_dir)
    ops = _read_yaml(Path(ops_path) if ops_path else data_dir / "ops_params.yaml")

    stations_df = pd.read_csv(data_dir / "stations.csv")
    targets_df = pd.read_csv(data_dir / "targets.csv")
    drones_df = pd.read_csv(data_dir / "drones.csv")
    scen_df = pd.read_csv(data_dir / "reduced_scenarios.csv")
    ft_df = pd.read_csv(data_dir / "scenario_flight_times.csv")

    stations_df.columns = [c.strip().lower() for c in stations_df.columns]
    targets_df.columns = [c.strip().lower() for c in targets_df.columns]
    drones_df.columns = [c.strip().lower() for c in drones_df.columns]
    scen_df.columns = [c.strip().lower() for c in scen_df.columns]
    ft_df.columns = [c.strip().lower() for c in ft_df.columns]

    stations = stations_df["id"].astype(str).tolist()
    targets = targets_df["id"].astype(str).tolist()
    drones = drones_df["id"].astype(str).tolist()
    if max_stations is not None:
        stations = stations[: max(1, int(max_stations))]
    if max_targets is not None:
        targets = targets[: max(1, int(max_targets))]
    if max_drones is not None:
        drones = drones[: max(1, int(max_drones))]
        drones_df = drones_df[
            drones_df["id"].astype(str).isin(drones)
        ].reset_index(drop=True)

    # Scenario selection
    n_all = len(scen_df)
    s_default = int(ops.get("S_use", n_all))
    s_keep = int(s_use) if s_use is not None else s_default
    s_keep = max(1, min(s_keep, n_all))
    scen_df = scen_df.head(s_keep).copy()
    raw_w = scen_df["probability_weight"].to_numpy(dtype=float)
    raw_w = np.maximum(raw_w, 0.0)
    if raw_w.sum() <= 0:
        raw_w = np.ones(s_keep) / s_keep
    else:
        raw_w = raw_w / raw_w.sum()
    pi = np.full(s_keep, 1.0 / s_keep) if equal_weights else raw_w
    scenarios = scen_df["scenario_id"].astype(str).tolist()

    R_max = int(r_max) if r_max is not None else int(ops.get("R_max", 3))
    R = list(range(1, R_max + 1))

    md = ModelData(
        targets=targets,
        stations=stations,
        drones=drones,
        scenarios=scenarios,
        R=R,
        target_idx={t: i for i, t in enumerate(targets)},
        station_idx={s: j for j, s in enumerate(stations)},
        drone_idx={d: k for k, d in enumerate(drones)},
        scenario_idx={s: m for m, s in enumerate(scenarios)},
        p=int(ops.get("p", 5)),
        H=float(ops.get("H", 180.0)),
        R_max=R_max,
        kappa_C=float(ops.get("kappa_C", 0.5)),
        eta_L=float(ops.get("eta_L", 1.0)),
        alpha=float(ops.get("alpha", 0.9)),
        lambda_risk=float(ops.get("lambda_risk", 0.5)),
        pi=pi,
    )

    M, N, K, S = md.M, md.N, md.K, md.S
    md.tau = np.full((S, M, N, K), np.nan)
    md.t_out = np.full((S, M, N, K), np.nan)
    md.t0 = np.full((S, M, N, K), np.nan)
    md.tau0 = np.full((S, M, N, K), np.nan)
    md.distance_m = np.full((S, M, N, K), np.nan)
    md.feasible = np.zeros((S, M, N, K), dtype=bool)

    # Filter flight table to selected scenarios
    ft = ft_df[ft_df["scenario_id"].astype(str).isin(scenarios)].copy()
    for row in ft.itertuples(index=False):
        sid = str(row.scenario_id)
        tid = str(row.target_id)
        bid = str(row.station_id)
        did = str(row.drone_id)
        if sid not in md.scenario_idx or tid not in md.target_idx:
            continue
        if bid not in md.station_idx or did not in md.drone_idx:
            continue
        m = md.scenario_idx[sid]
        i = md.target_idx[tid]
        j = md.station_idx[bid]
        k = md.drone_idx[did]
        feas = bool(row.feasible) if hasattr(row, "feasible") else True
        md.feasible[m, i, j, k] = feas
        md.tau[m, i, j, k] = float(row.tau_ij_minutes) if feas else np.nan
        md.t_out[m, i, j, k] = (
            float(row.t_tilde_out_minutes) if feas else np.nan
        )
        md.t0[m, i, j, k] = float(row.t_ij0_minutes)
        md.tau0[m, i, j, k] = float(row.tau_ij0_minutes)
        md.distance_m[m, i, j, k] = float(row.distance_m)

    # Fill calm-air values from any scenario slice (geometry independent of m)
    for i in range(M):
        for j in range(N):
            for k in range(K):
                if not np.isfinite(md.t0[0, i, j, k]):
                    # try other scenarios
                    for m in range(S):
                        if np.isfinite(md.t0[m, i, j, k]):
                            md.t0[:, i, j, k] = md.t0[m, i, j, k]
                            md.tau0[:, i, j, k] = md.tau0[m, i, j, k]
                            md.distance_m[:, i, j, k] = md.distance_m[m, i, j, k]
                            break

    # Target / station ops
    h_map = ops.get("target_priority") or {}
    l_map = ops.get("target_deadline") or {}
    dh = float(ops.get("default_h_i", 100.0))
    dl = float(ops.get("default_l_i", 120.0))
    md.h = np.array([float(h_map.get(t, dh)) for t in targets], dtype=float)
    md.l = np.array([float(l_map.get(t, dl)) for t in targets], dtype=float)

    cap_map = ops.get("station_capacity") or {}
    dc = float(ops.get("default_C_j", 2))
    md.C = np.array([float(cap_map.get(s, dc)) for s in stations], dtype=float)

    # Drone ops
    dop = ops.get("drone_ops") or {}
    B, beta, Tbud, pO, pD, tf, tt, vv = [], [], [], [], [], [], [], []
    for _, dr in drones_df.iterrows():
        did = str(dr["id"])
        cfg = dop.get(did, {})
        B.append(float(cfg.get("B_k", 25000.0)))
        beta.append(float(cfg.get("beta_k", 1.0)))
        Tbud.append(float(cfg.get("T_k", 150.0)))
        pO.append(float(cfg.get("p_k_O", 80.0)))
        pD.append(float(cfg.get("p_k_D", 2.0)))
        tf.append(float(dr.get("t_f_minutes", 2.0)))
        tt.append(float(dr.get("t_turn_minutes", 5.0)))
        vv.append(float(dr.get("v_ms", 15.0)))
    md.B = np.asarray(B)
    md.beta = np.asarray(beta)
    md.T = np.asarray(Tbud)
    md.p_O = np.asarray(pO)
    md.p_D = np.asarray(pD)
    md.t_f = np.asarray(tf)
    md.t_turn = np.asarray(tt)
    md.v = np.asarray(vv)

    # bar_E_ij^k = 2 * beta_k * d_ij  (use scenario-0 distance)
    dist0 = md.distance_m[0]
    md.bar_E = np.zeros((M, N, K))
    for k in range(K):
        md.bar_E[:, :, k] = 2.0 * md.beta[k] * np.nan_to_num(dist0[:, :, k], nan=0.0)

    # Wind-adjusted cruise energy (paper eq. 3E) and fold into feasible / A_ij^{km}
    # E_tilde = beta * v * 60 * (t_out + t_in)  [minutes → seconds]
    md.E_tilde = np.full((S, M, N, K), np.nan)
    for m in range(S):
        for i in range(M):
            for j in range(N):
                for k in range(K):
                    if not md.feasible[m, i, j, k]:
                        continue
                    t_out = float(md.t_out[m, i, j, k])
                    # inbound from tau - t_out - t_f - t_turn when available
                    tau = float(md.tau[m, i, j, k])
                    if not np.isfinite(t_out) or not np.isfinite(tau):
                        md.feasible[m, i, j, k] = False
                        continue
                    t_in = tau - t_out - float(md.t_f[k]) - float(md.t_turn[k])
                    if t_in < 0 or not np.isfinite(t_in):
                        md.feasible[m, i, j, k] = False
                        continue
                    e_tilde = float(md.beta[k] * md.v[k] * 60.0 * (t_out + t_in))
                    md.E_tilde[m, i, j, k] = e_tilde
                    if e_tilde > float(md.B[k]) + 1e-9:
                        md.feasible[m, i, j, k] = False

    # Calm tau0 for drone k (geometry): use mean over i,j of tau0[0]
    tau0_k = np.nan_to_num(md.tau0[0], nan=0.0)
    md.bar_tau0 = np.array(
        [float(np.max(tau0_k[:, :, k])) if tau0_k.size else 0.0 for k in range(K)]
    )

    # Max scenario tau ONLY over feasible (A_ij^{km}=1) combinations — paper (11)
    md.bar_tau = np.zeros(K)
    for k in range(K):
        mask = md.feasible[:, :, :, k]
        vals = md.tau[:, :, :, k][mask]
        md.bar_tau[k] = float(np.max(vals)) if vals.size else 0.0
    md.H_k = md.H + md.R_max * md.bar_tau
    md.M_O = np.maximum(0.0, md.R_max * md.bar_tau - md.T)
    md.M_H = md.H_k.copy()

    # M_D[i,j,k] = max(0, H + t0 + tf - l_i)
    t0_0 = np.nan_to_num(md.t0[0], nan=0.0)
    md.M_D = np.zeros((M, N, K))
    md.M_L = np.zeros((M, N, K))
    for i in range(M):
        for j in range(N):
            for k in range(K):
                md.M_D[i, j, k] = max(
                    0.0, md.H + t0_0[i, j, k] + md.t_f[k] - md.l[i]
                )
                # max outbound only over feasible scenarios for this (i,j,k)
                feas_m = md.feasible[:, i, j, k]
                tout_vals = md.t_out[:, i, j, k][feas_m]
                max_tout = float(np.max(tout_vals)) if tout_vals.size else 0.0
                md.M_L[i, j, k] = max(
                    0.0,
                    md.H_k[k] + max_tout + md.t_f[k] - md.l[i],
                )

    md.meta = {
        "data_dir": str(data_dir.resolve()),
        "instance_name": ops.get("instance_name", "Macau"),
        "S_use": S,
        "S_all": n_all,
        "equal_weights": equal_weights,
        "calibrated_pi": raw_w.tolist(),
        "ops": ops,
    }
    return md
