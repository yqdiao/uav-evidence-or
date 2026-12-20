'use strict'
// Algebraic LP fixtures, not flight instances. All exact partitions are
// enumerated, including empty duties. No new instance seeds are used.
const assert=require('node:assert/strict'),fs=require('node:fs')
const lib=Function('loadLP',fs.readFileSync(__dirname+'/../../docs/map/joint_solver.js','utf8')+
 ';return {master,loadMaster,separate,quintRows}')(()=>require('../../docs/map/highs.js')())
const empty=k=>({k,path:[],fee:0,time:0})
function integral(cols,n,rt,sets){
 const full=(1<<n)-1
 let best=Infinity,count=0
 function visit(k,mask,val,T,plan){
  if(k===4){
   if(mask!==full)return
   for(const S of sets){
    const lhs=plan.reduce((s,p)=>s+Math.floor(p.filter(v=>S.includes(Math.abs(v)-1)).length/2),0)
    assert(lhs<=Math.floor(S.length/2))
   }
   count++;best=Math.min(best,val+.07*T)
   return
  }
  for(const c of cols)if(c.k===k){
   const m=c.path.reduce((s,a)=>s|(1<<(Math.abs(a)-1)),0)
   if(mask&m)continue
   for(const i of c.path)assert(rt[k*n+Math.abs(i)-1]<=c.time)
   visit(k+1,mask|m,val+c.fee,Math.max(T,c.time),plan.concat([c.path]))
  }
 }
 visit(0,0,0,0,[])
 assert(count>0)
 return [best,count]
}
async function test(){
 globalThis.loadLP=()=>require('../../docs/map/highs.js')()
 await lib.loadMaster()
 const init=()=>[0,1,2,3].map(empty)
 // Two targets can be fractionally covered by four different
 // 8-minute duties. The original target RT is 1, the old LP makespan 2.
 const cols=init(),rt=new Float64Array(8).fill(1)
 for(let k=0;k<4;k++)cols.push({k,path:[-1,2],fee:.12,time:8})
 const raw=lib.master(cols,2,rt),strong=lib.master(cols,2,rt,[],true)
 const [best,num]=integral(cols,2,rt,[])
 assert(Math.abs(raw.objective-.26)<1e-7&&Math.abs(strong.objective-best)<1e-7)
 console.log('time row | original, lifted, integer, partitions',raw.objective,strong.objective,best,num)
 for(const n of [3,5]){
  const pool=init(),rt=new Float64Array(n*4).fill(1)
  for(let i=0;i<n;i++){
   pool.push({k:i%4,path:[-1-i,(i+1)%n+1],time:1,fee:.015})
   for(let k=0;k<4;k++)pool.push({k,path:[-1-i],time:1,fee:.12})
  }
  const a=lib.master(pool,n,rt,[],true)
  const sets=n===3?lib.separate(pool,a.values,n):lib.quintRows(pool,a.values,n)
  assert(sets.length)
  const b=lib.master(pool,n,rt,n===3?sets:[],true,n===5?sets:[])
  const [best,count]=integral(pool,n,rt,sets)
  assert(b.objective>a.objective+1e-5&&b.objective<=best+1e-7)
  assert([...b.charges,...b.five].some(r=>r[n]>0))
  console.log(n+'-cycle | original, lifted, integer, partitions',a.objective,b.objective,best,count)
 }
}
test().catch(e=>{console.error(e);process.exitCode=1})
