"""Create a stand-alone, offline SVG dashboard from verified terminal records."""
from pathlib import Path
import json, gzip,sys
from collections import Counter
here=Path(__file__).resolve().parent
out=Path(sys.argv[1]) if len(sys.argv)>1 else here
data=[]
for line in gzip.open(out/'records.jsonl.gz','rt'):
    r=json.loads(line)
    if r['budget']!=r['limit']: continue
    v={k:r[k] for k in ('mode','limit','seed','index','design','rep','ub','lb','first','pdi','gap','callback','trace')}
    v.update({k:r['bp'][k] for k in ('cutValid','cutHits','cutDup','peerUseful','supportPeer','near','withoutPrice','withoutSupport','withoutLift') if k in r['bp']})
    data.append(v)
counts=Counter((r['limit'],r['mode']) for r in data)
data=[r for r in data if counts[r['limit'],r['mode']]==16]
if out==here: assert len(data)==272
html=(here/'template.html').read_text()
assert html.count('@@records@@')==1
(out/'explorer.html').write_text(html.replace('@@records@@',json.dumps(data,separators=(',',':'))))
