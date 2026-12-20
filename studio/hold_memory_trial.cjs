// Run in a CPU-pinned container staged by memory.sh. No manual continuation.
'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict')
const [mode,indexArg,secondsArg='120',repArg='1']=process.argv.slice(2)
const index=Number(indexArg), budget=Number(secondsArg), rep=Number(repArg)
assert(budget>0&&budget<=120,'Budget must be positive and at most 120 seconds')
assert(['legacy','full','static','blind','quota'].includes(mode))
assert(Number.isInteger(index)&&index>=0&&index<8&&[1,2].includes(rep))
const cpu=fs.readFileSync('/proc/self/status','utf8').match(/Cpus_allowed_list:\s*(.*)/)[1]
assert.equal(cpu,String((index+4*(rep-1))%8))
const read=f=>fs.readFileSync('./run/'+f)
const wasm=read('kernel.wasm'),src=read('solver.js').toString()
const {bases,winds,cases}=JSON.parse(read('cases.json'))
const c=cases.filter(x=>x.n===100)[index]
const nodes=c.nodes.map(n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
const problem={mode,nodes,bases,winds,lam:.5,pins:[],budget}
const Worker=require('node:worker_threads').Worker
class Agent{
 constructor(){
  this.worker=new Worker("globalThis.loadLP=()=>require('./run/highs.js')();const {parentPort}=require('node:worker_threads');globalThis.self=globalThis;globalThis.postMessage=x=>parentPort.postMessage(x);parentPort.on('message',data=>self.onmessage({data}));\n"+src,{eval:true})
  this.worker.on('message',data=>this.onmessage({data}));this.worker.on('error',e=>this.onerror(e))
 }
 postMessage(m){this.worker.postMessage(m)}
 terminate(){this.worker.terminate()}
}
const {coordinate,verify,matrix,risk}=Function('Worker','fetch','postMessage',src+';return {coordinate,verify,matrix,risk}')(Agent,async()=>({arrayBuffer:()=>wasm}),emit)
let first=null,area=0,stamp=0,gap=1,prev
const trace=[],marks=[15,60].filter(t=>t<budget)
function record(t,terminal={}){
 assert(prev&&prev.elapsed<=t)
 const {elapsed,lb,ub,dispatch,cuts,complete,z,bp}=prev
 console.log(JSON.stringify({first,pdi:area+(t-stamp)*gap,trace,rep,cpu,mode,index,seed:c.seed,design:c.design,budget:t,
   elapsed,lb,ub,gap:ub==null?null:100*gap,dispatch,cuts,complete,z,bp,...terminal}))
}
function emit(m){
 const callback=(performance.now()-start)/1000
 if(m.type==='error'||m.type==='infeasible')throw Error(JSON.stringify(m))
 const now=m.elapsed
 assert(now>=stamp&&Number.isFinite(now))
 if(prev)assert(m.lb>=prev.lb-1e-8&&(prev.ub==null||m.ub<=prev.ub+1e-8))
 // Never give credit for an update beyond the checkpoint, even on timer jitter.
 while(marks.length&&marks[0]<now)record(marks.shift())
 if(now<=budget){
  area+=(now-stamp)*gap;stamp=now
  if(m.ub!=null&&first===null)first=now
  gap=m.ub==null?1:Math.max(0,1-m.lb/m.ub)
  if(!prev||m.lb!==prev.lb||m.ub!==prev.ub)trace.push([now,m.lb,m.ub])
  // Unlike Web Worker messages the in-process callback receives mutable bp.
  prev={...m,bp:{...m.bp}}
 }
 if(m.type==='done'){
  const costs=winds.map((w,i)=>verify(matrix(problem,w),m.z,m.solution.plans[i],100))
  assert(Math.abs(risk(costs,winds.map(w=>w.p),problem.lam)-m.ub)<1e-7)
  assert(m.lb<=m.ub+1e-7)
  while(marks.length)record(marks.shift())
  record(budget,{finished:now,callback,verifiedUB:m.ub})
 }
}
const start=performance.now()
coordinate(problem).catch(e=>{console.error(e);process.exit(1)})
