'use strict'
// Replay assignment branching independently of the solver's saved queues and
// restricted master. Reuse the frozen WASM pricing kernels, never LP objectives.
const assert=require('node:assert/strict')
const sum=xs=>xs.reduce((a,b)=>a+b,0)
const capacity=[14.4,14.4,9.6,9.6]

function rootNode(t,z,n){
 const N=n+12,rt=new Float64Array(4*n),can=new Uint8Array(4*n)
 assert(Number.isInteger(n)&&n>0&&n<=100,'target count')
 assert(z.length===4&&new Set(z).size===4&&z.every(j=>Number.isInteger(j)&&j>=0&&j<12),'bases')
 assert(t.length===2&&t.every(d=>d.length===N*N),'flight-time matrices')
 for(let k=0;k<4;k++){
  const home=n+z[k],d=t[k>>1]
  for(let i=0;i<n;i++){
   const v=d[home*N+i]+d[i*N+home]
   assert(Number.isFinite(v)&&v>=0,'round-trip time')
   rt[k*n+i]=v
   can[k*n+i]=+(v<=capacity[k]+1e-9)
  }
 }
 for(let i=0;i<n;i++)assert(can[i]||can[i+n]||can[i+2*n]||can[i+3*n],'unreachable target')
 return {rt,queue:[{bound:0,can}],closed:Infinity}
}

function partition(tree,can,bound,split,n){
 // Closed leaves keep their lower bound: a stop flag alone does not prove
 // infeasibility. Both children of a split must cover the entire parent.
 if(split===-1){
  tree.closed=Math.min(tree.closed,bound)
  return
 }
 assert(Number.isInteger(split)&&split>=0&&split<4*n&&can[split]===1,'invalid branch')
 const i=split%n,yes=can.slice(),no=can.slice()
 no[split]=0
 assert(no[i]||no[i+n]||no[i+2*n]||no[i+3*n],'empty negative branch')
 for(let j=i;j<4*n;j+=n)yes[j]=+(j===split)
 tree.queue.push({bound,can:yes},{bound,can:no})
}

function vector(x,n,positive=false){
 assert((Array.isArray(x)||ArrayBuffer.isView(x))&&x.length===n,'multiplier count')
 for(const v of x)assert(Number.isFinite(v)&&(!positive||v>=0),'invalid multiplier')
}

function priceRound(w,n,rt,can,round){
 const {dual,beta,gamma,charges,quints=[],cap,ng}=round
 assert(Number.isInteger(cap)&&cap>0&&cap<=8000,'invalid pricing budget')
 assert(typeof ng==='boolean','invalid ng flag')
 assert(round.pairs===undefined||Array.isArray(round.pairs)&&!round.pairs.length,'unsupported pair cuts')
 vector(dual,n)
 vector(beta,4,true)
 vector(gamma,gamma.length?n:0,true)
 // beta prices aircraft return constraints. gamma prices the implied
 // round-trip lower bounds for each target. Both draw on the same max-time fee.
 assert(sum(beta)+sum(gamma)<=.07+1e-12,'makespan multiplier budget')
 assert(Array.isArray(charges)&&charges.length<=4,'subset row count')
 assert(Array.isArray(quints),'invalid five-target rows')
 for(const [cuts,size] of [[charges,3],[quints,5]])for(const row of cuts){
  assert(Array.isArray(row),'expected array of target IDs and a multiplier')
  vector(row,size+1,true)
  const ids=row.slice(0,size)
  assert(new Set(ids).size===size&&ids.every(i=>Number.isInteger(i)&&i<n),'invalid subset row')
 }
 // Bound numerical scale before entering WASM (finite inputs alone do not
 // prevent overflow or cancellation against the kernel's finite sentinels).
 const tripleCost=sum(charges.map(a=>a[3])),quintCost=2*sum(quints.map(a=>a[5]))
 assert(sum(Array.from(dual,Math.abs))+tripleCost+quintCost<=1e6,'unsupported multiplier scale')
 const ptr=w.triplesWeb(charges.length)
 new Float64Array(w.memory.buffer,ptr,4*charges.length).set(charges.flat())
 // In a partition, sum_d floor(|S intersect d|/2) <= floor(|S|/2).
 // Omit nonnegative five-target column costs in pricing and keep -2*lambda.
 let value=sum(dual)-tripleCost-quintCost
 for(let k=0;k<4;k++){
  const shifts=new Float64Array(w.memory.buffer,w.multipliers(),n)
  for(let i=0;i<n;i++)shifts[i]=dual[i]-(gamma.length?gamma[i]*rt[k*n+i]:0)
  new Uint8Array(w.memory.buffer,w.maskWeb(),n).set(can.subarray(k*n,(k+1)*n))
  w.elementaryWeb(n,k,cap,beta[k])
  // stats[1] includes the live frontier when the label budget expires.
  // stats[0] is the best column found, not a certified pricing bound.
  let lo=new Float64Array(w.memory.buffer,w.statsWeb(),3)[1]
  if(ng)lo=Math.max(lo,w.memoryWeb(n,k,beta[k],1)-1e-8)
  assert(Number.isFinite(lo)&&lo<=1e-9,'pricing bound exceeds the empty-column cost')
  value+=lo
 }
 assert(Number.isFinite(value),'nonfinite node bound')
 return value-1e-7
}

