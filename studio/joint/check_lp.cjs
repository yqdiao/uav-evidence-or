'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs')
const {replayTree}=require('./proof_tree.cjs')
const {cases,bases,winds}=require('../deficit/cases.json')
const {plans,z}=require('../deficit/start.json')[0]
const {matrix,branch,loadMaster,quintRows,master,verify,smallDuties}=Function('loadLP',fs.readFileSync(__dirname+'/../../docs/map/joint_solver.js','utf8')+';return {matrix,branch,loadMaster,quintRows,master,verify,smallDuties}')(()=>require('../../docs/map/highs.js')())
const w=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(__dirname+'/kernel.wasm')),{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
function prepare(n,o){
 const N=n+12
 const nodes=cases[0].nodes.slice(0,n).map(q=>[(q.lon-113.53)*103083,(q.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
 const t=matrix({nodes,bases},winds[o])
 for(let k=0;k<4;k++)new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(t[k>>1])
 new Int32Array(w.memory.buffer,w.bases(),4).set(z)
 return t
}
async function run(){
 globalThis.loadLP=()=>require('../../docs/map/highs.js')()
 await loadMaster()
 // Odd cycle is a fractional cover; adding a five-target row excludes its half-edges.
 const cycle=Array.from({length:5},(_,i)=>({path:[-1-i,1+(i+1)%5]}))
 assert.ok(quintRows(cycle,[.5,.5,.5,.5,.5],5).length)
 const t=prepare(100,0)
 for(const mode of ['joint','staticJ','deficit']){
  let saved,prior
  w.batteryWeb(100,2,0)
  const dual=new Float64Array(w.memory.buffer,w.multipliers(),104).slice()
  for(let j=0;j<2;j++){
   const r=branch(w,t,z,100,2,plans[0],dual,saved,true,true,mode,true)
   prior=replayTree({w,t,z,n:100,prior,proof:JSON.parse(JSON.stringify(r.certificate)),bound:r.bound})
   saved=r.state
   assert.ok(Math.abs(prior.frontier-r.bound)<1e-7)
   assert.equal(prior.pending,saved.queue.length)
   assert.ok(r.bound<=verify(t,z,r.routes,100)+1e-8)
   console.log(mode,j,r.lps,r.nodes,r.lpLift,r.lpCuts,prior.pending,prior.frontier)
  }
 }
 for(const o of [0,7,17,29]){
  const n=8,m=prepare(n,o)
  const plan=plans[o].map(route=>route.filter(i=>Math.abs(i)<=n).map(i=>-Math.abs(i)))
  const b=branch(w,m,z,n,4,plan,null,undefined,true,true,'joint',true)
  const s=replayTree({w,t:m,z,n,proof:b.certificate,bound:0})
  const opt=verify(m,z,b.routes,n)
  assert(s.frontier<=opt+1e-7)
  console.log('small',o,b.lpCuts,b.lpLift,s.frontier,opt)
 }
}
run().catch(e=>{console.error(e);process.exit(1)})
