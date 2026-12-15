"""Build the D-FLAS-SEC Gurobi model (eqs. 16 + F* + S*)."""

from __future__ import annotations

from typing import Any

import numpy as np

from .data_loader import ModelData

try:
    import gurobipy as gp
    from gurobipy import GRB
except ImportError as exc:  # pragma: no cover
    gp = None  # type: ignore
    GRB = None  # type: ignore
    _IMPORT_ERROR = exc
else:
    _IMPORT_ERROR = None


def build_model(
    data: ModelData,
    *,
    time_limit: float | None = None,
    mip_gap: float | None = None,
    threads: int | None = None,
    name: str = "D_FLAS_SEC",
) -> tuple[Any, dict[str, Any]]:
    """
    Construct a Gurobi model for D-FLAS-SEC.

    Returns (model, var_dict).
    """
    if gp is None:
        raise ImportError(
            "gurobipy is required. Install gurobipy and ensure a valid Gurobi license."
        ) from _IMPORT_ERROR

    M, N, K, S = data.M, data.N, data.K, data.S
    R = data.R
    R_max = data.R_max

    model = gp.Model(name)
    if time_limit is not None:
        model.Params.TimeLimit = float(time_limit)
    if mip_gap is not None:
        model.Params.MIPGap = float(mip_gap)
    if threads is not None:
        model.Params.Threads = int(threads)
    model.Params.OutputFlag = 1

    # ---- First-stage variables ----
    y = model.addVars(N, vtype=GRB.BINARY, name="y")
    z = model.addVars(N, K, vtype=GRB.BINARY, name="z")
    x = model.addVars(M, N, K, R_max, vtype=GRB.BINARY, name="x")
    a = model.addVars(K, R_max, vtype=GRB.BINARY, name="a")
    s = model.addVars(K, R_max, lb=0.0, name="s")

    # ---- Second-stage variables ----
    u = model.addVars(M, N, K, R_max, S, vtype=GRB.BINARY, name="u")
    b = model.addVars(K, R_max, S, vtype=GRB.BINARY, name="b")
    sigma = model.addVars(K, R_max, S, lb=0.0, name="sigma")
    e = model.addVars(K, R_max, S, lb=0.0, name="e")
    # e0 is identically 0; we use auxiliary for r recursion start
    n_miss = model.addVars(M, N, K, R_max, S, vtype=GRB.BINARY, name="n")
    D = model.addVars(K, S, lb=0.0, name="D")
    delta = model.addVars(K, S, lb=0.0, name="delta")
    o = model.addVars(K, S, vtype=GRB.BINARY, name="o")
    Bsc = model.addVars(S, lb=0.0, name="B")
    Csc = model.addVars(S, lb=0.0, name="C")
    Lsc = model.addVars(S, lb=0.0, name="L")
    phi = model.addVars(S, lb=0.0, name="phi")
    theta = model.addVar(lb=-GRB.INFINITY, name="vartheta")  # CVaR VaR aux (paper ϑ)

    # Precompute safe tau / t_out (large placeholder when infeasible → u forced 0)
    BIG_TAU = 1e5
    tau = np.nan_to_num(data.tau, nan=BIG_TAU)
    t_out = np.nan_to_num(data.t_out, nan=BIG_TAU)
    t0 = np.nan_to_num(data.t0, nan=0.0)
    tau0 = np.nan_to_num(data.tau0, nan=0.0)
    feas = data.feasible

    # ===================== First-stage constraints =====================
    # F1: each target planned at most once
    for i in range(M):
        model.addConstr(
            gp.quicksum(x[i, j, k, r - 1] for j in range(N) for k in range(K) for r in R)
            <= 1,
            name=f"F1_{i}",
        )

    # F2: a_kr = sum x
    for k in range(K):
        for r in R:
            model.addConstr(
                gp.quicksum(x[i, j, k, r - 1] for i in range(M) for j in range(N))
                == a[k, r - 1],
                name=f"F2_{k}_{r}",
            )

    # F3
    model.addConstr(gp.quicksum(y[j] for j in range(N)) <= data.p, name="F3")

    # F4
    for j in range(N):
        model.addConstr(
            gp.quicksum(z[j, k] for k in range(K)) <= data.C[j], name=f"F4_{j}"
        )

    # F5
    for k in range(K):
        model.addConstr(gp.quicksum(z[j, k] for j in range(N)) <= 1, name=f"F5_{k}")

    # F6
    for j in range(N):
        for k in range(K):
            model.addConstr(z[j, k] <= y[j], name=f"F6_{j}_{k}")

    # F7
    for i in range(M):
        for j in range(N):
            for k in range(K):
                for r in R:
                    model.addConstr(
                        x[i, j, k, r - 1] <= z[j, k], name=f"F7_{i}_{j}_{k}_{r}"
                    )

    # F8
    for k in range(K):
        for r in R:
            model.addConstr(
                a[k, r - 1] <= gp.quicksum(z[j, k] for j in range(N)),
                name=f"F8_{k}_{r}",
            )

    # F9 battery
    for k in range(K):
        for r in R:
            model.addConstr(
                gp.quicksum(
                    data.bar_E[i, j, k] * x[i, j, k, r - 1]
                    for i in range(M)
                    for j in range(N)
                )
                <= data.B[k],
                name=f"F9_{k}_{r}",
            )

    # F10 nominal deadline
    for i in range(M):
        for j in range(N):
            for k in range(K):
                for r in R:
                    model.addConstr(
                        s[k, r - 1] + t0[0, i, j, k] + data.t_f[k]
                        <= data.l[i]
                        + data.M_D[i, j, k] * (1 - x[i, j, k, r - 1]),
                        name=f"F10_{i}_{j}_{k}_{r}",
                    )

    # F11
    for k in range(K):
        for r in R:
            model.addConstr(s[k, r - 1] <= data.H * a[k, r - 1], name=f"F11_{k}_{r}")

    # F12 ordered activation
    for k in range(K):
        for r in range(1, R_max):
            model.addConstr(a[k, r] <= a[k, r - 1], name=f"F12_{k}_{r}")

    # F13 nominal sequencing
    for k in range(K):
        for r in range(1, R_max):
            model.addConstr(
                s[k, r]
                >= s[k, r - 1]
                + gp.quicksum(
                    tau0[0, i, j, k] * x[i, j, k, r - 1]
                    for i in range(M)
                    for j in range(N)
                )
                - (data.H + data.bar_tau0[k]) * (1 - a[k, r]),
                name=f"F13_{k}_{r}",
            )

    # ===================== Second-stage =====================
    for m in range(S):
        for k in range(K):
            for r in R:
                # S1
                for i in range(M):
                    for j in range(N):
                        model.addConstr(
                            u[i, j, k, r - 1, m] <= x[i, j, k, r - 1],
                            name=f"S1_{i}_{j}_{k}_{r}_{m}",
                        )
                        # Infeasible wind legs cannot be executed
                        if not feas[m, i, j, k]:
                            model.addConstr(
                                u[i, j, k, r - 1, m] == 0,
                                name=f"INF_{i}_{j}_{k}_{r}_{m}",
                            )

                # S2
                model.addConstr(
                    gp.quicksum(
                        u[i, j, k, r - 1, m] for i in range(M) for j in range(N)
                    )
                    == b[k, r - 1, m],
                    name=f"S2_{k}_{r}_{m}",
                )
                # S3
                model.addConstr(b[k, r - 1, m] <= a[k, r - 1], name=f"S3_{k}_{r}_{m}")
                # S4
                model.addConstr(
                    sigma[k, r - 1, m]
                    >= s[k, r - 1] - data.H_k[k] * (1 - b[k, r - 1, m]),
                    name=f"S4_{k}_{r}_{m}",
                )
                # S5: operational takeoff within response window H
                # (H_k is reserved for big-M linearization elsewhere)
                model.addConstr(
                    sigma[k, r - 1, m] <= data.H * b[k, r - 1, m],
                    name=f"S5_{k}_{r}_{m}",
                )
                # S5b: executed sortie must complete within H
                m_h = float(data.M_H[k]) if hasattr(data, "M_H") else float(data.H_k[k])
                model.addConstr(
                    e[k, r - 1, m] <= data.H + m_h * (1 - b[k, r - 1, m]),
                    name=f"S5b_{k}_{r}_{m}",
                )

        # Completion recursion
        for k in range(K):
            for r in R:
                ri = r - 1
                # S6
                if r == 1:
                    # e >= 0 already; when cancelled e can stay 0
                    pass
                else:
                    model.addConstr(
                        e[k, ri, m] >= e[k, ri - 1, m], name=f"S6_{k}_{r}_{m}"
                    )
                    # S7
                    model.addConstr(
                        e[k, ri, m]
                        <= e[k, ri - 1, m] + data.H_k[k] * b[k, ri, m],
                        name=f"S7_{k}_{r}_{m}",
                    )
                    # S8
                    model.addConstr(
                        sigma[k, ri, m]
                        >= e[k, ri - 1, m] - data.H_k[k] * (1 - b[k, ri, m]),
                        name=f"S8_{k}_{r}_{m}",
                    )
                # For r==1, S7/S8 with e0=0:
                if r == 1:
                    model.addConstr(
                        e[k, ri, m] <= data.H_k[k] * b[k, ri, m],
                        name=f"S7_0_{k}_{r}_{m}",
                    )

                tau_sum = gp.quicksum(
                    tau[m, i, j, k] * u[i, j, k, ri, m]
                    for i in range(M)
                    for j in range(N)
                )
                # S9
                model.addConstr(
                    e[k, ri, m]
                    >= sigma[k, ri, m] + tau_sum - data.H_k[k] * (1 - b[k, ri, m]),
                    name=f"S9_{k}_{r}_{m}",
                )
                # S10
                model.addConstr(
                    e[k, ri, m]
                    <= sigma[k, ri, m] + tau_sum + data.H_k[k] * (1 - b[k, ri, m]),
                    name=f"S10_{k}_{r}_{m}",
                )

                # S11–S12 deadline miss
                for i in range(M):
                    for j in range(N):
                        model.addConstr(
                            sigma[k, ri, m]
                            + t_out[m, i, j, k]
                            + data.t_f[k]
                            - data.l[i]
                            <= data.M_L[i, j, k]
                            * (n_miss[i, j, k, ri, m] + 1 - u[i, j, k, ri, m]),
                            name=f"S11_{i}_{j}_{k}_{r}_{m}",
                        )
                        model.addConstr(
                            n_miss[i, j, k, ri, m] <= u[i, j, k, ri, m],
                            name=f"S12_{i}_{j}_{k}_{r}_{m}",
                        )

        # S13–S16 duty time
        for k in range(K):
            model.addConstr(
                D[k, m]
                == gp.quicksum(
                    tau[m, i, j, k] * u[i, j, k, r - 1, m]
                    for r in R
                    for i in range(M)
                    for j in range(N)
                ),
                name=f"S13_{k}_{m}",
            )
            model.addConstr(delta[k, m] >= D[k, m] - data.T[k], name=f"S14_{k}_{m}")
            model.addConstr(
                delta[k, m] <= data.M_O[k] * o[k, m], name=f"S15_{k}_{m}"
            )
            model.addConstr(
                D[k, m] - data.T[k] <= data.M_O[k] * o[k, m], name=f"S16_{k}_{m}"
            )

        # S17 benefit
        model.addConstr(
            Bsc[m]
            == gp.quicksum(
                data.h[i] * u[i, j, k, r - 1, m]
                for i in range(M)
                for j in range(N)
                for k in range(K)
                for r in R
            ),
            name=f"S17_{m}",
        )

        # S18 cost
        cancel = gp.quicksum(
            data.h[i] * (x[i, j, k, r - 1] - u[i, j, k, r - 1, m])
            for i in range(M)
            for j in range(N)
            for k in range(K)
            for r in R
        )
        late = gp.quicksum(
            data.h[i] * n_miss[i, j, k, r - 1, m]
            for i in range(M)
            for j in range(N)
            for k in range(K)
            for r in R
        )
        over = gp.quicksum(
            data.p_O[k] * o[k, m] + data.p_D[k] * delta[k, m] for k in range(K)
        )
        model.addConstr(
            Csc[m] == data.kappa_C * cancel + data.eta_L * late + over,
            name=f"S18_{m}",
        )

        # S19 loss
        model.addConstr(Lsc[m] == cancel + Csc[m], name=f"S19_{m}")

        # S20–S21 CVaR
        model.addConstr(phi[m] >= Lsc[m] - theta, name=f"S20_{m}")

    # Objective (16) with equal 1/S (paper) — data.pi kept for weighted variants
    inv_S = 1.0 / S
    cvar_term = theta + (1.0 / ((1.0 - data.alpha) * S)) * gp.quicksum(
        phi[m] for m in range(S)
    )
    model.setObjective(
        inv_S * gp.quicksum(Bsc[m] - Csc[m] for m in range(S))
        - data.lambda_risk * cvar_term,
        GRB.MAXIMIZE,
    )

    vars_ = {
        "y": y,
        "z": z,
        "x": x,
        "a": a,
        "s": s,
        "u": u,
        "b": b,
        "sigma": sigma,
        "e": e,
        "n": n_miss,
        "D": D,
        "delta": delta,
        "o": o,
        "B": Bsc,
        "C": Csc,
        "L": Lsc,
        "phi": phi,
        "theta": theta,  # paper symbol ϑ (vartheta)
        "vartheta": theta,
    }
    return model, vars_
