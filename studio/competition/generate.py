"""Build an isolated worker for lift / focus. Refuse stale or ambiguous patch anchors."""
from pathlib import Path
import sys
src = Path(__file__).resolve().parents[2] / 'docs/map/solver_audit.js'
s = src.read_text()
def edit(a,b):
    global s
    if s.count(a) != 1:
        raise RuntimeError(a)
    s = s.replace(a,b)

edit('function cutAt(c,z){','''function cutAt(c,z){
 const a=c.coef
 // Only global price certificates under A,A,B,B interchangeability.
 return c.constant+Math.max(a[z[0]]+a[12+z[1]],a[z[1]]+a[12+z[0]])+
  Math.max(a[24+z[2]]+a[36+z[3]],a[24+z[3]]+a[36+z[2]])
}
function directAt(c,z){''')
edit('function apply(o,c,rows,p,lam){','function apply(o,c,rows,p,lam,origin,oldLB){')
edit('  let improved=0\n  for(const row of rows){','''  let improved=0,peer=false
  for(const row of rows){
   const d=directAt(c,row.z)
   row.noLift[o]=Math.max(row.noLift[o],d)
''')
edit('   if(delta>1e-9)improved++','''   if(delta>1e-9){
    improved++
    if(v>d+1e-9)bp.swapRows++
    if(row!==origin&&row.bound<=1.01*oldLB){bp.frontierRows++;peer=true}
    if(row===origin)bp.selfRows++
   }''')
edit('  bp.cutRows+=improved','''  if(peer)bp.peerUseful++
  bp.cutRows+=improved''')
edit('  const {rows,all}=screen(mats,n,pins,p,lam)'.lstrip(),'''const {rows,all}=screen(mats,n,pins,p,lam)
 check(!problem.resume&&!problem.keep&&n===100&&['focus','lift'].includes(problem.mode))
 for(const a of rows){
  a.noLift=a.low.slice();a.noPrice=a.low.slice();a.core=a.low.slice()
 }
 Object.assign(bp,{swapRows:0,peerUseful:0,frontierRows:0,selfRows:0,supportRows:0,supportCalls:0,
  supportNear:0,supportPeer:0,supportHits:0,supportLift:0,retries:0,cooldowns:0,offLeader:0,redirect:0})''')
edit('  postMessage({type,firstFeasible,area,','''  if(type==='done'){
   for(const [key,k] of [['withoutLift','noLift'],['withoutPrice','noPrice'],['withoutSupport','core']]){
    bp[key]=Math.min(...rows.map(a=>risk(a[k],p,lam)))
    check(bp[key]<=lb+1e-7)
   }
   bp.near=rows.filter(a=>a.bound<=1.01*lb).length
   bp.rows=rows.length
  }
  postMessage({type,firstFeasible,area,''')
# The deployment front is chosen at dispatch, hits are tested at receipt.
edit('plan,state:task.state,layouts:',"plan,state:task.state,front:kind==='tree'?rank():null,layouts:")
edit('''   return {bounds:new Float64Array(w.memory.buffer,ptr,size).slice()}
  }
  if(kind==='branch')''','''   const bounds=new Float64Array(w.memory.buffer,ptr,size).slice()
   const m=task.front.length
   ints('layoutsWeb',4*m).set(task.front.flatMap(j=>Array.from(task.layouts.subarray(4*j,4*j+4))))
   const extra=new Float64Array(w.memory.buffer,w.supportWeb(n,m),m)
   return {bounds,support:task.front.map((j,i)=>[j,extra[i]])}
  }
  if(kind==='branch')''')
edit('if(res.bounds[j]<=a.low[o])continue','''
    for(const x of [a.noPrice,a.noLift,a.core])x[o]=Math.max(x[o],res.bounds[j])
    if(res.bounds[j]<=a.low[o])continue''')
edit("   bp[kind==='tree'?'trees':'subsets']++;lower()",'''   bp[kind==='tree'?'trees':'subsets']++;lower()
   if(res.support){
    const before=lb
    for(const [j,v] of res.support){
     const a=rows[j];bp.supportCalls++
     check(Number.isFinite(v)&&(!a.loss||v<=a.loss[o]+1e-7))
     a.noPrice[o]=Math.max(a.noPrice[o],v)
     if(v<=a.low[o])continue
     if(v>a.low[o]+1e-9){
      bp.supportRows++
      if(a.bound<=1.01*before){bp.supportNear++;if(a!==row)bp.supportPeer++}
     }
     a.low[o]=v;a.bound=risk(a.low,p,lam)
    }
    lower()
    if(lb>before+1e-9){bp.supportHits++;bp.supportLift+=lb-before}
   }''')
