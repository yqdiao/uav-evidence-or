#!/usr/bin/env python3
"""CLI: solve D-FLAS-SEC with Gurobi on typhoon pipeline data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Allow `python -m exact_solver.solve` from project root
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from exact_solver.data_loader import load_model_data
from exact_solver.export import export_solution
from exact_solver.model_builder import build_model


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=_ROOT / "data",
        help="Directory with stations/targets/drones/scenarios/flight_times/ops_params",
    )
    parser.add_argument("--ops", type=Path, default=None, help="Override ops_params.yaml")
    parser.add_argument("--s-use", type=int, default=None, help="Number of scenarios")
    parser.add_argument("--max-targets", type=int, default=None)
    parser.add_argument("--max-stations", type=int, default=None)
    parser.add_argument("--max-drones", type=int, default=None)
    parser.add_argument("--r-max", type=int, default=None)
    parser.add_argument(
        "--tiny",
        action="store_true",
        help="Size-limited license smoke: M=3,N=2,K=1,R=2,S=2",
    )
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--mip-gap", type=float, default=None)
    parser.add_argument("--threads", type=int, default=None)
    parser.add_argument(
        "--out",
        type=Path,
        default=_ROOT / "results" / "gurobi_macau",
        help="Output directory",
    )
    parser.add_argument(
        "--weighted",
        action="store_true",
        help="Use calibrated scenario weights instead of equal 1/S in bookkeeping "
        "(objective still follows paper equal-weight form unless --weighted-obj)",
    )
    parser.add_argument(
        "--weighted-obj",
        action="store_true",
        help="Replace 1/S in objective (16) with calibrated pi^m (experimental)",
    )
    args = parser.parse_args(argv)

    if args.tiny:
        args.s_use = args.s_use or 2
        args.max_targets = args.max_targets or 3
        args.max_stations = args.max_stations or 2
        args.max_drones = args.max_drones or 1
        args.r_max = args.r_max or 2
        print("TINY mode for size-limited Gurobi licenses")

    data = load_model_data(
        args.data_dir,
        s_use=args.s_use,
        ops_path=args.ops,
        equal_weights=not args.weighted and not args.weighted_obj,
        max_targets=args.max_targets,
        max_stations=args.max_stations,
        max_drones=args.max_drones,
        r_max=args.r_max,
    )
    # CLI overrides from ops defaults
    ops = data.meta.get("ops") or {}
    time_limit = args.time_limit
    if time_limit is None:
        time_limit = float(ops.get("time_limit_sec", 600))
    mip_gap = args.mip_gap
    if mip_gap is None:
        mip_gap = float(ops.get("mip_gap", 0.02))

    print(
        f"Instance {data.meta.get('instance_name')}: "
        f"M={data.M} N={data.N} K={data.K} R_max={data.R_max} S={data.S}"
    )
    model, vars_ = build_model(
        data, time_limit=time_limit, mip_gap=mip_gap, threads=args.threads
    )

    if args.weighted_obj:
        # Rebuild objective with pi weights
        import gurobipy as gp
        from gurobipy import GRB

        B, C, phi, theta = vars_["B"], vars_["C"], vars_["phi"], vars_["theta"]
        cvar_term = theta + (1.0 / (1.0 - data.alpha)) * gp.quicksum(
            data.pi[m] * phi[m] for m in range(data.S)
        )
        model.setObjective(
            gp.quicksum(data.pi[m] * (B[m] - C[m]) for m in range(data.S))
            - data.lambda_risk * cvar_term,
            GRB.MAXIMIZE,
        )
        print("Using weighted-SAA objective with calibrated pi^m")

    model.optimize()

    paths = export_solution(data, model, vars_, args.out)
    print(f"Wrote results → {args.out}")
    for k, p in paths.items():
        print(f"  {k}: {p}")
    obj_path = paths["objective"]
    print(json.dumps(json.loads(obj_path.read_text()), indent=2))
    return 0 if model.SolCount > 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
