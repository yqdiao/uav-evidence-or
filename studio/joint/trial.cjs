// Node wrapper for the frozen browser worker. All variants start from identical feasible plans.
'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict')
const [mode,indexArg,secArg,repArg]=process.argv.slice(2)
const index=+indexArg,budget=+secArg,rep=+repArg
const slot=[15,60,120].indexOf(budget),modes=['deficit','joint','staticJ']
assert(slot>=0&&modes.includes(mode))
assert([1,2,3].includes(rep)&&Number.isInteger(index)&&index>=0&&index<8)
const position=1+[0,1,2].find(order=>modes[((slot===1?2-order:order)+index+rep-1+slot)%3]===mode)
if(process.argv[6])assert.equal(+process.argv[6],position)
const cpu=fs.readFileSync('/proc/self/status','utf8').match(/Cpus_allowed_list:\s*(.*)/)[1]
assert.equal(cpu,String((index+3*(rep-1)+slot)%8))
const read=f=>fs.readFileSync('./run/'+f)
const wasm=read('kernel.wasm'),src=read('solver.js').toString()
const {bases,winds,cases}=JSON.parse(read('cases.json'))
const c=cases[index],nodes=c.nodes.map(n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
const common=JSON.parse(read('start.json'))[index]
assert.equal(common.sha,c.sha)
const {digest,...payload}=common
assert.equal(require('node:crypto').createHash('sha256').update(JSON.stringify(payload)).digest('hex'),digest)
const effectiveCpu=fs.existsSync('/sys/fs/cgroup/cpuset.cpus.effective')?fs.readFileSync('/sys/fs/cgroup/cpuset.cpus.effective','utf8').trim():cpu
assert.equal(effectiveCpu,cpu)
const initial={digest:common.digest,lb:common.lb,ub:common.ub}
const problem={mode,common,nodes,bases,winds,lam:.5,pins:[],budget,logProof:true}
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
const history=[],trace=[],marks=[5,15,30,60,90].filter(t=>t<budget)
function record(t,terminal={}){
 assert(prev&&prev.elapsed<=t)
 const {elapsed,lb,ub,dispatch,cuts,complete,z,bp}=prev
 const used=process.cpuUsage(cpu0),cpuSec=(used.system+used.user)/1e6
 console.log(JSON.stringify({initial,effectiveCpu,cpuSec,position,history,limit:budget,sha:c.sha,first,pdi:area+(t-stamp)*gap,trace,rep,cpu,mode,index,seed:c.seed,design:c.design,budget:t,
   elapsed,lb,ub,gap:ub==null?null:100*gap,dispatch,cuts,complete,z,bp,...terminal}))
}
function emit(m){
 let proof
 if(m.type==='done'){
  proof=m.proof
  delete m.proof
  m=structuredClone(m)
 }
 const callback=(performance.now()-start)/1000
 if(m.type==='error'||m.type==='infeasible')throw Error(JSON.stringify(m))
 const now=m.elapsed
 assert(now>=stamp&&Number.isFinite(now))
 if(prev)assert(m.lb>=prev.lb-1e-8&&(prev.ub==null||m.ub<=prev.ub+1e-8))
 // Never give credit for an update beyond the checkpoint, even on timer jitter.
 while(marks.length&&marks[0]<now)record(marks.shift())
 if(now<=budget){
  if(!prev){
   assert.deepEqual(m.z,common.z)
   assert(Math.abs(m.lb-initial.lb)<1e-7&&Math.abs(m.ub-initial.ub)<1e-7)
  }
  const b=m.bp
  history.push([now,b.closed,b.horizon,b.deficit,b.width,b.eligible,b.reclaimed])
  area+=(now-stamp)*gap;stamp=now
  if(m.ub!=null&&first===null)first=now
  gap=m.ub==null?1:Math.max(0,1-m.lb/m.ub)
  if(!prev||m.lb!==prev.lb||m.ub!==prev.ub)trace.push([now,m.lb,m.ub])
  // Unlike Web Worker messages the in-process callback receives mutable bp.
  prev={...m,bp:structuredClone(m.bp)}
 }
 if(m.type==='done'){
  const costs=winds.map((w,i)=>verify(matrix(problem,w),m.z,m.solution.plans[i],100))
  assert(Math.abs(risk(costs,winds.map(w=>w.p),problem.lam)-m.ub)<1e-7)
  assert(m.lb<=m.ub+1e-7)
  while(marks.length)record(marks.shift())
  assert(Array.isArray(proof),'terminal lower-bound evidence missing')
  record(budget,{finished:now,callback,verifiedUB:m.ub,plans:m.solution.plans,loss:costs,proofEvents:proof.length})
  // Evidence compression is outside the timed callback and CPU snapshot.
  const path='/evidence/'+[mode,budget,rep,index].join('-')+'.json.gz'
  const gz=require('node:zlib').gzipSync(JSON.stringify(proof),{level:1})
  fs.writeFileSync(path+'.partial',gz,{flag:'wx'})
  fs.renameSync(path+'.partial',path)
 }
}
const cpu0=process.cpuUsage(),start=performance.now()
coordinate(problem).catch(e=>{console.error(e);process.exit(1)})