// Retain only states actually produced by this replay. Bind them to a specific
// deployment and both flight-time matrices, even across consecutive resumes.
const accepted=new WeakMap()
exports.replayTree=function replayTree({w,t,z,n,prior,proof,bound}){
 assert(Number.isFinite(bound)&&bound>=0,'invalid reported branch bound')
 assert(Array.isArray(proof)&&proof.length>0,'missing branch nodes')
 const root=rootNode(t,z,n)
 const N=n+12
 const loaded=new Float64Array(w.memory.buffer,w.matrices(),4*N*N)
 const homes=new Int32Array(w.memory.buffer,w.bases(),4)
 for(let k=0;k<4;k++){
  assert.equal(homes[k],z[k],'different deployment loaded')
  const matrix=t[k>>1]
  for(let i=0;i<N*N;i++){
   const duration=matrix[i]
   if(!Number.isFinite(duration)||duration<0||loaded[k*N*N+i]!==duration)
    throw Error('wrong or invalid flight-time matrix')
  }
 }
 let context,previous
 if(prior!==undefined&&prior!==null){
  previous=accepted.get(prior)
  context=previous?.context
  assert(context&&context.n===n&&context.z===z.join(','),'wrong tree continuation')
  for(let k=0;k<2;k++)for(let i=0;i<N*N;i++)
   if(t[k][i]!==context.t[k][i])throw Error('different wind or layout on resume')
 }else context={n,z:z.join(','),t:t.map(d=>Float64Array.from(d))}
 // Do not mutate a prior state on a failed audit.
 const tree=previous?{queue:previous.queue.slice(),closed:previous.closed}:root
 for(const {rounds,split} of proof){
  assert(tree.queue.length,'branch after all leaves closed')
  tree.queue.sort((a,b)=>b.bound-a.bound)
  const node=tree.queue.pop()
  let lower=node.bound
  assert(Array.isArray(rounds)&&rounds.length>0,'missing pricing rounds')
  for(const round of rounds)lower=Math.max(lower,priceRound(w,n,root.rt,node.can,round))
  partition(tree,node.can,lower,split,n)
 }
 // The original worker also takes min with its incumbent. Any lower value
 // is safe. No unverified incumbent or pruned leaf may lift this bound.
 const frontier=tree.queue.reduce((b,x)=>Math.min(b,x.bound),tree.closed)
 assert(Number.isFinite(frontier)&&bound<=frontier+1e-9,
        'branch bound '+bound+' exceeds replayed frontier '+frontier)
 const state=Object.freeze({pending:tree.queue.length,closed:tree.closed,frontier})
 accepted.set(state,{queue:tree.queue,closed:tree.closed,context})
 return state
}
