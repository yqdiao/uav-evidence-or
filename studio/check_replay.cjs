const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict')
const path=__dirname+'/../docs/map/',s=fs.readFileSync(path+'view.js','utf8')
const {cases,bases,winds}=JSON.parse(fs.readFileSync(path+'cases.json'))
const lib={}
vm.runInNewContext([s.match(/^const point=.*$/m)[0],s.slice(s.indexOf('function position('),s.indexOf('function drone(')),s.slice(s.indexOf('function buildFlight('),s.indexOf('async function archiveRun('))].join('\n'),lib)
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
// Follow-up dataset. Recheck exact routes used by the public experiment links.
if(fs.existsSync(path+'deficit-routes.json')){
 const d=JSON.parse(fs.readFileSync(path+'deficit.json'))
 const entries=JSON.parse(fs.readFileSync(path+'deficit-routes.json'))
 const keys=new Set()
 assert.deepEqual(d.winds,winds);assert.deepEqual(d.bases,bases)
 for(const v of entries){
  const c=d.cases.find(c=>c.sha===v.sha)
  assert(c&&v.seed===c.seed&&v.design===c.design&&v.plans.length===30)
  assert(['fixed','weak','focus','noD','keepPrice','deficit'].includes(v.mode)&&[1,2].includes(v.rep)&&[15,60,120].includes(v.limit))
  keys.add([v.mode,v.limit,v.rep,v.sha].join('/'))
  winds.forEach((w,j)=>{
   const {dots,legs,total}=lib.buildFlight(c,v,j,w,bases)
   assert.equal(dots.filter(Boolean).length,100)
   for(const line of legs)assert(lib.position(line,total).done)
  })
 }
 assert.equal(keys.size,288);assert.equal(entries.length,288)
 console.log(keys.size*30,'additional experiment routes verified')
}
