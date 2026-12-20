'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict')
const p=__dirname+'/../docs/map/',view=fs.readFileSync(p+'view.js','utf8')
const split=Function(view.slice(view.indexOf('function decomposeRisk('),view.indexOf('function renderRisk('))+';return decomposeRisk')()
const {cases,winds}=require(p+'cases.json'),weights=winds.map(w=>w.p)
const solver=Function(fs.readFileSync(p+'solver.js','utf8')+';return risk')()
const run=(loss,probs)=>{
 const {mean,cvar,tail}=split(loss,probs)
 assert(Math.abs(tail.reduce((v,r)=>v+r.mass,0)-.1)<1e-9)
 assert(tail.every(({o,mass})=>mass>0&&mass<=probs[o]+1e-9))
 for(const lam of [0,.5])assert(Math.abs(mean+lam*cvar-solver(loss,probs,lam))<1e-7)
 return cvar
}
assert.equal(run([5,10,3],[.9,.04,.06]),7)
assert.equal(run([10,10,1],[.04,.12,.84]),10)
assert.throws(()=>split([1,Infinity],[.9,.1]))
for(const c of cases)for(const r of c.policies)run(r.loss,weights)
for(const f of ['audit','elite'])assert.deepEqual(require(p+f+'.json').winds,winds)
console.log('Tail mass, ties, discretization, 80 archive policies and wind identity verified')
