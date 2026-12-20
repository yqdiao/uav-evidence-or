"""Derive the joint variant from the last immutable release; all edits fail closed."""
from pathlib import Path
here=Path(__file__).resolve().parent
web=here.parents[1]/'docs/map'
s=(web/'deficit_solver.js').read_text()
def edit(a,b):
    global s
    if s.count(a)!=1:raise ValueError(a)
    s=s.replace(a,b)
edit("['focus','deficit','fixed','weak','noD','keepPrice'].includes(problem.mode)","['deficit','joint','staticJ'].includes(problem.mode)")
edit('deficit_solver.js?v=deficit1','joint_solver.js?v=joint1')
edit('deficit.wasm?v=deficit1','joint.wasm?v=joint1')
edit(' const experiment=problem.mode',(here/'adaptive.js').read_text()+' const experiment=problem.mode')
edit('  if(!vary){bp.width','  if(!vary||experiment==="staticJ"){bp.width')
edit('  const pref=shareStats','  if(policy)w=chooseWidth(w,o)\n  const pref=shareStats')
edit('  if(!recyclePrices)return false','  if(!recyclePrices||policy&&budget>15&&timeLeft()>2500)return false')
edit('  return Math.max(.18,Math.min(.78,base+', '''  if(policy){
   const phase=progressOfRun()
   const advance=budget<=15?-.10:(budget<=60?-.04:.025)
   const flowCredit=signals.tree.reduce((a,g)=>a+g.unit,0)
   const scarce=curve.flat>12&&flowCredit>total
   return Math.max(.12,Math.min(.72,base+advance+.22*(effect-.5)+.16*(phase-.5)-(scarce?.09:0)))
  }
  return Math.max(.18,Math.min(.78,base+''')
edit('depth:dry[o]>=3?', 'depth:advanced?priceDepth(o,q[o]>0):dry[o]>=3?')
edit('depth:n<=20?8:(dynamic&&q[o]>0?4:2)','depth:advanced?depthForTree(q[o]):n<=20?8:(dynamic&&q[o]>0?4:2)')
edit('const stride=dynamic?', 'const stride=policy?(budget<=15?210:budget<=60?145:105):dynamic?')
edit('const cadence=dynamic?', 'const cadence=policy&&budget<=15?9:dynamic?')
edit("if(kind==='price')pendingPrice[o]++","if(kind==='price'){pendingPrice[o]++;bp.priceDepth=depth;bp[depth<=6?'shallow':depth<=16?'medium':'deep']++}")
edit('   const m=task.front.length','''   const broadcast=problem.mode!=='deficit'&&task.broadcast?new Float64Array(w.memory.buffer,w.broadcastWeb(n,size),size).slice():null
   const m=task.front.length''')
edit('return {bounds,support:','return {broadcast,bounds,support:')
edit("   if(kind==='tree')task.front=receivers(o)","""   if(kind==='tree'){
    task.front=receivers(o)
    task.broadcast=advanced&&(!policy||depth===180||(!dense&&timeLeft()>1600&&bp.eligible>=16))
   }""")
edit('front:task.front,layouts:', 'front:task.front,broadcast:task.broadcast,layouts:')
edit('   if(res.support){','''   if(res.broadcast){
    check(res.broadcast.length===rows.length)
    const before=lb;bp.jointCalls++
    for(let j=0;j<rows.length;j++){
     const a=rows[j],v=res.broadcast[j]
     check(Number.isFinite(v)&&(!a.loss||v<=a.loss[o]+1e-7))
     if(v<=a.low[o])continue
     const prev=a.bound
     a.low[o]=v;a.bound=risk(a.low,p,lam)
     bp.jointHits++;bp.jointGain+=a.bound-prev
    }
    lower();bp.jointLift+=lb-before
   }
   if(res.support){''')
