"""Replay fixed 15 s validation runs with the parent study's unchanged checks.

  python3 -B audit.py --inputs-only
  python3 -B audit.py ../../../../tmp/joint-check/log --screen --evidence ../../../../tmp/joint-check/evidence
  python3 -B audit.py records.jsonl.gz

Default design: 72 runs (three policies, three repetitions, eight layouts).
Counts and trajectories do not by themselves prove pricing bounds. Use the
parent study's separate event replay to reconstruct terminal lower bounds.
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = spec_from_file_location('joint_main_audit',HERE.parent/'audit.py')
base = module_from_spec(spec)
spec.loader.exec_module(base)
base.HERE = HERE
base.__doc__ = __doc__
MODES = base.MODES = ('joint','staticJ','reserve')
LIMITS = base.LIMITS = (15,)
SEEDS = base.SEEDS = (754203593,2145324227,718445420,1600516118)
base.CASES_SHA = '604370613df9c3d3cb0edbe2003cc809cd20f64ca72cc70a247264c23a58af50'
base.START_SHA = '91f5c2c04b792b1796991b42c9699bb2efaba09e671a69256f74cf335f4d3652'
REPS = base.REPS
inputs,read_logs,audit_run = base.inputs,base.read_logs,base.audit_run

if __name__ == '__main__':
    base.main()
