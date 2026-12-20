// Allocations, aircraft labels, orders and wind-specific feasibility are frozen before comparing policies.
'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict'),crypto=require('node:crypto')
const root=__dirname+'/../../../docs/map/'
const {matrix,screen,verify,risk}=Function(fs.readFileSync(root+'solver_audit.js','utf8')+';return {matrix,screen,verify,risk}')()
const mod=new WebAssembly.Module(fs.readFileSync(root+'kernel.wasm'))
const {cases,bases,winds}=require('./cases.json'),p=winds.map(w=>w.p),n=100,N=n+12
const start=cases.map(c=>{
 const w=new WebAssembly.Instance(mod,{wasi_snapshot_preview1:{random_get(ptr,len){new Uint8Array(w.memory.buffer,ptr,len).fill(31);return 0}}}).exports
 w._initialize?.()
 const nodes=c.nodes.map(n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
 const mats=winds.map(o=>matrix({nodes,bases},o))
 const {rows}=screen(mats,n,[],p,.5),score=r=>r.prior+.8*r.bound
 const z=rows.reduce((a,b)=>score(a)<=score(b)?a:b).z
 const plans=[],loss=[]
 for(const [o,t] of mats.entries()){
  new Int32Array(w.memory.buffer,w.bases(),4).set(z)
  for(let k=0;k<4;k++)new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(t[k>>1])
  const cost=w.searchWeb(n,4,-1)
  const routes=z.map((_,k)=>Array.from(new Int32Array(w.memory.buffer,w.routes()+4*k*n,n)).filter(Boolean))
  assert(Number.isFinite(cost)&&cost>=0&&Math.abs(verify(t,z,routes,n)-cost)<1e-7)
  plans[o]=routes;loss[o]=verify(t,z,routes,n)
 }
 const v={sha:c.sha,z,plans,loss,ub:risk(loss,p,.5),lb:Math.min(...rows.map(x=>x.bound))}
 return {...v,digest:crypto.createHash('sha256').update(JSON.stringify(v)).digest('hex')}
})
const path=__dirname+'/start.json',body=JSON.stringify(start)
if(fs.existsSync(path))assert.equal(fs.readFileSync(path,'utf8'),body)
else fs.writeFileSync(path,body)
console.log('Initial routes verified',start.length,crypto.createHash('sha256').update(body).digest('hex'))
