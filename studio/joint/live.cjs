#!/usr/bin/env node
// Reuse locally shipped solver primitives only. Never execute downloaded JS.
'use strict'
const fs=require('node:fs'),assert=require('node:assert/strict')
const {verify}=require('../check_certificate.cjs'),{prepare}=require('./proof.cjs')
function auditLive(log){
 const audit=verify(log)
 const {input,pricingProof,events,result}=log
 assert(input.logProof&&['joint','staticJ','reserve'].includes(input.mode),'此记录未启用定价复核')
 assert(Array.isArray(pricingProof),'缺少定价事件')
 const {bases,winds}=require('./cases.json')
 assert.deepEqual(input.bases,bases)
 assert.deepEqual(input.winds,winds)
 const {seed,design,sha}=audit
 const r={...result,seed,design,sha,mode:input.mode,initial:{lb:events[0].lb},gap:audit.reportedGapPercent,
          bp:events.at(-1).bp,proofEvents:pricingProof.length}
 const report=prepare(null,{...input,seed,design,sha})(r,pricingProof)
 return {...audit,reconstructedLB:report.lb,lbError:report.signedError,verifiedEvents:report.events,
   checkedLabelsPricingCalls:report.prices,verifiedBranchNodes:report.nodes,
   scope:'已逐航段核验上界并复用同版数值内核重建终点下界。仅限给定风情景、风险参数和基地限制。未独立核验中间每一步或计时真实性。'}
}
module.exports={auditLive}
if(require.main===module){
 try{
  assert.equal(process.argv.length,3,'用法 node studio/joint/live.cjs 文件路径')
  const log=JSON.parse(fs.readFileSync(process.argv[2],'utf8'))
  console.log(JSON.stringify(auditLive(log),null,2))
 }catch(e){console.error('核验失败',e.message);process.exitCode=1}
}
