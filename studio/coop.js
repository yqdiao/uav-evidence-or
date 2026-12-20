'use strict'
let coopResult=null,coopActive=false,coopBusy=false,coKey='',coHistory=[],coCtrl
function selectedPolicy(x,k,test){
 if(!live&&!test&&coopActive&&coopResult?.sha===x.sha&&coopResult.lam===k*.5)return coopResult.policy
}
function syncCoop(){
 $('coopOpen').hidden=!!live||!!c.city
 if(live||c.city){$('coopPanel').hidden=true;$('coopOpen').setAttribute('aria-expanded','false');return}
 const key=c.sha+'-'+risk
 if(key!==coKey&&!coopBusy){
  for(const opt of $('coMode').options)if(['search6','ref6'].includes(opt.value))opt.disabled=c.n!==100
  if(c.n!==100&&['search6','ref6'].includes($('coMode').value))$('coMode').value='dual'
  coKey=key;matchedResults(key);coopResult=null;coopActive=false;coHistory=[]
  resetCoView()
 }
 $('coCase').textContent=c.n+' 点 · '+c.seed+' · '+(risk?'λ 0.5':'λ 0')
 if(r===coopResult?.policy){
  $('curve').replaceChildren(textEl('strong','协同续算 · 训练风 · '+coopResult.mode),textEl('div','均值 '+fmt(r.mean)+'　CVaR₉₀ '+fmt(r.cvar)))
 }
}
function budgetCo(t=0){
 const limit=+$('coTime').value
 $('coMeter').max=limit
 $('coMeter').value=Math.min(t,limit)
 $('coBudgetLabel').textContent='搜索用时 '+fmt(t,2)+' / '+limit+' 秒'
}
function resetCoView(){
 const mode=$('coMode').value
 $('coopOpen').querySelector('span').textContent=mode==='dual'?'双池协同搜索':'协同搜索'
 const lanes=['dual','search6','ref6','repair5','joint4','price4','control4','base4'].includes(mode)?2:4
 $('coopPanel').dataset.state='ready'
 $('coStatus').textContent='从 24 组驻机检查点续算 · 30 个训练风情景 · '+lanes+' 进程。预热和复核计入全程用时。'
 $('coApply').disabled=$('coExport').disabled=true
 $('coJobs').replaceChildren()
 $('coGraph').replaceChildren()
 $('coPools').hidden=mode!=='dual'
 if(mode==='dual'){
  $('coPools').replaceChildren(
   poolGroup('上界精英池','UB','保留 5 个精英部署及最多 6 个历史方案，复核路线后更新上界。'),
   poolGroup('下界割池','LB','每个情景最多保留 8 条割用于定价。移出池的割仍计入主问题下界。'))
 }
 budgetCo()
}
function poolGroup(title,role,hint,...items){
 const block=textEl('div','','poolGroup '+role)
 block.append(textEl('strong',title))
 if(hint)block.append(textEl('p',hint))
 for(const [label,val] of items){
  const row=textEl('div',label)
  row.append(textEl('b',val))
  block.append(row)
 }
 return block
}
function renderPools(m){
 $('coPools').hidden=!m
 if(!m)return
 $('coPools').replaceChildren(
  poolGroup('上界精英池','UB','',['在池部署',m.elites],['历史方案',m.history],
   ['候选路线组',m.donors],['方案更新次数',m.replacements]),
  poolGroup('下界割池','LB','',['在池割',m.cuts],['有效割 / 生成割',m.effective+' / '+m.generated],
   ['定价热启动',m.warmStarts],['全局下界提升次数',m.globalLifts]))
}
function graphCo(){
 if(!coHistory.length)return
 const a=coHistory,last=a.at(-1),first=a[0],span=first.ub-first.lb||1
 // A bound stays in force until the next certified update. Keep the full
 // event stream for export, but draw only changes in each step function.
 function stairs(key){
  const y=v=>5+64*(first.ub-v[key])/span
  let path='M3 '+y(first),prev=first[key]
  for(const v of a){
   if(v[key]===prev)continue
   path+='H'+(3+314*v.t/Math.max(.001,last.t))+'V'+y(v)
   prev=v[key]
  }
  return path+'H317'
 }
 const box=$('coGraph')
 const metrics=textEl('div','','coMetrics')
 for(const [title,value,gain,style] of [
  ['可行上界',fmt(last.ub),'下降 '+fmt(Math.max(0,first.ub-last.ub)),'UB'],
  ['全局下界',fmt(last.lb),'提升 '+fmt(Math.max(0,last.lb-first.lb)),'LB'],
  ['相对间隙',fmt(100*last.gap,2)+'%','初始 '+fmt(100*first.gap,2)+'%','gap']]){
  const cell=textEl('div',title,style)
  cell.append(textEl('strong',value),textEl('small',gain))
  metrics.append(cell)
 }
 const chart=textEl('div','','coPlot')
 chart.innerHTML='<svg role="img" aria-label="上下界随时间变化，橙色为上界，青绿为下界" viewBox="0 0 320 74"><path d="M3 5H317M3 37H317M3 69H317M82 5V69M160 5V69M239 5V69" stroke="#dae6e8" stroke-dasharray="3 3"/><g fill="none" stroke-width="2"><path stroke="var(--orange)" d="'+stairs('ub')+'"/><path stroke="var(--green)" d="'+stairs('lb')+'"/></g></svg>'
 const caption=textEl('small','0 秒')
 caption.append(textEl('span',(a.length-1)+' 轮更新'),textEl('span',fmt(last.t,2)+' 秒'))
 const base=textEl('div','当前最佳驻机','coBase')
 base.append(textEl('b',last.best.map(i=>'B'+(1+i)).join(' / ')))
 box.replaceChildren(metrics,chart,caption,base)
 budgetCo(coopResult?.elapsed??last.t)
 renderPools(last.memory)
}
function showCoJobs(jobs,complete=false){
 const box=$('coJobs')
 if(!jobs?.length){box.replaceChildren();return}
 const lb=jobs.filter(j=>j.role==='LB').length
 const label=({routes:'路线优先',pricing:'定价优先',fixed:'固定配额',feedback:'收益反馈'})[jobs[0]?.phase]||'协同搜索'
 box.replaceChildren(textEl('strong',complete?'最后一轮已核验任务':label+' · 上界 × '+(jobs.length-lb)+'　下界 × '+lb))
 for(const j of jobs){
  const row=textEl('div','','coJob '+j.role)
  row.append(textEl('b',(j.role==='LB'?'定价':'路线')+(j.depth?' ×'+j.depth:'')),
   textEl('span',j.z.map(i=>'B'+(1+i)).join(' ')),textEl('span','风 '+(1+j.o)),
   textEl('span',risk?'尾权 '+fmt(j.q*100,1)+'%':'风险中性'))
  box.append(row)
 }
}
let coPaint=0
function coEvent(e){
 if(e.type==='error')throw Error('求解失败 · '+e.reason)
 if(e.type==='loading'&&e.sha!==c.sha)throw Error('地图与求解实例不一致')
 if(e.type==='step'){
  coHistory.push(e)
  if(coHistory.length===1){
   $('coopPanel').dataset.state='running'
   $('coStatus').textContent='正在协同搜索，界值按核验结果更新。'
  }
  if(!coPaint)coPaint=requestAnimationFrame(()=>{coPaint=0;graphCo()})
 }
 if(e.type==='dispatch')showCoJobs(e.jobs)
 if(e.type==='done'){
  const a=e.result
  if(a.sha!==c.sha||a.lam!==risk*.5||a.mode!==$('coMode').value)throw Error('实例或策略已改变')
  coopResult=a
  $('coopPanel').dataset.state='done'
  $('coStatus').textContent='主问题和路线已复核 · 搜索 '+fmt(a.elapsed,2)+' 秒 · 全程 '+fmt(a.wall,2)+' 秒'
  graphCo()
  showCoJobs(coHistory.at(-1)?.jobs,true)
  $('coApply').disabled=$('coExport').disabled=false
 }
}
$('coopOpen').onclick=()=>{
 stop();$('coopPanel').hidden=false;syncCoop()
 $('coopOpen').setAttribute('aria-expanded','true')
 $('coopPanel').scrollIntoView({block:'nearest'});$('coMode').focus({preventScroll:true})
}
$('coClose').onclick=()=>{
 $('coopPanel').hidden=true;$('coopOpen').setAttribute('aria-expanded','false')
 $('coopOpen').focus({preventScroll:true})
}
$('coopPanel').onkeydown=e=>{if(e.key==='Escape'&&!coopBusy)$('coClose').click()}
$('coMode').onchange=$('coTime').onchange=()=>{
 if(coopActive){coopActive=false;selectWind();fit()}
 coopResult=null;coHistory=[];resetCoView()
}
$('coApply').onclick=()=>{coopActive=true;$('sample').value='train';focus=-1;sample();fit()}
$('coReset').onclick=()=>{coopActive=false;selectWind();fit()}
$('coExport').onclick=()=>saveJSON(coopResult,'cooperative-'+c.seed+'-'+c.n+'-'+coopResult.mode+'.json')
$('coRun').onclick=async()=>{
 if(coopBusy){coCtrl.abort();return}
 stop();coopBusy=true;coopResult=null;coopActive=false;coHistory=[]
 resetCoView();$('coopPanel').dataset.state='starting'
 const lock=b=>document.querySelectorAll('#area,#size,#seed,[data-risk],#experiment,#coMode,#coTime,#coReset,#coClose').forEach(el=>el.disabled=b)
 lock(true);$('coRun').textContent='停止';$('coStatus').textContent='正在读取初始界、验证路线并预热工作进程…'
 coCtrl=new AbortController()
 try{
  $('sample').value='train';sample()
  const body={seed:c.seed,n:c.n,lam:risk*.5,mode:$('coMode').value,seconds:+$('coTime').value}
  const res=await fetch('/cooperate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:coCtrl.signal})
  if(!res.ok)throw Error((await res.json()).error)
  const stream=res.body.pipeThrough(new TextDecoderStream()).getReader()
  let rest=''
  for(;;){
   const {value,done}=await stream.read()
   if(done)break
   const lines=(rest+value).split('\n');rest=lines.pop()
   for(const line of lines)coEvent(JSON.parse(line))
  }
  if(!coopResult)throw Error('日志中断，未收到最终证书')
 }catch(err){
  $('coopPanel').dataset.state='failed'
  $('coJobs').replaceChildren()
  $('coStatus').textContent=coCtrl.signal.aborted?'已停止接收，工作进程将在批次结束后释放。':err.message}
 finally{coopBusy=false;lock(false);$('coRun').textContent='启动续算'}
}
async function matchedResults(key){
 const root=$('coData')
 root.textContent='正在读取…'
 if(!risk){root.textContent='对照实验固定 λ=0.5。';return}
 try{
  const list=await fetch(c.confirm?'/confirm-results':c.adaptive?'/adaptive-results':c.phase?'/phase-results':'/matched-results').then(r=>r.json())
  if(c.adaptive)list.push(...await fetch('/repair-results').then(r=>r.json()))
  if(key!==coKey)return
  root.replaceChildren(textEl('small',(c.phase||c.adaptive||c.confirm)?'历史实验 · 两次重复的平均间隙 · 300 秒轨迹截点':'历史实验 · 相对间隙 · 首轮检查点续算 · 4 个任务依次执行'))
  const table=document.createElement('table')
  const top=table.insertRow()
  for(const title of ['策略','15 秒','60 秒','300 秒'])top.insertCell().textContent=title
  for(const [mode,title] of c.confirm?[['ref6','全弧参照'],['search6','全局反馈']]:c.adaptive?[['base4','固定'],['control4','协调'],['price4','路径'],['joint4','联合'],['repair5','修正*']]:c.phase? [['joint2','原联合'],['stage3','分阶段'],['price3','强定价'],['both3','两项结合']]:[['plain2','固定'],['dynamic2','动态'],['tail2','尾权'],['joint2','联合']]){
   const line=table.insertRow();line.insertCell().textContent=title
   for(const t of [15,60,300]){
    const v=list.filter(a=>a.sha===c.sha&&a.mode===mode&&+a.budget===t)
    line.insertCell().textContent=v.length===((c.phase||c.adaptive||c.confirm)?2:1)?fmt(v.reduce((s,x)=>s+Number(x.gap),0)*100/v.length,2)+'%':'待计算'
   }
  }
  root.append(table)
  if(c.adaptive)root.append(textEl('small','* 根据首批结果追加，单独解读。'))
 }catch{root.textContent='未读到对照数据'}
}
