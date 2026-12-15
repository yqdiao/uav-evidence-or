# Numerical campaign, 7–8 October 2026

This package records completed numerical experiments. It does **not** contain a completed report-extraction rules/single-agent/multi-agent comparison, human-adjudicated disaster labels, screened launch-site register, or a historical as-issued T0 replay. Those inputs were unavailable, as confirmed by the researcher.

## Results and scope

| Group | Completed evidence | Main boundary |
|---|---|---|
| S0 | 50 random instances; 200 independent deployment–scenario comparisons (154 feasible, 46 infeasible) | Small instances; newly implemented independent enumerator |
| S1 | All 8 scale cases retained: 4 TIME_LIMIT, 4 MODEL_LIMIT | No claim of large-route scalability; checked feasible incumbents retained |
| S2 | 48 matched cold-cache runs; all tolerance certified | Three repeats per setting; elapsed-time ranges, not confidence intervals |
| S3 | 3- and 30-scenario extensive form vs LBBD | 30-scenario extensive form times out; LBBD certifies the small benchmark |
| E2 | 762 constructed-instance solves; 647 reference-feasible, 115 SITE_INELIGIBLE | Synthetic fault injections, not observed LLM errors |
| E5 | 24 planning comparisons and 6 fixed-deployment route-family pairs | Planning variants select the same bases; no demonstrated CVaR benefit |
| E6 | 15 actual deterministic input-contract fixtures; cached NetCDF audit of all 1,625 observations | Tool checks, not an Agent detection experiment or as-issued availability proof |
| E7 | 16 residual-budget runs, 2 close gaps; all retain valid feasible certificates | Maximum actual overrun 0.235357 s; not hard real time |

Raw run outputs and statuses are retained under `results/`. Tables are CSV and JSON; figures are vector PDFs with PNG previews. `configs/` contains the frozen protocols and amendments. `data/E2/` contains every constructed instance. Archived evidence is kept separate from new results. The 162-instance registry is not represented as a completed campaign.

## Main findings

- In the 150-scenario full-policy probability-order comparison, median time is 15.659 s with one worker and 8.524 s with two (about 1.84x). Tail ordering has no stable advantage under matched settings.
- All 762 constructed instances close their own optimization gaps. Deliberately attractive false-site admissions nevertheless cause 115 invalid deployments in common-reference evaluation. This is not an estimate of real extraction failure frequency.
- Relative to clean-input deployments, 114 reference-feasible perturbed cases have a strictly positive loss change at 1e-7 tolerance; none has a strictly negative change. Report failures separately from conditional loss means.
- Full routes reduce loss relative to singleton-only routes by an average 8.83% in six fixed-deployment, training-wind comparisons. This does not mean every route merge improves makespan.
- All four planning alternatives select the same base in each of the six references. The experiment does not demonstrate risk-averse deployment superiority or a heterogeneous-fleet advantage.

## Execution and reproducibility

Python 3.13, NumPy, SciPy/HiGHS, pandas, matplotlib, xarray and netCDF4 were used. Each numerical solver uses one thread. Hardware: macOS ARM64, 10 logical CPUs, 16 GB RAM. No LLM API was called. No new paid service or CDS download was used.

Run from a writable copy. Commands below preserve existing per-run caches; to rerun, use a fresh copy with its corresponding result subdirectory moved aside. Keep this original archive unchanged.

```sh
python3 src/run_validation_campaign.py
python3 src/run_solver_campaign.py S1
python3 src/run_solver_campaign.py S2
python3 src/run_error_campaign.py
python3 src/run_additional_campaign.py
python3 src/run_sparse_guard_checks.py
```

The isolated S2 timing campaign and initial S0 checks used the source whose hashes are in `configs/protocol_manifest.json`. Matching source is retained in `source_snapshots/protocol_v1/`. To reproduce that precise implementation, overlay those files into `src/` in a separate copy. Final source adds sparse LP conversion, a 40,000-variable guard and worker-failure reporting; all S1 cases were rerun after the amendment. The S2 small-matrix path was unchanged. E7's later audit-interface correction changes no optimization result. Initial pilots and their failures remain in the package.

Frozen CSV inputs, 6/30/150 training scenarios and the 50 held-out observations allow numerical reruns without obtaining weather data again. `freeze_campaign.py` is a historical creation script and intentionally refuses to overwrite the frozen protocol. It and `audit_cached_era5.py` reference the researcher's original desktop pipeline; their local paths must be configured if reproducing those acquisition/audit stages on another computer. Cached NetCDF files themselves are not redistributed here; their hashes and extracted grid metadata are in the audit output. Neither final reanalysis nor best tracks establish contemporaneous availability at a historical T0.

`summarize_campaign.py` rebuilds result tables and figures and copies PDFs into the sibling manuscript directory `experiment_revision_20261007/source/figures/`. Create that directory before invoking it in an extracted standalone package. The plotting stage requires an installed Chinese font (the original run uses Arial Unicode MS).

## Verification and certificates

The objective is expected loss plus lambda times CVaR. Upper bounds use independently checked feasible schedules for every scenario of the same instance/deployment; lower bounds come from valid master bounds. Incomplete route pools supply no global LP or integer point cuts. Time limits, model guards and worker errors are distinct from proved infeasibility. Floating-point "tolerance certified" is distinct from exact arithmetic optimality.

All model data are geographical or synthetic research proxies. No selected coordinate is represented as an approved launch site or a real flight instruction.
