// Development samples only: never use current evaluation layouts for tuning.
const fs=require('node:fs'),assert=require('node:assert/strict')
const {cases,bases,winds}=require('../competition/cases.json')
const {matrix,smallDuties,screen,verify}=Function(
 fs.readFileSync(__dirname+'/../../docs/map/solver_audit.js','utf8')+';return {matrix,smallDuties,screen,verify}')()
const w=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(__dirname+'/kernel.wasm')),{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
const f=(key,len)=>new Float64Array(w.memory.buffer,w[key](),len)
const ints=(key,len)=>new Int32Array(w.memory.buffer,w[key](),len)
let timingsAll=[],stronger={random:0,cluster:0},tot={random:0,cluster:0};let checked=0,smallImproved=0,timings=[]
const samples={random:[],cluster:[]},changes={random:[],cluster:[]}
for(const n of [8,100])for(const [idx,c] of cases.entries())for(const o of [0,11,29]){
 const N=n+12
 const nodes=Array.from({length:n},(_,i)=>c.nodes[n===8?12*i:i]).map(p=>[(p.lon-113.53)*103083,(p.lat-22.18)*111320])
 const t=matrix({nodes,bases},winds[o])
 const {rows}=screen([t],n,[],[1],0)
 rows.sort((a,b)=>a.bound-b.bound)
 const zs=n===8?[0,.2,.5,.9].map(x=>rows[Math.floor(x*rows.length)].z):rows.slice(0,16).map(a=>a.z)
 const len=zs.length
 for(let k=0;k<4;k++)f('matrices',4*N*N).set(t[k>>1],k*N*N)
 ints('bases',4).set(zs[0])
 w.treeWeb(n,180); ints('layoutsWeb',4*len).set(zs.flat()); w.forestWeb(n,len)
 const old=new Float64Array(w.memory.buffer,w.pairedWeb(n,len,100),len).slice()
 ints('layoutsWeb',4*len).set(zs.slice().reverse().flat())
 const prior=new Float64Array(w.memory.buffer,w.deficitWeb(n,len),len).slice().reverse()
 const start=performance.now()
 const out=new Float64Array(w.memory.buffer,w.broadcastWeb(n,len),len).slice().reverse()
 if(n===100){
    timings.push(performance.now()-start)
    const all=rows.map(a=>a.z)
    ints('layoutsWeb',4*all.length).set(all.flat())
    const startAll=performance.now()
    const b=new Float64Array(w.memory.buffer,w.broadcastWeb(n,all.length),all.length)
    timingsAll.push([all.length,performance.now()-startAll])
    for(let i=0;i<len;i++)assert(Math.abs(out[i]-b[i])<1e-8)
  }
 for(const [j,z] of zs.entries()){
  assert(Number.isFinite(out[j]))
  if(n===8){
   const can=new Uint8Array(4*n)
   for(let k=0;k<4;k++){
    const h=n+z[k],d=t[k>>1]
    for(let i=0;i<n;i++)can[k*n+i]=+(d[h*N+i]+d[i*N+h]<=(k<2?14.4:9.6)+1e-9)
   }
   const optimum=verify(t,z,smallDuties(t,z,n,can).routes,n)
   assert(Number.isFinite(optimum)&&out[j]<=optimum+1e-8)
   checked++;if(out[j]>prior[j]+1e-9)smallImproved++
  } else {
   const ref=old[j]
   const diff=Math.max(0,out[j]-ref);if(out[j]>prior[j]+1e-8){stronger[c.design]++;tot[c.design]+=out[j]-prior[j]}
   samples[c.design].push(diff/ref)
   changes[c.design].push(diff)
  }
 }
}
const avg=a=>a.reduce((p,q)=>p+q,0)/a.length
console.log({checked,smallImproved,stronger,tot,timingsAll})
for(const key of ['random','cluster'])console.log(key,{rows:samples[key].length,improved:samples[key].filter(r=>r>1e-8).length,relativeGain:avg(samples[key]),absoluteGain:avg(changes[key])})
console.log('16 rows/100 targets med-ms',timings.sort((a,b)=>a-b)[12])
// Independent check against the previous holdout's 240 verified feasible
// scenario plans, using precisely their millimetre coordinate convention.
const archive=__dirname+'/../competition/records.jsonl.gz'
if(fs.existsSync(archive)){
 const lines=require('node:zlib').gunzipSync(fs.readFileSync(archive)).toString().trim().split('\n').map(JSON.parse)
 const set=lines.filter(r=>r.mode==='lift'&&r.budget===120&&r.rep===1)
 assert.equal(set.length,8)
 let count=0,margin=Infinity
 for(const r of set){
  const c=cases[r.index],n=100,N=112
  assert.equal(c.sha,r.sha)
  const nodes=c.nodes.map(p=>[(p.lon-113.53)*103083,(p.lat-22.18)*111320].map(v=>Math.round(1e3*v)/1e3))
  for(const [o,wind] of winds.entries()){
   const t=matrix({nodes,bases},wind)
   for(let k=0;k<4;k++)f('matrices',4*N*N).set(t[k>>1],k*N*N)
   ints('bases',4).set(r.z);ints('layoutsWeb',4).set(r.z)
   w.treeWeb(n,180);w.forestWeb(n,1);w.pairedWeb(n,1,100)
   const cert=new Float64Array(w.memory.buffer,w.broadcastWeb(n,1),1)[0]
   const cost=verify(t,r.z,r.plans[o],n)
   assert(Math.abs(cost-r.loss[o])<1e-7&&cert<=cost+1e-8)
   count++;margin=Math.min(margin,cost-cert)
  }
 }
 console.log({feasiblePlans:count,minimumSlack:margin})
}
