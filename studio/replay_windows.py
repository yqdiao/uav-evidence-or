"""Reproduce the fixed synthetic layout across historical training windows.

Only R is used. No network or key is required. Keep full timestamps and raw
data outside the comparison; the CSV contains deterministic scalar summaries.
"""
import argparse
import csv
import io
from pathlib import Path

from engine import events, run, evidence

REFERENCE = Path(__file__).with_name("windows_r.csv")


def summary(event_id):
    d = run(event=event_id, mode="R", n=6, seed=42, alpha=.9, lam=.5,
            battery=90, source="demo")
    if d["usage"]:
        raise RuntimeError("Unexpected API usage")
    _, full = evidence(events[event_id], "R", [], limit=None)
    stats = d["stats"]
    best = d["result"]["best"] if d["result"] else None
    return dict(
        event_id=event_id, storm_id=d["event"]["storm_id"],
        T0=d["event"]["T0"], cutoff_basis=d["event"]["cutoff_basis"],
        layout="demo", pre_candidates=d["event"]["pre_candidates"],
        matching_segments=d["count"], screened=len(d["records"]),
        observed_place_strings=len(d["places"]),
        registry_candidates=sum(r["verdict"] == "候选待核" for r in d["records"]),
        all_segments_with_place=sum(r["state"] == "实况" and bool(r["place"]) for r in full),
        all_registry_candidates=sum(r["verdict"] == "候选待核" for r in full),
        training_hours=stats["total"], in_domain_hours=stats["inside"],
        representatives=len(d["winds"]),
        status="no_training_wind" if not d["winds"] else "solved" if best else "infeasible",
        bases="|".join(f"B{j+1}" for j in best["z"]) if best else "",
        **{k: format(best[k], ".8f") if best else "" for k in ("mean", "cvar", "value")}
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, help="Write a new CSV instead of verifying the reference")
    args = p.parse_args()
    rows = [summary(key) for key in sorted(events)]
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="") as f:
            f.write(stream.getvalue())
    elif REFERENCE.read_text(encoding="utf-8") != stream.getvalue():
        raise SystemExit("Reference mismatch. Use --output new.csv to inspect differences.")
    else:
        print("Matched", REFERENCE.name)
    print("Windows", len(rows), "solved", sum(r["status"] == "solved" for r in rows),
          "with matches", sum(r["matching_segments"] > 0 for r in rows),
          "with extracted place", sum(r["observed_place_strings"] > 0 for r in rows),
          "registry candidates", sum(r["registry_candidates"] for r in rows))
    print("Full rule scan", sum(r["matching_segments"] for r in rows), "segments",
          sum(r["all_segments_with_place"] > 0 for r in rows), "windows with extracted place",
          sum(r["all_registry_candidates"] for r in rows), "registry candidates")


if __name__ == "__main__":
    main()
