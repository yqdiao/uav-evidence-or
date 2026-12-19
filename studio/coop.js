'use strict'
let coopResult=null,coopActive=false,coopBusy=false,coKey='',coHistory=[],coCtrl
function selectedPolicy(x,k,test){
 if(!live&&!test&&coopActive&&coopResult?.sha===x.sha&&coopResult.lam===k*.5)return coopResult.policy
}
function syncCoop(){
 $('coopOpen').hidden=!!live||!!c.city
 if(live||c.city){$('coopPanel').hidden=true;return}
 const key=c.sha+'-'+risk
 if(key!==coKey&&!coopBusy){
  for(const opt of $('coMode').options)if(['search6','ref6'].includes(opt.value))opt.disabled=c.n!==100
  if(c.confirm)$('coMode').value='search6'
  else if(c.n!==100&&['search6','ref6'].includes($('coMode').value))$('coMode').value='control4'
  coKey=key;matchedResults(key);coopResult=null;coopActive=false;coHistory=[]
  $('coGraph').replaceChildren();$('coJobs').replaceChildren()
  $('coApply').disabled=$('coExport').disabled=true
  $('coStatus').textContent=c.confirm?'独立复验 · 全局反馈和全弧参照在线双进程，归档单进程。':c.adaptive?'100 点复验 · 初始部署 24 组 · 新协调器在线双进程，归档单进程。':c.phase?'左侧为复验首轮方案。新策略双进程，旧策略四进程，归档每条轨迹单进程。阶段按所选总预算切换。':'从 24 组初始驻机结果续算。训练风 30 个，预热和复核单独计时。左侧为长时归档。新策略双进程，旧策略四进程，归档单进程。'
 }
 $('coCase').textContent=c.n+' 点 · '+c.seed+' · '+(risk?'λ 0.5':'λ 0')
 if(r===coopResult?.policy){
  $('curve').replaceChildren(textEl('strong','协同续算 · 训练风 · '+coopResult.mode),textEl('div','均值 '+fmt(r.mean)+'　CVaR₉₀ '+fmt(r.cvar)))
 }
}
function graphCo(){
 const a=coHistory,last=a.at(-1),lo=a[0].lb,span=a[0].ub-lo||1
 const line=k=>a.map(v=>(2+296*v.t/Math.max(.001,last.t))+','+(73-70*(v[k]-lo)/span)).join(' ')
 const box=$('coGraph')
 box.innerHTML='<div class="coTitle"><b style="color:#007667">下界 '+fmt(last.lb)+'</b><b style="color:#b55719">上界 '+fmt(last.ub)+'</b><strong>'+fmt(last.gap*100,2)+'%</strong></div><svg role="img" aria-label="随时间变化的上下界" viewBox="0 0 300 76"><path d="M2 4H298M2 38H298M2 73H298" stroke="#e0e9e8" stroke-dasharray="4 3"/><g fill="none" stroke-width="2"><polyline stroke="#007667" points="'+line('lb')+'"/><polyline stroke="#b55719" points="'+line('ub')+'"/></g></svg>'
 box.append(textEl('small','0 → '+fmt(last.t,2)+' 秒　'+(a.length-1)+' 轮　初始间隙 '+fmt(100*a[0].gap,2)+'%'))
}
function showCoJobs(jobs){
 const lb=jobs.filter(j=>j.role==='LB').length
 const label=({routes:'路线优先',pricing:'定价优先',fixed:'固定配额',feedback:'收益反馈'})[jobs[0]?.phase]||'协调器'
 $('coJobs').replaceChildren(textEl('strong',label+'　下界 × '+lb+'　上界 × '+(jobs.length-lb)))
 for(const j of jobs){
  const row=textEl('div',j.role==='LB'?'定价':'路线','coJob '+j.role)
  if(j.depth)row.textContent+=' ×'+j.depth
  row.append(textEl('span',j.z.map(i=>'B'+(1+i)).join(' ')),textEl('span','风 '+(1+j.o)),textEl('span','尾权 '+fmt(j.q*100,1)+'%'))
  $('coJobs').append(row)
 }
}
function coEvent(e){
 if(e.type==='error')throw Error('求解失败 · '+e.reason)
 if(e.type==='loading'&&e.sha!==c.sha)throw Error('地图与求解实例不一致')
 if(e.type==='step'){coHistory.push(e);graphCo();$('coStatus').textContent='正在搜索 · 当前最佳驻机 '+e.best.map(i=>'B'+(1+i)).join(' / ')}
 if(e.type==='dispatch')showCoJobs(e.jobs)
 if(e.type==='done'){
  const a=e.result
  if(a.sha!==c.sha||a.lam!==risk*.5)throw Error('实例已改变')
  coopResult=a
  $('coStatus').textContent='主问题和路线已复核 · 续算 '+fmt(a.elapsed,2)+' 秒 · 全程 '+fmt(a.wall,2)+' 秒'
  if(coHistory.length>1)showCoJobs(coHistory.at(-1).jobs)
  $('coApply').disabled=$('coExport').disabled=false
 }
}
$('coopOpen').onclick=()=>{stop();$('coopPanel').hidden=false;syncCoop();$('coopPanel').scrollIntoView({block:'nearest'})}
$('coClose').onclick=()=>{$('coopPanel').hidden=true}
$('coApply').onclick=()=>{coopActive=true;$('sample').value='train';focus=-1;sample();fit()}
$('coReset').onclick=()=>{coopActive=false;selectWind();fit()}
$('coExport').onclick=()=>saveJSON(coopResult,'cooperative-'+c.seed+'-'+c.n+'-'+coopResult.mode+'.json')
$('coRun').onclick=async()=>{
 if(coopBusy){coCtrl.abort();return}
 stop();coopBusy=true;coopResult=null;coopActive=false;coHistory=[]
 $('coJobs').replaceChildren();$('coGraph').replaceChildren()
 $('coApply').disabled=$('coExport').disabled=true
 const lock=b=>document.querySelectorAll('#size,#seed,[data-risk],#experiment,#coMode,#coTime,#coReset,#coClose').forEach(el=>el.disabled=b)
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
 }catch(err){$('coStatus').textContent=coCtrl.signal.aborted?'已停止接收，工作进程将在批次结束后释放。':err.message}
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
  root.replaceChildren(textEl('small',(c.phase||c.adaptive||c.confirm)?'两次重复的平均间隙 · 300 秒轨迹截点':'相对间隙 · 首轮检查点续算 · 4 个任务依次执行'))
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
