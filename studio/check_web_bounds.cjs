// Independently enumerate all signed orders of 6 targets and all partitions.
const fs=require('fs'),assert=require('assert/strict')
const root=__dirname+'/../docs/map/'
const {winds,bases,cases}=require(root+'cases.json')
const {matrix,verify,smallDuties,branch}=Function(fs.readFileSync(root+'solver.js','utf8')+';return {matrix,verify,smallDuties,branch}')()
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
let checked=0
for(const c of cases.filter(c=>c.n===10))for(const o of [0,11,29]){
 const n=6,N=n+12,z=c.policies[0].z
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
 const opt=brute(t,z,n)
 const seed=smallDuties(t,z,n,can)
 assert(Math.abs(opt-verify(t,z,seed.routes,n))<1e-8)
 const res=branch(w,t,z,n,3,seed.routes)
 assert(Math.abs(opt-res.bound)<1e-7)
 w.treeWeb(n,180)
 const ptr=w.forestWeb(n,1)
 assert(new Float64Array(w.memory.buffer,ptr,1)[0]<=opt+1e-8)
 checked++
}
console.log('independent enumeration passed:',checked)
