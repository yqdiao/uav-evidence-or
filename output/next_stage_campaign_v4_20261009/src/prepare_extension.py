"""Archive a bounded official corpus; freeze cutoffs before model calls."""
from pathlib import Path
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
import csv, hashlib, json, shutil, re
import requests
from bs4 import BeautifulSoup

BASE=Path(__file__).resolve().parents[1]
PROJECT=BASE.parents[1]
OLD=PROJECT/'output/development_integration_20261009'
PIPE=Path('typhoon_wind_pipeline/data')

def save(path,value):
    p=BASE/path;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

EVENTS=[
 {'event_id':'EXT_WIPHA_2019','storm_id':'2019210N16117','name':'韋帕','T0_proposed':'2019-08-01T02:54:00+08:00','anchor':'WIPHA_2019_SUMMARY'},
 {'event_id':'EXT_KOINU_2023','storm_id':'2023271N14144','name':'小犬','T0_proposed':'2023-10-09T13:35:00+08:00','anchor':'KOINU_2023_SUMMARY'},
 {'event_id':'EXT_RAGASA_2025','storm_id':'2025260N13138','name':'樺加沙','T0_proposed':'2025-09-25T00:45:00+08:00','anchor':'RAGASA_2025_SUMMARY'},
]
EXTRA=[
 {'id':'WIPHA_2019_FORECAST','event_id':'EXT_WIPHA_2019','url':'https://www.gov.mo/zh-hant/news/295494/?noredirect=zh_hant','expected':'韋帕'},
 {'id':'KOINU_2023_MET_SUMMARY','event_id':'EXT_KOINU_2023','url':'https://www.gov.mo/zh-hant/news/1016669/','expected':'小犬'},
 {'id':'RAGASA_2025_IAM_PREVENTION','event_id':'EXT_RAGASA_2025','url':'https://www.gov.mo/zh-hant/news/1175137/','expected':'樺加沙'},
 {'id':'RAGASA_2025_SPORT_POST_CUTOFF','event_id':'EXT_RAGASA_2025','url':'https://www.gov.mo/zh-hant/news/1177283/','expected':'樺加沙'},
]

def extract(s,raw):
    soup=BeautifulSoup(raw,'html.parser');section=soup.select_one('section.news-details')
    if not section:raise ValueError('Article scope missing')
    article=section.select_one('article');stamp=section.select_one('time[datetime]');heading=section.select_one('h1')
    if not article or not stamp:raise ValueError('Article or scoped publication time missing')
    text=article.get_text('\n',strip=True).replace('\n查看圖庫','').strip()
    if s['expected'] not in text:raise ValueError('Expected storm name missing')
    local=datetime.fromisoformat(stamp['datetime']).replace(tzinfo=timezone(timedelta(hours=8)))
    rawp=BASE/'data/raw'/(s['id']+'.html');rawp.write_bytes(raw)
    textp=BASE/'data/text'/(s['id']+'.txt');textp.write_text(text+'\n')
    return dict(s,status='ARCHIVED',title=heading.get_text(' ',strip=True) if heading else s['id'],text=text,
        publication_time=local.isoformat(),raw_file=str(rawp.relative_to(BASE)),raw_sha256=sha(rawp),
        text_file=str(textp.relative_to(BASE)),text_sha256=sha(textp),historical_version_verified=False)

def fetch(s):
    p=BASE/'data/raw'/(s['id']+'.html')
    try:
        if p.exists():raw=p.read_bytes();retrieval={'cache_reused':True}
        else:
            r=requests.get(s['url'],timeout=(10,25),headers={'User-Agent':'Mozilla/5.0 (compatible; AcademicResearchArchive/1.0)'})
            r.raise_for_status();raw=r.content
            retrieval={'retrieved_at_utc':datetime.now(timezone.utc).isoformat(),'http_status':r.status_code,'final_url':r.url}
        return extract(s,raw)|retrieval
    except Exception as exc:return dict(s,status='FAILED',error=type(exc).__name__+': '+str(exc)[:200])

def main():
    prior=json.loads((OLD/'data/future_source_manifest.json').read_text())
    records=[]
    for e in EVENTS:
        s=next(x for x in prior if x['id']==e['anchor'])
        records.append(extract(dict(id=s['id'],event_id=e['event_id'],url=s['url'],expected=e['name']),
            (OLD/s['raw_file']).read_bytes())|{'retrieved_at_utc':s['retrieved_at_utc'],'cache_reused':True})
    with ThreadPoolExecutor(max_workers=2) as pool:records.extend(pool.map(fetch,EXTRA))
    corpus=[]
    for r in records:
        e=next(e for e in EVENTS if e['event_id']==r['event_id']);t0=datetime.fromisoformat(e['T0_proposed'])
        r['T0']=e['T0_proposed']
        r['time_admitted']=r['status']=='ARCHIVED' and t0-timedelta(hours=96)<=datetime.fromisoformat(r['publication_time'])<=t0
        r['time_rejection_reason']=None if r['time_admitted'] else ('AFTER_T0_OR_OUTSIDE_WINDOW' if r['status']=='ARCHIVED' else 'RETRIEVAL_FAILED')
        if r['time_admitted']:
            corpus.append(dict(source_id=r['id'],event_id=r['event_id'],title=r['title'],text=r['text'],
                published_lower=r['publication_time'],published_upper=r['publication_time'],body_update_time=None,
                T0_proposed=e['T0_proposed'],historical_version_verified=False,url=r['url'],text_sha256=r['text_sha256']))
    save('data/source_manifest.json',[{k:v for k,v in r.items() if k!='text'} for r in records])
    save('data/development_events.json',{'events':EVENTS,'cutoff_rule':'Publication of located official civil-protection summary; preceding 96h search window; bounded located corpus, not exhaustive',
        'phase':'chronological_retrospective_development','not_formal_test_set':True})
    (BASE/'data/development_corpus.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in corpus))
    assumptions=json.loads((PROJECT/'output/idealized_study_plan_20261009/configs/idealized_assumptions.json').read_text())
    save('configs/idealized_assumptions.json',assumptions)
    print(json.dumps({'archived':sum(r['status']=='ARCHIVED' for r in records),'admitted':len(corpus),
        'sources':[{k:r.get(k) for k in ['id','status','publication_time','time_admitted','error']} for r in records]},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
