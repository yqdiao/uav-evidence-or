// Deterministic upper-memory tests, independent of WebAssembly and timing.
const fs=require('node:fs'),assert=require('node:assert/strict')
const {makeElitePool,enumerate,risk,crossDuty,matrix,verify}=Function(
 fs.readFileSync(__dirname+'/../docs/map/solver.js','utf8')+
 ';return {makeElitePool,enumerate,risk,crossDuty,matrix,verify}')()
const p=[.9,.1],lam=.5
const id=([a,b,c,d])=>(1<<a)|(1<<b)|(1<<(c+12))|(1<<(d+12))
const make=(z,c,t=c)=>({z,loss:[c,t],plans:[0,1].map(()=>[[-1],[-2],[-3],[-4]])})
const cost=row=>risk(row.loss,p,lam)
const rows=enumerate([]).slice(0,177).map((z,i)=>make(z,1+i*.01))
const add=(pool,r)=>pool.accept(r,cost(r))
for(const mode of ['full','noCuts','static','oldElite','legacy','noElite']){
 const bp={},pool=makeElitePool(p,lam,mode,bp)
 const bad=make([0,1,2,3],.5)
 bad.plans[0]=null
 add(pool,bad)
 assert.equal(bp.eliteSize,0)
 for(const row of rows)add(pool,row)
 const state=pool.save(),legacy=['oldElite','legacy'].includes(mode)
 if(mode==='noElite'){
  assert.equal(bp.eliteSize,0)
  assert.equal(pool.donor(rows[0],0,1,false),null)
  continue
 }
 assert.deepEqual(state.best,rows.slice(0,legacy?6:10).map(r=>id(r.z)))
 if(legacy){
  assert.equal(bp.eliteSize,6)
  assert.equal(bp.eliteHistory,0)
  assert.equal(pool.donor(rows[0],0,1,false),rows[1])
 }else{
  assert.equal(bp.eliteHistory,20)
  assert.equal(bp.eliteDiverse,10)
  assert.equal(bp.eliteRisk,10)
  assert.equal(bp.eliteBest,10)
  assert.equal(state.batch,1)
  assert.deepEqual(state.history,Array.from({length:20},(_,i)=>id(rows[176-8*i].z)))
  assert(bp.eliteSize>10&&bp.eliteSize<=50)
  assert.equal(bp.eliteSize,new Set([...state.best,...state.history,...state.diverse,...state.tail]).size)
 }
 const bp2={},restored=makeElitePool(p,lam,mode,bp2,rows,structuredClone(state))
 assert.deepEqual(restored.save(),state)
 assert.deepEqual(bp,bp2)
 for(let v=1;v<100;v+=3){
  const donor=pool.donor(rows[0],0,v,false)
  assert.notEqual(id(donor.z),id(rows[0].z))
  assert.equal(restored.donor(rows[0],0,v,false),donor)
 }
}
// Intra-type swaps are the same deployment, changing aircraft type is not.
const bp={},pool=makeElitePool(p,lam,'full',bp)
const best=make([0,1,2,3],.1,1),swapped=make([1,0,3,2],.2,1),lowTail=make([2,3,0,1],.6)
add(pool,best);add(pool,swapped)
assert.equal(bp.eliteSize,1)
add(pool,lowTail)
assert.equal(bp.eliteSize,2)
assert.equal(pool.save().best[0],id(best.z))
assert.equal(pool.save().tail[0],id(lowTail.z))
assert.equal(pool.save().batch,2)
const near=make([0,1,2,4],.65)
add(pool,near)
assert.equal(pool.save().diverse[0],id(lowTail.z))
assert.equal(pool.donor(near,1,1,true),lowTail)
// An independent small metric split: one donor task is unreachable
// from its recipient home. Never return that trial for dispatch.
const nodes=[[30,0],[9990,0],[20,30],[20,10]]
const toy=matrix({nodes,bases:[[0,0],[10000,0],...Array.from({length:10},()=>[0,0])]}, {u:0,v:0})
const base=[[-1],[-2],[-3],[-4]],donor=[[-2],[-1],[-3],[-4]]
assert.equal(crossDuty(toy,best.z,4,base,donor,0),null)
const trial=crossDuty(toy,best.z,4,base,[[-3],[-2],[-1],[-4]],0)
assert(trial&&Number.isFinite(verify(toy,best.z,trial,4)))
console.log('Bounded multi-generation pools, symmetry, risk, donor replay, ablations and battery rejection verified.')
