"""Load and resolve pipeline configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    cfg_path = Path(path) if path else PROJECT_ROOT / "config.yaml"
    with cfg_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    if not isinstance(cfg, dict):
        raise ValueError(f"Invalid config at {cfg_path}")
    cfg["_config_path"] = str(cfg_path.resolve())
    cfg["_project_root"] = str(PROJECT_ROOT)
    return cfg


def resolve_path(cfg: dict[str, Any], key: str) -> Path:
    """Resolve a paths.* entry relative to the project root."""
    rel = cfg["paths"][key]
    p = Path(rel)
    if p.is_absolute():
        return p
    return PROJECT_ROOT / p


def ensure_dirs(cfg: dict[str, Any]) -> None:
    for key in ("data_dir", "raw_dir", "figures_dir"):
        resolve_path(cfg, key).mkdir(parents=True, exist_ok=True)
