// Exercise the public worker through the same postMessage interface as the map.
// No prebuilt initial deployment, external server or paid API.
'use strict'
const {Worker}=require('node:worker_threads'),fs=require('node:fs'),path=require('node:path')
const assert=require('node:assert/strict')
const {auditLive}=require('./live.cjs')
const root=path.resolve(__dirname,'../../docs/map')
const [mode='staticJ',budget='10',lam='0']=process.argv.slice(2)
assert(['staticJ','reserve','joint'].includes(mode)&&(+budget>0&&+budget<=120))
assert([0,.5].includes(+lam)&&(mode!=='reserve'||+budget===15))
const name=mode==='reserve'?'reserve':'joint_solver'
const {cases,bases,winds}=require(mode==='reserve'?'./hold/cases.json':'./cases.json')
const c=cases[0]
const nodes=c.nodes.map(n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
const input={mode,budget:+budget,lam:+lam,logProof:true,resume:false,keep:false,nodes,sha:c.sha,bases,winds,
 pins:require(mode==='reserve'?'./hold/start.json':'./start.json')[0].z.slice(0,2)}
const init=`
const fs=require('node:fs')
const path=require('node:path')
const {Worker:Thread,workerData:data,parentPort}=require('node:worker_threads')
globalThis.Worker=class {
 constructor(file){
  if(file.split('?')[0]!==data.name+'.js')throw Error(file)
  this.child=new Thread(data.boot,{eval:true,workerData:data})
  this.child.on('message',v=>this.onmessage({data:v}))
  this.child.on('error',e=>this.onerror(e))
 }
 postMessage(x){this.child.postMessage(x)}
 terminate(){return this.child.terminate()}
}
globalThis.self=globalThis
globalThis.loadLP=()=>require(path.join(data.root,'highs.js'))()
globalThis.postMessage=x=>parentPort.postMessage(x)
globalThis.fetch=async file=>{
 if(file.split('?')[0]!=='joint.wasm')throw Error(file)
 return {arrayBuffer:async()=>fs.readFileSync(path.join(data.root,'joint.wasm'))}
}
parentPort.on('message',v=>self.onmessage({data:v}))
`
const boot=init+fs.readFileSync(path.join(root,name+'.js'),'utf8')
const agent=new Worker(boot,{eval:true,workerData:{boot,name,root}})
const events=[]
agent.on('message',m=>{
 assert(['step','done'].includes(m.type),JSON.stringify(m).slice(0,80))
 const {proof,solution,...progress}=m
 progress.gap=m.ub==null?null:Math.max(0,1-m.lb/m.ub)
 events.push(progress)
 if(m.type!=='done')return
 agent.terminate()
 const log=JSON.parse(JSON.stringify({input,events,result:solution,pricingProof:proof,priorRounds:[]}))
 const r=auditLive(log)
 console.log('PASS',r.mode,'pins',r.pinnedBases,'events',r.verifiedEvents,'elapsed',r.elapsedSeconds,
  'LB error',r.lbError,'gap',r.reportedGapPercent)
 assert.throws(()=>auditLive({...log,pricingProof:null}))
 assert.throws(()=>auditLive({...log,pricingProof:log.pricingProof.slice(1)}))
 assert.throws(()=>auditLive({...log,input:{...log.input,lam:1}}))
 assert.throws(()=>auditLive({...log,input:{...log.input,pins:[99]}}))
})
agent.postMessage({problem:input})
