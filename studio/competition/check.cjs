// Cross-deployment checks against complete small-instance dynamic programming.
const fs=require('node:fs'),assert=require('node:assert/strict')
const {cases,bases,winds}=require('./cases.json')
const {matrix,smallDuties,screen,cutAt,directAt,verify}=Function(
 fs.readFileSync(process.argv[2],'utf8')+';return {matrix,smallDuties,screen,cutAt,directAt,verify}')()
const w=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(__dirname+'/enhanced.wasm')),{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
const f=(key,len)=>new Float64Array(w.memory.buffer,w[key](),len)
const ints=(key,len)=>new Int32Array(w.memory.buffer,w[key](),len)
let checks=0,strong=0,swaps=0,larger=0
for(const c of cases)for(const o of [0,11,29]){
 const n=8,N=n+12
 const nodes=Array.from({length:n},(_,i)=>c.nodes[12*i]).map(p=>[(p.lon-113.53)*103083,(p.lat-22.18)*111320])
 const t=matrix({nodes,bases},winds[o])
 const {rows}=screen([t],n,[],[1],0)
 assert(rows.length>4)
 const zs=[0,.2,.5,.9].map(x=>rows[Math.floor(x*rows.length)].z)
 const len=zs.length
 for(let k=0;k<4;k++)f('matrices',4*N*N).set(t[k>>1],k*N*N)
 ints('bases',4).set(zs[0])
 w.treeWeb(n,180); ints('layoutsWeb',4*len).set(zs.flat()); w.forestWeb(n,len)
 const old=new Float64Array(w.memory.buffer,w.pairedWeb(n,len,100),len).slice()
 ints('layoutsWeb',4*len).set(zs.slice().reverse().flat())
 const extra=new Float64Array(w.memory.buffer,w.supportWeb(n,len),len).slice().reverse()
 const cuts=zs.map(z=>{
  ints('bases',4).set(z)
  const val=w.batteryWeb(n,16,0),coef=f('cuts',48).slice(),constant=f('multipliers',n).reduce((a,b)=>a+b,0)
  assert(Math.abs(val-directAt({coef,constant},z))<1e-7)
  return {coef,constant:constant-1e-7}
 })
 for(const [j,z] of zs.entries()){
  const can=new Uint8Array(4*n)
  for(let k=0;k<4;k++){
   const h=n+z[k],d=t[k>>1]
   for(let i=0;i<n;i++)can[k*n+i]=+(d[h*N+i]+d[i*N+h]<=(k<2?14.4:9.6)+1e-9)
  }
  const optimum=verify(t,z,smallDuties(t,z,n,can).routes,n)
  assert(Number.isFinite(optimum)&&old[j]<=optimum+1e-8&&extra[j]<=optimum+1e-8)
  if(extra[j]>old[j]+1e-9)strong++
  checks++
  for(const a of cuts){
   const v=cutAt(a,z),d=directAt(a,z)
   assert(v<=optimum+1e-8&&v>=d-1e-8)
   const [x,y,h,k]=z
   assert(Math.abs(v-Math.max(...[z,[y,x,h,k],[x,y,k,h],[y,x,k,h]].map(b=>directAt(a,b))))<1e-9)
   if(v>d+1e-9)larger++
   swaps++
  }
 }
}
console.log({checks,strong,swaps,larger})
