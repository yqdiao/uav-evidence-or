"""Download missing archive records, alternating event windows, with connection reuse."""
from fetch import *
from collections import defaultdict
import itertools
items=defaultdict(set)
for f in cache.glob('p*.list'):
 for day,t,u,i in json.loads(f.read_text()):
  for e in events:
   if e['date_start']<=day<=e['date_end'] and re.search('風球|風暴|風災|強風|颱風|熱帶|氣旋|水浸|暴雨|民防|停駛|復航|防汛|避險|防風|風後|風前|風雨|積水|低窪|風力|風勢|懸掛|風信號',t):
    items[e['event_id']].add(u)
local=threading.local()
def download(u):
 if not re.fullmatch(r'https://www.gov.mo/zh-hant/news/\d+/',u):return
 f=cache/('art'+u.split('/')[-2])
 if f.exists():return
 if not hasattr(local,'client'):local.client=requests.Session()
 try:
  time.sleep(.6)
  r=local.client.get(u,timeout=15)
  if r.status_code==429:time.sleep(40);return
  if r.ok and not f.exists():
   f.write_bytes(r.content)
   f.with_suffix('.json').write_text(json.dumps(dict(url=u,final=r.url,utc=datetime.now(timezone.utc).isoformat(),sha256=hashlib.sha256(r.content).hexdigest())))
 except requests.RequestException:pass
urls=list(dict.fromkeys(x for group in itertools.zip_longest(*(sorted(v,reverse=True) for v in items.values())) for x in group if x))
with ThreadPoolExecutor(4) as t:list(t.map(download,urls))
