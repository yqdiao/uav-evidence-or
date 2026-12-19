'use strict'
// Coordinates in metres. Durations in minutes. Each worker owns its matrices.
const limits=[14.4,14.4,9.6,9.6],sum=a=>a.reduce((x,y)=>x+y,0)
function check(ok,msg='求解结果校验失败'){if(!ok)throw Error(msg)}
function matrix({nodes,bases},w){
 const pts=nodes.concat(bases),N=pts.length
 return [15,18].map(v=>{
  const D=v*v-w.u*w.u-w.v*w.v,t=new Float64Array(N*N)
  check(D>0)
  pts.forEach(([x,y],i)=>pts.forEach(([a,b],j)=>{
   const dx=a-x,dy=b-y,s=dx*w.u+dy*w.v
   t[i*N+j]=(Math.sqrt(s*s+D*(dx*dx+dy*dy))-s)/(60*D)
  }))
  return t
 })
}
function verify(mat,z,plan,n){
 const N=n+12,seen=new Uint8Array(n)
 let longest=0,total=0,late=0
 for(let k=0;k<4;k++){
  const t=mat[k>>1],h=n+z[k]
  let prev=h,now=0,used=0
  for(const v of plan[k]){
   const i=Math.abs(v)-1
   check(Number.isInteger(i)&&i>=0&&i<n&&!seen[i]&&(prev!==h||v<0))
   seen[i]=1
   if(v<0&&prev!==h){now+=t[prev*N+h];prev=h;used=0}
   now+=t[prev*N+i];used+=t[prev*N+i]
   if(used+t[i*N+h]>limits[k]+1.01e-9)return Infinity
   late+=Math.max(0,now-2);prev=i
  }
  now+=t[prev*N+h];total+=now;longest=Math.max(longest,now)
 }
 check(sum(seen)===n)
 return .015*total+.07*(longest+late/n)
}
function risk(x,p,lam,weights=false){
 const q=weights?new Float64Array(p.length):null
 let mean=0,tail=0,left=.1
 for(let j=0;j<x.length;j++)mean+=x[j]*p[j]
 if(lam||weights){
  const order=Array.from(x.keys()).sort((a,b)=>x[b]-x[a])
  for(const j of order){
   const a=Math.min(p[j],left);left-=a;tail+=10*a*x[j]
   if(q)q[j]=10*a
   if(left<=0)break
  }
 }
 return weights?{q,mean,cvar:tail,value:mean+lam*tail}:mean+lam*tail
}
function enumerate(pins){
 const rows=[]
 for(let a=0;a<12;a++)for(let b=a+1;b<12;b++)
 for(let d=0;d<12;d++)for(let e=d+1;e<12;e++){
  if(a===d||a===e||b===d||b===e)continue
  const z=[a,b,d,e]
  if(pins.every(j=>z.includes(j)))rows.push(z)
 }
 return rows
}
// A missing round trip excludes a deployment under the shortcut assumptions.
// Count depot legs in full, inter-target legs by halves, as in city_run.setup.
function screen(mats,n,pins,p,lam){
 const N=n+12,raw=enumerate(pins)
 const info=mats.map(mat=>{
  const inc=new Float64Array(n).fill(Infinity),out=inc.slice()
  for(const t of mat)for(let i=0;i<n;i++)for(let j=0;j<n;j++)if(i!==j){
   const a=t[i*N+j]/2;inc[j]=Math.min(inc[j],a);out[i]=Math.min(out[i],a)
  }
  return {mat,inc,out}
 })
 const rows=[]
 outer:for(const z of raw){
  const low=[],prior=[]
  for(const {mat,inc,out} of info){
   let largest=0,total=0,late=0,rt=0
   for(let i=0;i<n;i++){
    let near=Infinity,first=Infinity,a=inc[i],b=out[i]
    for(let k=0;k<4;k++){
     const t=mat[k>>1],h=n+z[k],go=t[h*N+i],back=t[i*N+h]
     a=Math.min(a,go);b=Math.min(b,back)
     if(go+back<=limits[k]+1e-9){near=Math.min(near,go+back);first=Math.min(first,go)}
    }
    if(!Number.isFinite(near))continue outer
    total+=a+b;largest=Math.max(largest,near);late+=Math.max(0,first-2);rt+=near
   }
   low.push(.015*total+.07*(Math.max(largest,total/4)+late/n)-1e-7)
   prior.push(.5*largest+rt/n)
  }
  rows.push({z,low,bound:risk(low,p,lam),prior:risk(prior,p,lam)})
 }
 return {rows,all:raw.length}
}
const fail=e=>postMessage({type:'error',message:String(e.message||e)})
// Restricted master: coverage and convexity equalities, four makespan
// inequalities. Artificial columns only seed the basis, never certify LB.
function master(pool,n){
 const m=n+8,L=pool.length+1,width=L+m+1
 const rows=Array.from({length:m},()=>new Float64Array(width))
 const rc=new Float64Array(width),basis=[]
 for(let i=0;i<m;i++){
  rows[i][L+i]=1;basis.push(L+i)
  if(i<n+4){rows[i][width-1]=1;rc[L+i]=1000}
  else rows[i][L-1]=-1
 }
 rc[L-1]=.07
 pool.forEach(({k,path,time,fee},j)=>{
  for(const v of path)rows[Math.abs(v)-1][j]=1
  rows[n+k][j]=1;rows[n+4+k][j]=time;rc[j]=fee
 })
 const cost=rc.slice()
 const sub=(a,b,x)=>{if(x)for(let j=0;j<width;j++)a[j]-=x*b[j]}
 rows.forEach((r,i)=>sub(rc,r,cost[L+i]))
 for(let it=0;it<4*m;it++){
  let enter=-1,leave=-1,r=Infinity
  for(let j=0;j<width-1;j++)if(rc[j]<-1e-8&&(enter<0||rc[j]<rc[enter]))enter=j
  if(enter<0)break
  for(let i=0;i<m;i++)if(rows[i][enter]>1e-9){
   const step=Math.max(0,rows[i][width-1])/rows[i][enter]
   if(step<r){r=step;leave=i}
  }
  if(leave<0)break
  const a=rows[leave],p=a[enter]
  for(let j=0;j<width;j++)a[j]/=p
  rows.forEach((b,i)=>{if(i!==leave)sub(b,a,b[enter])})
  sub(rc,a,rc[enter]);basis[leave]=enter
 }
 const beta=Array.from({length:4},(_,k)=>Math.max(0,rc[L+n+4+k]))
 const scale=Math.max(1,sum(beta)/.07)
 const dual=Array.from({length:n},(_,i)=>Math.max(-1,Math.min(1,cost[L+i]-rc[L+i])))
 const x=new Float64Array(4*n)
 basis.forEach((j,i)=>{
  if(j<L-1)for(const v of pool[j].path)x[pool[j].k*n+Math.abs(v)-1]+=rows[i][width-1]
 })
 return {x,dual,beta:beta.map(v=>v/scale)}
}
// Exact small-instance fallback. Equivalent to the desktop complete duty
// frontier: combine Pareto labels (elapsed, battery used, tardiness) before
// partitioning targets. At home only duration and fee matter.
function smallDuties(t,z,n,can){
 const N=n+12,M=1<<n
 function add(bucket,p){
  const dom=(a,b)=>a.time<=b.time&&a.used<=b.used&&a.cost<=b.cost
  if(bucket.some(q=>dom(q,p)))return
  for(let j=bucket.length-1;j>=0;j--)if(dom(p,bucket[j]))bucket.splice(j,1)
  bucket.push(p)
 }
 let pack=Array.from({length:M},()=>[])
 pack[0].push({time:0,used:0,cost:0,paths:[]})
 for(let k=0;k<4;k++){
  const d=t[k>>1],h=n+z[k],closed=Array.from({length:M},()=>[]),dp=new Map()
  closed[0].push({time:0,used:0,cost:0,path:[]})
  function extend(mask,i,p){
   for(let j=0;j<n;j++)if(!(mask>>j&1)&&can[n*k+j]){
    const leg=d[i*N+j],used=p.used+leg,time=p.time+leg
    if(used+d[j*N+h]>limits[k]+1e-9)continue
    const key=(mask|1<<j)*n+j
    if(!dp.has(key))dp.set(key,[])
    add(dp.get(key),{time,used,cost:p.cost+.07/n*Math.max(0,time-2),path:p.path.concat(i===h?-1-j:1+j)})
   }
  }
  for(let m=0;m<M;m++){
   for(let i=0;i<n;i++)if(m>>i&1){
    for(const p of dp.get(m*n+i)||[]){
     add(closed[m],{...p,time:p.time+d[i*N+h],used:0});extend(m,i,p)
    }
    dp.delete(m*n+i)
   }
   for(const p of closed[m])extend(m,h,p)
  }
  const next=Array.from({length:M},()=>[])
  for(let m=0;m<M;m++)if(pack[m].length){
   for(let sub=M-1-m;;sub=(sub-1)&(M-1-m)){
    for(const a of pack[m])for(const b of closed[sub])
     add(next[m|sub],{time:Math.max(a.time,b.time),used:0,cost:a.cost+b.cost+.015*b.time,paths:a.paths.concat([b.path])})
    if(!sub||k===3)break
   }
  }
  pack=next
 }
 const value=p=>p.cost+.07*p.time
 const best=pack[M-1].reduce((a,b)=>value(a)<value(b)?a:b)
 check(Math.abs(verify(t,z,best.paths,n)-value(best))<1e-7)
 return {routes:best.paths,bound:value(best)-1e-8}
}
// Best-bound assignment branching. Each node inherits its parent's
// certified bound including when a label budget expires.
function branch(w,t,z,n,depth,plan,initial){
 const N=n+12,pool=[],keys=new Set(),can=new Uint8Array(4*n)
 let ub=verify(t,z,plan,n),routes=plan,closed=Infinity,nodes=0,prices=0,exact=0,labels=0,splits=0
 function add(k,path){
  const key=k+'|'+path.join()
  if(keys.has(key))return false
  const d=t[k>>1],h=n+z[k];let last=h,time=0,late=0
  for(const v of path){
   if(v<0){time+=d[last*N+h];last=h}
   const i=Math.abs(v)-1;time+=d[last*N+i];late+=Math.max(0,time-2);last=i
  }
  time+=d[last*N+h];pool.push({k,path,time,fee:.015*time+.07*late/n});keys.add(key);return true
 }
 z.forEach((j,k)=>{
  const d=t[k>>1],h=n+j
  add(k,[]);add(k,plan[k])
  for(let i=0;i<n;i++)can[k*n+i]=+(d[h*N+i]+d[i*N+h]<=limits[k]+1e-9)
 })
 const queue=[{bound:0,can}]
 while(queue.length&&nodes<depth){
  queue.sort((a,b)=>b.bound-a.bound)
  let {bound,can}=queue.pop();nodes++
  const paths=z.map(()=>[]),times=z.map(()=>0)
  for(let i=0;i<n;i++){
   let k=-1,b=Infinity
   z.forEach((j,l)=>{
    const h=n+j,d=t[l>>1],s=d[h*N+i]+d[i*N+h]
    if(can[l*n+i]&&times[l]+s<b){k=l;b=times[l]+s}
   })
   paths[k].push(-i-1);times[k]=b
  }
  paths.forEach((p,k)=>add(k,p))
  const cost=verify(t,z,paths,n)
  if(cost<ub){ub=cost;routes=paths}
  let x
  for(let r=0;r<(n<=20?8:3);r++){
   const cols=pool.filter(c=>c.path.every(v=>can[c.k*n+Math.abs(v)-1]))
   const lp=master(cols,n);x=lp.x
   const warm=!r&&initial,dual=warm?initial.slice(0,n):lp.dual
   let value=sum(dual),changed=false
   new Float64Array(w.memory.buffer,w.multipliers(),n).set(dual)
   for(let k=0;k<4;k++){
    new Uint8Array(w.memory.buffer,w.maskWeb(),n).set(can.subarray(k*n,k*n+n))
    exact+=w.elementaryWeb(n,k,n<=20?8000:1200,warm?initial[n+k]:lp.beta[k]);prices++
    const [,lo,count]=new Float64Array(w.memory.buffer,w.statsWeb(),3)
    value+=lo;labels+=count
    if(add(k,Array.from(new Int32Array(w.memory.buffer,w.routes(),n)).filter(Boolean)))changed=true
   }
   bound=Math.max(bound,value-1e-7)
   if(bound>=ub-1e-7||(!changed&&!warm))break
  }
  let pos=-1,dist=Infinity
  for(let i=0;i<n;i++)if(can[i]+can[i+n]+can[i+2*n]+can[i+3*n]>1)
   for(let j=i;j<4*n;j+=n)if(can[j]&&Math.abs(x[j]-.5)<dist){pos=j;dist=Math.abs(x[j]-.5)}
  if(dist>=.5-1e-7){
   const trial=z.map((_,k)=>pool.find(c=>c.k===k&&c.path.length===sum(x.slice(k*n,k*n+n).map(v=>+(v>.5)))&&c.path.every(v=>x[k*n+Math.abs(v)-1]>.5))?.path)
   if(trial.every(Boolean)&&new Set(trial.flat().map(Math.abs)).size===n&&trial.flat().length===n){
    const v=verify(t,z,trial,n);if(v<ub){ub=v;routes=trial}
   }
  }
  if(pos<0||bound>=ub-1e-7){closed=Math.min(closed,bound);continue}
  const yes=can.slice(),no=can.slice();no[pos]=0
  for(let j=pos%n;j<4*n;j+=n)yes[j]=+(j===pos)
  queue.push({bound,can:yes},{bound,can:no});splits++
 }
 const bound=Math.min(ub,closed,...queue.map(x=>x.bound))
 const small=n<=11?smallDuties(t,z,n,can):null
 if(small)check(bound<=small.bound+1e-7,'分支界高于精确补救值')
 return {bound,routes,nodes,exact,prices,labels,splits,columns:pool.length,...small}
}

