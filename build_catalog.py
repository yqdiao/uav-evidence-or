"""Build the two public indexes offline from archived inputs."""
import csv,json,math
from pathlib import Path
from datetime import datetime,timedelta
root=Path(__file__).resolve().parent
out=root/'catalog'
out.mkdir(exist_ok=True)
def load(name):
    with (root/'typhoon_wind_pipeline/data'/name).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def save(name,rows):
    with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
items=[]
for f in sorted(root.glob('output/*/data/source_manifest.json')):
    for r in json.loads(f.read_text()):
        status=('admitted' if r['time_admitted'] else 'excluded_by_time') if 'time_admitted' in r else r['admission_status']
        items.append(dict(event_id=r['event_id'],id=r.get('source_id') or r['id'],title=r.get('title'),url=r['url'],published_or_lower=r.get('publication_time',r.get('published_lower')),published_upper=r.get('published_upper'),archive=r.get('archive_status',r.get('status')),screening=status,historical_version_verified=r['historical_version_verified'],text_sha256=r.get('text_sha256'),manifest=f.relative_to(root)))
save('official_reports.csv',items)
events=load('typhoon_events.csv')
key=lambda r:(r['storm_id'],r['timestamp'])
hold={key(r) for r in load('holdout_wind_observations.csv')}
rows=[]
for r in load('wind_observations.csv'):
    b=float(r['wind_speed_ms'])
    psi=math.radians(float(r['wind_dir_deg']))
    elapsed=lambda e:datetime.fromisoformat(r['timestamp'])-datetime.fromisoformat(e['landfall_time'] or e['closest_approach_time'])
    matches=[e for e in events if e['storm_id']==r['storm_id'] and timedelta(hours=6)<=elapsed(e)<=timedelta(hours=30)]
    if len(matches)!=1:raise ValueError(key(r))
    rows.append(dict(catalog_event_id=matches[0]['catalog_event_id'],**r,east_ms=-b*math.sin(psi),north_ms=-b*math.cos(psi),in_archive_holdout=key(r) in hold))
assert len(set(map(key,rows)))==len(rows)==1625
assert sum(r['in_archive_holdout'] for r in rows)==len(hold)
save('hourly_wind.csv',rows)
