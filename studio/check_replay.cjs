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
// Verify both independent studies against their own layouts. The baseline
// 'deficit' occurs in both archives, so a strategy ID alone is insufficient.
function checkStudy(study,layout,modes,reps){
 const filename=path+study+'-routes.json'
 if(!fs.existsSync(filename))return
 const d=JSON.parse(fs.readFileSync(path+layout+'.json'))
 const entries=JSON.parse(fs.readFileSync(filename))
 const keys=new Set(),budgets=[15,60,120]
 assert.deepEqual(d.winds,winds);assert.deepEqual(d.bases,bases)
 assert.equal(d.cases.length,8);assert.equal(new Set(d.cases.map(c=>c.sha)).size,8)
 for(const v of entries){
  const c=d.cases.find(c=>c.sha===v.sha)
  assert(c&&c.n===100&&v.seed===c.seed&&v.design===c.design&&v.plans.length===30&&v.loss.length===30)
  assert(modes.includes(v.mode)&&reps.includes(v.rep)&&budgets.includes(v.limit))
  assert(v.z.length===4&&v.z.every(j=>Number.isInteger(j)&&j>=0&&j<bases.length)&&new Set(v.z).size===4)
  assert(Number.isFinite(v.lb)&&Number.isFinite(v.ub)&&v.lb>=0&&v.lb<=v.ub+1e-7)
  keys.add([v.mode,v.limit,v.rep,v.sha].join('/'))
  winds.forEach((w,j)=>{
   const {dots,legs,total}=lib.buildFlight(c,v,j,w,bases)
   assert.equal(dots.filter(Boolean).length,100)
   for(const line of legs)assert(lib.position(line,total).done)
  })
  const mean=fn=>v.loss.reduce((total,x,j)=>total+winds[j].p*fn(x),0)
  const tail=Math.min(...v.loss.map(t=>t+10*mean(x=>Math.max(0,x-t))))
  assert(Math.abs(mean(x=>x)+.5*tail-v.ub)<1e-7,'mean-CVaR mismatch in '+study)
 }
 const count=d.cases.length*modes.length*reps.length*budgets.length
 assert.equal(keys.size,count);assert.equal(entries.length,count)
 console.log(keys.size*30,study,'experiment routes verified')
}
checkStudy('deficit','deficit',['fixed','weak','focus','noD','keepPrice','deficit'],[1,2])
checkStudy('joint','joint-layouts',['deficit','joint','staticJ'],[1,2,3])
