// Risk and achieved-gap accounting stay in distinct units from the sum of deficits.
 const experiment=problem.mode
 const driven=!['focus','noD'].includes(experiment)
 const vary=!['focus','fixed'].includes(experiment)
 const recyclePrices=!['focus','keepPrice'].includes(experiment)
 const stats=()=>({unit:0,n:0,last:-1,flat:0,ms:0})
 const signals=Object.fromEntries(['price','tree','subset','branch'].map(k=>[k,p.map(stats)]))
 const pendingPrice=p.map(()=>0)
 const curve={kind:'',initial:0,remaining:0,flat:0,lastProbe:0,turn:0}
 const shareStats=new Map()
 Object.assign(bp,{closed:0,horizon:0,deficit:0,reclaimed:0,width:0,
  w8:0,w16:0,w32:0,w64:0,coverage:0,pricedMass:0,treeMass:0,branchMass:0,subsetMass:0,
  reclaimedUpper:0,winUpper:0,winLower:0,upperMs:0,lowerMs:0,probes:0,received:0,eligible:0})
 function refresh(reset=false){
  if(reset){
   bp.horizon=Math.min(ub,lb*1.005)
   if(!(bp.horizon>lb))bp.horizon=lb
  }
  let total=0,count=0
  for(const a of rows)if(a.bound<bp.horizon){total+=bp.horizon-a.bound;count++}
  bp.eligible=count;bp.deficit=total
  if(reset)curve.initial=total
  curve.remaining=total
 }
 function delivery(t,L,U){
  const ms=Math.max(1,performance.now()-t.start),kind=t.kind,g=signals[kind]?.[t.o]
  if(Number.isFinite(U)){
   if(lb>L)bp.winLower+=100*(lb-L)/U
   if(ub<U)bp.winUpper+=100*lb*(1/ub-1/U)
  }
  if(!g){bp.upperMs+=ms;return}
  bp.lowerMs+=ms
  const before=curve.remaining
  refresh()
  const progress=Math.max(0,before-curve.remaining)
  const rate=(progress/Math.max(1e-10,curve.initial))*1000/ms
  bp[kind==='price'?'pricedMass':kind+'Mass']+=progress
  g.unit=.75*g.unit+.25*rate;g.last=dispatch;g.n++;g.ms=.8*g.ms+.2*ms
  g.flat=progress>1e-10?0:g.flat+1
  if(kind==='price'){
   pendingPrice[t.o]--
   curve.flat=progress>1e-10?0:curve.flat+1
  }
  if(kind==='tree'){
   const w=t.front.length
   const h=shareStats.get(w)||stats()
   const gain=(t.supportGain||0)/Math.max(1e-10,curve.initial)*1000/ms
   h.unit=.75*h.unit+.25*gain;h.n++;h.ms=h.ms?.8*h.ms+.2*ms:ms
   h.flat=gain>1e-10?0:h.flat+1;shareStats.set(w,h)
  }
  if(lb>=bp.horizon-1e-10&&lb<ub-1e-7){
   bp.closed++;refresh(true)
  }
 }
 function receivers(o){
  if(!vary){bp.width=Math.min(16,rows.length);bp.w16++;return rank()}
  const active=rows.map((a,i)=>[a.bound,i]).filter(x=>x[0]<bp.horizon).sort((a,b)=>a[0]-b[0])
  if(!active.length)active.push([leader.bound,rows.indexOf(leader)])
  let k=0,covered=0
  while(k<active.length&&covered<curve.remaining*.5)covered+=bp.horizon-active[k++][0]
  let w=k<=8?8:k<=16?16:k<=32?32:64
  const left=deadline-performance.now()
  if(left<1500||dispatch-lastRise>250)w=Math.min(w,16)
  else if(left<5000)w=Math.min(w,32)
  const pref=shareStats.get(w),cheap=shareStats.get(w/2)
  if(w>=16&&pref?.n>=2&&(pref.flat>=2||pref.ms>left/5||
      (driven&&cheap?.n>=2&&pref.unit<.7*cheap.unit)))w/=2
  if(w>=16&&curve.turn%7===3)w/=2
  bp['w'+w]++;w=Math.min(w,active.length)
  // Keep the weakest half. Rotate the other half when the frontier is crowded.
  const core=Math.ceil(w/2),m=active.length-core,idx=active.slice(0,core).map(v=>v[1])
  for(let i=0;i<w-core;i++)idx.push(active[core+(i+curve.turn*13+o*7)%m][1])
  curve.turn++;bp.width=idx.length
  bp.coverage=idx.reduce((s,i)=>s+Math.max(0,bp.horizon-rows[i].bound),0)/Math.max(1e-10,bp.deficit)
  return idx
 }
 function influence(a,o,weight,residual){
  if(!driven)return 1
  // The incumbent is only a priority hint. It cannot certify a different row.
  const short=Math.max(0,bp.horizon-a.bound)
  const potential=Math.min(short,weight*residual)/Math.max(1e-9,bp.horizon-lb)
  const s=signals.price[o],historic=s.unit/(.01+s.unit)
  return (.06+potential)*(.55+historic)/(1+pendingPrice[o])
 }
 function refund(){
  if(!recyclePrices)return false
  // A compact geometry alone cannot trigger an exit. Demand actual failed prices.
  const cap=dense?12:32,skip=dense?47:17
  if(curve.flat<cap)return false
  if(dispatch-curve.lastProbe>=skip){curve.lastProbe=dispatch;bp.probes++;return false}
  bp.reclaimed++;return true
 }
 function roleFraction(share){
  const base=(dense?.38:.46)+.42*(share-.5)
  if(!driven)return Math.max(.23,Math.min(.78,base))
  const total=signals.price.reduce((s,g)=>s+g.unit,0)
  // Extra budget for a validated complementary price even if the global LB is flat.
  const effect=total/(total+.12)
  const left=Math.max(0,(deadline-performance.now())/(budget*1000))
  return Math.max(.18,Math.min(.78,base+.26*(effect-.5)+.10*(.5-left)))
 }
