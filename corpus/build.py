"""Build the public corpus from a local retrieval cache. No model calls."""
from fetch import *
from opencc import OpenCC
from collections import Counter,defaultdict
from urllib.parse import urlsplit
from shutil import copyfile
cc=OpenCC('t2s')
tw=OpenCC('s2t')
def norm(s):return re.sub(r'[\W_]+','',cc.convert(s).lower())
def read(f):return list(csv.DictReader(open(f,encoding='utf-8-sig')))
def out(name,rows):
 if not rows:return
 with (dest/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
  writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
def load(f):return json.loads(f.read_text())
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
dest=Path('corpus/v1')
for sub in ['html','text']:(dest/sub).mkdir(exist_ok=True,parents=True)
tz=timezone(timedelta(hours=8))
signals=read('typhoon_wind_pipeline/data/typhoon_events.csv')
winds=defaultdict(list)
for r in read('catalog/hourly_wind.csv'):winds[r['catalog_event_id']].append(r['timestamp'])
anchors={}
for f in Path('output').glob('*/data/development_events.json'):
 for r in load(f)['events']:anchors[r['storm_id']]=r['T0_proposed']
windows={}
for e in events:
 k=e['event_id'];sid=next(r['storm_id'] for r in signals if r['catalog_event_id']==k)
 first=date.fromisoformat(e['date_start']);last=date.fromisoformat(e['date_end'])
 cutoff=anchors.get(sid,last.isoformat()+'T12:00:00+08:00')
 windows[k]=dict(event_id=k,simplified=e['name_zh'],traditional=tw.convert(e['name_zh']),english=e['name_en'] or 'UNNAMED',start=first,end=last,storm_id=sid,T0=cutoff,cutoff_basis='development' if sid in anchors else 'exploratory_end_day_noon',wind_start_utc=min(winds[k]),wind_end_utc=max(winds[k]),wind_rows=len(winds[k]))
def assign(t,title,body):
 headline=norm(title);full=norm(title+body)
 found=[]
 named={e['simplified'] for e in windows.values() if e['simplified']!='无定名' and e['simplified'] in full and abs((t.date()-e['end']).days)<=60}
 for k,e in windows.items():
  if not e['start']-timedelta(days=1)<=t.date()<=e['end']+timedelta(days=2):continue
  n=e['simplified']
  score=0 if n=='无定名' else 3 if n in headline else 2 if n in full else 0
  if not score and named:continue
  if not score and re.search('路面维修|维修路面|渠道优化工程|道路工程|管道铺设',headline):continue
  if not score and k.startswith('2017') and k!='2017-03' and re.search(r'8[.．月]23日?[”」]?风灾',cc.convert(title+body)):continue
  if not score and not re.search('台风|风暴|热带|气旋|风球|停航|暴雨|水浸|防风|风灾|避险|民防|低洼|停课|关闭|暂停|停驶|恢复|重开|停运|风后|天气|预警|停电|供水|交通管制|封闭|积水|防浸|停工|安全措施|防范措施',headline):continue
  if not score and not re.search('台风|风暴潮|热带气旋|热带低气压|风球|风灾|风后|风前|防风|热带风暴|水浸|低洼|暴雨|民防行动中心|避险中心',full):continue
  found.append((score,int(e['start']<=t.date()<=e['end']),k))
 if not found:return '', 'outside_or_unrelated'
 found.sort(reverse=True)
 if len(found)>1 and found[0][:2]==found[1][:2]:return '', 'ambiguous'
 score,inside,k=found[0]
 return k,['date_topic_only','','body_name','title_name'][score]
rules={'warning':'预测|预计|预料|警告|预警|可能|将于|呼吁|提醒|有机会','situation':'录得|工作总结|工作总结|实况|截至|事故|接获|已出现|水浸|积水|受灾','traffic':'交通管制|停驶|暂停行驶|停航|封路|道路封闭|封闭.*大桥|巴士|交通安排|交通措施|复航|禁行','closure':'暂停开放|暂停对外|关闭|封闭|暂时关闭|停课|暂停服务|闭馆|停用|暂停使用|暂停运作','recovery':'恢复|重开|重新开放|重新对外|解封|重建|清理|清障|抢修|善后|清障|清运|风后|重启|复课'}
def classify(s):
 s=cc.convert(s)
 return '|'.join(k for k,p in rules.items() if re.search(p,s)) or 'other'
from build_helpers import extract as parse
records=[];log=[];seen=set()
def record(key,url,title,pub,dept,body,raw,txt,utc,old):
 t=datetime.fromisoformat(pub)
 if not t.tzinfo:t=t.replace(tzinfo=tz)
 t=t.astimezone(tz)
 k,why=assign(t,title,body)
 if old:
  k=next(x for x in windows if windows[x]['english'] in key and windows[x]['start'].year==t.year)
  why='prior_catalog'
 if not k:return why
 if not body.strip():return 'empty'
 if not old and not dept.strip():return 'no_publisher'
 if not old:
  txt.write_text(body+'\n')
  target=dest/'html'/(key+'.html')
  if not target.exists() or sha(target)!=sha(raw):copyfile(raw,target)
  raw=target
 e=windows[k];delta=(datetime.fromisoformat(e['T0'])-t).total_seconds()
 screen='post_T0' if delta<0 else 'older_than_96h' if delta>96*3600 else 'pre_T0_candidate'
 if key=='SAOLA_SPORTS':screen='day_precision_review'
 if key=='SAOLA_FORECAST':screen='recovered_only'
 records.append(dict(doc_id=key,event_id=k,storm_id=e['storm_id'],match=why,published=t.isoformat() if key!='SAOLA_SPORTS' else str(t.date()),T0=e['T0'],screen=screen,topics=classify(title+body),title=title,publisher=dept,url=url,retrieved_utc=utc,html=str(raw),text=str(txt),html_sha256=sha(raw),text_sha256=sha(txt),normalized_hash=hashlib.sha256(norm(body).encode()).hexdigest(),canonical_id=key))
 return 'matched'
oldinfo={r['id']:r for r in read('catalog/official_reports.csv')}
for r in read('catalog/report_files.csv'):
 key=r['id'];d=oldinfo[key];raw=Path(r['html']);txt=Path(r['article'])
 try:dept=parse(raw)[2]
 except Exception:dept=BeautifulSoup(raw.read_bytes(),'lxml').title.text.split(' – ')[-1].strip()
 if key=='SAOLA_FORECAST':dept='地球物理气象局'
 if key=='SAOLA_SPORTS':dept='體育局'
 record(key,r['url'],d['title'],d['published_or_lower'],dept,txt.read_text(),raw,txt,r['retrieved_utc'],True)
 seen.add(r['url'].split('?')[0])
for meta in sorted([*cache.glob('art*.json'),*cache.glob('gcs*.json')]):
 f=meta.with_suffix('');key=f.name;entry=load(meta);url=entry['url']
 try:
  if sha(f)!=entry['sha256']:raise ValueError('cache checksum')
  parsed=cache/(entry['sha256']+'.parsed')
  if not parsed.exists():parsed.write_text(json.dumps(parse(f),ensure_ascii=False))
  title,pub,dept,body=load(parsed)
  status='prior_url' if url in seen else record(key,url,title,pub,dept,body,f,dest/'text'/(key+'.txt'),entry['utc'],False)
 except Exception as exc:status='parse_'+type(exc).__name__
 if status in ('empty','ambiguous','no_publisher'):
  extra=dest/'review'
  extra.mkdir(exist_ok=True)
  copyfile(f,extra/(key+'.html'))
  if body:(extra/(key+'.txt')).write_text(body+'\n')
 log.append(dict(url=url,status=status,retrieved_utc=entry['utc'],sha256=entry['sha256'],review_file='corpus/v1/review/'+key+'.html' if status in ('empty','ambiguous','no_publisher') else ''))
for f in sorted(cache.glob('*.fail')):
 if not f.with_suffix('').exists():log.append(dict(url=('https://www.gov.mo/zh-hant/news/'+f.stem[3:]+'/') if f.stem.startswith('art') else f.stem,status='request_failed',retrieved_utc='',sha256=''))
groups={}
for r in sorted(records,key=lambda r:(r['screen']=='recovered_only',r['published'],r['doc_id'])):
 keys=[(r['event_id'],r['normalized_hash'],norm(r['title']) if len(norm(Path(r['text']).read_text()))<80 else '')]
 if 'gcs.gov.mo' in r['url']:keys.append((r['event_id'],'gcs',r['url'].split('/')[-1]))
 r['canonical_id']=next((groups[k] for k in keys if k in groups),r['doc_id'])
 for k in keys:groups[k]=r['canonical_id']
out('documents',records);out('retrieval',log)
for k,e in windows.items():
 docs=[r for r in records if r['event_id']==k and r['canonical_id']==r['doc_id']]
 e.update(unique_docs=len(docs),name_or_prior=sum(r['match']!='date_topic_only' for r in docs),pre_candidates=sum(r['screen']=='pre_T0_candidate' for r in docs),post=sum(r['screen']=='post_T0' for r in docs),status='no_match' if not docs else 'date_only_review' if not any(r['match']!='date_topic_only' for r in docs) else 'candidate')
out('events',list(windows.values()))
out('unmatched',[e for e in windows.values() if not e['unique_docs']])
print(len(records),Counter(r['status'] for r in log),Counter(e['status'] for e in windows.values()),Counter(r['match'] for r in records))
