const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const path=__dirname+'/../docs/map/',s=fs.readFileSync(path+'view.js','utf8')
const {cases,bases,winds}=JSON.parse(fs.readFileSync(path+'cases.json'))
const lib={}
vm.runInNewContext([s.match(/^const point=.*$/m)[0],s.slice(s.indexOf('function position('),s.indexOf('function drone(')),s.slice(s.indexOf('function buildFlight('),s.indexOf('async function load('))].join('\n'),lib)
let count=0
for(const c of cases)for(const r of c.policies)winds.forEach((w,j)=>{
 const {legs,homes,total,dots}=lib.buildFlight(c,r,j,w,bases)
 assert.equal(dots.filter(Boolean).length,c.n)
 legs.forEach((line,k)=>{
  assert.equal(lib.position(line,total).done,true)
  assert.equal(lib.position(line,total).pos,homes[k])
  for(const d of line.slice(1)){
   const p=lib.position(line,d.t).pos
   assert(Math.hypot(p[0]-d.xy[0],p[1]-d.xy[1])<1e-6)
  }
 });count++
})
console.log(count,'flight plans verified')
let verified=0
for(const c of cases){
 const {sha,rows}=JSON.parse(fs.readFileSync(path+'deployments/'+c.design+'_'+c.seed+'_'+c.n+'.json'))
 assert.equal(sha,c.sha)
 for(const v of rows){
  assert.equal(new Set(v.z).size,4)
  winds.forEach((w,j)=>{lib.buildFlight(c,v,j,w,bases);verified++})
 }
 for(const [i,policy] of c.policies.entries()){
  assert(Math.abs(Math.min(...rows.map(v=>v.mean+i*.5*v.cvar))-policy.ub)<1e-7)
 }
}
console.log(verified,'deployment-scenario pairs verified')
