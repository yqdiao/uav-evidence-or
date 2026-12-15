#!/usr/bin/env python3
"""Generate 15 Macau D-FLAS-SEC instances (M01–M15) from master typhoon data.

Each instance folder under data/instances/ contains:
  stations.csv, targets.csv, drones.csv,
  reduced_scenarios.csv, scenario_flight_times.csv, ops_params.yaml

Scale bands mirror the old F1–F15 progression (small / medium / large)
but use wind-adjusted tau scenarios instead of synthetic distance noise.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from typhoon_pipeline.config import PROJECT_ROOT, load_config
from typhoon_pipeline.flight_time import build_scenario_flight_times

ROOT = PROJECT_ROOT
DATA = ROOT / "data"
INST_ROOT = DATA / "instances"

# Station order: geographic coverage (peninsula north → bridges → Taipa/Coloane)
STATION_ORDER = [
    "SMG_SUN_YAT_SEN",
    "SMG_MONTE",
    "SMG_ETAR",
    "SMG_AMIZADE_N",
    "SMG_AMIZADE_S",
    "SMG_NOBRE_CARVALHO",
    "SMG_SAI_VAN",
    "SMG_MARITIME_MUSEUM",
    "SMG_TAIPA_GRANDE",
    "SMG_KAHO",
    "SMG_COLOANE",
]

# Target order: priority flood districts first
TARGET_ORDER = [
    "T_INNER_HARBOUR",
    "T_AREIA_PRETA",
    "T_FAI_CHI_KEI",
    "T_ILHA_VERDE",
    "T_HORTA_E_COSTA",
    "T_BARRA",
    "T_PORTAS_DO_CERCO",
    "T_PRAIA_GRANDE",
    "T_OLD_TAIPA",
]

# Extra inspection points near real flood districts (for M13–M15)
EXTRA_TARGETS = [
    {
        "id": "T_INNER_HARBOUR_N",
        "lat": 22.1985,
        "lon": 113.5365,
        "name_en": "Inner Harbour north quay",
        "name_zh": "內港北岸",
        "source": "synthetic offset near Inner Harbour",
        "h": 145.0,
        "l": 95.0,
    },
    {
        "id": "T_AREIA_PRETA_E",
        "lat": 22.2105,
        "lon": 113.5595,
        "name_en": "Areia Preta east",
        "name_zh": "黑沙環東",
        "source": "synthetic offset near Areia Preta",
        "h": 135.0,
        "l": 105.0,
    },
    {
        "id": "T_FAI_CHI_KEI_W",
        "lat": 22.2065,
        "lon": 113.5385,
        "name_en": "Fai Chi Kei west",
        "name_zh": "筷子基西",
        "source": "synthetic offset near Fai Chi Kei",
        "h": 125.0,
        "l": 105.0,
    },
    {
        "id": "T_BARRA_S",
        "lat": 22.1835,
        "lon": 113.5305,
        "name_en": "Barra south waterfront",
        "name_zh": "媽閣南岸",
        "source": "synthetic offset near Barra",
        "h": 115.0,
        "l": 110.0,
    },
    {
        "id": "T_OLD_TAIPA_W",
        "lat": 22.1535,
        "lon": 113.5525,
        "name_en": "Old Taipa west",
        "name_zh": "氹仔舊城西",
        "source": "synthetic offset near Old Taipa",
        "h": 95.0,
        "l": 130.0,
    },
    {
        "id": "T_COLOANE_VILLAGE",
        "lat": 22.1250,
        "lon": 113.5510,
        "name_en": "Coloane Village waterfront",
        "name_zh": "路環市區岸線",
        "source": "synthetic flood-proxy near Coloane",
        "h": 90.0,
        "l": 140.0,
    },
]

# (id, N, M, K, p, S, R_max, default_C_j, band)
INSTANCE_SPECS = [
    ("M01", 4, 4, 2, 2, 20, 2, 2, "small"),
    ("M02", 5, 5, 2, 3, 25, 2, 2, "small"),
    ("M03", 5, 5, 3, 3, 30, 3, 2, "small"),
    ("M04", 6, 6, 3, 3, 30, 3, 2, "small"),
    ("M05", 6, 6, 3, 4, 35, 3, 2, "small"),
    ("M06", 7, 7, 3, 4, 40, 3, 2, "medium"),
    ("M07", 8, 8, 3, 5, 45, 3, 2, "medium"),
    ("M08", 8, 8, 3, 5, 50, 3, 2, "medium"),
    ("M09", 9, 9, 3, 5, 50, 3, 2, "medium"),
    ("M10", 9, 9, 3, 6, 55, 3, 2, "medium"),
    ("M11", 10, 9, 3, 6, 60, 3, 2, "large"),
    ("M12", 11, 9, 3, 7, 75, 3, 2, "large"),
    ("M13", 11, 12, 3, 7, 100, 4, 2, "large"),
    ("M14", 11, 12, 3, 8, 120, 4, 2, "large"),
    ("M15", 11, 15, 3, 8, 150, 4, 3, "large"),
]


def _base_ops() -> dict:
    path = DATA / "ops_params.yaml"
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _expand_targets(base: pd.DataFrame) -> pd.DataFrame:
    rows = base.copy()
    existing = set(rows["id"].astype(str))
    for e in EXTRA_TARGETS:
        if e["id"] in existing:
            continue
        rows = pd.concat(
            [
                rows,
                pd.DataFrame(
                    [
                        {
                            "id": e["id"],
                            "lat": e["lat"],
                            "lon": e["lon"],
                            "name_en": e["name_en"],
                            "name_zh": e["name_zh"],
                            "source": e["source"],
                        }
                    ]
                ),
            ],
            ignore_index=True,
        )
    return rows


def _target_priority_deadline(ops: dict, target_ids: list[str]) -> tuple[dict, dict]:
    h_map = dict(ops.get("target_priority") or {})
    l_map = dict(ops.get("target_deadline") or {})
    for e in EXTRA_TARGETS:
        h_map.setdefault(e["id"], e["h"])
        l_map.setdefault(e["id"], e["l"])
    # Keep only used targets
    h_out = {t: float(h_map.get(t, ops.get("default_h_i", 100.0))) for t in target_ids}
    l_out = {t: float(l_map.get(t, ops.get("default_l_i", 120.0))) for t in target_ids}
    return h_out, l_out


def _select_stations(all_st: pd.DataFrame, n: int) -> pd.DataFrame:
    order = [s for s in STATION_ORDER if s in set(all_st["id"].astype(str))]
    # append any missing
    for s in all_st["id"].astype(str):
        if s not in order:
            order.append(s)
    keep = order[:n]
    return all_st[all_st["id"].astype(str).isin(keep)].set_index("id").loc[keep].reset_index()


def _select_targets(all_tg: pd.DataFrame, m: int) -> pd.DataFrame:
    order = [t for t in TARGET_ORDER if t in set(all_tg["id"].astype(str))]
    for e in EXTRA_TARGETS:
        if e["id"] in set(all_tg["id"].astype(str)) and e["id"] not in order:
            order.append(e["id"])
    for t in all_tg["id"].astype(str):
        if t not in order:
            order.append(t)
    keep = order[:m]
    return all_tg[all_tg["id"].astype(str).isin(keep)].set_index("id").loc[keep].reset_index()


def _select_drones(all_dr: pd.DataFrame, k: int) -> pd.DataFrame:
    # Prefer D1, D3, D2 when k=2 (medium+fast); all three when k=3
    pref = ["D1", "D3", "D2"] if k == 2 else ["D1", "D2", "D3"]
    ids = [d for d in pref if d in set(all_dr["id"].astype(str))][:k]
    return all_dr[all_dr["id"].astype(str).isin(ids)].set_index("id").loc[ids].reset_index()


def _select_scenarios(scen: pd.DataFrame, s: int, seed: int) -> pd.DataFrame:
    """Take first s (forward-selection order), or stratified subsample if needed."""
    n = len(scen)
    s = min(s, n)
    out = scen.head(s).copy()
    w = out["probability_weight"].to_numpy(dtype=float)
    w = np.maximum(w, 0.0)
    if w.sum() <= 0:
        w = np.ones(s) / s
    else:
        w = w / w.sum()
    out["probability_weight"] = w
    # light seed tag for reproducibility metadata
    out.attrs["seed"] = seed
    return out


def _filter_flight_times(
    ft: pd.DataFrame,
    stations: list[str],
    targets: list[str],
    drones: list[str],
    scenarios: list[str],
) -> pd.DataFrame:
    cols = {c.lower(): c for c in ft.columns}
    sid = cols.get("station_id", "station_id")
    tid = cols.get("target_id", "target_id")
    did = cols.get("drone_id", "drone_id")
    scid = cols.get("scenario_id", "scenario_id")
    mask = (
        ft[sid].astype(str).isin(stations)
        & ft[tid].astype(str).isin(targets)
        & ft[did].astype(str).isin(drones)
        & ft[scid].astype(str).isin(scenarios)
    )
    return ft.loc[mask].copy()


def _write_ops(
    path: Path,
    *,
    name: str,
    p: int,
    r_max: int,
    c_j: int,
    s_use: int,
    target_ids: list[str],
    drone_ids: list[str],
    base: dict,
) -> None:
    ops = dict(base)
    ops["instance_name"] = name
    ops["p"] = int(p)
    ops["R_max"] = int(r_max)
    ops["default_C_j"] = int(c_j)
    ops["S_use"] = int(s_use)
    h_map, l_map = _target_priority_deadline(base, target_ids)
    ops["target_priority"] = h_map
    ops["target_deadline"] = l_map
    # keep only selected drones in drone_ops
    drone_ops = dict(base.get("drone_ops") or {})
    ops["drone_ops"] = {d: drone_ops[d] for d in drone_ids if d in drone_ops}
    # tighter time limits for small; longer for large
    if s_use <= 35:
        ops["time_limit_sec"] = 300
        ops["mip_gap"] = 0.01
    elif s_use <= 75:
        ops["time_limit_sec"] = 600
        ops["mip_gap"] = 0.02
    else:
        ops["time_limit_sec"] = 1800
        ops["mip_gap"] = 0.03
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(ops, f, sort_keys=False, allow_unicode=True)


def ensure_master_flight_times(
    stations: pd.DataFrame,
    targets: pd.DataFrame,
    drones: pd.DataFrame,
    scenarios: pd.DataFrame,
) -> pd.DataFrame:
    """Build / cache flight times covering all stations × expanded targets × drones × S150."""
    master_dir = DATA / "master"
    master_dir.mkdir(exist_ok=True)
    cache = master_dir / "scenario_flight_times_expanded.csv"
    tgt_cache = master_dir / "targets_expanded.csv"
    targets.to_csv(tgt_cache, index=False)

    need_rebuild = True
    if cache.exists():
        ft = pd.read_csv(cache)
        have_t = set(ft["target_id"].astype(str).unique()) if "target_id" in ft.columns else set()
        need_t = set(targets["id"].astype(str))
        have_s = set(ft["scenario_id"].astype(str).unique()) if "scenario_id" in ft.columns else set()
        need_s = set(scenarios["scenario_id"].astype(str))
        if need_t.issubset(have_t) and need_s.issubset(have_s):
            need_rebuild = False

    if need_rebuild:
        cfg = load_config()
        g_min = float(cfg.get("drone", {}).get("g_min_ms", 1e-3))
        # rename wind dir for flight_time if needed
        scen = scenarios.copy()
        ft = build_scenario_flight_times(
            scen,
            stations,
            targets,
            drones=drones,
            g_min=g_min,
        )
        ft.to_csv(cache, index=False)
        print(f"  rebuilt expanded flight times: {len(ft)} rows -> {cache}")
    else:
        ft = pd.read_csv(cache)
        print(f"  using cached expanded flight times: {cache}")
    return ft


def generate_all(out_root: Path | None = None) -> pd.DataFrame:
    out_root = Path(out_root or INST_ROOT)
    out_root.mkdir(parents=True, exist_ok=True)

    stations_all = pd.read_csv(DATA / "stations.csv")
    targets_base = pd.read_csv(DATA / "targets.csv")
    targets_all = _expand_targets(targets_base)
    drones_all = pd.read_csv(DATA / "drones.csv")
    scenarios_all = pd.read_csv(DATA / "reduced_scenarios.csv")
    base_ops = _base_ops()

    print(f"master: N={len(stations_all)} M_base={len(targets_base)} "
          f"M_exp={len(targets_all)} K={len(drones_all)} S={len(scenarios_all)}")

    ft_all = ensure_master_flight_times(
        stations_all, targets_all, drones_all, scenarios_all
    )

    catalog_rows = []
    for idx, (mid, n, m, k, p, s, r_max, c_j, band) in enumerate(INSTANCE_SPECS):
        name = f"{mid}_N{n}_M{m}_K{k}_S{s}"
        folder = out_root / name
        folder.mkdir(parents=True, exist_ok=True)

        st = _select_stations(stations_all, n)
        tg = _select_targets(targets_all, m)
        dr = _select_drones(drones_all, k)
        sc = _select_scenarios(scenarios_all, s, seed=42 + idx)
        sid = st["id"].astype(str).tolist()
        tid = tg["id"].astype(str).tolist()
        did = dr["id"].astype(str).tolist()
        scid = sc["scenario_id"].astype(str).tolist()

        ft = _filter_flight_times(ft_all, sid, tid, did, scid)
        expected = n * m * k * s
        if len(ft) < expected:
            cfg = load_config()
            ft = build_scenario_flight_times(
                sc,
                st,
                tg,
                drones=dr,
                g_min=float(cfg.get("drone", {}).get("g_min_ms", 1e-3)),
            )

        st.to_csv(folder / "stations.csv", index=False)
        tg.to_csv(folder / "targets.csv", index=False)
        dr.to_csv(folder / "drones.csv", index=False)
        sc.to_csv(folder / "reduced_scenarios.csv", index=False)
        ft.to_csv(folder / "scenario_flight_times.csv", index=False)
        _write_ops(
            folder / "ops_params.yaml",
            name=name,
            p=p,
            r_max=r_max,
            c_j=c_j,
            s_use=s,
            target_ids=tid,
            drone_ids=did,
            base=base_ops,
        )

        infeas = int((~ft["feasible"]).sum()) if "feasible" in ft.columns else -1
        row = {
            "instance_id": mid,
            "folder": name,
            "band": band,
            "N": n,
            "M": m,
            "K": k,
            "p": p,
            "S": s,
            "R_max": r_max,
            "C_j": c_j,
            "flight_rows": len(ft),
            "infeasible_legs": infeas,
            "path": str(folder.relative_to(ROOT)),
        }
        catalog_rows.append(row)
        print(
            f"  {mid}: N={n} M={m} K={k} p={p} S={s} R={r_max} "
            f"ft={len(ft)} infeas={infeas}"
        )

    catalog = pd.DataFrame(catalog_rows)
    catalog.to_csv(out_root / "catalog.csv", index=False)
    with open(out_root / "catalog.json", "w", encoding="utf-8") as f:
        json.dump(catalog_rows, f, indent=2, ensure_ascii=False)
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=INST_ROOT,
        help="Output root (default: data/instances)",
    )
    args = parser.parse_args()
    cat = generate_all(args.out)
    print(f"\nWrote {len(cat)} instances -> {args.out}")
    print(cat.to_string(index=False))


if __name__ == "__main__":
    main()
