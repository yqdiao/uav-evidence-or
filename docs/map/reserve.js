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
// Each worker keeps a private HiGHS runtime. Only pricing certifies the bound.
let lpEngine
async function loadMaster(){
 if(lpEngine)return
 if(globalThis.loadLP)lpEngine=await globalThis.loadLP()
 else{
  importScripts('highs.js')
  lpEngine=await Module({locateFile:f=>new URL(f,self.location.href).href})
 }
}
// Three-target subset rows. Look for fractional triangles by pair overlap.
// Each pair's LP mass is counted once; columns covering all three need
// a correction of two. Only the final exact violation triggers separation.
function separate(cols,values,n){
 const pairs=new Float64Array(n*n),frac=[]
 for(let j=0;j<cols.length;j++)if(values[j]>1e-7&&values[j]<1-1e-7){
  const ids=cols[j].path.map(v=>Math.abs(v)-1)
  frac.push([new Set(ids),values[j]])
  for(const a of ids)for(const b of ids)if(a!==b)pairs[a*n+b]+=values[j]
 }
 const cuts=[]
 for(let a=0;a<n&&cuts.length<4;a++)for(let b=a+1;b<n&&cuts.length<4;b++){
  const ab=pairs[a*n+b]
  if(ab<1e-7)continue
  for(let c=b+1;c<n&&cuts.length<4;c++){
   let lhs=ab+pairs[a*n+c]+pairs[b*n+c]
   if(lhs<=1.000001)continue
   for(const [ids,v] of frac)if(ids.has(a)&&ids.has(b)&&ids.has(c))lhs-=2*v
   if(lhs>1.000001)cuts.push([a,b,c])
  }
 }
 return cuts
}
// Bounded bidirectional elementary pricing: join disjoint forward and
// backward labels, then rescore the exact single-sortie reduced cost.
// These columns enrich the LP only. A beam minimum is never a bound.
function joinLabels(d,n,h,k,mask,u,beta,charges){
 const N=n+12,A=.015+beta,q=.07/n,B=limits[k]
 const extend=(front,reverse)=>{
  const next=[]
  for(const x of front)for(let i=0;i<n;i++){
   if(!mask[k*n+i]||x.path.includes(i))continue
   const length=x.length+(reverse?d[i*N+x.end]:d[x.end*N+i])
   if(length+(reverse?d[h*N+i]:d[i*N+h])>B+1e-9)continue
   next.push({end:i,path:x.path.concat(i),length,cost:x.cost-u[i]})
  }
  next.sort((a,b)=>a.cost+A*a.length-b.cost-A*b.length)
  return next.slice(0,10)
 }
 let f=[{end:h,path:[],length:0,cost:0}],b=f
 const left=[],right=[]
 for(let i=0;i<6;i++){f=extend(f,false);b=extend(b,true);left.push(...f);right.push(...b)}
 let low=-1e-8,ans=null
 for(const a of left)for(const z of right){
  const dur=a.length+d[a.end*N+z.end]+z.length
  let cost=dur*A+a.cost+z.cost
  if(dur>B+1e-9||cost>=low||a.path.some(i=>z.path.includes(i)))continue
  const path=a.path.concat(z.path.slice().reverse())
  let last=h,time=0
  for(const i of path){time+=d[last*N+i];cost+=q*Math.max(0,time-2);last=i}
  for(const [i,j,l,g] of charges)if(+path.includes(i)+path.includes(j)+path.includes(l)>=2)cost+=g
  if(cost<low){low=cost;ans=path.map((i,j)=>j?i+1:-1-i)}
 }
 return ans
}
// A deployment key records occupied bases by aircraft type. Permuting
// identical aircraft does not create a new donor or a diversity benefit.
function makeElitePool(p,lam,mode,bp,rows=[],saved=null){
 const legacy=mode==='oldElite'||mode==='legacy'
 const key=z=>(1<<z[0])|(1<<z[1])|(1<<(12+z[2]))|(1<<(12+z[3]))
 const distance=(a,b)=>{
  let bits=a.id^b.id,d=0
  while(bits){bits&=bits-1;d++}
  return d
 }
 const quality=(a,b)=>a.cost-b.cost||a.id-b.id
 const ready=row=>row.loss?.length===p.length&&row.plans?.length===p.length&&
  p.every((_,i)=>Number.isFinite(row.loss[i])&&Array.isArray(row.plans[i]))
 const entry=(row,cost)=>({row,cost,id:key(row.z),tail:legacy?0:risk(row.loss,p,lam,true).cvar})
 const costs=new Map()
 let best=[],tail=[],diverse=[],history=[],batch=0
 function publish(){
  Object.assign(bp,{eliteBest:best.length,eliteRisk:tail.length,eliteDiverse:diverse.length,
   eliteHistory:history.length,eliteSize:new Set([...best,...tail,...diverse,...history].map(x=>x.id)).size})
 }
 // Restore membership, never prior numerical bounds. The coordinator has
 // replayed every scenario of each retained deployment under this identity.
 if(saved&&mode!=='noElite'){
  const available=new Map()
  for(const row of rows)if(ready(row)){
   const id=key(row.z),cost=risk(row.loss,p,lam)
   costs.set(id,cost);available.set(id,row)
  }
  const restore=ids=>ids.filter(id=>available.has(id)).map(id=>entry(available.get(id),costs.get(id)))
  best=restore(saved.best);tail=restore(saved.tail);diverse=restore(saved.diverse)
  history=restore(saved.history);batch=saved.batch
 }
 publish()
 function accept(row,value){
  if(mode==='noElite'||!Number.isFinite(value))return
  const id=key(row.z),old=costs.get(id)
  if((old!==undefined&&old<=value)||!ready(row))return
  costs.set(id,value)
  const x=entry(row,value)
  const refresh=a=>a.filter(v=>v.id!==id).concat(x)
  if(legacy){
   best=refresh(best).sort((a,b)=>a.cost-b.cost).slice(0,6)
  }else{
   best=refresh(best).sort(quality).slice(0,10)
   tail=refresh(tail).sort((a,b)=>a.tail-b.tail||quality(a,b)).slice(0,10)
   // A generation is eight newly verified deployments. Retain its best
   // entrant and use the latest verified routes for that deployment.
   if(old===undefined){
    if(!batch){
     history.unshift(x)
     if(history.length>20)history.pop()
    }else if(quality(x,history[0])<0)history[0]=x
    batch=(batch+1)%8
   }else history=history.map(a=>a.id===id?x:a)
   // Greedy farthest-first selection from a bounded candidate set.
   const choices=new Map()
   for(const a of [...diverse,...best,...tail,...history,x])choices.set(a.id,a)
   let anchor=best[0]
   choices.delete(anchor.id);diverse=[]
   for(const a of choices.values())a.dist=Infinity
   while(choices.size&&diverse.length<10){
    let far
    for(const a of choices.values()){
     a.dist=Math.min(a.dist,distance(a,anchor))
     if(!far||a.dist>far.dist||(a.dist===far.dist&&quality(a,far)<0))far=a
    }
    diverse.push(far);choices.delete(far.id);anchor=far
   }
  }
  publish()
 }
 function donor(row,o,visits,inTail){
  if(bp.eliteSize<2)return null
  const id=key(row.z),round=Math.floor(visits/3)
  if(legacy)return best.filter(a=>a.id!==id)[round%(best.length-1)]?.row
  const lists=inTail?[tail,best,tail,diverse,history]:[best,diverse,history,tail]
  for(let j=0;j<lists.length;j++){
   const list=lists[(round+j)%lists.length].filter(a=>a.id!==id)
   if(!list.length)continue
   // Prefer donors with a low loss in the current wind, then rotate.
   list.sort((a,b)=>a.row.loss[o]-b.row.loss[o]||quality(a,b))
   return list[Math.floor(round/lists.length)%list.length].row
  }
  return null
 }
 const ids=list=>list.map(a=>a.id)
 return {accept,donor,save:()=>({best:ids(best),tail:ids(tail),diverse:ids(diverse),history:ids(history),batch})}
}
// Keep one whole duty from a different deployment. Remove its targets
// from the recipient, then reinsert displaced tasks with battery splits.
function crossDuty(t,z,n,base,donor,serial){
 const N=n+12,k=serial%4,ids=a=>a.map(v=>Math.abs(v)-1)
 const take=ids(donor[k]),seen=new Set(take)
 if(!take.length)return null
 const orders=base.map((a,j)=>j===k?take:ids(a).filter(i=>!seen.has(i)))
 const left=ids(base[k]).filter(i=>!seen.has(i))
 for(const i of left){
  let val=Infinity,at=-1,pos=-1
  for(let j=0;j<4;j++){
   const a=orders[j],d=t[j>>1],h=n+z[j]
   if(d[h*N+i]+d[i*N+h]>limits[j]+1e-9)continue
   for(let r=0;r<=a.length;r++){
    const l=a[r-1]??h,b=a[r]??h,v=d[l*N+i]+d[i*N+b]-d[l*N+b]
    if(v<val){at=j;pos=r;val=v}
   }
  }
  if(at<0)return null
  orders[at].splice(pos,0,i)
 }
 const trial=orders.map((a,j)=>{
  const h=n+z[j],d=t[j>>1];let prev=h,spent=0
  return a.map(i=>{
   if(spent+d[prev*N+i]+d[i*N+h]>limits[j]+1e-9){prev=h;spent=0}
   const v=prev===h?-1-i:i+1;spent+=d[prev*N+i];prev=i;return v
  })
 })
 return Number.isFinite(verify(t,z,trial,n))?trial:null
}
// Fractional support supplies candidate five-sets, never their violation.
// Each column is elementary. The exact coefficient is floor(|S intersect d|/2).
function quintRows(cols,values,n){
 const weights=Array.from({length:n},()=>new Float64Array(n)),fraction=[]
 for(let j=0;j<cols.length;j++)if(values[j]>1e-8&&values[j]<1-1e-8){
  const s=new Set(cols[j].path.map(v=>Math.abs(v)-1))
  fraction.push([s,values[j]])
  for(const i of s)for(const h of s)if(i!==h)weights[i][h]+=values[j]
 }
 if(!fraction.length||n<5)return []
 const seen=new Set(),ranked=[]
 const supports=cols.map(c=>new Set(c.path.map(v=>Math.abs(v)-1)))
 for(let i=0;i<n;i++){
  const v=Array.from(weights[i].keys()).filter(h=>h!==i&&weights[i][h]>1e-8)
   .sort((a,b)=>weights[i][b]-weights[i][a]||a-b).slice(0,6)
  // Include two-hop neighbors so an isolated fractional 5-cycle is detectable.
  if(v.length>=2&&v.length<4)for(const middle of v.slice())
   for(let h=0;h<n&&v.length<6;h++)
    if(h!==i&&!v.includes(h)&&weights[middle][h]>1e-8)v.push(h)
  for(let a=0;a<v.length;a++)for(let b=a+1;b<v.length;b++)
   for(let c=b+1;c<v.length;c++)for(let d=c+1;d<v.length;d++){
    const s=[i,v[a],v[b],v[c],v[d]].sort((l,r)=>l-r)
    if(seen.has(s.join()))continue
    seen.add(s.join())
    // Mass on columns of odd intersection must be at least one.
    let odd=0
    for(const [set,y] of fraction){
     if(s.reduce((r,h)=>r+set.has(h),0)%2)odd+=y
     if(odd>=.999999)break
    }
    if(odd>=.999999)continue
    let lhs=0
    for(let j=0;j<cols.length;j++)if(values[j]>0)lhs+=values[j]*Math.floor(s.reduce((r,h)=>r+supports[j].has(h),0)/2)
    if(lhs>2.000001)ranked.push({s,lhs})
   }
 }
 return ranked.sort((a,b)=>b.lhs-a.lhs).slice(0,3).map(x=>x.s)
}
function master(pool,n,rt,triples=[],lift=false,quints=[]){
 const odd=quints.map(()=>[])
 const extra=triples.map(()=>[]),values=[]
 const rows=Array.from({length:n+8+(rt?n:0)},()=>[])
 const obj=['0.07 T']
 pool.forEach(({k,path,time,fee},j)=>{
  const name='x'+j
  if(fee)obj.push(fee+' '+name)
  for(const v of path)rows[Math.abs(v)-1].push(name)
  if(rt)for(const v of path){
   const i=Math.abs(v)-1
   rows[n+8+i].push((lift?time:rt[k*n+i])+' '+name)
  }
  if(triples.length||quints.length){
   const cover=new Set(path.map(v=>Math.abs(v)-1))
   quints.forEach((s,i)=>{
    const count=Math.floor(s.reduce((r,h)=>r+cover.has(h),0)/2)
    if(count)odd[i].push(count+' '+name)
   })
   triples.forEach(([a,b,c],i)=>{if(+cover.has(a)+cover.has(b)+cover.has(c)>=2)extra[i].push(name)})
  }
  rows[n+k].push(name)
  if(time)rows[n+4+k].push(time+' '+name)
 })
 const text=['Minimize',' obj: '+obj.join(' + '),'Subject To',...rows.map((r,i)=>
  ' r'+i+': '+(i<n+4?r.join(' + ')+' = 1':(r.length?r.join(' + '):'0 T')+' - T <= 0')),...extra.map((v,i)=>' s'+i+': '+v.join(' + ')+' <= 1'),...odd.map((v,i)=>' q'+i+': '+v.join(' + ')+' <= 2'),'End'].join('\n')
 return lpEngine.withModel({format:'lp',data:text},model=>{
  model.options.set({output_flag:false,solver:'simplex',primal_feasibility_tolerance:1e-9,dual_feasibility_tolerance:1e-9})
  model.run()
  check(model.getModelStatus()===7,'HiGHS 未确认限制主问题最优')
  const {rowDual,colValue,rowValue}=model.getSolution()
  const x=new Float64Array(4*n)
  for(let i=0;i<n+4;i++)check(Math.abs(rowValue[i]-1)<1e-6)
  for(let i=n+4;i<rows.length;i++)check(rowValue[i]<=1e-6)
  pool.forEach(({k,path},j)=>{
   const v=colValue[model.getColByName('x'+j)]
   values.push(v);check(Number.isFinite(v)&&v>=-1e-6)
   for(const a of path)x[k*n+Math.abs(a)-1]+=v
  })
  const beta=rowDual.slice(n+4,rows.length).map(v=>Math.max(0,-v)),scale=Math.max(1,sum(beta)/.07)
  const charges=triples.map((a,i)=>{
   check(rowValue[rows.length+i]<=1.000001)
   return [...a,Math.max(0,-rowDual[rows.length+i])]
  })
  const five=quints.map((a,i)=>{
   const ix=rows.length+triples.length+i
   check(rowValue[ix]<=2.000001)
   return [...a,Math.max(0,-rowDual[ix])]
  })
  return {values,charges,five,x,dual:rowDual.slice(0,n),beta:beta.slice(0,4).map(v=>v/scale),gamma:beta.slice(4).map(v=>v/scale),objective:model.getObjectiveValue()}
 })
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
function branch(w,t,z,n,depth,plan,initial,saved,strong=true,pathBound=true,mode="full",record=false){
 const lifted=mode==='joint'||mode==='reserve'||mode==='staticJ',certificate=record?[]:null
 let lpCuts=0,lpLift=0,quintCount=0,ngRounds=0
 let srcRows=0,joinCalls=0,joinCols=0,ngDeep=0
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
 if(saved)for(const c of saved.pool)add(c.k,c.path)
 const rt=strong?Float64Array.from(can,(_,index)=>{
  const k=Math.floor(index/n),i=index%n,h=n+z[k],d=t[k>>1]
  return d[h*N+i]+d[i*N+h]
 }):null
 const queue=saved?.queue??[{bound:0,can}]
 closed=saved?.closed??Infinity
 let lps=0,ng=0
 const oldCols=saved?.pool.length||0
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
  const node={split:-1,rounds:[]}
  if(record)certificate.push(node)
  for(let r=0;r<(n<=20?8:3);r++){
   const cols=pool.filter(c=>c.path.every(v=>can[c.k*n+Math.abs(v)-1]))
   let lp=master(cols,n,rt,[],lifted);lps++;if(lifted)lpLift+=n
   if(mode!=='noSRC'){
    const cuts=separate(cols,lp.values,n)
    const quints=lifted?quintRows(cols,lp.values,n):[]
    if(cuts.length||quints.length){
     lp=master(cols,n,rt,cuts,lifted,quints);lps++;srcRows+=cuts.length
     lpCuts+=cuts.length+quints.length;quintCount+=quints.length
     if(lifted)lpLift+=n
    }
   }
   x=lp.x
   const warm=!r&&initial,dual=warm?initial.slice(0,n):lp.dual
   const charges=warm?[]:lp.charges
   new Float64Array(w.memory.buffer,w.triplesWeb(charges.length),4*charges.length).set(charges.flat())
   const quints=warm?[]:lp.five
   const cap=n<=20?8000:!lifted?1200:mode==='staticJ'?1600:depth===1?650:depth>=4?2600:1600
   const strengthen=(!saved&&r===0&&nodes===1)||(lifted&&r===1&&nodes===1&&depth>=2)
   if(record)node.rounds.push({dual:Array.from(dual),beta:Array.from(warm?initial.slice(n):lp.beta),
     gamma:warm?[]:Array.from(lp.gamma),charges,quints,cap,ng:strengthen})
   if(strengthen)ngRounds++
   // The recovery bound relaxes duty time to round trip per covered target,
   // and drops the nonnegative five-set price, keeping its dual constant.
   let value=sum(dual)-sum(charges.map(a=>a[3]))-2*sum(quints.map(a=>a[5])),changed=false
   for(let k=0;k<4;k++){
    const shifted=rt&&!warm?dual.map((v,i)=>v-lp.gamma[i]*rt[k*n+i]):dual
    new Float64Array(w.memory.buffer,w.multipliers(),n).set(shifted)
    new Uint8Array(w.memory.buffer,w.maskWeb(),n).set(can.subarray(k*n,k*n+n))
    if(mode!=='noJoin'&&r===1){
     joinCalls++
     const joined=joinLabels(t[k>>1],n,n+z[k],k,can,shifted,lp.beta[k],charges)
     if(joined&&add(k,joined)){changed=true;joinCols++}
    }
    exact+=w.elementaryWeb(n,k,cap,warm?initial[n+k]:lp.beta[k]);prices++
    const [,lo,count]=new Float64Array(w.memory.buffer,w.statsWeb(),3)
    if(strengthen)ng++
    value+=strengthen?Math.max(lo,(pathBound?w.memoryWeb:w.ngWeb)(n,k,warm?initial[n+k]:lp.beta[k],+(mode!=="fixedNG"))-1e-8):lo
    if(strengthen&&pathBound&&new Float64Array(w.memory.buffer,w.statsWeb(),3)[0]>4)ngDeep++
    labels+=count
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
  node.split=pos
  const yes=can.slice(),no=can.slice();no[pos]=0
  for(let j=pos%n;j<4*n;j+=n)yes[j]=+(j===pos)
  queue.push({bound,can:yes},{bound,can:no});splits++
 }
 const bound=Math.min(ub,closed,...queue.map(x=>x.bound))
 const small=n<=11?smallDuties(t,z,n,can):null
 if(small)check(bound<=small.bound+1e-7,'分支界高于精确补救值')
 return {certificate,lpCuts,lpLift,quintRows:quintCount,ngRounds,srcRows,joinCalls,joinCols,ngDeep,ineq:strong?n*lps:0,bound,routes,nodes,exact,prices,labels,splits,columns:pool.length-oldCols,ng,lps,resumes:+!!saved,state:{queue,pool,closed,done:!!small||!queue.length||ub-bound<=1e-7},...small}
}

let job
async function initAgent({problem,module}){
 const {nodes,winds}=problem,n=nodes.length,N=n+12
 const instance=await WebAssembly.instantiate(module,{wasi_snapshot_preview1:{random_get(ptr,len){crypto.getRandomValues(new Uint8Array(instance.exports.memory.buffer,ptr,len));return 0}}})
 const w=instance.exports;w._initialize?.()
 const mats=winds.map(o=>matrix(problem,o))
 const ints=(f,size)=>new Int32Array(w.memory.buffer,w[f](),size)
 const floats=(f,size)=>new Float64Array(w.memory.buffer,w[f](),size)
 job=async task=>{
  const {z,o,kind,depth,dual,plan,serial}=task,t=mats[o]
  ints('bases',4).set(z)
  const d=floats('matrices',4*N*N)
  for(let k=0;k<4;k++)d.set(t[k>>1],k*N*N)
  if(kind==='subset'){
   ints('layoutsWeb',task.layouts.length).set(task.layouts)
   const size=task.layouts.length/4,ptr=depth===8?w.subsetWeb(n,size,serial):w.deepWeb(n,size,serial,depth)
   return {bounds:new Float64Array(w.memory.buffer,ptr,size).slice()}
  }
  if(kind==='tree'){
   w.treeWeb(n,depth)
   ints('layoutsWeb',task.layouts.length).set(task.layouts)
   const size=task.layouts.length/4,base=w.forestWeb(n,size),ptr=problem.mode==="noPath"?base:w.pairedWeb(n,size,100)
   const bounds=new Float64Array(w.memory.buffer,ptr,size).slice()
   const broadcast=problem.mode!=='deficit'&&task.broadcast?new Float64Array(w.memory.buffer,w.broadcastWeb(n,size),size).slice():null
   const m=task.front.length
   ints('layoutsWeb',4*m).set(task.front.flatMap(j=>Array.from(task.layouts.subarray(4*j,4*j+4))))
   const extra=new Float64Array(w.memory.buffer,(problem.mode==='weak'||problem.mode==='focus'?w.supportWeb:w.deficitWeb)(n,m),m)
   return {broadcast,bounds,support:task.front.map((j,i)=>[j,extra[i]])}
  }
  if(kind==='branch'){await loadMaster();return branch(w,t,z,n,depth,plan,dual,task.state,problem.mode!=="noLP",problem.mode!=="noBattery",problem.mode,problem.logProof)}
  if(kind==='price'){
   if(dual)floats('multipliers',n+4).set(dual)
   const val=(problem.mode==="noBattery"?w.priceWeb:w.batteryWeb)(n,depth,+!!dual)
   const u=floats('multipliers',n+4).slice(),coef=floats('cuts',48).slice()
   const constant=sum(u.slice(0,n)),mult=u.slice(n)
   check(mult.every(v=>v>=0)&&Math.abs(sum(mult)-.07)<1e-9)
   check(Math.abs(val-constant-sum(z.map((j,k)=>coef[k*12+j])))<1e-7)
   return {dual:u,coef,constant:constant-1e-7}
  }
  if(plan){
   const buf=ints('routes',4*n);buf.fill(0);plan.forEach((a,k)=>buf.set(a,k*n))
  }
  let cost=w.searchWeb(n,depth,plan?serial:-1)
  const joint=!!plan&&problem.mode!=='noJoint'&&serial%3===0
  if(joint)cost=w.jointWeb(n,serial)
  const output=ints('routes',4*n),routes=z.map((_,k)=>Array.from(output.subarray(k*n,(k+1)*n)).filter(Boolean))
  check(cost>=0&&Math.abs(verify(t,z,routes,n)-cost)<1e-7,'路线或电池校验失败')
  return {routes,joint}
 }
 postMessage({ready:true})
}
// The master enumerates every admissible deployment. A price result
// defines a lower affine function for one wind and all four homes.
// Folding it into every row is lossless even if its multiplier is evicted.
const MAX_SOLVE_SECONDS=120
function sessionBudget(request,used=0){
 check(Number.isFinite(request)&&request>0,'求解预算须为正数')
 const seconds=Math.min(request,MAX_SOLVE_SECONDS-used)
 check(seconds>=.5,'本次求解的剩余时间不足，请重新开始')
 return seconds
}
function cutAt(c,z){
 const a=c.coef
 // Only global price certificates under A,A,B,B interchangeability.
 return c.constant+Math.max(a[z[0]]+a[12+z[1]],a[z[1]]+a[12+z[0]])+
  Math.max(a[24+z[2]]+a[36+z[3]],a[24+z[3]]+a[36+z[2]])
}
function directAt(c,z){
 const a=c.coef
 return c.constant+a[z[0]]+a[12+z[1]]+a[24+z[2]]+a[36+z[3]]
}
function makeCutPool(n,count,mode,bp,saved){
 const enabled=mode!=='legacy'&&mode!=='noCuts'
 const bank=saved?.bank??Array.from({length:count},()=>[])
 const seen=saved?.seen??Array.from({length:count},()=>new Set())
 const dry=new Map()
 Object.assign(bp,{cutSize:bank.reduce((s,v)=>s+v.length,0),cutValid:0,cutUnique:0,
  cutUseful:0,cutLift:0,cutHits:0,cutReplays:0,cutDup:0,cutRows:0,cutEvicted:0})
 function apply(o,c,rows,p,lam,origin,oldLB){
  check(c.coef.length===48&&c.dual.length===n+4&&Number.isFinite(c.constant)&&
   c.coef.every(Number.isFinite)&&c.dual.every(Number.isFinite),'定价系数异常')
  const b=c.dual.subarray(n)
  check(b.every(x=>x>=0)&&Math.abs(sum(b)-.07)<1e-9,'对偶预算异常')
  bp.cutValid++
  // Deduplicate only exactly equal functions in the same scenario.
  const signature=c.constant+'|'+c.coef.join(',')
  if(seen[o].has(signature)){bp.cutDup++;return 0}
  seen[o].add(signature);bp.cutUnique++
  let improved=0,peer=false
  for(const row of rows){
   const d=directAt(c,row.z)

   const v=cutAt(c,row.z),delta=v-row.low[o]
   if(delta<=0)continue
   if(row.loss)check(v<=row.loss[o]+1e-7,'共享割超过可行损失')
   if(delta>1e-9){
    improved++
    if(v>d+1e-9)bp.swapRows++
    if(row!==origin&&row.bound<=1.01*oldLB){bp.frontierRows++;peer=true}
    if(row===origin)bp.selfRows++
   }
   row.low[o]=v;row.bound=risk(row.low,p,lam)
  }
  if(peer)bp.peerUseful++
  bp.cutRows+=improved
  if(improved)bp.cutUseful++
  return improved
 }
 function remember(o,c,improved,lift,task,ms){
  if(lift>1e-9){bp.cutHits++;bp.cutLift+=lift}
  if(!enabled)return
  dry.set(task.key,improved?0:(dry.get(task.key)||0)+1)
  if(!improved&&lift<=1e-9)return
  const group=bank[o]
  const score=(lift+1e-5*Math.log1p(improved))/Math.max(1,ms)
  group.push({...c,score,uses:0});bp.cutSize++
  if(group.length>12){
   // Protect the strongest cut at this origin and a recent arrival.
   const champion=group.reduce((a,b)=>cutAt(a,task.row.z)>=cutAt(b,task.row.z)?a:b)
   let drop=-1
   for(let i=0;i<group.length-1;i++)if(group[i]!==champion&&
     (drop<0||group[i].score<group[drop].score))drop=i
   group.splice(drop,1);bp.cutSize--;bp.cutEvicted++
  }
 }
 function seed(o,row,prior,key,visits,branch=false){
  if(!enabled||!bank[o].length)return prior
  // A past cut is never added twice. Reuse its dual as a starting
  // point for fresh pricing, with alternative seeds on stagnation.
  const stale=(dry.get(key)||0)>=2
  if(!branch&&prior&&visits%4!==0&&!stale)return prior
  const sorted=bank[o].slice().sort((a,b)=>cutAt(b,row.z)-cutAt(a,row.z)||b.score-a.score)
  const pick=sorted[stale?visits%Math.min(4,sorted.length):0]
  if(prior===pick.dual)return prior
  pick.uses++;bp.cutReplays++
  if(!prior||branch)return pick.dual
  return prior.map((v,i)=>.65*pick.dual[i]+.35*v)
 }
 return {apply,remember,seed,save:()=>({bank,seen})}
}
let workers=[],finish,checkpoint
async function coordinate(problem){
 const start=performance.now(),{winds,nodes,pins,lam}=problem,n=nodes.length,p=winds.map(w=>w.p)
 check([10,20,30,50,100].includes(n)&&winds.length===30&&Math.abs(sum(p)-1)<1e-8&&problem.bases.length===12)
 const identity=JSON.stringify([nodes,problem.bases,winds,pins,lam,problem.mode])
 const previous=problem.resume&&checkpoint?.identity===identity?checkpoint:null
 if(problem.resume)check(previous,'续算需要同一实例和未用完的预算')
 const used=previous?.used||0,budget=sessionBudget(problem.budget,used)
 // Leave time for message delivery and final route transfer. Late
 // results cannot mutate bounds after this internal cutoff.
 const deadline=start+1000*budget-Math.min(950,budget*55)
 let done=false,lb=0,ub=Infinity,best=null,cuts=0,dispatch=0,covered=0,prev=0,leader,complete=0
 // Measured geometry only, no layout label or test seed enters dispatch.
 const nn=nodes.map(([x,y],i)=>Math.min(...nodes.map(([a,b],j)=>i===j?Infinity:Math.hypot(x-a,y-b)))).sort((a,b)=>a-b)
 const median=(nn[(n-1)>>1]+nn[n>>1])/2,dense=median<75,dynamic=problem.mode!=='static'
 const wide=n>=12&&problem.mode!=='eight'&&problem.mode!=='noSubset'
 const baseWidth=problem.mode==='eight'?8:10
 const bp={srcRows:0,joinCalls:0,joinCols:0,ngDeep:0,crosses:0,eliteSize:0,ineq:0,parallel:0,battery:0,paired:0,joint:0,recycled:0,p8:0,p10:0,p12:0,p14:0,ng:0,subsets:0,lps:0,resumes:0,nodes:0,exact:0,prices:0,labels:0,splits:0,columns:0,trees:0},trees=Array.from(p.keys()).sort((a,b)=>p[b]-p[a]),savedTrees=new Map(),cache=new Map()
 const states=[],warm=new Map(),pending=new Set(),attempts=new Map(),gains=[0,0],lastRole=[0,0]
 const mats=winds.map(w=>matrix(problem,w))
 const {rows,all}=screen(mats,n,pins,p,lam)
 check(!problem.resume&&!problem.keep&&n===100&&['deficit','joint','staticJ','reserve'].includes(problem.mode))
 Object.assign(bp,{swapRows:0,peerUseful:0,frontierRows:0,selfRows:0,supportRows:0,supportCalls:0,
  supportNear:0,supportPeer:0,supportHits:0,supportLift:0,retries:0,cooldowns:0,offLeader:0,redirect:0})
 if(!rows.length){postMessage({type:'infeasible',all});return}
 // Retain only completed work. Pending groups are rebuilt from verified
 // incumbents. Unreturned worker messages cannot change a checkpoint.
 if(previous){
  for(let j=0;j<rows.length;j++){
   const a=rows[j]
   a.low=previous.bounds[j];a.bound=risk(a.low,p,lam)
   if(previous.plans.has(a.z.join())){
    a.plans=previous.plans.get(a.z.join())
    a.loss=mats.map((mat,o)=>verify(mat,a.z,a.plans[o],n))
    const value=risk(a.loss,p,lam);if(value<ub){best=a;ub=value};complete++
   }
  }
  for(const [k,v] of previous.savedTrees)savedTrees.set(k,v)
  for(const [k,v] of previous.cache)cache.set(k,v)
 }
 if(problem.common){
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
 let lastRise=0,reclaimUntil=0,probeAt=0
 const lower=()=>{
  leader=rows.reduce((a,b)=>a.bound<=b.bound?a:b)
  if(leader.bound>lb+1e-7&&lb>0)lastRise=dispatch
  lb=leader.bound
  check(Number.isFinite(lb)&&lb<=ub+1e-7,'上下界顺序异常，停止认证')
 }
 lower()
// Risk and achieved-gap accounting stay in distinct units from the sum of deficits.
 const policy=problem.mode==='joint'||problem.mode==='reserve',advanced=policy||problem.mode==='staticJ'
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
  if(!vary||experiment==="staticJ"){bp.width=Math.min(16,rows.length);bp.w16++;return rank()}
  const active=rows.map((a,i)=>[a.bound,i]).filter(x=>x[0]<bp.horizon).sort((a,b)=>a[0]-b[0])
  if(!active.length)active.push([leader.bound,rows.indexOf(leader)])
  let k=0,covered=0
  while(k<active.length&&covered<curve.remaining*.5)covered+=bp.horizon-active[k++][0]
  let w=k<=8?8:k<=16?16:k<=32?32:64
  const left=deadline-performance.now()
  if(left<1500||dispatch-lastRise>250)w=Math.min(w,16)
  else if(left<5000)w=Math.min(w,32)
  if(policy)w=chooseWidth(w,o)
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
  if(!recyclePrices||policy&&budget>15&&timeLeft()>2500)return false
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
  if(policy){
   const phase=progressOfRun()
   const advance=budget<=15?-.10:(budget<=60?-.04:.025)
   const flowCredit=signals.tree.reduce((a,g)=>a+g.unit,0)
   const scarce=curve.flat>12&&flowCredit>total
   return Math.max(.12,Math.min(.72,base+advance+.22*(effect-.5)+.16*(phase-.5)-(scarce?.09:0)))
  }
  return Math.max(.18,Math.min(.78,base+.26*(effect-.5)+.10*(.5-left)))
 }

 refresh(true)
 let firstFeasible=null,area=0,stamp=0,prevGap=1
 function update(force=false,type='step'){
  const now=performance.now()
  if(!force&&now-prev<140)return
  prev=now
  const seconds=Math.min(budget,(now-start)/1000)
  area+=prevGap*(seconds-stamp);stamp=seconds
  if(Number.isFinite(ub)&&firstFeasible===null)firstFeasible=seconds
  prevGap=Number.isFinite(ub)?Math.max(0,1-lb/ub):1
  const usedTotal=used+(now-start)/1000
  if(type==='done'){
   bp.near=rows.filter(a=>a.bound<=1.01*lb).length
   bp.rows=rows.length
  }
  postMessage({proof:type==='done'?proof:null,type,firstFeasible,area,elapsed:(now-start)/1000,budget,usedTotal,remaining:Math.max(0,MAX_SOLVE_SECONDS-usedTotal),lb,ub:Number.isFinite(ub)?ub:null,z:best?.z,leader:leader.z,
   all,feasible:rows.length,cuts,complete,covered,dispatch,states,gains,bp,median,solution:type==='done'&&best?
   {z:best.z,plans:best.plans,loss:best.loss,ub,lb}:null})
 }
 const pool=makeCutPool(n,p.length,problem.mode,bp,previous?.pool)
 const elite=makeElitePool(p,lam,problem.mode,bp,rows,previous?.elite)
 if(best)elite.accept(best,ub)
 let timer
 finish=()=>{
  if(done)return
  done=true;clearTimeout(timer);workers.forEach(w=>w.terminate());workers=[]
  if(problem.keep&&used+(performance.now()-start)/1000<MAX_SOLVE_SECONDS-.5)checkpoint={identity,elite:elite.save(),pool:pool.save(),bounds:rows.map(a=>a.low),plans:new Map(rows.filter(a=>a.plans?.every(Boolean)).map(a=>[a.z.join(),a.plans])),savedTrees,cache}
  if(checkpoint)checkpoint.used=used+(performance.now()-start)/1000
  update(true,'done')
 }
 timer=setTimeout(finish,Math.max(0,deadline-performance.now()))
 update(true)
 const module=await WebAssembly.compile(await (await fetch('joint.wasm?v=joint1')).arrayBuffer())
 if(done)return
 const layouts=Int32Array.from(rows.flatMap(a=>a.z))
 const projected=problem.mode==='noSubset'?[]:Array.from(p.keys()).sort((a,b)=>p[b]-p[a])
 const tried=p.map(()=>new Set()),deep=p.map(()=>new Map()),active=new Set()
 const rate={tree:0,subset:0,price:0,branch:0,route:0,exchange:0}
 let lastWide=0,lastTree=0,lastBuild=0,lastBranch=0,stalls=0

 const schedulerRisk=(x,p,lam,weights)=>{
  const r=risk(x,p,lam,weights)
  if(problem.mode==='blind')r.q.fill(0)
  return r
 }
 const rank=()=>rows.map((a,i)=>[a.bound,i]).sort((a,b)=>a[0]-b[0]).slice(0,16).map(x=>x[1])
 const control=true,dry=p.map(()=>0),until=p.map(()=>0),priceMs=p.map(()=>2)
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
    const priority=influence(a,o,weight,residual)*weight*residual/((1+visits)**1.5*(1+(a.bound-lb)/Math.max(1e-8,.003*lb))*
      (1+dry[o])*Math.sqrt(Math.max(1,priceMs[o])))
    if(priority>score){
     score=priority;choice={row:a,o,key,weight,visits,kind:'price',
      depth:advanced?priceDepth(o,q[o]>0):dry[o]>=3?(q[o]>0?24:12):(q[o]>0?16:6),dual:warm.get(key)||cache.get(o)}
    }
   }
  }
  return choice
 }
 function expand(){
  const ids=rank(),{q}=schedulerRisk(leader.low,p,lam,true)
  let choice=null,score=-1
  for(let j=0;j<p.length;j++){
   if(active.has(j))continue
   const visits=deep[j].get(ids[0])||0
   if(visits>=12)continue
   const residual=Math.max(.001,(Number.isFinite(leader.loss?.[j])?leader.loss[j]:best.loss[j])-leader.low[j])
   const priority=(dynamic?(p[j]+lam*q[j])*residual:1)/(1+visits)**1.5
   if(priority>score){score=priority;choice={o:j,visits}}
  }
  if(!choice)return null
  const {o,visits}=choice
  const width=n<14?12:(!visits?12:14)
  const serial=visits<2?-1:(17*visits+11*o)%n
  const targets=ids.filter(i=>(deep[o].get(i)||0)===visits)
  for(const i of targets)deep[o].set(i,visits+1)
  active.add(o)
  return {kind:'subset',row:leader,o,depth:width,serial,targets}
 }
 const unvisited=new Set(rows)
 if(best)for(const a of rows)if(a.plans)unvisited.delete(a)
 function begin(){
  let row=null
  for(const a of unvisited)if(a.bound<ub&&(!row||a.prior+.8*a.bound<row.prior+.8*row.bound))row=a
  if(!row)return null
  unvisited.delete(row)
  row.loss=p.map(()=>Infinity);row.plans=p.map(()=>null)
  row.queue=Array.from(p.keys()).sort((a,b)=>p[b]-p[a])
  return row
 }
 const multi=problem.mode!=='single',flow=[0,0]
 let building=best?null:begin(),second=null,turn=0
 function account(t,oldLB,oldUB){
  delivery(t,oldLB,oldUB)
  const ms=Math.max(1,performance.now()-t.start)
  const role=+(t.kind==='tree'||t.kind==='subset'||t.kind==='price'||t.kind==='branch')
  for(let a=0;a<2;a++){
   const benefit=a?lb-oldLB:(Number.isFinite(oldUB)?oldUB-ub:0)
   if(a===role||benefit>0)flow[a]=.96*flow[a]+.04*1000*Math.max(0,benefit)/ms
  }
 }
 function pick(){
  if(best&&multi&&building&&!second&&!building.paired&&unvisited.size){
   building.paired=true
   second=begin()
   if(second){second.paired=true;bp.parallel++}
  }
  if(second?.queue.length&&(!building?.queue.length||turn++%2)){
   return {row:second,o:second.queue.shift(),kind:'route',depth:8}
  }
  if(building?.queue.length){
   const o=building.queue.shift()
   return {row:building,o,kind:'route',depth:best?8:4}
  }
  if(!best)return null
  while(previous&&best&&previous.savedTrees.size){
   const [key,state]=previous.savedTrees.entries().next().value
   previous.savedTrees.delete(key)
   const [,z,wind]=key.split('|'),o=+wind
   const restored=rows.find(a=>a.z.join()===z)
   if(!state.done&&restored?.plans&&!pending.has(key)){
    return {kind:'branch',key,visits:0,o,row:restored,state,depth:2,dual:cache.get(o),plan:restored.plans[o]}
   }
  }
  if(trees.length)return {kind:'tree',row:leader,o:trees.shift(),depth:180}
  if(projected.length)return {kind:'subset',row:leader,o:projected.shift(),depth:baseWidth,serial:-1}
  const share=(flow[1]+1e-7)/(flow[0]+flow[1]+2e-7)
  if(recyclePrices&&dense&&curve.flat>=12&&dispatch-lastWide>=35&&wide&&deadline-performance.now()>1000){
   lastWide=dispatch
   const task=expand()
   if(task){bp.reclaimed++;return task}
  }
  if(dynamic&&dense&&share<.55&&problem.mode!=='noRecycle'&&dispatch>=probeAt&&dispatch-lastRise>=(dense?160:90)){
   reclaimUntil=dispatch+(dense?125:72)
   probeAt=reclaimUntil+60
  }
  const recycle=dispatch<reclaimUntil&&dispatch-lastRise>40
  const preferLB=gains[1]>=gains[0],useful=rate.subset>rate.tree
  const interval=dynamic?(dense?(useful||preferLB?3:6):(bp.p14<4?19:220)):11
  if(!recycle&&wide&&dispatch-lastWide>=interval&&deadline-performance.now()>80){
   const task=expand();lastWide=dispatch
   if(task)return task
  }
  if(!recycle&&problem.mode!=='noSubset'&&dispatch%(dynamic?(dense?23:175):35)===0&&bp.subsets<30*(1+n)){
   const {q}=schedulerRisk(leader.low,p,lam,true)
   let o=-1,score=-1
   for(let j=0;j<p.length;j++)if(tried[j].size<n){
    const v=(p[j]+lam*q[j])*(Math.max(0,ub-leader.low[j])+.01)/(1+tried[j].size)
    if(v>score){o=j;score=v}
   }
   if(o>=0){
    let serial=-1,m=-1
    for(let i=0;i<n;i++)if(!tried[o].has(i)){
     const v=Math.min(...leader.z.map((h,k)=>mats[o][k>>1][(n+h)*(n+12)+i]))
     if(v>m){m=v;serial=i}
    }
    tried[o].add(serial)
    return {kind:'subset',row:leader,o,depth:baseWidth,serial}
   }
  }
  if(!recycle&&dispatch-lastTree>=(dynamic?(dense?97:24):19)&&bp.trees<1800){
   lastTree=dispatch
   const q=schedulerRisk(leader.low,p,lam,true).q
   const o=Array.from(p.keys()).sort((a,b)=>(p[b]+lam*q[b])/(1+(leader.reps?.[b]||0))-(p[a]+lam*q[a])/(1+(leader.reps?.[a]||0)))[0]
   leader.reps??=p.map(()=>0);leader.reps[o]++
   if(leader.reps[o]===1)return {kind:'tree',row:leader,o,depth:240}
  }
  const stride=policy?(budget<=15?210:budget<=60?145:105):dynamic?(rate.branch>rate.price?42:85):45
  if(!recycle&&dispatch-lastBranch>=stride&&deadline-performance.now()>250){
   const row=leader.plans&&leader!==building&&leader!==second?leader:best
   const {q}=schedulerRisk(row===leader?row.low:row.loss,p,lam,true)
   let task=null,score=-1
   for(let o=0;o<p.length;o++){
    const key='bp|'+row.z+'|'+o,state=savedTrees.get(key),visits=attempts.get(key)||0
    if(pending.has(key)||state?.done||visits>=12)continue
    const gain=(p[o]+lam*q[o])*(row.loss[o]-row.low[o])/(1+visits)**1.4
    if(gain>score){
     score=gain
     task={kind:'branch',key,visits,o,row,state,depth:advanced?depthForTree(q[o]):n<=20?8:(dynamic&&q[o]>0?4:2),dual:cache.get(o),plan:row.plans[o]}
    }
   }
   lastBranch=dispatch;if(task)return task
  }
  const bottleneck=leader.bound<ub*.9
  const lbShare=(gains[1]+1e-6)/(sum(gains)+2e-6)
  let role=+(lbShare>(bottleneck?.30:.55))
  if(dispatch-lastRole[0]>=3)role=0
  if(dispatch-lastRole[1]>=(gains[0]>gains[1]?4:2))role=1
  if(!dynamic)role=dispatch%2
  else {
   const target=roleFraction(share)
   role=problem.mode==='quota'?dispatch%2:+((dispatch*.61803398875)%1<target)
   if(dispatch-lastRole[0]>=5)role=0
   if(dispatch-lastRole[1]>=5)role=1
  }
  if(recycle&&role&&dispatch%8!==0){role=0;bp.recycled++}
  if(!control)lastRole[role]=dispatch
  // Two 30-scenario deployments occupy 60 dispatches. Reserve at least
  // 24 other dispatch opportunities before another pair, even if flow flips.
  // The first pair can start at the same time as in joint.
  const cadence=problem.mode==='reserve'&&lastBuild>0?39:policy&&budget<=15?9:dynamic?(recycle?8:Math.round((dense?12:8)+20*share)):12
  if(!building&&unvisited.size&&dispatch-lastBuild>=cadence){
   lastBuild=dispatch+(multi?45:22)
   if(dynamic&&unvisited.has(leader)&&(dense||complete%5===0)){
   unvisited.delete(leader);building=leader
   leader.loss=p.map(()=>Infinity);leader.plans=p.map(()=>null)
   leader.queue=Array.from(p.keys()).sort((a,b)=>p[b]-p[a])
   return pick()
   }
   building=begin()
   if(building)return pick()
  }
  if(control&&role&&refund()){role=0;bp.reclaimedUpper++}
  if(control&&role){
   const challengeTask=challenge()
   if(challengeTask){
    if(challengeTask.row!==leader)bp.offLeader++
    lastRole[1]=dispatch;return challengeTask
   }
   role=0;bp.redirect++
  }
  if(control)lastRole[role]=dispatch
  const row=role?leader:best
  const {q}=schedulerRisk(role?row.low:row.loss,p,lam,true)
  let chosen=null,score=-Infinity
  for(let o=0;o<p.length;o++){
   const key=role+'|'+row.z.join()+'|'+o
   if(pending.has(key))continue
   const visits=attempts.get(key)||0,weight=p[o]+lam*q[o]
   const residual=Math.max(0,(role?(row.loss?.[o]??ub):row.loss[o])-row.low[o])
   const priority=weight*(Number.isFinite(residual)?residual:ub)/(1+visits)**2
   if(priority>score){
    score=priority;chosen={row,o,key,weight,visits,kind:role?'price':'exchange',depth:role?(q[o]>0?16:6):(dynamic&&q[o]>0?8:4),
      dual:role?(warm.get(key)||cache.get(o)):null,plan:role?null:row.plans[o],serial:o+100*visits}
   }
  }
  if(!role&&chosen&&chosen.visits%3===1){
   const donor=elite.donor(row,chosen.o,chosen.visits,q[chosen.o]>0)
   const trial=donor&&crossDuty(mats[chosen.o],row.z,n,chosen.plan,donor.plans[chosen.o],chosen.o+chosen.visits)
   if(trial){chosen.plan=trial;bp.crosses++}
  }
  return chosen
 }
 function accept(t,res){
  const {row,o,kind,key}=t
  const oldLB=lb,oldUB=ub
  capture(t,res)
  if(kind==='tree'&&problem.mode!=='noPath')bp.paired++
  if(res.joint)bp.joint++
  if(kind==='price'&&problem.mode!=='noBattery')bp.battery++
  let local=0
  if(key)pending.delete(key)
  if(kind==='tree'||kind==='subset'){
   if(t.targets)active.delete(o)
   if(kind==='subset')bp['p'+t.depth]++
   for(let j=0;j<res.bounds.length;j++){const a=rows[t.targets?t.targets[j]:j];
    if(res.bounds[j]<=a.low[o])continue
    if(a.loss)check(res.bounds[j]<=a.loss[o]+1e-7)
    a.low[o]=res.bounds[j];a.bound=risk(a.low,p,lam)
   }
   bp[kind==='tree'?'trees':'subsets']++;lower()
   if(res.broadcast){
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
   if(res.support){
    const before=lb
    for(const [j,v] of res.support){
     const a=rows[j];bp.supportCalls++
     check(Number.isFinite(v)&&(!a.loss||v<=a.loss[o]+1e-7))
     if(v<=a.low[o])continue
     if(v>a.low[o]+1e-9){
      bp.supportRows++
      if(a.bound<=1.01*before){bp.supportNear++;if(a!==row)bp.supportPeer++}
     }
     const prev=a.bound
     a.low[o]=v;a.bound=risk(a.low,p,lam)
     t.supportGain=(t.supportGain||0)+Math.max(0,Math.min(bp.horizon,a.bound)-prev)
     bp.received++
    }
    lower()
    if(lb>before+1e-9){bp.supportHits++;bp.supportLift+=lb-before}
   }
   account(t,oldLB,oldUB)
   rate[kind]=.9*rate[kind]+.1*(lb-oldLB)/Math.max(.001,(performance.now()-t.start)/1000)
   if(problem.mode!=='static')gains[1]=.85*gains[1]+.15*(lb-oldLB)/Math.max(.001,(performance.now()-t.start)/1000)
   return
  }
  if(kind==='branch'){
   savedTrees.set(key,res.state)
   for(const k in bp)if(typeof res[k]==="number")bp[k]+=res[k]
   check(res.bound<=row.loss[o]+1e-7)
   row.low[o]=Math.max(row.low[o],res.bound)
   row.bound=risk(row.low,p,lam);lower()
  }
  if(kind==='price'){
   const {dual}=res;warm.set(key,dual);cache.set(o,dual)
   const before=row.low[o]
   const oldPeers=bp.peerUseful
   const improved=pool.apply(o,res,rows,p,lam,row,oldLB)
   cuts++;local=t.weight*(row.low[o]-before);lower()
   pool.remember(o,res,improved,lb-oldLB,t,performance.now()-t.start)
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
   }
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
    if(row===building){complete++;building=second;second=null}
    else if(row===second){complete++;second=null}
    const value=risk(row.loss,p,lam)
    elite.accept(row,value)
    if(value<ub){best=row;ub=value}
   }
  }
  account(t,oldLB,oldUB)
  const role=+(kind==='price'||kind==='branch'),benefit=lb-oldLB+(Number.isFinite(oldUB)?oldUB-ub:0)+.15*local
  rate[kind]=.9*rate[kind]+.1*(lb-oldLB+(Number.isFinite(oldUB)?oldUB-ub:0))/Math.max(.001,(performance.now()-t.start)/1000)
  if(kind==='route'&&row!==building)stalls=oldUB>ub?0:stalls+1
  gains[role]=.75*gains[role]+.25*Math.max(0,benefit)/Math.max(.001,(performance.now()-t.start)/1000)
 }
 function send(){
  if(done)return
  if(performance.now()>=deadline||ub-lb<=1e-7)return finish()
  workers.forEach((w,i)=>{
   if(done||!w.ready||w.task)return
   const task=pick();if(!task)return
   if(performance.now()>=deadline)return finish()
   const {row,o,kind,key,visits,depth,serial,plan}=task
   let dual=kind==='price'||kind==='branch'?pool.seed(o,row,task.dual,key,visits,kind==='branch'):task.dual
   if(control&&kind==='price'&&dry[o]>=3){
    bp.retries++
    if(dry[o]%3===0)dual=null
    else if(dual)dual=dual.map((v,i)=>i<n?v*(dry[o]%3===1?.9:1.1):v)
   }
   if(key){pending.add(key);attempts.set(key,visits+1)}
   dispatch++;task.start=performance.now();w.task=task
   Object.assign(states[i],{kind,o,z:row.z,depth})
   if(kind==='tree'){
    task.front=receivers(o)
    task.broadcast=advanced&&(!policy||depth===180||(!dense&&timeLeft()>1600&&bp.eligible>=16))
   }
   if(kind==='price'){pendingPrice[o]++;bp.priceDepth=depth;bp[depth<=6?'shallow':depth<=16?'medium':'deep']++}
   w.postMessage({kind,o,z:row.z,depth,serial,dual,plan,state:task.state,front:task.front,broadcast:task.broadcast,layouts:task.targets?Int32Array.from(task.targets.flatMap(i=>rows[i].z)):kind==='tree'||kind==='subset'?layouts:null})
  })
  if(!done)update()
 }
 function abort(e){if(!done){done=true;clearTimeout(timer);workers.forEach(w=>w.terminate());fail(e)}}
 for(let i=0;i<3;i++){
  const w=new Worker('reserve.js?v=hold1')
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
  else job(data).then(x=>postMessage(x)).catch(fail)
 }catch(e){fail(e)}
}
