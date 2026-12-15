"""Produce per-event navigation, coverage and provenance for the public snapshot."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,json,sys
base=Path('corpus/v1')
cache=Path(sys.argv[1])
def rows(p):return list(csv.DictReader(open(base/p,encoding='utf-8-sig')))
def save(name,fields,rows):
 with (base/name).open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(fields);w.writerows(rows)
events=rows('events.csv')
docs=rows('documents.csv')
pages=[]
for f in sorted(cache.glob('*.list')):
 m=cache/(('page'+f.stem[1:]) if f.name.startswith('p') else f.stem)
 info=json.loads(m.with_suffix('.json').read_text())
 entries=json.loads(f.read_text())
 dates=[r[0] for r in entries if len(r)==4]
 pages.append([info['url'],info['utc'],info['sha256'],len(entries),min(dates,default=''),max(dates,default='')])
save('discovery.csv',['url','retrieved_utc','sha256','items','oldest','newest'],pages)
seen=[d for d in docs if d['doc_id']==d['canonical_id']]
save('duplicates.csv',['version','canonical','basis'],[[d['doc_id'],d['canonical_id'],'same_normalized_text' if d['normalized_hash']==next(r for r in docs if r['doc_id']==d['canonical_id'])['normalized_hash'] else 'same_gcs_id'] for d in docs if d['doc_id']!=d['canonical_id']])
wind=defaultdict(list)
for i,r in enumerate(csv.DictReader(open('catalog/hourly_wind.csv',encoding='utf-8-sig')),2):wind[r['catalog_event_id']].append(i)
save('wind_join.csv',['event_id','storm_id','wind_csv_lines','document_ids'],[[e['event_id'],e['storm_id'],'|'.join(map(str,wind[e['event_id']])),'|'.join(d['doc_id'] for d in seen if d['event_id']==e['event_id'])] for e in events])
folder=base/'by-event'
folder.mkdir(exist_ok=True)
table=['# 澳门历史台风通报索引','',f'65 个窗口，{len(docs)} 份网页快照，{len(seen)} 条去重记录。点击事件查看原文、机构与时间。日期匹配和主题标签均为程序筛选。','',
'|窗口|名称|去重|名称命中或原目录|时点前 96 小时|时点后|','|---|---|---:|---:|---:|---:|']
screens={'pre_T0_candidate':'前96小时','older_than_96h':'早于窗口','post_T0':'事后','recovered_only':'事后补抓','day_precision_review':'日级待核'}
for e in events:
 k=e['event_id']
 group=sorted([d for d in seen if d['event_id']==k],key=lambda r:r['published'])
 table.append(f"|[{k}](by-event/{k}.md)|{e['traditional']} {e['english']}|{len(group)}|{e['name_or_prior']}|{e['pre_candidates']}|{e['post']}|")
 title=f"# {k} {e['traditional']} {e['english']}"
 lines=[title,'',f"{e['start']} 至 {e['end']} · IBTrACS {e['storm_id']} · 分界 {e['T0']} ({e['cutoff_basis']})",'','[风记录索引](../wind_join.csv) · [返回目录](../README.md)','']
 if group:
  lines+=['|发布时间|发布机构|标题与官方原址|存档|匹配|时间|','|---|---|---|---|---|---|']
  for d in group:
   title=d['title'].replace('|','／').replace('\n',' ')
   lines.append(f"|{d['published'][:16]}|{d['publisher'].replace('|','／')}|[{title}]({d['url']})|[HTML](../../../{d['html']}) · [正文](../../../{d['text']})|{d['match']}|{screens[d['screen']]}|")
 else:lines.append('本次检索范围内未匹配到通报。不能由此推断没有发布通报或没有发生灾情。')
 (folder/(k+'.md')).write_text('\n'.join(lines)+'\n')
(base/'README.md').write_text('\n'.join(table)+'\n')
print(len(docs),len(seen),Counter(e['status'] for e in events),Counter(d['screen'] for d in seen),Counter(d['match'] for d in seen))
print(Counter(d['publisher'] for d in seen).most_common(8))
print([e['event_id'] for e in events if not int(e['unique_docs'])])

stats=Counter(r['status'] for r in rows('retrieval.csv'))
print(stats)
save('summary.csv',['year','windows','with_docs','canonical','pre_candidates','post','name_or_prior'],[[year,len(group),sum(int(r['unique_docs'])>0 for r in group),*[sum(int(r[a]) for r in group) for a in ('unique_docs','pre_candidates','post','name_or_prior')]] for year in range(2017,2026) for group in [[r for r in events if r['event_id'].startswith(str(year))]]])
save('topics.csv',['topic','canonical_records'],[[k,v] for k,v in sorted(Counter(t for d in seen for t in d['topics'].split('|')).items())])
