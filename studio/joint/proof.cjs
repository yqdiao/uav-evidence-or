// Independent endpoint reconstruction. Dispatch decisions and LP objective values
// are never needed. The release WASM provides the numerical pricing primitives.
'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict')
const {gunzipSync}=require('node:zlib'),{createHash}=require('node:crypto'),path=require('node:path')
const {replayTree}=require('./proof_tree.cjs')
const hold=process.argv.includes('--hold')
const {cases,bases,winds}=require(hold?'./hold/cases.json':'./cases.json')
const common=require(hold?'./hold/start.json':'./start.json')
const modes=hold?['joint','reserve','staticJ']:['deficit','joint','staticJ']
const {screen,matrix}=Function(fs.readFileSync(__dirname+'/../../docs/map/joint_solver.js','utf8')+';return {screen,matrix}')()
const {readFileSync:read}=fs,sha=b=>createHash('sha256').update(b).digest('hex')
const bin=read(__dirname+'/kernel.wasm'),mod=new WebAssembly.Module(bin)
const w=new WebAssembly.Instance(mod,{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
const n=100,N=112,p=winds.map(w=>w.p)
const f=(fn,len)=>new Float64Array(w.memory.buffer,w[fn](),len)
const ints=(fn,len)=>new Int32Array(w.memory.buffer,w[fn](),len)
const vec=(ptr,len)=>new Float64Array(w.memory.buffer,ptr,len).slice()
const sum=a=>a.reduce((x,y)=>x+y,0)
function risk(x,lam=.5){
 let mean=0,tail=0,mass=500
 for(const i of x.keys())mean+=x[i]*p[i]
 for(const o of Array.from(x.keys()).sort((i,j)=>x[j]-x[i])){
  let units=Math.min(mass,Math.round(5000*p[o]))
  tail+=units*x[o];mass-=units
  if(!mass)break
 }
 assert.equal(mass,0)
 return mean+lam*tail/500
}
assert.equal(winds.length,30)
assert(p.every(x=>x>0&&Math.abs(5000*x-Math.round(5000*x))<1e-9))
assert.equal(sum(p.map(x=>Math.round(x*5000))),5000)
const int=(i,s)=>Number.isInteger(i)&&i>=0&&i<s
function prepare(index,live=null){
 const lam=live?.lam??.5
 const metric=x=>risk(x,lam)
 if(!live)assert(int(index,8))
 const c=live||cases[index],nodes=live?live.nodes:c.nodes.map(q=>[(q.lon-113.53)*103083,(q.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
 const mats=winds.map(o=>matrix({nodes,bases},o)),{rows}=screen(mats,n,live?.pins||[],p,lam)
 const all=Int32Array.from(rows.flatMap(r=>r.z))
 function set(o,z){
  ints('bases',4).set(z)
  const mat=f('matrices',4*N*N)
  for(let k=0;k<4;k++)mat.set(mats[o][k>>1],k*N*N)
 }
 // All keys include the wind, and the lifetime of this cache is one layout.
 const cache=new Map()
 function reusable(key,fn){
  let x=cache.get(key)
  if(!x){
   x=fn()
   if(cache.size>=3200)cache.delete(cache.keys().next().value)
   cache.set(key,x)
  }
  return x
 }
 const layouts=ids=>{
  if(!ids)return all
  assert(Array.isArray(ids)&&ids.length>0&&ids.length<=64&&new Set(ids).size===ids.length&&ids.every(i=>int(i,rows.length)))
  return Int32Array.from(ids.flatMap(i=>rows[i].z))
 }
 function replay(r,events){
  assert.equal(c.sha,r.sha);assert.equal(c.seed,r.seed);assert.equal(c.design,r.design)
  if(!live)assert.equal(r.initial.digest,common[index].digest)
  assert.equal(rows.length,r.bp.rows);assert.equal(events.length,r.proofEvents)
  assert((live?['joint','staticJ','reserve']:modes).includes(r.mode))
  const low=rows.map(row=>Float64Array.from(row.low)),saved=new Map()
  const tally={trees:0,jointCalls:0,subsets:0,cutValid:0,nodes:0,prices:0,splits:0,resumes:0}
  // Recompute the bound under deletion of one family, freezing all others.
  // A price multiplier obtained elsewhere remains a legal multiplier.
  const families=['base','broadcast','local','projection','price','branch']
  const contributions=Object.fromEntries(families.map(f=>[f,rows.map(()=>new Float64Array(p.length))]))
  const merge=(family,o,values,ids)=>{
   const group=contributions[family]
   assert.equal(values.length,ids?ids.length:rows.length)
   for(let l=0;l<values.length;l++){
    const j=ids?ids[l]:l,v=values[l]
    assert(Number.isFinite(v)&&Math.abs(v)<1e6)
    if(v>low[j][o])low[j][o]=v
    if(v>group[j][o])group[j][o]=v
   }
  }
  for(const ev of events){
   const [type,o,i,d,a,b]=ev
   assert(int(o,winds.length)&&int(i,rows.length))
   const z=rows[i].z
   if(type==='t'){
    assert([180,240].includes(d)&&typeof b==='boolean')
    assert(!b||r.mode!=='deficit')
    const front=layouts(a)
    const target=JSON.stringify([o,i,d])
    function potential(){
     set(o,z);w.treeWeb(n,d)
    }
    const base=reusable('tree'+target,()=>{
     potential();ints('layoutsWeb',all.length).set(all);w.forestWeb(n,rows.length)
     return vec(w.pairedWeb(n,rows.length,100),rows.length)
    })
    merge('base',o,base)
    // With count zero pairedWeb rebuilds the optimal potentials but prices no rows.
    // On a fresh local or broadcast key initialise all state before each call.
    if(b){
     const alt=reusable('joint'+target,()=>{
      potential();w.pairedWeb(n,0,100)
      ints('layoutsWeb',all.length).set(all)
      return vec(w.broadcastWeb(n,rows.length),rows.length)
     })
     merge('broadcast',o,alt);tally.jointCalls++
    }
    const local=reusable('local'+target+JSON.stringify(a),()=>{
     potential();w.pairedWeb(n,0,100)
     ints('layoutsWeb',front.length).set(front)
     return vec(w.deficitWeb(n,a.length),a.length)
    })
    merge('local',o,local,a);tally.trees++
   }else if(type==='s'){
    assert([10,12,14].includes(d)&&Number.isInteger(a)&&a>=-1&&a<n)
    assert(d===10?b===null:Array.isArray(b)&&b.length<=16)
    const mat=layouts(b)
    const v=reusable(JSON.stringify([type,o,d,a,b]),()=>{
     set(o,z);ints('layoutsWeb',mat.length).set(mat)
     return vec(w.deepWeb(n,mat.length/4,a,d),mat.length/4)
    })
    merge('projection',o,v,b);tally.subsets++
   }else if(type==='p'){
    assert(d.length===104&&d.every(v=>Number.isFinite(v)&&Math.abs(v)<1e4))
    assert(d.slice(n).every(x=>x>=0)&&Math.abs(sum(d.slice(n))-.07)<1e-10)
    // Reprice *all* homes at the saved multipliers. A one-round call has no update.
    const v=reusable(JSON.stringify([type,o,d]),()=>{
     set(o,z);f('multipliers',104).set(d);w.batteryWeb(n,1,1)
     const c=f('cuts',48),off=sum(d.slice(0,n))-1e-7
     const val=new Float64Array(rows.length)
     for(let j=0;j<rows.length;j++){
      const [l,m,h,k]=rows[j].z
      val[j]=off+Math.max(c[l]+c[m+12],c[m]+c[l+12])+Math.max(c[h+24]+c[k+36],c[k+24]+c[h+36])
     }
     return val
    })
    merge('price',o,v);tally.cutValid++
   }else if(type==='b'){
    set(o,z)
    const key=o+'|'+i,prior=saved.get(key)
    const state=replayTree({w,t:mats[o],z,n,prior,proof:a,bound:d})
    saved.set(key,state)
    if(prior)tally.resumes++
    for(const node of a){tally.nodes++;tally.prices+=4*node.rounds.length;tally.splits+=+(node.split!==-1)}
    merge('branch',o,[d],[i])
   }else throw Error('unknown bound update')
  }
  for(const [key,val] of Object.entries(tally))assert.equal(val,r.bp[key],key)
  const vector=low.map(metric),lb=Math.min(...vector),lbIndex=vector.indexOf(lb)
  const incumbent=rows.findIndex(a=>a.z.join()===r.z.join())
  assert(incumbent>=0&&low[incumbent].every((x,o)=>x<=r.loss[o]+1e-7))
  assert(Math.abs(lb-r.lb)<=1e-8,'LB mismatch '+lb+' '+r.lb)
  assert(lb<=r.ub+1e-7&&Math.abs(100*(1-lb/r.ub)-r.gap)<1e-6)
  const without={}
  let rebuilt=Infinity,initial=Infinity
  for(const f of families)without[f]=Infinity
  for(let j=0;j<rows.length;j++){
   const start=rows[j].low
   initial=Math.min(initial,metric(start))
   const stack=families.map(f=>contributions[f][j])
   const hi=Float64Array.from(start),second=hi.slice(),key=new Int8Array(p.length).fill(-1)
   for(let k=0;k<stack.length;k++)for(let o=0;o<p.length;o++){
    const y=stack[k][o]
    if(y>hi[o]){second[o]=hi[o];hi[o]=y;key[o]=k}
    else if(y>second[o])second[o]=y
   }
   rebuilt=Math.min(rebuilt,metric(hi))
   for(let k=0;k<families.length;k++){
    const f=families[k]
    let v=vector[j]
    if(key.includes(k)){
     const vals=hi.slice()
     for(let o=0;o<p.length;o++)if(key[o]===k)vals[o]=second[o]
     v=metric(vals)
    }
    without[f]=Math.min(without[f],v)
   }
  }
  assert(Math.abs(rebuilt-lb)<1e-9&&Math.abs(initial-r.initial.lb)<1e-8)
  for(const v of Object.values(without))assert(v>=initial-1e-9&&v<=lb+1e-9)
  return {lb,lbIndex,signedError:lb-r.lb,rows:rows.length,events:events.length,...tally,initial,without}
 }
 return replay
}
module.exports={prepare}
if(require.main===module){
 const [root='.',indices='0,1,2,3,4,5,6,7',max='120',tag='all']=process.argv.slice(2).filter(x=>x!=='--hold'&&x!=='--only120')
 let archive=null
 if(fs.existsSync(path.join(root,'records.jsonl.gz'))){
  const lines=gunzipSync(read(path.join(root,'records.jsonl.gz'))).toString().trimEnd().split('\n')
  archive=new Map()
  for(const line of lines)if(line.includes('"proofEvents":')){
   const r=JSON.parse(line),key=[r.mode,r.limit,r.rep,r.index].join('-')
   assert(!archive.has(key));archive.set(key,r)
  }
 }
 for(const index of indices.split(',').map(Number)){
  const replay=prepare(index)
  for(const budget of (hold?[15]:[15,60,120]))if(budget<=Number(max)&&(!process.argv.includes('--only120')||budget===120))
   for(const rep of [1,2,3])for(const mode of modes){
    const id=[mode,budget,rep,index].join('-')
    if(tag!=='all'&&tag!==id)continue
    const r=archive?archive.get(id):JSON.parse(read(path.join(root,'log',id),'utf8').trimEnd().split('\n').pop())
    assert(r&&[r.mode,r.limit,r.rep,r.index].join('-')===id)
    const compressed=read(path.join(root,'evidence',id+'.json.gz'))
    const result=replay(r,JSON.parse(gunzipSync(compressed)))
    console.log(JSON.stringify({id,sha:sha(compressed),...result}))
   }
 }
}
