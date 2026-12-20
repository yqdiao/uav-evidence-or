"""Generate a separate worker from the frozen competition code; other map modes keep their original binaries."""
import sys
from pathlib import Path
here=Path(__file__).resolve().parent
sys.path.insert(0,str(here.parent/'competition'))
import runpy
s=runpy.run_path(str(here.parent/'competition/generate.py'))['s']
def edit(a,b):
    global s
    if s.count(a)!=1:raise RuntimeError(a)
    s=s.replace(a,b)
edit("['focus','lift'].includes(problem.mode)","['focus','deficit','fixed','weak','noD','keepPrice'].includes(problem.mode)")
edit("const control=problem.mode==='focus'","const control=true")
edit("w.supportWeb(n,m)","(problem.mode==='weak'||problem.mode==='focus'?w.supportWeb:w.deficitWeb)(n,m)")
edit('Math.min(250,budget*30)','Math.min(950,budget*55)')
edit("fetch('kernel.wasm?v=memory1')","fetch('deficit.wasm?v=deficit1')")
edit("new Worker('solver.js?v=memory1')","new Worker('deficit_solver.js?v=deficit1')")
edit(' checkpoint=null\n let lastRise',''' if(problem.common){
  const c=problem.common
  const a=rows.find(r=>r.z.join()===c.z.join())
  check(a&&c.plans.length===p.length)
  a.plans=c.plans
  a.loss=mats.map((t,o)=>verify(t,a.z,a.plans[o],n))
  check(a.loss.every(Number.isFinite))
  best=a;ub=risk(a.loss,p,lam);complete=1
  check(Math.abs(ub-c.ub)<1e-8)
 }
 checkpoint=null
 let lastRise''')
edit(' lower()\n let firstFeasible',' lower()\n'+(here/'scheduling.js').read_text()+'\n refresh(true)\n let firstFeasible')
edit(' let timer\n finish=',' if(best)elite.accept(best,ub)\n let timer\n finish=')
# Recalculate shadow tables only offline. Publish a usable plan before any audit work.
i=s.index("  if(type==='done'){\n   for(const [key,k]")
j=s.index('  postMessage({type,firstFeasible',i)
s=s[:i]+'''  if(type==='done'){
   bp.near=rows.filter(a=>a.bound<=1.01*lb).length
   bp.rows=rows.length
  }
'''+s[j:]
# Eliminate counterfactual state and its overhead for all timed arms.
s='\n'.join(x for x in s.split('\n') if not any(t in x for t in ('row.noLift','a.noLift','row.core','a.noPrice')))
edit('  const ms=Math.max(1,performance.now()-t.start)\n  const role=', '  delivery(t,oldLB,oldUB)\n  const ms=Math.max(1,performance.now()-t.start)\n  const role=')
edit("   w.postMessage({kind,o,z:row.z,depth,serial,dual,plan,state:task.state,front:kind==='tree'?rank():null,", """   if(kind==='tree')task.front=receivers(o)
   if(kind==='price')pendingPrice[o]++
   w.postMessage({kind,o,z:row.z,depth,serial,dual,plan,state:task.state,front:task.front,""")
edit("     a.low[o]=v;a.bound=risk(a.low,p,lam)","""     const prev=a.bound
     a.low[o]=v;a.bound=risk(a.low,p,lam)
     t.supportGain=(t.supportGain||0)+Math.max(0,Math.min(bp.horizon,a.bound)-prev)
     bp.received++""")
edit('const priority=weight*residual/((1+visits)**1.5','const priority=influence(a,o,weight,residual)*weight*residual/((1+visits)**1.5')
edit('   const target=Math.max(.23,Math.min(.78,(dense?.38:.46)+.42*(share-.5)))','   const target=roleFraction(share)')
edit('  if(control&&role){','  if(control&&role&&refund()){role=0;bp.reclaimedUpper++}\n  if(control&&role){')
edit("   const trial=donor&&crossDuty","   const trial=donor&&crossDuty")
edit('  const share=(flow[1]+1e-7)/(flow[0]+flow[1]+2e-7)','''  const share=(flow[1]+1e-7)/(flow[0]+flow[1]+2e-7)
  if(recyclePrices&&dense&&curve.flat>=12&&dispatch-lastWide>=35&&wide&&deadline-performance.now()>1000){
   lastWide=dispatch
   const task=expand()
   if(task){bp.reclaimed++;return task}
  }''')
# Reproduce original low-overhead objective and bounds while accounting for all completed tasks.
edit(' for(const a of rows){\n }\n Object.assign(bp',' Object.assign(bp')

if __name__=='__main__':
    dest=here.parents[1]/'docs/map/deficit_solver.js'
    dest.write_text(s)