# noLift must omit BOTH symmetry and support. core omits only support.
edit('   if(delta<=0)continue','''   row.core[o]=Math.max(row.core[o],v)
   if(delta<=0)continue''')
edit('   row.low[o]=Math.max(row.low[o],res.bound)','''   for(const x of [row.noPrice,row.noLift,row.core])x[o]=Math.max(x[o],res.bound)
   row.low[o]=Math.max(row.low[o],res.bound)''')
edit('   const improved=pool.apply(o,res,rows,p,lam)','''   const oldPeers=bp.peerUseful
   const improved=pool.apply(o,res,rows,p,lam,row,oldLB)''')
edit('   pool.remember(o,res,improved,lb-oldLB,t,performance.now()-t.start)','''   pool.remember(o,res,improved,lb-oldLB,t,performance.now()-t.start)
   if(control){
    const hit=bp.peerUseful>oldPeers||lb>oldLB+1e-9
    const elapsed=Math.max(1,performance.now()-t.start)
    priceMs[o]=.8*priceMs[o]+.2*elapsed
    dry[o]=hit?0:dry[o]+1
    if(hit)until[o]=0
    if(dry[o]>=3){
     until[o]=dispatch+Math.min(640,40*2**Math.min(4,dry[o]-3))
     bp.cooldowns++
    }
   }''')
edit(' function expand(){',''' const control=problem.mode==='focus',dry=p.map(()=>0),until=p.map(()=>0),priceMs=p.map(()=>2)
 function challenge(){
  let choice=null,score=-1
  // One pass for four cheapest surviving deployments. No label or test seed.
  const ids=[]
  for(const a of rows)if(a.bound<=1.01*lb&&(ids.length<4||a.bound<ids[3].bound)){
   ids.push(a);ids.sort((x,y)=>x.bound-y.bound);if(ids.length>4)ids.pop()
  }
  for(const a of ids){
   const {q}=schedulerRisk(a.low,p,lam,true)
   for(let o=0;o<p.length;o++){
    if(until[o]>dispatch)continue
    const key='1|'+a.z.join()+'|'+o
    if(pending.has(key))continue
    const visits=attempts.get(key)||0,weight=p[o]+lam*q[o]
    // A peer cost here is just a dispatch hint, never an upper bound for a.
    const residual=Math.max(.001,(Number.isFinite(a.loss?.[o])?a.loss[o]:best.loss[o])-a.low[o])
    const priority=weight*residual/((1+visits)**1.5*(1+(a.bound-lb)/Math.max(1e-8,.003*lb))*
      (1+dry[o])*Math.sqrt(Math.max(1,priceMs[o])))
    if(priority>score){
     score=priority;choice={row:a,o,key,weight,visits,kind:'price',
      depth:dry[o]>=3?(q[o]>0?24:12):(q[o]>0?16:6),dual:warm.get(key)||cache.get(o)}
    }
   }
  }
  return choice
 }
 function expand(){''')
edit('  lastRole[role]=dispatch','  if(!control)lastRole[role]=dispatch')
edit('  const row=role?leader:best','''  if(control&&role){
   const challengeTask=challenge()
   if(challengeTask){
    if(challengeTask.row!==leader)bp.offLeader++
    lastRole[1]=dispatch;return challengeTask
   }
   role=0;bp.redirect++
  }
  if(control)lastRole[role]=dispatch
  const row=role?leader:best''')
edit("   const dual=kind==='price'||kind==='branch'?pool.seed(o,row,task.dual,key,visits,kind==='branch'):task.dual",'''   let dual=kind==='price'||kind==='branch'?pool.seed(o,row,task.dual,key,visits,kind==='branch'):task.dual
   if(control&&kind==='price'&&dry[o]>=3){
    bp.retries++
    if(dry[o]%3===0)dual=null
    else if(dual)dual=dual.map((v,i)=>i<n?v*(dry[o]%3===1?.9:1.1):v)
   }''')
if __name__=='__main__':
    dst = Path(sys.argv[1]).resolve()
    if dst.name != 'solver.js' or src.parent in dst.parents:
        raise ValueError('expected an isolated solver.js')
    dst.write_text(s)
