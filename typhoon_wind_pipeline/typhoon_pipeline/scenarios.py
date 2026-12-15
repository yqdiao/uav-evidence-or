"""Monte Carlo scenario generation and reduction."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans

from .distributions import BootstrapResampler, sample_parametric


def _circular_diff_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    d = np.abs(a - b) % 360.0
    return np.minimum(d, 360.0 - d)


def scenario_distance(
    speed_a: np.ndarray,
    dir_a: np.ndarray,
    speed_b: float,
    dir_b: float,
    speed_scale: float,
) -> np.ndarray:
    """
    Weighted Euclidean-like distance with circular direction component.
    Used as a Kantorovich cost proxy between scenarios.
    """
    ds = (speed_a - speed_b) / max(speed_scale, 1e-6)
    dd = _circular_diff_deg(dir_a, np.full_like(dir_a, dir_b, dtype=float)) / 180.0
    return np.sqrt(ds**2 + dd**2)


def forward_selection(
    speed: np.ndarray,
    direction: np.ndarray,
    n_keep: int,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Greedy fast-forward selection (Dupačová / Heitsch–Römisch style).

    Starts from the empty reduced set and iteratively adds the candidate that
    most reduces the Kantorovich-type transport cost of redistributing
    equiprobable mass from all candidates onto the reduced set.
    Returns (kept_speed, kept_direction, probability_weights).
    """
    n = len(speed)
    n_keep = min(n_keep, n)
    if n_keep <= 0:
        raise ValueError("n_keep must be positive")

    rng = np.random.default_rng(seed)
    # Equiprobable candidates
    p = np.full(n, 1.0 / n)
    speed_scale = float(np.std(speed)) if np.std(speed) > 0 else 1.0

    # Precompute pairwise distances lazily via selected set
    selected: list[int] = []
    # Initialise with medoid-like: candidate closest to mean speed / circular mean
    mean_speed = float(np.mean(speed))
    sin_m = float(np.mean(np.sin(np.deg2rad(direction))))
    cos_m = float(np.mean(np.cos(np.deg2rad(direction))))
    mean_dir = float(np.rad2deg(np.arctan2(sin_m, cos_m)) % 360.0)
    d0 = scenario_distance(speed, direction, mean_speed, mean_dir, speed_scale)
    selected.append(int(np.argmin(d0)))

    while len(selected) < n_keep:
        best_j = None
        best_cost = np.inf
        selected_set = set(selected)
        for j in range(n):
            if j in selected_set:
                continue
            trial = selected + [j]
            # Cost: sum_i p_i * min_{k in trial} dist(i,k)
            mins = np.full(n, np.inf)
            for k in trial:
                dk = scenario_distance(
                    speed, direction, float(speed[k]), float(direction[k]), speed_scale
                )
                mins = np.minimum(mins, dk)
            cost = float(np.dot(p, mins))
            if cost < best_cost:
                best_cost = cost
                best_j = j
        if best_j is None:
            break
        selected.append(best_j)

    selected_arr = np.asarray(selected, dtype=int)
    # Redistribute probability: each candidate maps to nearest selected
    assign = np.zeros(n, dtype=int)
    for i in range(n):
        dists = [
            scenario_distance(
                np.array([speed[i]]),
                np.array([direction[i]]),
                float(speed[k]),
                float(direction[k]),
                speed_scale,
            )[0]
            for k in selected_arr
        ]
        assign[i] = int(np.argmin(dists))
    weights = np.zeros(len(selected_arr), dtype=float)
    for a in assign:
        weights[a] += 1.0 / n
    # Numerical cleanup
    weights = weights / weights.sum()
    return speed[selected_arr], direction[selected_arr], weights


