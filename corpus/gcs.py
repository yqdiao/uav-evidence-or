from fetch import *
import subprocess
qs=json.loads(Path('corpus/queries.json').read_text())
def one(url):
 if not re.fullmatch('https://www.gcs.gov.mo/news/detail/zh-han[st]/N[A-Za-z0-9]+',url):return
 f=cache/('gcs-'+url.split('/')[-2]+'-'+url.split('/')[-1])
 if f.exists():return
 time.sleep(.8)
 result=subprocess.run(['curl','-fsSL','--max-time','20',url],capture_output=True)
 if result.returncode:
  f.with_suffix('.fail').write_text(result.stderr.decode()[:120]);return
 f.write_bytes(result.stdout)
 f.with_suffix('.json').write_text(json.dumps(dict(url=url,utc=datetime.now(timezone.utc).isoformat(),sha256=hashlib.sha256(result.stdout).hexdigest())))
with ThreadPoolExecutor(3) as t:list(t.map(one,sorted(set(sum(qs.values(),[])))))
