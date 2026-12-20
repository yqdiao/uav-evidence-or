"""Package an explicit, public-data-only list of dependencies and outputs."""
from pathlib import Path
import hashlib,zipfile,sys
here=Path(__file__).resolve().parent
root=here.parents[1]
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
deps='''studio/competition_example.py studio/COMPETITION_EXAMPLE.md studio/competition_policy.py studio/COMPETITION_POLICY.md studio/competition_policy.csv
studio/hold_memory_report.py studio/memory_report.py studio/HOLD_MEMORY_RESULTS.md studio/hold_memory.jsonl studio/hold_memory.sha256
studio/hold_memory_layouts.py studio/hold_memory_trial.cjs studio/hold_memory_variants.py studio/hold_memory.sh
studio/macau/network.json studio/city_cases.py studio/build_web.sh
studio/web_kernel.cpp studio/exchange.cpp studio/improve.cpp studio/fleet_search.cpp studio/stabilized.cpp studio/elementary.cpp studio/duty_bound.cpp
studio/web_tree.h studio/web_subset.h studio/ng_walk.cpp docs/map/highs.js docs/map/highs.wasm docs/map/solver.js docs/map/solver_audit.js docs/map/kernel.wasm
docs/map/cases.json docs/map/held.json docs/map/joint.json docs/map/portfolio.json docs/map/elite.json docs/map/audit.json'''.split()
project='''archive.py audit.py build.sh cases.json check.cjs deadline.py effects.py enhanced.wasm generate.py initial.sh joined.cpp layouts.py policy.py rebuild_inputs.py repeat.sh replay.sh report.py reprice.py run.sh strength.h template.html transfer.py transfer.sh trial.cjs verify_price.cjs visual.py wide.py
DEADLINE.md EFFECTS.md METHODS.md POLICY.md README.md RESULTS.md TRANSFER.md endpoints.csv explorer.html records.jsonl.gz transfer.jsonl.gz verification.txt'''.split()
def make(paths,dst):
    paths=sorted(set(paths))
    checks=''.join(f"{sha(f)}  {f.relative_to(root)}\n" for f in paths)
    with zipfile.ZipFile(dst,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        z.writestr('START.md','# 竞争部署与调度实验复核\n\n打开 [研究摘要](studio/competition/README.md) 或用浏览器打开 [交互报告](studio/competition/explorer.html)。复核入口与依赖见摘要。\n')
        z.writestr('SHA256SUMS',checks)
        for f in paths:z.write(f,f.relative_to(root))
    with zipfile.ZipFile(dst) as z:
        assert z.testzip() is None
        for line in checks.splitlines():
            wanted,key=line.split('  ')
            assert hashlib.sha256(z.read(key)).hexdigest()==wanted
    print('Verified',len(paths),'files.',dst,sha(dst))
if __name__=='__main__':
    dst=Path(sys.argv[1]).resolve()
    assert dst.suffix=='.zip'
    paths=[root/f for f in deps]+[here/f for f in project]+[f for f in (root/'docs/map/licenses').iterdir() if f.is_file() and not f.name.startswith('.')]
    make(paths,dst)