let job
async function initAgent({problem,module}){
 const {nodes,winds}=problem,n=nodes.length,N=n+12
 const instance=await WebAssembly.instantiate(module,{wasi_snapshot_preview1:{random_get(ptr,len){crypto.getRandomValues(new Uint8Array(instance.exports.memory.buffer,ptr,len));return 0}}})
 const w=instance.exports;w._initialize?.()
 const mats=winds.map(o=>matrix(problem,o))
 const ints=(f,size)=>new Int32Array(w.memory.buffer,w[f](),size)
 const floats=(f,size)=>new Float64Array(w.memory.buffer,w[f](),size)
 job=task=>{
  const {z,o,kind,depth,dual,plan,serial}=task,t=mats[o]
  ints('bases',4).set(z)
  const d=floats('matrices',4*N*N)
  for(let k=0;k<4;k++)d.set(t[k>>1],k*N*N)
  if(kind==='tree'){
   w.treeWeb(n,depth)
   ints('layoutsWeb',task.layouts.length).set(task.layouts)
   const size=task.layouts.length/4,ptr=w.forestWeb(n,size)
   return {bounds:new Float64Array(w.memory.buffer,ptr,size).slice()}
  }
  if(kind==='branch')return branch(w,t,z,n,depth,plan,dual)
  if(kind==='price'){
   if(dual)floats('multipliers',n+4).set(dual)
   const val=w.priceWeb(n,depth,+!!dual)
   const u=floats('multipliers',n+4).slice(),coef=floats('cuts',48).slice()
   const constant=sum(u.slice(0,n)),mult=u.slice(n)
   check(mult.every(v=>v>=0)&&Math.abs(sum(mult)-.07)<1e-9)
   check(Math.abs(val-constant-sum(z.map((j,k)=>coef[k*12+j])))<1e-7)
   return {dual:u,coef,constant:constant-1e-7}
  }
  if(plan){
   const buf=ints('routes',4*n);buf.fill(0);plan.forEach((a,k)=>buf.set(a,k*n))
  }
  const cost=w.searchWeb(n,depth,plan?serial:-1)
  const output=ints('routes',4*n),routes=z.map((_,k)=>Array.from(output.subarray(k*n,(k+1)*n)).filter(Boolean))
  check(cost>=0&&Math.abs(verify(t,z,routes,n)-cost)<1e-7,'路线或电池校验失败')
  return {routes}
 }
 postMessage({ready:true})
}
let workers=[],finish
async function coordinate(problem){
 const start=performance.now(),{winds,nodes,pins,lam,budget}=problem,n=nodes.length,p=winds.map(w=>w.p)
 check([10,20,30,50,100].includes(n)&&winds.length===30&&Math.abs(sum(p)-1)<1e-8&&problem.bases.length===12)
 const deadline=start+budget*1000
 let done=false,lb=0,ub=Infinity,best=null,cuts=0,dispatch=0,covered=0,prev=0,leader,complete=0
 const bp={nodes:0,exact:0,prices:0,labels:0,splits:0,columns:0,trees:0},trees=Array.from(p.keys()).sort((a,b)=>p[b]-p[a]),branched=new Set(),cache=new Map()
 const states=[],warm=new Map(),pending=new Set(),attempts=new Map(),gains=[0,0],lastRole=[0,0]
 const mats=winds.map(w=>matrix(problem,w))
 const {rows,all}=screen(mats,n,pins,p,lam)
 if(!rows.length){postMessage({type:'infeasible',all});return}
 const lower=()=>{
  leader=rows.reduce((a,b)=>a.bound<=b.bound?a:b)
  lb=leader.bound
  check(Number.isFinite(lb)&&lb<=ub+1e-7,'上下界顺序异常，停止认证')
 }
 lower()
 function update(force=false,type='step'){
  const now=performance.now()
  if(!force&&now-prev<140)return
  prev=now
  postMessage({type,elapsed:(now-start)/1000,lb,ub:Number.isFinite(ub)?ub:null,z:best?.z,leader:leader.z,
   all,feasible:rows.length,cuts,complete,covered,dispatch,states,gains,bp,solution:type==='done'&&best?
   {z:best.z,plans:best.plans,loss:best.loss,ub,lb}:null})
 }
 let timer
 finish=()=>{
  if(done)return
  done=true;clearTimeout(timer);workers.forEach(w=>w.terminate());update(true,'done')
 }
 timer=setTimeout(finish,Math.max(0,deadline-performance.now()))
 update(true)
 const module=await WebAssembly.compile(await (await fetch('kernel.wasm?v=bp2')).arrayBuffer())
 if(done)return
 const layouts=Int32Array.from(rows.flatMap(a=>a.z))
 const unvisited=new Set(rows)
 function begin(){
  let row=null
  for(const a of unvisited)if(a.bound<ub&&(!row||a.prior+.8*a.bound<row.prior+.8*row.bound))row=a
  if(!row)return null
  unvisited.delete(row)
  row.loss=p.map(()=>Infinity);row.plans=p.map(()=>null)
  row.queue=Array.from(p.keys()).sort((a,b)=>p[b]-p[a])
  return row
 }
 let building=begin()
 function pick(){
  if(building?.queue.length){
   const o=building.queue.shift()
   return {row:building,o,kind:'route',depth:best?8:4}
  }
  if(!best)return null
  if(trees.length)return {kind:'tree',row:leader,o:trees.shift(),depth:180}
  if(dispatch%19===0&&bp.trees<1800){
   const q=risk(leader.low,p,lam,true).q
   const o=Array.from(p.keys()).sort((a,b)=>(p[b]+lam*q[b])/(1+(leader.reps?.[b]||0))-(p[a]+lam*q[a])/(1+(leader.reps?.[a]||0)))[0]
   leader.reps??=p.map(()=>0);leader.reps[o]++
   if(leader.reps[o]===1)return {kind:'tree',row:leader,o,depth:240}
  }
  if(dispatch%31===0&&deadline-performance.now()>250){
   const row=leader.plans&&leader!==building?leader:best
   const {q}=risk(row.loss,p,lam,true)
   const o=Array.from(p.keys()).filter(j=>!branched.has(row.z+'|'+j))
    .sort((a,b)=>(p[b]+lam*q[b])*(row.loss[b]-row.low[b])-(p[a]+lam*q[a])*(row.loss[a]-row.low[a]))[0]
   if(o!==undefined){
    branched.add(row.z+'|'+o)
    return {kind:'branch',o,row,depth:n<=20?8:3,dual:cache.get(o),plan:row.plans[o]}
   }
  }
  let role=+(gains[1]>gains[0])
  if(dispatch-lastRole[0]>=3)role=0
  if(dispatch-lastRole[1]>=(gains[0]>gains[1]?4:2))role=1
  lastRole[role]=dispatch
  if(!role&&!building&&unvisited.size&&dispatch%17<2){
   building=begin()
   if(building)return pick()
  }
  const row=role?leader:best
  const {q}=risk(role?row.low:row.loss,p,lam,true)
  let chosen=null,score=-Infinity
  for(let o=0;o<p.length;o++){
   const key=role+'|'+row.z.join()+'|'+o
   if(pending.has(key))continue
   const visits=attempts.get(key)||0,weight=p[o]+lam*q[o]
   const priority=weight*Math.max(0,(role?ub:row.loss[o])-row.low[o])/(1+visits)**2
   if(priority>score){
    score=priority;chosen={row,o,key,weight,visits,kind:role?'price':'exchange',depth:role?(q[o]>0?16:6):4,
      dual:role?(warm.get(key)||cache.get(o)):null,plan:role?null:row.plans[o],serial:o+100*visits}
   }
  }
  return chosen
 }
 function accept(t,res){
  const {row,o,kind,key}=t
  const oldLB=lb,oldUB=ub
  let local=0
  if(key)pending.delete(key)
  if(kind==='tree'){
   for(let j=0;j<rows.length;j++){const a=rows[j];if(res.bounds[j]<=a.low[o])continue
    if(a.loss)check(res.bounds[j]<=a.loss[o]+1e-7)
    a.low[o]=res.bounds[j];a.bound=risk(a.low,p,lam)
   }
   bp.trees++;lower();return
  }
  if(kind==='branch'){
   for(const k in bp)bp[k]+=res[k]||0
   check(res.bound<=row.loss[o]+1e-7)
   row.low[o]=Math.max(row.low[o],res.bound)
   row.bound=risk(row.low,p,lam);lower()
  }
  if(kind==='price'){
   const {coef,constant,dual}=res;warm.set(key,dual);cache.set(o,dual)
   const before=row.low[o]
   for(const a of rows){
    const z=a.z
    const v=constant+coef[z[0]]+coef[12+z[1]]+coef[24+z[2]]+coef[36+z[3]]
    if(v>a.low[o]){
     if(a.loss)check(v<=a.loss[o]+1e-7,'共享割超过可行损失')
     a.low[o]=v;a.bound=risk(a.low,p,lam)
    }
   }
   cuts++;local=t.weight*(row.low[o]-before);lower()
  }else{
   for(let j=0;j<p.length;j++){
    if(kind==='route'&&j!==o)continue
    const val=verify(mats[j],row.z,res.routes,n)
    if(j===o)check(Number.isFinite(val))
    if(val<row.loss[j]){
     check(val+1e-7>=row.low[j],'路线低于定价下界')
     if(kind==='exchange')local+=p[j]*(row.loss[j]-val)
     row.loss[j]=val;row.plans[j]=res.routes
    }
   }
   if(row===building)covered=row.plans.filter(Boolean).length
   if(row.loss.every(Number.isFinite)){
    if(row===building){complete++;building=null}
    const value=risk(row.loss,p,lam)
    if(value<ub){best=row;ub=value}
   }
  }
  const role=+(kind==='price'||kind==='branch'),benefit=lb-oldLB+(Number.isFinite(oldUB)?oldUB-ub:0)+.15*local
  gains[role]=.75*gains[role]+.25*Math.max(0,benefit)/Math.max(.001,(performance.now()-t.start)/1000)
 }
 function send(){
  if(done)return
  if(performance.now()>=deadline||ub-lb<=1e-7)return finish()
  workers.forEach((w,i)=>{
   if(!w.ready||w.task)return
   const task=pick();if(!task)return
   const {row,o,kind,key,visits,depth,serial,dual,plan}=task
   if(key){pending.add(key);attempts.set(key,visits+1)}
   dispatch++;task.start=performance.now();w.task=task
   Object.assign(states[i],{kind,o,z:row.z,depth})
   w.postMessage({kind,o,z:row.z,depth,serial,dual,plan,layouts:kind==='tree'?layouts:null})
  })
  update()
 }
 function abort(e){if(!done){done=true;clearTimeout(timer);workers.forEach(w=>w.terminate());fail(e)}}
 for(let i=0;i<3;i++){
  const w=new Worker('solver.js?v=bp2')
  workers.push(w);states.push({kind:'init',count:0})
  w.onerror=abort
  w.onmessage=({data})=>{
   if(done)return
   try{
    if(data.type==='error')throw Error(data.message)
    if(performance.now()>=deadline)return finish()
    if(data.ready)w.ready=true
    else{
     accept(w.task,data);w.task=null;states[i].count++;states[i].kind='idle'
    }
    send()
   }catch(e){abort(e)}
  }
  w.postMessage({problem,module})
 }
}
if(typeof self!=='undefined')self.onmessage=({data})=>{
 try{
  if(data.stop)finish?.()
  else if(data.module)initAgent(data).catch(fail)
  else if(data.problem)coordinate(data.problem).catch(fail)
  else postMessage(job(data))
 }catch(e){fail(e)}
}
