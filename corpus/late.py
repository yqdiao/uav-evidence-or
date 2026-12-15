from fetch import *
pool(page,range(409,440))
urls=set()
for i in range(409,440):
 f=cache/('p%d.list'%i)
 if f.exists():
  for d,t,u,_ in json.loads(f.read_text()):
   if '2025-11-09'<=d<='2025-11-13' and re.search('鳳凰|熱帶|颱風|風球|風暴|氣旋|水浸|防風|暴雨',t):urls.add(u)
print('late',len(urls),flush=True)
pool(article,urls)