def kmeans_reduction(
    speed: np.ndarray,
    direction: np.ndarray,
    n_keep: int,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """k-means on (speed, sinθ, cosθ); weights = cluster fractions."""
    n_keep = min(n_keep, len(speed))
    theta = np.deg2rad(direction)
    X = np.column_stack([speed, np.sin(theta), np.cos(theta)])
    km = KMeans(n_clusters=n_keep, random_state=seed, n_init=10)
    labels = km.fit_predict(X)
    centers = km.cluster_centers_
    c_speed = centers[:, 0]
    c_dir = np.rad2deg(np.arctan2(centers[:, 1], centers[:, 2])) % 360.0
    weights = np.bincount(labels, minlength=n_keep).astype(float)
    weights = weights / weights.sum()
    return c_speed, c_dir, weights


def generate_candidates(
    params: dict[str, Any],
    wind_df: pd.DataFrame,
    cfg: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray]:
    mc = cfg["monte_carlo"]
    n = int(mc["n_candidates"])
    seed = int(mc["random_seed"])
    mode = str(mc["sampling_mode"]).lower()
    if mode == "parametric":
        return sample_parametric(params, n, seed)
    if mode == "bootstrap":
        resampler = BootstrapResampler(
            wind_df["wind_speed_ms"].to_numpy(),
            wind_df["wind_dir_deg"].to_numpy(),
            seed=seed,
        )
        return resampler.sample(n)
    raise ValueError("monte_carlo.sampling_mode must be 'parametric' or 'bootstrap'")


def reduce_scenarios(
    speed: np.ndarray, direction: np.ndarray, cfg: dict[str, Any]
) -> pd.DataFrame:
    mc = cfg["monte_carlo"]
    n_keep = int(mc["n_reduced"])
    seed = int(mc["random_seed"])
    method = str(mc["reduction_method"]).lower()
    if method == "forward_selection":
        # Forward selection is O(S * N^2); for large N use a random subset first
        n = len(speed)
        max_fs = 800
        if n > max_fs:
            rng = np.random.default_rng(seed)
            idx = rng.choice(n, size=max_fs, replace=False)
            speed_fs, dir_fs = speed[idx], direction[idx]
        else:
            speed_fs, dir_fs = speed, direction
        s, d, w = forward_selection(speed_fs, dir_fs, n_keep, seed=seed)
    elif method == "kmeans":
        s, d, w = kmeans_reduction(speed, direction, n_keep, seed=seed)
    else:
        raise ValueError(
            "monte_carlo.reduction_method must be 'forward_selection' or 'kmeans'"
        )

    return pd.DataFrame(
        {
            "scenario_id": [f"S{i:03d}" for i in range(len(s))],
            "wind_speed_ms": s,
            "wind_dir_deg": d,
            "probability_weight": w,
        }
    )


def empirical_scenarios_from_series(
    wind_df: pd.DataFrame, cfg: dict[str, Any], prefix: str = "H"
) -> pd.DataFrame:
    """
    Build a reduced scenario set directly from an observed wind series
    (used for holdout / ground-truth backtests — no fitted distribution).
    """
    speed = wind_df["wind_speed_ms"].to_numpy(dtype=float)
    direction = wind_df["wind_dir_deg"].to_numpy(dtype=float)
    if len(speed) == 0:
        return pd.DataFrame(
            columns=["scenario_id", "wind_speed_ms", "wind_dir_deg", "probability_weight"]
        )
    # If few points, keep all equally weighted; else reduce
    n_keep = min(int(cfg["monte_carlo"]["n_reduced"]), len(speed))
    if len(speed) <= n_keep:
        w = np.full(len(speed), 1.0 / len(speed))
        return pd.DataFrame(
            {
                "scenario_id": [f"{prefix}{i:03d}" for i in range(len(speed))],
                "wind_speed_ms": speed,
                "wind_dir_deg": direction,
                "probability_weight": w,
            }
        )
    method = str(cfg["monte_carlo"]["reduction_method"]).lower()
    seed = int(cfg["monte_carlo"]["random_seed"])
    if method == "forward_selection":
        s, d, w = forward_selection(speed, direction, n_keep, seed=seed)
    else:
        s, d, w = kmeans_reduction(speed, direction, n_keep, seed=seed)
    return pd.DataFrame(
        {
            "scenario_id": [f"{prefix}{i:03d}" for i in range(len(s))],
            "wind_speed_ms": s,
            "wind_dir_deg": d,
            "probability_weight": w,
        }
    )