edit('  postMessage({type,firstFeasible',"""  postMessage({proof:type==='done'?proof:null,type,firstFeasible""")
edit('  const oldLB=lb,oldUB=ub','  const oldLB=lb,oldUB=ub\n  capture(t,res)')
# Lift target-wise max-time rows. Add a small batch of violated odd subset rows.
edit('function master(pool,n,rt,triples=[]){',(here/'strength.js').read_text()+'''function master(pool,n,rt,triples=[],lift=false,quints=[]){
 const odd=quints.map(()=>[])''')
edit("rows[n+8+i].push(rt[k*n+i]+", "rows[n+8+i].push((lift?time:rt[k*n+i])+")
edit('  if(triples.length){','  if(triples.length||quints.length){')
edit('   triples.forEach(','''   quints.forEach((s,i)=>{
    const count=Math.floor(s.reduce((r,h)=>r+cover.has(h),0)/2)
    if(count)odd[i].push(count+' '+name)
   })
   triples.forEach(''')
edit("+' <= 1'),'End']", "+' <= 1'),...odd.map((v,i)=>' q'+i+': '+v.join(' + ')+' <= 2'),'End']")
edit('  return {values,charges,x,dual:', '''  const five=quints.map((a,i)=>{
   const ix=rows.length+triples.length+i
   check(rowValue[ix]<=2.000001)
   return [...a,Math.max(0,-rowDual[ix])]
  })
  return {values,charges,five,x,dual:''')
edit('mode="full"){\n let srcRows', '''mode="full",record=false){
 const lifted=mode==='joint'||mode==='staticJ',certificate=record?[]:null
 let lpCuts=0,lpLift=0,quintCount=0,ngRounds=0
 let srcRows''')
edit('  let x\n  for(let r=', '''  let x
  const node={split:-1,rounds:[]}
  if(record)certificate.push(node)
  for(let r=''')
edit('let lp=master(cols,n,rt);lps++','let lp=master(cols,n,rt,[],lifted);lps++;if(lifted)lpLift+=n')
edit('    if(cuts.length){lp=master(cols,n,rt,cuts);lps++;srcRows+=cuts.length}', '''    const quints=lifted?quintRows(cols,lp.values,n):[]
    if(cuts.length||quints.length){
     lp=master(cols,n,rt,cuts,lifted,quints);lps++;srcRows+=cuts.length
     lpCuts+=cuts.length+quints.length;quintCount+=quints.length
     if(lifted)lpLift+=n
    }''')
edit('   let value=sum(dual)-sum(charges.map(a=>a[3])),changed=false', '''   const quints=warm?[]:lp.five
   const cap=n<=20?8000:!lifted?1200:mode==='staticJ'?1600:depth===1?650:depth>=4?2600:1600
   const strengthen=(!saved&&r===0&&nodes===1)||(lifted&&r===1&&nodes===1&&depth>=2)
   if(record)node.rounds.push({dual:Array.from(dual),beta:Array.from(warm?initial.slice(n):lp.beta),
     gamma:warm?[]:Array.from(lp.gamma),charges,quints,cap,ng:strengthen})
   if(strengthen)ngRounds++
   // The recovery bound relaxes duty time to round trip per covered target,
   // and drops the nonnegative five-set price, keeping its dual constant.
   let value=sum(dual)-sum(charges.map(a=>a[3]))-2*sum(quints.map(a=>a[5])),changed=false''')
edit('k,n<=20?8000:1200,warm?', 'k,cap,warm?')
edit('    const strengthen=!saved&&r===0&&nodes===1\n','')
edit('  const yes=can.slice()', '  node.split=pos\n  const yes=can.slice()')
edit('return {srcRows,joinCalls','return {certificate,lpCuts,lpLift,quintRows:quintCount,ngRounds,srcRows,joinCalls')
edit('problem.mode!=="noBattery",problem.mode)}','problem.mode!=="noBattery",problem.mode,problem.logProof)}')
# Avoid adding absent worker metrics or proof arrays as numbers.
edit('for(const k in bp)bp[k]+=res[k]||0','for(const k in bp)if(typeof res[k]==="number")bp[k]+=res[k]')
if __name__=='__main__': (web/'joint_solver.js').write_text(s)
