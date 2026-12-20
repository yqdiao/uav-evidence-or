 const policy=problem.mode==='joint',advanced=policy||problem.mode==='staticJ'
 const proof=problem.logProof?[]:null
 Object.assign(bp,{lpCuts:0,lpLift:0,quintRows:0,jointGain:0,jointHits:0,jointCalls:0,
  jointLift:0,priceDepth:0,shallow:0,medium:0,deep:0,ngRounds:0})
 const timeLeft=()=>Math.max(0,deadline-performance.now())
 const progressOfRun=()=>1-Math.min(1,timeLeft()/(budget*1000))
 function chooseWidth(w,o){
  const left=timeLeft(),flat=signals.price[o].flat,skip=curve.flat
  const many=bp.eligible>=64
  if(budget<=15&&progressOfRun()<.6)w=Math.min(w,16)
  else if(many&&((flat>=2&&skip>4)||signals.tree[o].unit>signals.price[o].unit))w=Math.min(64,w*2)
  if(left<2000)w=Math.min(w,16)
  return w
 }
 function priceDepth(o,tail){
  if(!policy)return 12
  const g=signals.price[o],left=timeLeft()
  const focus=bp.eligible<=32||bp.width<16
  const profitable=g.unit>.003&&g.flat<2
  if(left<Math.max(1200,4*g.ms)||g.flat>3)return 4
  if(budget<=15)return tail&&focus?10:4
  if(!focus&&!profitable)return tail?10:6
  if(budget<=60)return tail||profitable?16:8
  return tail&&profitable?32:(tail||profitable?20:10)
 }
 function depthForTree(q){
  if(!policy)return 2
  if(budget<=15||timeLeft()<2500)return 1
  return q>0&&bp.eligible<32&&budget>=100?4:2
 }
 function capture(t,res){
  if(!proof)return
  const o=t.o,j=rows.indexOf(t.row)
  if(t.kind==='price')proof.push(['p',o,j,Array.from(res.dual)])
  if(t.kind==='tree')proof.push(['t',o,j,t.depth,t.front,!!res.broadcast])
  if(t.kind==='subset')proof.push(['s',o,j,t.depth,t.serial,t.targets||null])
  if(t.kind==='branch')proof.push(['b',o,j,res.bound,res.certificate])
 }
