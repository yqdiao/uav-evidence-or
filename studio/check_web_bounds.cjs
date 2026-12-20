// Independently enumerate all signed orders of 8 targets and all partitions.
const fs=require('fs'),assert=require('assert/strict')
const root=__dirname+'/../docs/map/'
const {winds,bases,cases}=require(root+'cases.json')
;(async()=>{
const highs=await require(root+"highs.js")()
const {matrix,verify,smallDuties,branch,master,separate}=Function('engine',fs.readFileSync(root+'solver.js','utf8')+';lpEngine=engine;return {matrix,verify,smallDuties,branch,master,separate}')(highs)
const w=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(root+'kernel.wasm')),{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
function brute(t,z,n){
 const N=n+12,full=(1<<n)-1
 let best=Infinity
 function visit(k,mask,last,time,spent,maxTime,cost){
  if(cost+.07*Math.max(maxTime,time)>=best)return
  const h=n+z[k],d=t[k>>1],end=time+d[last*N+h]
  if(mask===full)best=Math.min(best,cost+.015*end+.07*Math.max(maxTime,end))
  else if(k<3)visit(k+1,mask,n+z[k+1],0,0,Math.max(maxTime,end),cost+.015*end)
  for(let j=0;j<n;j++)if(!(mask>>j&1))for(let r=0;r<=(last===h?0:1);r++){
   const used=r?d[h*N+j]:spent+d[last*N+j]
   if(used+d[j*N+h]>(k<2?14.4:9.6)+1e-9)continue
   const a=r?end+used:time+d[last*N+j]
   visit(k,mask|1<<j,j,a,used,maxTime,cost+.07*Math.max(0,a-2)/n)
  }
 }
 visit(0,0,n+z[0],0,0,0,0)
 return best
}
const lp=master([{k:0,path:[-1],time:2,fee:.03},...Array.from({length:4},(_,k)=>({k,path:[],time:0,fee:0}))],1)
assert(Math.abs(lp.objective-.17)<1e-8)
// Split one distant visit equally over four aircraft. A valid round-trip
// row eliminates this fractional makespan of 0.5.
const mix=Array.from({length:4},(_,k)=>[{k,path:[],time:0,fee:0},{k,path:[-1],time:2,fee:.03}]).flat()
assert(Math.abs(master(mix,1).objective-.065)<1e-8)
assert(Math.abs(master(mix,1,[2,2,2,2]).objective-.17)<1e-8)
const triangle=[0,1,2,3].map(k=>({k,path:[],time:0,fee:0}))
for(let i=0;i<3;i++){
 triangle.push({k:i,path:[-1-i,1+(i+1)%3],time:0,fee:1},{k:i,path:[-1-i],time:0,fee:1})
}
const fractional=master(triangle,3),cuts=separate(triangle,fractional.values,3)
assert.deepEqual(cuts,[[0,1,2]])
const tightened=master(triangle,3,null,cuts)
assert(Math.abs(fractional.objective-1.5)<1e-8&&Math.abs(tightened.objective-2)<1e-8)
assert(tightened.charges[0][3]>0)
let checked=0
for(const c of cases.filter(c=>c.n===10))for(const o of [0,11,29]){
 const n=8,N=n+12,z=c.policies[0].z
 const nodes=c.nodes.slice(0,n).map(p=>[(p.lon-113.53)*103083,(p.lat-22.18)*111320])
 const t=matrix({nodes,bases},winds[o])
 new Int32Array(w.memory.buffer,w.bases(),4).set(z)
 new Int32Array(w.memory.buffer,w.layoutsWeb(),4).set(z)
 const can=new Uint8Array(4*n)
 for(let k=0;k<4;k++){
  new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(t[k>>1])
  const h=n+z[k],d=t[k>>1]
  for(let i=0;i<n;i++)can[k*n+i]=+(d[h*N+i]+d[i*N+h]<=(k<2?14.4:9.6)+1e-9)
 }
 const opt=checked<3?brute(t,z,n):verify(t,z,smallDuties(t,z,n,can).routes,n)
 const cut=w.batteryWeb(n,6,0)
 assert(cut<=opt+1e-7)
 const seed=smallDuties(t,z,n,can)
 assert(Math.abs(opt-verify(t,z,seed.routes,n))<1e-8)
 const res=branch(w,t,z,n,3,seed.routes)
 assert(Math.abs(opt-res.bound)<1e-7)
 w.treeWeb(n,180)
 const ptr=w.forestWeb(n,1)
 assert(new Float64Array(w.memory.buffer,ptr,1)[0]<=opt+1e-8)
 const old=new Float64Array(w.memory.buffer,ptr,1)[0]
 const paired=new Float64Array(w.memory.buffer,w.pairedWeb(n,1,90),1)[0]
 assert(paired>=old&&paired<=opt+1e-8)
 const out=w.subsetWeb(n,1,-1)
 assert(new Float64Array(w.memory.buffer,out,1)[0]<=opt+1e-8)
 checked++
}
const c=cases[4],z=c.policies[0].z,n=100,N=112
const nodes=c.nodes.map(p=>[(p.lon-113.53)*103083,(p.lat-22.18)*111320])
const t=matrix({nodes,bases},winds[0])
new Int32Array(w.memory.buffer,w.bases(),4).set(z)
for(let k=0;k<4;k++)new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(t[k>>1])
assert(w.searchWeb(n,2,-1)>0)
const plan=z.map((_,k)=>Array.from(new Int32Array(w.memory.buffer,w.routes()+4*n*k,n)).filter(Boolean))
for(const c of cases.filter(c=>c.n===100)){
 const z=c.policies[1].z,nodes=c.nodes.map(p=>[(p.lon-113.53)*103083,(p.lat-22.18)*111320])
 new Int32Array(w.memory.buffer,w.bases(),4).set(z)
 new Int32Array(w.memory.buffer,w.layoutsWeb(),4).set(z)
 for(const o of [0,11,29]){
  const t=matrix({nodes,bases},winds[o])
  for(let k=0;k<4;k++)new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(t[k>>1])
  const ub=w.searchWeb(n,2,-1)
  assert(ub>0)
  w.treeWeb(n,100)
  const v=new Float64Array(w.memory.buffer,w.forestWeb(n,1),1)[0]
  const bound=new Float64Array(w.memory.buffer,w.pairedWeb(n,1,90),1)[0]
  const improved=w.jointWeb(n,o)
  const result=z.map((_,k)=>Array.from(new Int32Array(w.memory.buffer,w.routes()+4*n*k,n)).filter(Boolean))
  assert(Math.abs(verify(t,z,result,n)-improved)<1e-7)
  assert(v<=bound&&bound<=improved+1e-7&&improved<=ub+1e-7)
  for(const seed of [-1,23]){
   let lb=0
   for(const d of [8,10,12,14]){
    const ptr=d===8?w.subsetWeb(n,1,seed):w.deepWeb(n,1,seed,d)
    const s=new Float64Array(w.memory.buffer,ptr,1)[0]
    assert(s>=lb-1e-7&&s<=ub+1e-7);lb=s
   }
  }
 }
}
console.log('48 nested projection chains verified')
new Int32Array(w.memory.buffer,w.bases(),4).set(z)
for(let k=0;k<4;k++)new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(t[k>>1])
const a=branch(w,t,z,n,2,plan),b=branch(w,t,z,n,2,a.routes,null,structuredClone(a.state))
const uninterrupted=branch(w,t,z,n,4,plan)
assert(b.resumes===1&&b.bound>=a.bound-1e-7&&Math.abs(b.bound-uninterrupted.bound)<1e-7)
assert.deepEqual(b.state.queue,uninterrupted.state.queue)
assert.equal(b.state.pool.length,uninterrupted.state.pool.length)
console.log('resume OK',a.nodes,b.nodes,b.state.pool.length)
console.log('8-point checks (first three via brute enumeration):',checked)

})().catch(e=>{console.error(e);process.exit(1)})
