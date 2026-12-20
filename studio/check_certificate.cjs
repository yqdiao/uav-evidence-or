#!/usr/bin/env node
// Local replay of the JSON downloaded by docs/map/view.js. This file never
// evaluates the export or imports the optimizer, WebAssembly, or network code.
'use strict'
const fs = require('node:fs')
const path = require('node:path')
const {createHash} = require('node:crypto')
const {isDeepStrictEqual: same} = require('node:util')

const archives = {
  cases: 'b35d1742900de6d1b43a6850f3d0529a3f45f4424202d84d67de185c628008ca',
  held: 'bceaad2010f11bd19f773d8ab6320676cb0250b3902b31a730b90f3ce22746cd',
  joint: 'e6e9fcdf44961a8c766eac94c281d6ad2e8d60ce36606a9d5923fa1f6f265f9a',
  portfolio: '6c1a1bc98fe5e890c027e2349f505f36fce20107332fbde2cad4b96e124694a9',
  elite: '75374f2578b649c7823c580207aa2b528096de45760435b2cb6595b8e25ff1b0',
  deficit: 'cb9bfc945fb667681c26e8632b81671d8060e2286a9ae6c3d712db8fe2f84080',
  'reserve-layouts': '604370613df9c3d3cb0edbe2003cc809cd20f64ca72cc70a247264c23a58af50',
  'joint-layouts': '7febec0685b118c3a08a1d0c6428112e462255b83e1470ec34686f72eea97f29',
  audit: 'dd0e765c4605d8bd70d3ebe75178a328a08b9eee76555ba35eb7f940932962ac'
}
const jointModes = new Set(['joint','staticJ','reserve'])
const singleRound = new Set(['deficit',...jointModes])
const strategies = new Set([...singleRound,'full','noCuts','oldElite','legacy','static','quota','blind','noSRC',
  'fixedNG','noJoin','noElite','noLP','noBattery','single','noRecycle','noPath','noJoint','eight','noSubset'])
const speeds = [15,15,18,18], battery = [14.4,14.4,9.6,9.6]
const sum = a => a.reduce((s,x)=>s+x,0)
const finite = Number.isFinite
const site = i => Number.isInteger(i) && i>=0 && i<12
const exactLength = (a,n) => Array.isArray(a) && a.length===n
const check = (ok,msg) => { if(!ok) throw Error(msg) }
const close = (x,y,msg,eps=1e-8) => check(finite(x) && finite(y) && Math.abs(x-y)<=eps,msg)

function frozen(input){
  let matched, shared
  for(const [name,sha] of Object.entries(archives)){
    const buf=fs.readFileSync(path.join(__dirname,'../docs/map',name+'.json'))
    check(createHash('sha256').update(buf).digest('hex')===sha,name+'.json 与此核验器的冻结版本不符')
    const archive=JSON.parse(buf)
    if(name==='cases') shared=archive // view.js uses common bases and winds for all layouts
    const c=archive.cases.find(r=>r.sha===input.sha)
    if(c){ matched={...c,archive:name}; break }
  }
  check(matched,'找不到此 SHA 对应的冻结布局')
  const nodes=matched.nodes.map(v=>[(v.lon-113.53)*103083,(v.lat-22.18)*111320]
    .map(a=>Math.round(a*1000)/1000))
  check(nodes.length===matched.n && same(input.nodes,nodes),'目标坐标或次序与冻结布局不符')
  check(same(input.bases,shared.bases),'候选基地与冻结输入不符')
  check(same(input.winds,shared.winds),'风矢量、概率、情景次序或风来源与冻结输入不符')
  check(exactLength(input.winds,30) && input.winds.every(w=>w.p>0 && Math.hypot(w.u,w.v)<15),'风情景非法')
  close(sum(input.winds.map(w=>w.p)),1,'风情景概率和不为 1',1e-12)
  check(Array.isArray(input.pins) && input.pins.length<=4 && input.pins.every(site)
    && new Set(input.pins).size===input.pins.length,'锁定基地列表非法')
  check([0,.5].includes(input.lam) && strategies.has(input.mode),'风险权重或策略非法')
  if(singleRound.has(input.mode))check(matched.n===100,'不足量与联合共享模式仅支持百目标')
  return matched
}

function deployment(z,pins,ctx){
  check(exactLength(z,4) && z.every(site) && new Set(z).size===4 &&
    z[0]<z[1] && z[2]<z[3] && pins.every(i=>z.includes(i)),ctx+' 驻机组合或基地锁定不符')
}

