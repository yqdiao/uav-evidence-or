"""Export Gurobi solution artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from .data_loader import ModelData


def export_solution(
    data: ModelData,
    model: Any,
    vars_: dict[str, Any],
    out_dir: str | Path,
) -> dict[str, Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    y, z, x, a, s = vars_["y"], vars_["z"], vars_["x"], vars_["a"], vars_["s"]
    B, C, L, phi, theta = (
        vars_["B"],
        vars_["C"],
        vars_["L"],
        vars_["phi"],
        vars_["theta"],
    )
    u = vars_["u"]

    # First-stage bases
    bases = []
    for j, sid in enumerate(data.stations):
        if y[j].X > 0.5:
            bases.append({"station_id": sid, "y": 1})
    pd.DataFrame(bases).to_csv(out_dir / "first_stage_bases.csv", index=False)

    # Deployments
    deps = []
    for j, sid in enumerate(data.stations):
        for k, did in enumerate(data.drones):
            if z[j, k].X > 0.5:
                deps.append({"station_id": sid, "drone_id": did, "z": 1})
    pd.DataFrame(deps).to_csv(out_dir / "first_stage_deployments.csv", index=False)

    # Planned assignments
    plans = []
    for i, tid in enumerate(data.targets):
        for j, sid in enumerate(data.stations):
            for k, did in enumerate(data.drones):
                for r in data.R:
                    if x[i, j, k, r - 1].X > 0.5:
                        plans.append(
                            {
                                "target_id": tid,
                                "station_id": sid,
                                "drone_id": did,
                                "sortie_r": r,
                                "s_kr": s[k, r - 1].X,
                                "a_kr": a[k, r - 1].X,
                            }
                        )
    pd.DataFrame(plans).to_csv(out_dir / "first_stage_assignments.csv", index=False)

    # Per-scenario
    rows = []
    for m, scid in enumerate(data.scenarios):
        n_exec = 0
        for i in range(data.M):
            for j in range(data.N):
                for k in range(data.K):
                    for r in data.R:
                        if u[i, j, k, r - 1, m].X > 0.5:
                            n_exec += 1
        rows.append(
            {
                "scenario_id": scid,
                "B": B[m].X,
                "C": C[m].X,
                "L": L[m].X,
                "phi": phi[m].X,
                "n_executed": n_exec,
            }
        )
    pd.DataFrame(rows).to_csv(out_dir / "per_scenario.csv", index=False)

    status_map = {
        1: "LOADED",
        2: "OPTIMAL",
        3: "INFEASIBLE",
        4: "INF_OR_UNBD",
        5: "UNBOUNDED",
        9: "TIME_LIMIT",
        13: "SUBOPTIMAL",
    }
    obj = {
        "status": int(model.Status),
        "status_name": status_map.get(int(model.Status), str(model.Status)),
        "obj_val": float(model.ObjVal) if model.SolCount else None,
        "obj_bound": float(model.ObjBound) if hasattr(model, "ObjBound") else None,
        "mip_gap": float(model.MIPGap) if model.SolCount else None,
        "runtime_sec": float(model.Runtime),
        "theta": float(theta.X) if model.SolCount else None,
        "S": data.S,
        "lambda_risk": data.lambda_risk,
        "alpha": data.alpha,
        "instance": data.meta.get("instance_name"),
    }
    with (out_dir / "objective.json").open("w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)

    return {
        "bases": out_dir / "first_stage_bases.csv",
        "deployments": out_dir / "first_stage_deployments.csv",
        "assignments": out_dir / "first_stage_assignments.csv",
        "per_scenario": out_dir / "per_scenario.csv",
        "objective": out_dir / "objective.json",
    }
