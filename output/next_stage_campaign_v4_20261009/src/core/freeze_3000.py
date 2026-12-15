"""Freeze 3,000 paired SAA draws, an equivalent collapsed law, and holdout winds."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parent;DATA=ROOT.parent/"data"/"derived"/"wind_v2_20260907"
OUT=ROOT/"results"/"p1_3000"


def read(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    draws=read(DATA/"conditional_draw_assignment_5000.csv")[:3000]
    obs=read(DATA/"observations_with_provenance.csv");by_id={r["record_id"]:r for r in obs}
    assert len(draws)==3000 and len({int(r["draw_id"]) for r in draws})==3000
    full=[]
    for q in draws:
        r=by_id[q["record_id"]];speed=float(r["wind_speed_ms"])
        assert r["split"]=="train" and int(r["in_operating_domain"])==1 and speed<=10+1e-12
        full.append(dict(scenario_id=f"D{int(q['draw_id']):04d}",source_record_id=r["record_id"],
            storm_id=r["storm_id"],timestamp_utc=r["timestamp_utc"],east_ms=float(r["east_ms"]),
            north_ms=float(r["north_ms"]),wind_speed_ms=speed,prob=1/3000))
    counts=Counter(q["record_id"] for q in draws);collapsed=[]
    for rid,count in sorted(counts.items()):
        r=by_id[rid];collapsed.append(dict(scenario_id=f"C{len(collapsed):04d}",source_record_id=rid,
            storm_id=r["storm_id"],timestamp_utc=r["timestamp_utc"],east_ms=float(r["east_ms"]),
            north_ms=float(r["north_ms"]),wind_speed_ms=float(r["wind_speed_ms"]),
            multiplicity=count,prob=count/3000))
    hold=[]
    for r in obs:
        if r["split"]=="holdout" and int(r["in_operating_domain"])==1:
            hold.append(dict(scenario_id=f"H{len(hold):03d}",source_record_id=r["record_id"],
                storm_id=r["storm_id"],timestamp_utc=r["timestamp_utc"],east_ms=float(r["east_ms"]),
                north_ms=float(r["north_ms"]),wind_speed_ms=float(r["wind_speed_ms"]),prob=1/50))
    assert len(hold)==50 and math.isclose(math.fsum(q["prob"] for q in full),1)
    base=json.loads((ROOT/"formal_config.json").read_text(encoding="utf8"))
    OUT.mkdir(parents=True,exist_ok=True)
    files={}
    for name,winds,note in (("saa_3000",full,"3,000 paired bootstrap sampling units; duplicates retained"),
                            ("saa_3000_collapsed",collapsed,"exact probability-equivalent collapse by source record"),
                            ("holdout_50",hold,"untouched holdout observations; not used for tuning")):
        c=dict(base);c["version"]=f"{name}-v1-20260910";c["winds"]=[{k:v for k,v in q.items() if k in
            ("scenario_id","source_record_id","storm_id","timestamp_utc","east_ms","north_ms","multiplicity","prob")} for q in winds]
        c["scenario_note"]=note;p=OUT/f"{name}_instance.json"
        p.write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding="utf8");files[name]=dict(path=str(p.resolve()),sha256=sha(p),count=len(winds))
    manifest=dict(version="paired-SAA-3000-v1-20260910",seed_source="first 3000 draws of frozen PCG64 seed-42 5000 draw stream",
        sampling_units=3000,unique_source_records=len(collapsed),duplicates=3000-len(collapsed),
        probability_sum_full=math.fsum(q["prob"] for q in full),
        probability_sum_collapsed=math.fsum(q["prob"] for q in collapsed),holdout_count=len(hold),
        operating_domain="0 <= ERA5 10m mean wind speed <= 10 m/s; synthetic envelope, not flight permission",
        maximum_training_wind_ms=max(q["wind_speed_ms"] for q in full),
        maximum_holdout_wind_ms=max(q["wind_speed_ms"] for q in hold),files=files,
        provenance={"draws_sha256":sha(DATA/"conditional_draw_assignment_5000.csv"),
                    "observations_sha256":sha(DATA/"observations_with_provenance.csv")},
        exact_equivalence="full and collapsed objectives are identical whenever recourse depends only on stationary (east_ms,north_ms)")
    mp=OUT/"manifest_3000.json";mp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(manifest,ensure_ascii=False,indent=2))


if __name__=="__main__":main()