// Reconstruct ground speed from longitudinal and crosswind components.
// A negative target starts a new sortie, after return on the previous battery.
function replay(input,z,plan,o){
  const {nodes,bases,winds}=input, w=winds[o], n=nodes.length, ctx='情景 '+(o+1)
  const seen=new Set(), ends=[]
  let late=0, sorties=0, slack=Infinity
  check(exactLength(plan,4),ctx+' 机队规模不符')
  for(let k=0;k<4;k++){
    const base=bases[z[k]], path=plan[k]
    const minutes=(a,b)=>{
      const x=b[0]-a[0], y=b[1]-a[1], d=Math.hypot(x,y)
      if(!d)return 0
      const along=(x*w.u+y*w.v)/d, cross=(x*w.v-y*w.u)/d
      return d/(60*(along+Math.sqrt(speeds[k]**2-cross**2)))
    }
    check(Array.isArray(path) && (!path.length || path[0]<0),ctx+' 架次首点标记非法')
    let elapsed=0, prev=base, used=0
    const land=()=>{
      const back=minutes(prev,base)
      slack=Math.min(slack,battery[k]-used-back)
      check(slack>=-1.01e-9,ctx+' 无人机 '+(k+1)+' 电池不足')
      elapsed+=back; prev=base; used=0; sorties++
    }
    for(const [j,tag] of path.entries()){
      const i=Math.abs(tag)-1
      check(Number.isInteger(tag) && i>=0 && i<n && !seen.has(i),ctx+' 访问目标重复或编号非法')
      seen.add(i)
      if(j>0 && tag<0)land()
      const dt=minutes(prev,nodes[i])
      elapsed+=dt; used+=dt; prev=nodes[i]
      check(used+minutes(prev,base)<=battery[k]+1.01e-9,ctx+' 无法在剩余电量内返航')
      late+=Math.max(0,elapsed-2)
    }
    if(path.length)land()
    ends.push(elapsed)
  }
  check(seen.size===n,ctx+' 未覆盖全部目标')
  const total=sum(ends), longest=Math.max(...ends)
  return {loss:.015*total+.07*(longest+late/n),sorties,slack}
}

function auditEvents(log){
  check(Array.isArray(log.priorRounds),'缺少 priorRounds')
  const rounds=[...log.priorRounds,log], details=[]
  let last=null, total=0, globalPDI=0, prevGap=1, first=null
  for(const [r,round] of rounds.entries()){
    const {input,events}=round, {budget,pins}=input
    const label='第 '+(r+1)+' 轮'
    const adaptive=singleRound.has(input.mode)
    check(input.resume===(r>0) && input.keep===!adaptive && (!adaptive || rounds.length===1),label+' 续算标志异常')
    for(const k of ['sha','mode','lam','nodes','bases','winds','pins'])
      check(same(input[k],log.input[k]),label+' 续算输入发生变化 '+k)
    if(input.mode==='reserve')check(budget===15,label+' 追加复验模式仅支持 15 秒')
    check(finite(budget) && budget>=.5 && budget<=120-total+1e-8,label+' 申请超出剩余预算')
    check(Array.isArray(events) && events.length>=2,label+' 事件缺失')
    const offset=events[0].usedTotal-events[0].elapsed
    // The worker saves checkpoint.used just before posting the preceding done event.
    // Keep both clocks: reject a budget breach even within that message delay.
    check(finite(offset) && offset>=0 && offset<=total+1e-8 && total-offset<=.01,label+' 续算时钟不连续')
    let stamp=0, area=0, gap=1, published=null
    for(const [j,e] of events.entries()){
      const ctx=label+' 事件 '+(j+1)
      check(e.type===(j===events.length-1?'done':'step'),ctx+' 事件类型或顺序非法')
      check(e.budget===budget && finite(e.elapsed) && e.elapsed>=stamp && e.elapsed<=budget+1e-8,
        ctx+' 求解用时不单调或超过本轮预算')
      close(e.usedTotal,offset+e.elapsed,ctx+' 累计用时错误')
      close(e.remaining,Math.max(0,120-e.usedTotal),ctx+' 剩余时间错误')
      check(e.usedTotal<=120+1e-8 && total+e.elapsed<=120+1e-8,ctx+' 超出 120 秒')
      check(finite(e.lb) && e.lb>=0 && (!last || e.lb>=last.lb-1e-8),ctx+' 下界非法或回退')
      deployment(e.leader,pins,ctx)
      if(adaptive){
        const {closed,horizon,deficit,eligible,reclaimed,width}=e.bp
        check([closed,eligible,reclaimed,width].every(x=>Number.isInteger(x)&&x>=0)&&width<=64&&eligible<=e.feasible,ctx+' 共享参数错误')
        if(jointModes.has(input.mode)){
          const {jointGain,jointLift,jointHits,priceDepth,lpCuts}=e.bp
          check([jointHits,priceDepth,lpCuts].every(v=>Number.isInteger(v)&&v>=0)&&finite(jointGain)&&jointGain>=0&&
            finite(jointLift)&&jointLift>=0&&jointLift<=e.lb+1e-7&&jointLift<=jointGain+1e-7,
            ctx+' 联合共享计数非法')
          if(input.mode==='reserve')check([0,4,10].includes(priceDepth),ctx+' 15 秒预留调度定价深度不符')
          if(input.mode==='staticJ'){
            check((priceDepth===0||priceDepth===12)&&(width===0||width===Math.min(16,e.feasible)),
              ctx+' 联合固定定价深度或接收数与策略不符')
          }
          if(last)check(jointGain>=last.bp.jointGain-1e-8&&jointHits>=last.bp.jointHits&&lpCuts>=last.bp.lpCuts&&
            jointLift>=last.bp.jointLift-1e-8&&jointLift-last.bp.jointLift<=e.lb-last.lb+1e-7,
            ctx+' 联合共享累计计数回退')
        }
        const shortage=Math.max(0,horizon-e.lb)
        check(finite(horizon)&&finite(deficit)&&horizon>=0&&horizon<=1.005*e.lb+1e-7&&
          deficit>=0&&deficit+1e-7>=shortage&&deficit<=eligible*shortage+1e-7,ctx+' 累计不足量越界')
        if(last){
          check(closed>=last.bp.closed&&reclaimed>=last.bp.reclaimed,ctx+' 阶段或回收次数回退')
          if(closed===last.bp.closed)check(horizon===last.bp.horizon&&deficit<=last.bp.deficit+1e-7&&eligible<=last.bp.eligible,ctx+' 同阶段不足量回升')
        }
      }
      const dt=e.elapsed-stamp
      area+=gap*dt; globalPDI+=prevGap*dt; stamp=e.elapsed
      close(e.area,area,ctx+' 本轮 PDI 错误')
      if(e.ub===null){
        check(last?.ub==null && e.gap===null && e.z==null && e.complete===0,ctx+' 未认证上界或已丢失上界')
      }else{
        check(finite(e.ub) && e.ub>0 && e.lb<=e.ub+1e-7 && e.complete>0 &&
          (last?.ub==null || e.ub<=last.ub+1e-8),ctx+' 上界非法、越界或回退')
        deployment(e.z,pins,ctx)
        gap=Math.max(0,1-e.lb/e.ub)
        close(e.gap,gap,ctx+' 相对间隙错误')
        published??=stamp; first??=total+stamp
      }
      if(published===null)check(e.firstFeasible===null,ctx+' 首次可行时间过早')
      else close(e.firstFeasible,published,ctx+' 首次可行时间错误')
      prevGap=gap; last=e
    }
    total+=stamp
    details.push({budget,elapsed:stamp,firstFeasible:published,pdi:area})
    if(r<rounds.length-1)check(last.ub!=null && last.remaining>=.5 && last.gap>1e-7,label+' 未满足续算条件')
  }
  return {last,total,globalPDI,first,details}
}

