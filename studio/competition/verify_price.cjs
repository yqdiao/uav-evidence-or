// Reprice each distinct terminal-supporting multiplier vector for all 48 aircraft/site pairs.
// Uses the original, unmodified kernel on archived data. Does not certify other cut families.
const fs=require('node:fs'),zlib=require('node:zlib'),assert=require('node:assert/strict')
const {createInterface}=require('node:readline')
const root=__dirname+'/../../docs/map/'
const {matrix,screen}=Function(fs.readFileSync(root+'solver_audit.js','utf8')+';return {matrix,screen}')()
const w=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(root+'kernel.wasm')),{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
const {bases,cases,winds}=require('./cases.json')
const n=100,N=112,cache=new Map()
const make=i=>{
 const nodes=cases[i].nodes.map(p=>[(p.lon-113.53)*103083,(p.lat-22.18)*111320].map(v=>Math.round(v*1000)/1000))
 const mats=winds.map(o=>matrix({nodes,bases},o))
 const {rows}=screen(mats,n,[],winds.map(o=>o.p),.5)
 return {mats,zs:rows.map(row=>row.z)}
}
async function run(){
 const stream=fs.createReadStream(process.argv[2]||__dirname+'/transfer.jsonl.gz').pipe(zlib.createGunzip())
 const results=createInterface({input:stream,crlfDelay:Infinity})
 let all=0,unique=0,terminals=0,active='',largest=0
 const seen=new Set()
 for await(const line of results){
  const r=JSON.parse(line)
  if(r.limit!==r.budget)continue
  terminals++
  if(!cache.has(r.index))cache.set(r.index,make(r.index))
  const {mats,zs}=cache.get(r.index)
  assert.deepStrictEqual(r.bp.witness.map(a=>a[0]),zs)
  for(const [o,z,c,coef,d] of r.bp.priceLog){
   all++
   const sig=[r.index,o,...d].join(',')
   if(seen.has(sig+';'+coef.join(',')))continue
   seen.add(sig+';'+coef.join(','));unique++
   if(active!==r.index+'|'+o){
    active=r.index+'|'+o
    const table=new Float64Array(w.memory.buffer,w.matrices(),4*N*N)
    for(let k=0;k<4;k++)table.set(mats[o][k>>1],k*N*N)
   }
   new Int32Array(w.memory.buffer,w.bases(),4).set(z)
   new Float64Array(w.memory.buffer,w.multipliers(),n+4).set(d)
   const obj=w.batteryWeb(n,1,1)
   const alt=new Float64Array(w.memory.buffer,w.cuts(),48)
   const error=Math.max(Math.abs(obj-(c+1e-7+z.reduce((s,h,k)=>s+coef[12*k+h],0))),...coef.map((v,i)=>Math.abs(v-alt[i])))
   assert(error<1e-7)
   largest=Math.max(largest,error)
  }
 }
 assert.equal(terminals,16)
 console.log('Checked eligible deployment sets, origin values and 48 coefficients per distinct pricing input.')
 console.log({terminals,all,unique,largest})
}
run().catch(e=>{console.error(e);process.exit(1)})
