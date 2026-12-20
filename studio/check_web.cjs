const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm')
const path=__dirname+'/../docs/map/',src=fs.readFileSync(path+'solver.js','utf8')
const {cases,bases,winds}=JSON.parse(fs.readFileSync(path+'cases.json'))
const wasm=fs.readFileSync(path+'kernel.wasm')
const Worker=require('node:worker_threads').Worker
class Agent{
 constructor(){
  this.worker=new Worker("globalThis.loadLP=()=>require('"+__dirname+"/../docs/map/highs.js')();const {parentPort}=require('node:worker_threads');globalThis.self=globalThis;globalThis.postMessage=x=>parentPort.postMessage(x);parentPort.on('message',data=>self.onmessage({data}));\n"+src,{eval:true})
  this.worker.on('message',data=>this.onmessage({data}));this.worker.on('error',e=>this.onerror(e))
 }
 postMessage(m){this.worker.postMessage(m)}
 terminate(){this.worker.terminate()}
}
async function run(c,pins,lam){
 const nodes=c.nodes.map(n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
 const problem={nodes,bases,winds,lam,pins,budget:pins.length?3:6,keep:true}
 let prev=0,upper=Infinity
 await new Promise((resolve,reject)=>{
  const sandbox={Math,Number,Array,Float64Array,Uint8Array,Infinity,performance,setTimeout,clearTimeout,fetch:async()=>({arrayBuffer:()=>wasm}),Worker:Agent,postMessage:m=>{
   if(m.type==='error')return reject(Error(m.message))
   if(m.type==='infeasible'){assert.deepEqual(pins,[0,1,2,3]);console.log('infeasible',pins);return resolve()}
   assert(m.usedTotal<=120&&m.budget===problem.budget)
   if(problem.resume)assert(m.usedTotal>m.elapsed+4&&m.bp.eliteSize>=1)
   assert(m.lb>=prev-1e-8);prev=m.lb
   if(m.ub!=null){assert(m.ub<=upper+1e-8&&m.ub>=m.lb-1e-8);upper=m.ub}
   if(m.type==='done'){
    console.log(c.n,pins,m.feasible,m.lb,m.ub,m.cuts,m.complete,m.dispatch)
    assert(m.solution&&m.cuts&&m.solution.plans.length===30&&pins.every(k=>m.z.includes(k)))
    if(!pins.length){
     assert.equal(m.feasible,c.feasible)
     if(!problem.resume){
      problem.resume=true;problem.budget=3
      setImmediate(()=>sandbox.coordinate(problem).catch(reject))
      return
     }
     assert(m.bp.resumes>0&&m.bp.lps>0)
    }
    resolve()
   }
  }}
  sandbox.coordinate=Function("Worker","fetch","postMessage",src+";return coordinate")(Agent,sandbox.fetch,sandbox.postMessage)
  sandbox.coordinate(problem).catch(reject)
 })
}
;(async()=>{for(const [i,p,l] of [[4,[],.5],[4,[1,3,5,10],.5],[0,[0,1,2,3],0],[2,[3,9],0]])await run(cases[i],p,l)})()
