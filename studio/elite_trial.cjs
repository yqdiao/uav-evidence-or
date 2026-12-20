// Run from studio. Baseline read directly from the public release.
const fs=require('fs'),cp=require('child_process'),assert=require('assert/strict')
const [mode,index,seconds='300']=process.argv.slice(2)
const rep=+process.argv[5],cpu=fs.readFileSync('/proc/self/status','utf8').match(/Cpus_allowed_list:\s*(.*)/)[1]
assert.equal(cpu,String((+index+4*(rep-1))%8))
const root=mode==='baseline'?'./baseline/':'./run/'
const read=f=>fs.readFileSync(root+f)
const wasm=read('kernel.wasm'),src=read('solver.js').toString()
const {bases,winds,cases}=JSON.parse(read('cases.json'))
const c=cases.filter(x=>x.n===100)[+index]
const nodes=c.nodes.map(n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
const problem={mode,nodes,bases,winds,lam:.5,pins:[],budget:+seconds}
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
let first=null,area=0,stamp=0,gap=1,trace=[],prev,marks=[15,60,300].filter(x=>x<seconds)
function record(m,budget){
 const {elapsed,lb,ub,dispatch,cuts,complete,z,bp}=m
 console.log(JSON.stringify({first,pdi:area+(budget-stamp)*gap,trace,rep,cpu,mode,index:+index,seed:c.seed,design:c.design,budget,elapsed,lb,ub,gap:ub?100*(1-lb/ub):null,dispatch,cuts,complete,z,bp}))
}
function emit(m){
 if(m.type==='error'||m.type==='infeasible')throw Error(JSON.stringify(m))
 if(prev){assert(m.lb>=prev.lb-1e-8&&(!prev.ub||m.ub<=prev.ub+1e-8))}
 if(m.elapsed>=marks[0])record(prev,marks.shift())
 const now=Math.min(+seconds,m.elapsed)
 area+=(now-stamp)*gap;stamp=now
 if(m.ub!=null&&first===null)first=now
 gap=m.ub!=null?Math.max(0,1-m.lb/m.ub):1
 if(!prev||m.lb!==prev.lb||m.ub!==prev.ub)trace.push([now,m.lb,m.ub])
 prev=m
 if(m.type==='done'){
  const costs=winds.map((w,i)=>verify(matrix(problem,w),m.z,m.solution.plans[i],100))
  assert(Math.abs(risk(costs,winds.map(w=>w.p),problem.lam)-m.ub)<1e-7)
  assert(m.lb<=m.ub+1e-7)
  record(m,+seconds)
 }
}
coordinate(problem).catch(e=>{console.error(e);process.exit(1)})
