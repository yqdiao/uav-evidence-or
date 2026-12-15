"""Offline audit of the public corpus. Run from repository root."""
import hashlib,csv,collections
from pathlib import Path
from datetime import datetime,timedelta
base=Path('corpus/v1')
def rows(f):return list(csv.DictReader(open(f,encoding='utf-8-sig')))
def check(ok,msg):
 if not ok:raise ValueError(msg)
events={e['event_id']:e for e in rows(base/'events.csv')}
docs=rows(base/'documents.csv')
byid={d['doc_id']:d for d in docs}
wind=collections.Counter((r['catalog_event_id'],r['storm_id']) for r in rows('catalog/hourly_wind.csv'))
check(len(events)==65 and len(docs)==len(byid),'catalog size')
for d in docs:
 e=events[d['event_id']]
 check(e['storm_id']==d['storm_id'] and d['T0']==e['T0'],d['doc_id'])
 c=byid[d['canonical_id']]
 check(c['canonical_id']==c['doc_id'] and c['event_id']==d['event_id'],d['doc_id'])
 for kind in ['html','text']:
  f=Path(d[kind]);check(hashlib.sha256(f.read_bytes()).hexdigest()==d[kind+'_sha256'],f)
 if d['screen'] not in ('day_precision_review','recovered_only'):
  dt=datetime.fromisoformat(d['T0'])-datetime.fromisoformat(d['published'])
  check(d['screen']==('post_T0' if dt<timedelta(0) else 'older_than_96h' if dt>timedelta(hours=96) else 'pre_T0_candidate'),d['doc_id'])
for k,e in events.items():
 group=[d for d in docs if d['event_id']==k and d['canonical_id']==d['doc_id']]
 check(wind[k,e['storm_id']]==25 and int(e['unique_docs'])==len(group),k)
 check(int(e['pre_candidates'])==sum(d['screen']=='pre_T0_candidate' for d in group),k)
for kind in ['html','text']:
 check(set((base/kind).glob('*'))=={Path(d[kind]) for d in docs if d[kind].startswith('corpus/')},kind)
print('Verified',len(docs),'versions,',len(set(d['canonical_id'] for d in docs)),'canonical records.')
print(collections.Counter(e['status'] for e in events.values()))

for e in events.values():
 md=base/'by-event'/(e['event_id']+'.md')
 check(md.exists(),md)
for t in rows(base/'wind_join.csv'):
 check(len(t['wind_csv_lines'].split('|'))==25,t['event_id'])
for d in rows(base/'duplicates.csv'):
 a,b=byid[d['version']],byid[d['canonical']]
 check(a['normalized_hash']==b['normalized_hash'] or ('gcs.gov.mo' in a['url'] and a['url'].split('/')[-1]==b['url'].split('/')[-1]),d['version'])

import re
for md in (base/'by-event').glob('*.md'):
 for ref in re.findall(r'\]\((\.\./[^)]+)\)',md.read_text()):
  check((md.parent/ref).is_file(),ref)
rows_seen=rows(base/'retrieval.csv')
check(sum(r['status']=='matched' for r in rows_seen)==len(docs)-16,'retrieval count')
for r in rows_seen:
 if r['status']=='matched':
  check(any(d['url']==r['url'] and d['html_sha256']==r['sha256'] for d in docs),r['url'])

for r in rows_seen:
 if r.get('review_file'):
  check(hashlib.sha256(Path(r['review_file']).read_bytes()).hexdigest()==r['sha256'],r['url'])
