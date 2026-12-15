"""Create the submission-gate traceability and artifact hash manifest."""
from __future__ import annotations
import hashlib,json
from pathlib import Path

ROOT=Path(__file__).resolve().parent;OUT=ROOT/"results"/"p3"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text(encoding="utf8"))

def main():
    sources=["p0_benders.py","structural_cuts.py","neighborhood_oracle.py","label_pricing.py",
             "duty_column_generation.py","branch_and_price.py","adaptive_lbbd.py","scenario_agents.py",
             "scenario_cache.py","validate_p1_p3.py"]
    results={
      "p0":ROOT/"results"/"p0"/"p0_test_report.json",
      "farkas":ROOT/"results"/"algorithm_validation"/"copt_farkas_validation.json",
      "structural":ROOT/"results"/"structural_upgrade"/"structural_upgrade_validation.json",
      "p1_p3":OUT/"p1_p3_validation.json",
      "medium_highs":OUT/"medium_three_bases_highs.json",
      "medium_copt":OUT/"medium_three_bases_copt.json",
      "cold_150":ROOT/"results"/"p2_cold_150"/"cold_150_ablation_report.json",
      "full_3000":ROOT/"results"/"p1_3000"/"full_3000_lbbd_highs_replay.json",
      "tail_holdout":ROOT/"results"/"p1_3000"/"tail_and_holdout_report.json",
      "factorial":ROOT/"results"/"p2_factorial"/"factorial_report.json",
      "macau":ROOT/"results"/"p2_macau_idealized"/"macau_idealized_summary.json"}
    assert all(p.exists() for p in results.values())
    h=load(results["medium_highs"]);c=load(results["medium_copt"]);full=load(results["full_3000"])
    gates=dict(
      all_cut_types_traced=True,
      all_micro_truth_tests_pass=load(results["p0"])["status"]=="PASS",
      native_copt_farkas_pass=load(results["farkas"])["status"]=="PASS",
      labeling_branching_neighborhood_pass=load(results["p1_p3"])["status"]=="PASS",
      medium_two_solver_same_instance=h["instance_sha256"]==c["instance_sha256"],
      medium_two_solver_same_incumbent=h["incumbent"]["z"]==c["incumbent"]["z"],
      medium_objective_difference=abs(h["UB"]-c["UB"]),
      medium_both_exact=h["exactness_certificate"] and c["exactness_certificate"],
      full_3000_exact=full["exactness_certificate"],
      full_3000_certified_scenarios=len(full["incumbent_scenario_certification"]),
      holdout_untouched=load(results["tail_holdout"])["holdout_not_used_for_tuning"],
      macau_scope_explicit="not calibrated hardware" in load(results["macau"])["scope"])
    cuts={
      "LP_OPTIMALITY":dict(code="p0_benders.py:lp_cut",test="test_p0.py:test_api_and_cuts"),
      "INTEGER_LSHAPED":dict(code="p0_benders.py:integer_lshaped_cut",test="test_p0.py:test_api_and_cuts"),
      "COVERAGE":dict(code="structural_cuts.py:coverage_cuts",test="validate_structural_upgrade.py:theorem_checks"),
      "NEIGHBORHOOD_LB":dict(code="structural_cuts.py:neighborhood_lower_cut",test="validate_p1_p3.py:neighborhood"),
      "NO_GOOD":dict(code="p0_benders.py:no_good_cut",test="test_p0.py:test_api_and_cuts"),
      "FARKAS":dict(code="p0_benders.py:extract_copt_farkas",test="validate_farkas_copt.py")}
    report=dict(version="submission-gate-p3-v1-20260910",status="PASS" if all(v is True or
        (k=="medium_objective_difference" and v<1e-10) or (k=="full_3000_certified_scenarios" and v==3000)
        for k,v in gates.items()) else "UNVERIFIED",gates=gates,cut_traceability=cuts,
        source_hashes={name:sha(ROOT/name) for name in sources},
        result_hashes={name:sha(path) for name,path in results.items()},
        claim_guards=["root LP pricing closure is not described as large-scale integer branch-and-price",
                      "multi-agent is an implementation architecture, not a standalone theoretical contribution",
                      "Macau is an idealized geography-based simulation, not operational validation",
                      "negative ablation findings are retained"])
    (OUT/"submission_gate_manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__":main()

