// Post-run conditional diagnostic. One set of dual potentials per wind,
// identical at every width. Base = shared forest/screen rows for the whole master.
'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict'),zlib=require('node:zlib')
const {bases,cases,winds}=require('./cases.json'),starts=require('./start.json')
const {matrix,screen,risk}=Function(fs.readFileSync(__dirname+'/../../docs/map/deficit_solver.js','utf8')+';return {matrix,screen,risk}')()
const w=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(__dirname+'/kernel.wasm')),{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
const ints=(key,size)=>new Int32Array(w.memory.buffer,w[key](),size)
const n=100,N=112,p=winds.map(o=>o.p)
const outputs=[],diagnostics=[]
for(const [index,c] of cases.entries()){
 const z=starts[index].z
 const nodes=c.nodes.map(pt=>[(pt.lon-113.53)*103083,(pt.lat-22.18)*111320].map(x=>Math.round(x*1000)/1000))
 const mats=winds.map(o=>matrix({nodes,bases},o))
 const {rows}=screen(mats,n,[],p,.5)
 const size=rows.length,flat=Int32Array.from(rows.flatMap(r=>r.z))
 assert(size>0&&size<=2970)
 for(const [o,t] of mats.entries()){
  ints('bases',4).set(z)
  for(let k=0;k<4;k++)new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(t[k>>1])
  ints('layoutsWeb',flat.length).set(flat)
  w.treeWeb(n,180)
  w.forestWeb(n,size)
  const base=new Float64Array(w.memory.buffer,w.pairedWeb(n,size,100),size).slice()
  const old=new Float64Array(w.memory.buffer,w.supportWeb(n,size),size).slice()
  const extra=new Float64Array(w.memory.buffer,w.deficitWeb(n,size),size).slice()
  for(const [j,row] of rows.entries()){
   if(o===0){row.old=[];row.extra=[]}
   row.low[o]=Math.max(row.low[o],base[j])
   row.old[o]=Math.max(row.low[o],old[j])
   row.extra[o]=Math.max(row.low[o],extra[j])
   assert(row.extra[o]+1e-9>=row.old[o]&&Number.isFinite(row.extra[o]))
   if(row.z.join()===z.join())assert(row.extra[o]<=starts[index].loss[o]+1e-7)
  }
 }
 for(const r of rows){
  r.F=risk(r.low,p,.5);r.oldF=risk(r.old,p,.5);r.plusF=risk(r.extra,p,.5)
 }
 rows.sort((a,b)=>a.F-b.F)
 const L=rows[0].F,H=1.005*L,D=rows.reduce((s,r)=>s+Math.max(0,H-r.F),0)
 assert(D>0&&H<starts[index].ub)
 const near=rows.filter(r=>r.F<H).length
 const summary=[]
 for(const mode of ['oldF','plusF']){
  let last=L,prior=D
  for(const width of [0,8,16,32,64,128,256,512,1024,size].filter((w,i,a)=>w<=size&&a.indexOf(w)===i)){
   const vals=rows.map((r,i)=>i<width?r[mode]:r.F)
   const lb=Math.min(...vals)
   const d=vals.reduce((s,x)=>s+Math.max(0,H-x),0)
   assert(last<=lb+1e-8&&lb<=starts[index].ub+1e-7&&d<=prior+1e-7)
   assert(Math.abs(H-lb)<1e-8||((d===0)===(lb>=H)))
   last=lb;prior=d
   const out={index,seed:c.seed,design:c.design,mode,width:width===size?'all':width,
    rows:size,initialActive:near,active:vals.filter(x=>x<H).length,lb0:L,lb,H,D0:D,D:d,eliminated:100*(1-d/D),relativeLB:100*(lb/L-1)}
   summary.push(out);outputs.push(out)
  }
 }
 diagnostics.push({sha:c.sha,z,risks:rows.map(r=>[r.z,r.F,r.oldF,r.plusF])})
 console.log(c.design,c.seed,near,summary.slice(-1)[0].relativeLB.toFixed(4))
}
const dir=process.argv[2]||__dirname
fs.mkdirSync(dir,{recursive:true})
const keys=Object.keys(outputs[0])
fs.writeFileSync(dir+'/frontier.csv',[keys.join(','),...outputs.map(r=>keys.map(k=>r[k]).join(','))].join('\n')+'\n')
fs.writeFileSync(dir+'/frontier.json.gz',zlib.gzipSync(JSON.stringify(diagnostics)))
