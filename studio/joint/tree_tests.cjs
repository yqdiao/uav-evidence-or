'use strict'
// Run with node studio/joint/tree_tests.cjs. Only a prior study layout is used.
const fs=require('node:fs'),assert=require('node:assert/strict')
const {replayTree}=require('./proof_tree.cjs')
const {cases,bases,winds}=require('../deficit/cases.json')
const [{z,plans}]=require('../deficit/start.json')
const source=fs.readFileSync(__dirname+'/../../docs/map/deficit_solver.js','utf8')
const extract=code=>Function(code+';return matrix')()
const matrix=extract(source),n=100,N=n+12
const nodes=cases[0].nodes.map(g=>[(g.lon-113.53)*103083,(g.lat-22.18)*111320]
 .map(v=>Math.round(v*1000)/1000))
const t=matrix({nodes,bases},winds[0])
const kernel=new WebAssembly.Module(fs.readFileSync(__dirname+'/kernel.wasm'))
const w=new WebAssembly.Instance(kernel,{wasi_snapshot_preview1:{random_get(){return 0}}}).exports
w._initialize?.()
function load(matrices){
 new Int32Array(w.memory.buffer,w.bases(),4).set(z)
 for(let k=0;k<4;k++)
  new Float64Array(w.memory.buffer,w.matrices()+8*k*N*N,N*N).set(matrices[k>>1])
}
load(t)
const row={dual:Array(n).fill(.001),beta:[.01,.01,.01,.01],gamma:Array(n).fill(.0003),
 charges:[[0,1,2,.001]],quints:[[1,2,3,4,5,.001]],cap:100,ng:true}
const args={w,t,z,n,bound:0}
const one=(split,overrides={})=>[{split,rounds:[{...row,...overrides}]}]
let split
for(let i=0;i<n;i++){
 const choices=[]
 for(let k=0;k<4;k++){
  const h=n+z[k],d=t[k>>1]
  if(d[h*N+i]+d[i*N+h]<(k<2?14.4:9.6))choices.push(k*n+i)
 }
 if(choices.length>1){split=choices[0];break}
}
assert(Number.isInteger(split))
const root=replayTree({...args,proof:one(split)})
assert.equal(root.pending,2)
const finish=one(-1,{ng:false})
const child=replayTree({...args,prior:root,proof:finish})
assert.equal(child.pending,1)
const last=replayTree({...args,prior:child,proof:finish})
assert.equal(last.pending,0)
assert(last.frontier>0&&last.frontier===last.closed)
// Same triple rows and column prices, with the five-site penalty removed.
const noQuints=replayTree({...args,proof:one(split,{quints:[]})})
assert(Math.abs(noQuints.frontier-root.frontier-.002)<1e-10)
let rejected=0
function reject(changes,reason){
 assert.throws(()=>replayTree({...args,proof:finish,...changes}),reason)
 rejected++
}
reject({prior:last},/all leaves closed/)
reject({prior:{...root}},/wrong tree continuation/)
reject({prior:root,bound:10},/exceeds replayed frontier/)
reject({prior:root,proof:one(split)},/invalid branch/)
reject({prior:child,proof:one(split)},/empty negative branch/)
reject({proof:one(4*n)},/invalid branch/)
reject({proof:[]},/missing branch nodes/)
reject({proof:[{split:-1,rounds:[]}]},/missing pricing rounds/)
reject({bound:NaN},/invalid reported/)
reject({bound:Infinity},/invalid reported/)
for(const [change,reason] of [
 [{cap:8001},/pricing budget/],[{cap:0},/pricing budget/],
 [{beta:[1,0,0,0]},/multiplier budget/],[{gamma:Array(n).fill(.001)},/multiplier budget/],
 [{gamma:[-1]},/multiplier count/],[{dual:Array(n).fill(Infinity)},/invalid multiplier/],
 [{charges:[[1,1,3,.01]]},/subset row/],[{charges:[[1,2,3,-1]]},/invalid multiplier/],
 [{charges:Array(5).fill([1,2,3,.1])},/row count/],
 [{quints:[[1,2,3,4,5,-1]]},/invalid multiplier/],[{quints:[[1,2,3,4,n,0]]},/subset row/],
 [{ng:1},/ng flag/],[{pairs:[[2,4,1]]},/unsupported pair/]
])reject({proof:one(split,change)},reason)
const other=matrix({nodes,bases},winds[1])
reject({t:other},/flight-time matrix/)
load(other)
reject({prior:root,t:other},/different wind/)
load(t)
console.log('PASS assignment split, both closed leaves, five-site correction and',rejected,'rejections')

// Capture pricing requests from the frozen deficit baseline in memory. The
// replay sees only numerical multipliers and split decisions after JSON I/O.
async function compare(){
 const engine=await require('../../docs/map/highs.js')()
 const recorded=[]
 const instrumented=source
  .replace('let {bound,can}=queue.pop();nodes++',
   'let {bound,can}=queue.pop();nodes++;const rec={rounds:[],split:-1};recorded.push(rec)')
  .replace('const charges=warm?[]:lp.charges',
   'const charges=warm?[]:lp.charges;rec.rounds.push({dual:Array.from(dual),charges,'+
   'beta:Array.from(warm?initial.slice(n):lp.beta),gamma:warm?[]:Array.from(lp.gamma),'+
   'cap:1200,ng:!saved&&r===0&&nodes===1})')
  .replace('const yes=can.slice(),no=can.slice()',
   'rec.split=pos;const yes=can.slice(),no=can.slice()')
 const branch=Function('engine','recorded',instrumented+';lpEngine=engine;return branch')(engine,recorded)
 let saved,prior
 for(let run=0;run<2;run++){
  recorded.length=0
  const warm=run?null:Array(n).fill(.01).concat([.01,.01,.01,.04])
  const original=branch(w,t,z,n,2,plans[0],warm,saved)
  saved=original.state
  prior=replayTree({w,t,z,n,prior,proof:JSON.parse(JSON.stringify(recorded)),bound:original.bound})
  assert(Math.abs(original.bound-prior.frontier)<1e-9)
  assert.equal(prior.pending,saved.queue.length)
 }
 console.log('PASS prior solver LP pricing replay and resumption, final frontier',prior.frontier)
}
compare().catch(e=>{console.error(e);process.exitCode=1})