function verify(log){
  const {input,result}=log, c=frozen(input)
  const {last,total,globalPDI,first,details}=auditEvents(log)
  check(result && exactLength(result.plans,30) && exactLength(result.loss,30),'缺少 30 个情景方案，无法核验可行上界')
  check(same(last.z,result.z),'终点部署与路线部署不符')
  close(last.lb,result.lb,'终点下界不符')
  close(last.ub,result.ub,'终点上界不符')
  const checks=result.plans.map((plan,o)=>replay(input,result.z,plan,o))
  const losses=checks.map((a,o)=>{
    close(result.loss[o],a.loss,'情景 '+(o+1)+' 到达损失或返航损失不符')
    return a.loss
  })
  // Evaluate the Rockafellar–Uryasev objective at each discrete breakpoint.
  const E=x=>sum(x.map((v,o)=>input.winds[o].p*v))
  const mean=E(losses), cvar90=Math.min(...losses.map(t=>t+10*E(losses.map(x=>Math.max(0,x-t)))))
  const ub=mean+input.lam*cvar90
  close(result.ub,ub,'重算风险上界不符')
  return {archive:c.archive,seed:c.seed,design:c.design,n:c.n,sha:c.sha,mode:input.mode,lambda:input.lam,
    pinnedBases:input.pins.map(i=>'B'+(i+1)),deployment:result.z.map(i=>'B'+(i+1)),
    verifiedScenarios:checks.length,sorties:sum(checks.map(x=>x.sorties)),
    minBatterySlackMinutes:Math.min(...checks.map(x=>x.slack)),mean,cvar90,ub,reportedLB:last.lb,
    reportedGapPercent:100*last.gap,elapsedSeconds:total,firstFeasibleSeconds:first,
    continuousPDISeconds:globalPDI,rounds:details,
    scope:Array.isArray(log.pricingProof)?'终点上界已独立复算。下界另用 studio/joint/live.cjs 重建。':'终点上界已独立复算。此记录仅能核对下界、间隙和计时的一致性。'}
}

if(require.main===module){
  try{
    check(process.argv.length===3,'用法 node check_certificate.cjs 路径/lbbd-*.json')
    console.log(JSON.stringify(verify(JSON.parse(fs.readFileSync(process.argv[2],'utf8'))),null,2))
  }catch(e){
    console.error('核验失败：'+e.message)
    process.exitCode=1
  }
}
module.exports={verify}
