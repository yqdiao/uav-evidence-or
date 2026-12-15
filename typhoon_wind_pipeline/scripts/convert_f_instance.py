#!/usr/bin/env python3
"""Convert a legacy F*_ text instance into placeholder stations/targets CSVs.

This is for interface testing only — NOT for the Macau typhoon paper tables.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def parse_f_file(path: Path):
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    # Find general data line: 4 integers
    general = None
    customers = []
    facilities = []
    mode = None
    for line in lines:
        s = line.strip()
        if not s or s.startswith("Customer") or s.startswith("Facility") or s.startswith("General") or s.startswith("F"):
            low = s.lower()
            if "general" in low:
                mode = "general"
            elif "customer" in low:
                mode = "customer"
            elif "facility" in low:
                mode = "facility"
            continue
        parts = s.split()
        if mode == "general" and len(parts) >= 4 and general is None:
            general = list(map(int, parts[:4]))
        elif mode == "customer" and len(parts) >= 5:
            customers.append(parts)
        elif mode == "facility" and len(parts) >= 4:
            facilities.append(parts)
    return general, customers, facilities


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("f_file", type=Path)
    p.add_argument("--out-dir", type=Path, required=True)
    args = p.parse_args()
    general, customers, facilities = parse_f_file(args.f_file)
    if not general:
        raise SystemExit("Could not parse general data")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    # Fake lat/lon around Macau by scaling x,y
    with (args.out_dir / "targets.csv").open("w", encoding="utf-8") as f:
        f.write("id,lat,lon\n")
        for c in customers:
            oid, x, y = c[0], float(c[1]), float(c[2])
            lat = 22.1 + (y % 10000) / 100000.0
            lon = 113.5 + (x % 10000) / 100000.0
            f.write(f"T{oid},{lat:.6f},{lon:.6f}\n")
    with (args.out_dir / "stations.csv").open("w", encoding="utf-8") as f:
        f.write("id,lat,lon\n")
        for fac in facilities:
            fid, x, y = fac[0], float(fac[1]), float(fac[2])
            lat = 22.1 + (y % 10000) / 100000.0
            lon = 113.5 + (x % 10000) / 100000.0
            f.write(f"S{fid},{lat:.6f},{lon:.6f}\n")
    print(f"Wrote placeholder stations/targets to {args.out_dir}")
    print(f"General: locate={general[0]} drones={general[1]} orders={general[2]} sites={general[3]}")
    print("NOTE: still need drones.csv, scenarios, flight_times, ops_params for a full solve.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
