'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict')
const {makeCutPool,sessionBudget}=Function(fs.readFileSync(__dirname+'/../docs/map/solver.js','utf8')+';return {makeCutPool,sessionBudget}')()
assert.equal(sessionBudget(300),120)
assert.equal(sessionBudget(120,110),10)
for(const value of [0,-1,Infinity,NaN])assert.throws(()=>sessionBudget(value))
assert.throws(()=>sessionBudget(5,119.99))
const bp={},pool=makeCutPool(1,2,'full',bp)
const rows=[{z:[0,1,2,3],low:[0,0],loss:[10,10]},{z:[4,5,6,7],low:[0,0]}]
const task={key:'a',row:rows[0]},p=[.5,.5]
const make=c=>({coef:new Float64Array(48),dual:Float64Array.from([c,.01,.02,.02,.02]),constant:c})
const c=make(1);c.coef[0]=.2
function push(o,x){
 const count=pool.apply(o,x,rows,p,.5)
 pool.remember(o,x,count,0,task,12)
 return count
}
assert.equal(push(0,c),2)
assert.equal(push(0,c),0)
assert.equal(push(0,make(.4)),0)
assert.equal(bp.cutDup,1);assert.equal(bp.cutUseful,1)
assert.equal(pool.seed(1,rows[0],null,'a',0),null)
assert.equal(push(1,c),2)
assert.deepEqual(rows[0].low,[1.2,1.2]);assert.deepEqual(rows[1].low,[1,1])
for(let i=2;i<=18;i++)push(0,make(i/10+1))
assert.equal(bp.cutSize,13);assert.equal(bp.cutEvicted,6)
assert.equal(bp.cutUnique+bp.cutDup,bp.cutValid)
assert.equal(rows[0].low[0],2.8)
const restored=makeCutPool(1,2,'full',{},pool.save())
assert.equal(restored.seed(0,rows[0],null,'a',0)[0],2.8)
assert.equal(restored.apply(0,c,rows,p,.5),0)
assert.throws(()=>push(0,make(NaN)))
assert.throws(()=>push(0,make(11)))
console.log('Budget, per-wind scope, deduplication, eviction, replay and consistency checks passed')
