"""Materialise the holdout wrappers from the frozen main study, without running a trial."""
from pathlib import Path
from hashlib import sha256
import sys

HERE = Path(__file__).resolve().parent
CHECK = sys.argv[1:] == ['--check']
if sys.argv[1:] and not CHECK:
    raise SystemExit('Use no arguments to generate, or --check to verify.')


def derive(name, changes):
    data = (HERE.parent / name).read_text(encoding='utf8')
    for old,new,count in changes:
        if data.count(old) != count:
            raise ValueError(f'Unexpected parent template for {name} near {old!r}')
        data = data.replace(old,new)
    path = HERE / name
    if CHECK:
        if not path.exists() or path.read_text(encoding='utf8') != data:
            raise ValueError(f'Unexpected derived file {name}')
    else:
        path.write_text(data,encoding='utf8')
    print(sha256(data.encode()).hexdigest(), name)


# Check all prior 100-site selections including the immediately preceding
# eight layouts. The historical docs/map/joint.json is a separate older study.
shared = [
    ("here.parents[1]/'docs/map'", "here.parents[2]/'docs/map'", 1),
    ("here.parent/d/'cases.json'", "here.parents[1]/d/'cases.json'", 1),
    ("('competition','deficit')", "('competition','deficit','joint')", 1),
    ('joint-v1:', 'joint-check:', 1),
]
derive('layouts.py',shared+[
    ('str(here.parent)', 'str(here.parents[1])', 1),
    ('joint-v1 seeds','joint-check seeds',1),
])
derive('rebuild_inputs.py',shared+[
    ("here.parent/'macau/network.json'", "here.parents[1]/'macau/network.json'", 1),
])
derive('start.cjs', [
    ("'/../../docs/map/'", "'/../../../docs/map/'", 1),
])
derive('trial.cjs', [
    ("[15,60,120].indexOf(budget),modes=['deficit','joint','staticJ']",
     "[15].indexOf(budget),modes=['joint','staticJ','reserve']",1),
])
derive('batch.sh', [
    ('JOINT_DIR:-../../../tmp/joint-v1', 'JOINT_CHECK_DIR:-../../../../tmp/joint-check', 1),
    ('../../docs/map/joint_solver.js', '../reserve.js', 2),
    ('../../docs/map/', '../../../docs/map/', 3),
    (' cases.json kernel.wasm ', ' cases.json ../kernel.wasm ', 2),
    ('modes=(deficit joint staticJ)', 'modes=(joint staticJ reserve)', 1),
    ('for sec in 15 60 120;', 'for sec in 15;', 1),
])
