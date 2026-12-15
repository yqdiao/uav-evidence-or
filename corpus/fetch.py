"""Public Macau government news archive. Run from repository root."""
import requests,re,time,sys,json,csv,hashlib,threading
from pathlib import Path
from datetime import datetime,timedelta,timezone,date
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from urllib.parse import quote
cache=Path(sys.argv[1])
cache.mkdir(exist_ok=True,parents=True)
events=list(csv.DictReader(open('typhoon_wind_pipeline/data/macau_wind_signal_catalog.csv')))
def trad(s):return s.translate(str.maketrans('鸽玛苏芮无云贝韦杨剑鱼鹦鹉尔卢狮圆规兰马纳桦麦风凤蓝丝银万','鴿瑪蘇芮無雲貝韋楊劍魚鸚鵡爾盧獅圓規蘭馬納樺麥風鳳藍絲銀萬'))
def get(key,url):
 f=cache/key
 if not f.exists():
  for trial in range(2):
   try:
    time.sleep(.3+trial*2)
    r=requests.get(url,timeout=14)
    r.raise_for_status()
    f.write_bytes(r.content)
    (cache/(key+'.json')).write_text(json.dumps(dict(url=url,final=r.url,utc=datetime.now(timezone.utc).isoformat(),sha256=hashlib.sha256(r.content).hexdigest())))
    break
   except Exception as e: (cache/(key+'.fail')).write_text(str(e)[:240])
 if f.exists():return BeautifulSoup(f.read_bytes(),'lxml')
def page(i):
 s=get('page'+str(i),'https://www.gov.mo/zh-hant/news/page/%d/'%i)
 if not s:return []
 rows=[]
 for b in s.select('.news--item-body'):
  a=b.parent.select_one('a[href*="/news/"]')
  if not a:continue
  d=date(*map(int,re.findall(r'\d+',b.select_one('.news--item-date').text)[:3]))
  rows.append([str(d),b.parent.get_text(' ',strip=True)[:220],a['href'],i])
 (cache/('p%d.list'%i)).write_text(json.dumps(rows,ensure_ascii=False))
 return rows
def search(q):
 s=get('s'+q,'https://www.gov.mo/zh-hant/?s='+quote(q))
 if s:
  rows=[[a.parent.select_one('a').get_text(strip=True),a['href']] for a in s.select('a.permalink[href*="/news/"]')]
  (cache/('s'+q+'.list')).write_text(json.dumps(rows,ensure_ascii=False))
def pool(fn,items):
 with ThreadPoolExecutor(6) as t:list(t.map(fn,items))
if __name__=='__main__':
 pool(page,[3755,3600,3400,3200,3050]+list(range(450,3000,100)))
 pool(search,sorted({trad(e['name_zh']) for e in events if e['name_en']}))
def article(link):
 if re.fullmatch(r'https://www\.gov\.mo/zh-hant/news/[A-Za-z0-9%_-]+/',link):
  name=link.split('/')[-2]
  get('art'+(name if name[0].isdigit() else hashlib.sha256(link.encode()).hexdigest()[:16]),link)
def discover():
 periods=[(date.fromisoformat(e['date_start'])-timedelta(days=1),date.fromisoformat(e['date_end'])+timedelta(days=2)) for e in events if e['year']!='2017']
 for turn in range(12):
  pages={int(f.stem[1:]):json.loads(f.read_text()) for f in cache.glob('p*.list') if f.stem[1:].isdigit()}
  pts=sorted((i,date.fromisoformat(v[0][0]).toordinal()) for i,v in pages.items() if v)
  needed=set()
  for start,end in periods:
   for d in (start.toordinal()-1,end.toordinal()+1):
    for (i,a),(j,b) in zip(pts,pts[1:]):
     if a>=d>=b and j>1+i and b<a:
      needed.add(max(i+1,min(j-1,round(i+(a-d)*(j-i)/(a-b)))))
   for (i,a),(j,b) in zip(pts,pts[1:]):
    if start.toordinal()<=b<=a<=end.toordinal()+1 and j-i<25:needed.update(range(i+1,j))
  needed-=pages.keys()
  print('index',turn,len(needed),flush=True)
  if not needed:break
  pool(page,sorted(needed))
def collect():
 urls=set()
 for f in cache.glob('s*.list'):
  for title,url in json.loads(f.read_text()):
   if re.search('風|氣旋|水浸|暴雨|防災|民防|停駛|復航|開放|封閉|恢復',title):urls.add(url)
 for f in cache.glob('p*.list'):
  for day,title,url,i in json.loads(f.read_text()):
   if not any((date.fromisoformat(e['date_start'])-timedelta(days=1)).isoformat()<=day<=(date.fromisoformat(e['date_end'])+timedelta(days=2)).isoformat() for e in events):continue
   if re.search('風球|風暴|風災|強風|颱風|熱帶|氣旋|水浸|暴雨|民防|停駛|復航|防汛|避險|防風|風後|風前|風雨|積水|低窪|風力|風勢|懸掛|風信號',title):urls.add(url)
 print('articles',len(urls),flush=True)
 pool(article,sorted(urls))
if __name__=='__main__':
 discover()
 collect()
