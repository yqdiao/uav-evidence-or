"""Wind speed / direction distribution fitting and bootstrap resampling."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats


class BootstrapResampler:
    """Paired (speed, direction) empirical bootstrap from pooled observations."""

    def __init__(self, speed: np.ndarray, direction: np.ndarray, seed: int = 42):
        if len(speed) != len(direction):
            raise ValueError("speed and direction must have equal length")
        if len(speed) == 0:
            raise ValueError("need at least one observation for bootstrap")
        self.speed = np.asarray(speed, dtype=float)
        self.direction = np.asarray(direction, dtype=float)
        self.rng = np.random.default_rng(seed)

    def sample(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        idx = self.rng.integers(0, len(self.speed), size=n)
        return self.speed[idx].copy(), self.direction[idx].copy()


def fit_weibull_speed(speed: np.ndarray) -> dict[str, Any]:
    """Fit weibull_min; return shape/scale/loc and KS goodness-of-fit."""
    speed = np.asarray(speed, dtype=float)
    speed = speed[np.isfinite(speed) & (speed >= 0)]
    if len(speed) < 3:
        return {
            "distribution": "weibull_min",
            "shape": None,
            "loc": 0.0,
            "scale": None,
            "ks_statistic": None,
            "ks_pvalue": None,
            "n": int(len(speed)),
            "status": "insufficient_samples",
        }
    # floc=0 is common for wind speed Weibull
    shape, loc, scale = stats.weibull_min.fit(speed, floc=0)
    ks_stat, ks_p = stats.kstest(speed, "weibull_min", args=(shape, loc, scale))
    return {
        "distribution": "weibull_min",
        "shape": float(shape),
        "loc": float(loc),
        "scale": float(scale),
        "ks_statistic": float(ks_stat),
        "ks_pvalue": float(ks_p),
        "n": int(len(speed)),
        "status": "ok",
    }


def fit_vonmises_direction(direction_deg: np.ndarray) -> dict[str, Any]:
    """Fit von Mises on radians; report kappa/loc and KS on circular CDF proxy."""
    deg = np.asarray(direction_deg, dtype=float)
    deg = deg[np.isfinite(deg)]
    if len(deg) < 3:
        return {
            "distribution": "vonmises",
            "kappa": None,
            "loc": None,
            "loc_deg": None,
            "ks_statistic": None,
            "ks_pvalue": None,
            "n": int(len(deg)),
            "status": "insufficient_samples",
        }
    radians = np.deg2rad(deg)
    # scipy.stats.vonmises: kappa, loc, scale(fixed=1)
    kappa, loc, scale = stats.vonmises.fit(radians, fscale=1)
    # KS against fitted von Mises (approximation on unwrapped circle)
    ks_stat, ks_p = stats.kstest(radians, "vonmises", args=(kappa, loc, scale))
    return {
        "distribution": "vonmises",
        "kappa": float(kappa),
        "loc": float(loc),
        "loc_deg": float(np.rad2deg(loc) % 360.0),
        "scale": float(scale),
        "ks_statistic": float(ks_stat),
        "ks_pvalue": float(ks_p),
        "n": int(len(deg)),
        "status": "ok",
    }


def fit_all(
    wind_df: pd.DataFrame, cfg: dict[str, Any]
) -> tuple[dict[str, Any], BootstrapResampler]:
    speed = wind_df["wind_speed_ms"].to_numpy(dtype=float)
    direction = wind_df["wind_dir_deg"].to_numpy(dtype=float)
    weibull = fit_weibull_speed(speed)
    vonmises = fit_vonmises_direction(direction)
    n = len(wind_df)
    min_n = int(cfg["distribution"]["min_samples_parametric"])
    params = {
        "n_observations": n,
        "recommend_bootstrap": n < min_n,
        "min_samples_parametric": min_n,
        "weibull_speed": weibull,
        "vonmises_direction": vonmises,
        "note": (
            "Both parametric fits and an empirical BootstrapResampler are available. "
            "Set monte_carlo.sampling_mode to 'parametric' or 'bootstrap'."
        ),
    }
    resampler = BootstrapResampler(
        speed, direction, seed=int(cfg["monte_carlo"]["random_seed"])
    )
    return params, resampler


def save_params(params: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(params, f, indent=2)


def load_params(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def plot_diagnostics(
    wind_df: pd.DataFrame, params: dict[str, Any], figures_dir: Path
) -> list[Path]:
    figures_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []
    speed = wind_df["wind_speed_ms"].to_numpy(dtype=float)
    direction = wind_df["wind_dir_deg"].to_numpy(dtype=float)

    # Speed histogram + Weibull PDF
    fig, ax = plt.subplots(figsize=(7, 4.5))
    ax.hist(speed, bins=30, density=True, alpha=0.65, color="#3d5a80", edgecolor="white")
    w = params.get("weibull_speed", {})
    if w.get("status") == "ok":
        x = np.linspace(max(0, speed.min() * 0.8), speed.max() * 1.1, 200)
        pdf = stats.weibull_min.pdf(x, w["shape"], loc=w["loc"], scale=w["scale"])
        ax.plot(x, pdf, color="#ee6c4d", lw=2, label="Weibull PDF")
        ax.legend()
    ax.set_xlabel("Wind speed (m/s)")
    ax.set_ylabel("Density")
    ax.set_title("Post-landfall wind speed — histogram + Weibull fit")
    p1 = figures_dir / "wind_speed_weibull.png"
    fig.tight_layout()
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1)

    # Direction rose
    fig = plt.figure(figsize=(6, 6))
    ax = fig.add_subplot(111, projection="polar")
    theta = np.deg2rad(direction)
    bins = np.linspace(0, 2 * np.pi, 37)
    counts, edges = np.histogram(theta, bins=bins)
    widths = np.diff(edges)
    ax.bar(
        edges[:-1],
        counts / counts.max() if counts.max() else counts,
        width=widths,
        bottom=0.0,
        color="#98c1d9",
        edgecolor="#293241",
        alpha=0.85,
        align="edge",
    )
    ax.set_theta_zero_location("N")
    ax.set_theta_direction(-1)
    ax.set_title("Wind direction rose (from-direction)")
    p2 = figures_dir / "wind_direction_rose.png"
    fig.tight_layout()
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    saved.append(p2)
    return saved


def sample_parametric(
    params: dict[str, Any], n: int, seed: int
) -> tuple[np.ndarray, np.ndarray]:
    w = params["weibull_speed"]
    v = params["vonmises_direction"]
    if w.get("status") != "ok" or v.get("status") != "ok":
        raise RuntimeError("Parametric sampling requires successful Weibull + von Mises fits")
    rng = np.random.default_rng(seed)
    speed = stats.weibull_min.rvs(
        w["shape"], loc=w["loc"], scale=w["scale"], size=n, random_state=rng
    )
    radians = stats.vonmises.rvs(
        v["kappa"], loc=v["loc"], scale=v.get("scale", 1.0), size=n, random_state=rng
    )
    direction = np.rad2deg(radians) % 360.0
    speed = np.clip(speed, 0, None)
    return speed.astype(float), direction.astype(float)
