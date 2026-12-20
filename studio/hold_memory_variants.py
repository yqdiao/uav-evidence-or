"""Add two matched counterfactuals to a copy of the frozen worker."""
from pathlib import Path
import sys
src=Path(__file__).resolve().parents[1]/'docs'/'map'/'solver.js'
dst=Path(sys.argv[1]).resolve()
assert src.resolve()!=dst
s=src.read_text()
def edit(a,b,n):
    global s
    assert s.count(a)==n,(a,s.count(a))
    s=s.replace(a,b)
# The frozen risk() function, objective, pruning, elite membership and all
# certification paths stay unchanged. Blind uses probability alone, no
# tail-only donor preference or depth bonus. Other routing rules stay on.
edit("const rank=()=>","""const schedulerRisk=(x,p,lam,weights)=>{
  const r=risk(x,p,lam,weights)
  if(problem.mode==='blind')r.q.fill(0)
  return r
 }
 const rank=()=>""",1)
edit("risk(leader.low,p,lam,true)","schedulerRisk(leader.low,p,lam,true)",3)
edit("risk(row===leader?row.low:row.loss,p,lam,true)","schedulerRisk(row===leader?row.low:row.loss,p,lam,true)",1)
edit("risk(role?row.low:row.loss,p,lam,true)","schedulerRisk(role?row.low:row.loss,p,lam,true)",1)
# Only replace the routine route/pricing role choice. All extra work,
# starvation protection and stagnation recycling are unmodified.
edit("role=+((dispatch*.61803398875)%1<target)","role=problem.mode==='quota'?dispatch%2:+((dispatch*.61803398875)%1<target)",1)
dst.write_text(s)
