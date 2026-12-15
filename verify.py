"""Offline consistency checks. Run with Python 3.9+."""
from pathlib import Path
import csv, hashlib, math, re
root = Path(__file__).resolve().parent
dev = root/'output/next_stage_campaign_v4_20261009'
def rows(f):
    with f.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))
def check(ok, message):
    if not ok:
        raise ValueError(message)
for line in (root/'SHA256SUMS').read_text().splitlines():
    h, path = line.split('  ',1)
    check(hashlib.sha256((root/path).read_bytes()).hexdigest()==h,path)
sources = rows(dev/'results/source_links.csv')
check(len({r['id'] for r in sources})==len(sources),'duplicate source IDs')
print('Admitted reports',sum(r['admitted']=='True' for r in sources))
scenarios = sorted(dev.glob('data/runtime/*_scenarios.csv'))
check(len(scenarios)==3,'missing wind events')
for f in scenarios:
    s=rows(f)
    check(sum(int(r['assigned_count_5000']) for r in s)==5000,f)
    for r in s:
        w=float(r['probability_weight'])
        check(w>0 and math.isclose(w,int(r['assigned_count_5000'])/5000),r)
        check(math.isclose(math.hypot(float(r['east_ms']),float(r['north_ms'])),float(r['wind_speed_ms']),abs_tol=1e-5),r)
    print(f.name,len(s),'representatives')
tex='\n'.join(f.read_text() for f in (root/'manuscript').rglob('*.tex'))
check(not set(re.findall(r'\\(?:eq)?ref\{([^}]+)',tex)).difference(re.findall(r'\\label\{([^}]+)',tex)),'unresolved refs')
print('Archive, wind weights, wind vectors and cross-references checked.')
