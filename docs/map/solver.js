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
   all,feasible:rows.length,cuts,complete,covered,dispatch,states,gains,solution:type==='done'&&best?
   {z:best.z,plans:best.plans,loss:best.loss,ub,lb}:null})
 }
 let timer
 finish=()=>{
  if(done)return
  done=true;clearTimeout(timer);workers.forEach(w=>w.terminate());update(true,'done')
 }
 timer=setTimeout(finish,Math.max(0,deadline-performance.now()))
 update(true)
 const module=await WebAssembly.compile(await (await fetch('kernel.wasm')).arrayBuffer())
 if(done)return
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
   return {row:building,o,kind:'route',depth:best?3:1}
  }
  if(!best)return null
  let role=+(gains[1]>gains[0])
  if(dispatch-lastRole[0]>=3)role=0
  if(dispatch-lastRole[1]>=4)role=1
  lastRole[role]=dispatch
  if(!role&&!building&&unvisited.size&&dispatch%9<2){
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
    score=priority;chosen={row,o,key,weight,visits,kind:role?'price':'exchange',depth:role?(q[o]>0?24:9):2,
      dual:role?warm.get(key):null,plan:role?null:row.plans[o],serial:o+100*visits}
   }
  }
  return chosen
 }
 function accept(t,res){
  const {row,o,kind,key}=t
  const oldLB=lb,oldUB=ub
  let local=0
  if(key)pending.delete(key)
  if(kind==='price'){
   const {coef,constant,dual}=res;warm.set(key,dual)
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
  const role=+(kind==='price'),benefit=lb-oldLB+(Number.isFinite(oldUB)?oldUB-ub:0)+.15*local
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
   w.postMessage({kind,o,z:row.z,depth,serial,dual,plan})
  })
  update()
 }
 function abort(e){if(!done){done=true;clearTimeout(timer);workers.forEach(w=>w.terminate());fail(e)}}
 for(let i=0;i<3;i++){
  const w=new Worker('solver.js')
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
