'use strict'
const lab=$('labSheet'), states={A:'已发生水浸',F:'预报',N:'否认',R:'恢复或退水',U:'信息不足',P:'一般防备',review:'需复核'}
let preview=null,report=null,busy=false,version=0
const yuan=x=>'¥'+(x/1e6).toFixed(6)
function textEl(tag,s,cls=''){
 const el=document.createElement(tag);el.textContent=s;el.className=cls;return el
}
function sourceLink(row){
 const el=textEl('a','政府原文 ↗')
 if(/^https?:\/\//.test(row.url)){el.href=row.url;el.target='_blank';el.rel='noopener noreferrer'}
 return el
}
function configureSamples(){
 fill('sample',live?[['train','训练风 · '+live.winds.length]]:[['train','训练风 · 30'],['all','留出风 · 125'],...h.storms.map(x=>[x.sid,x.name])])
}
function activate(x){
 $('areaBar').hidden=!!x;live=x;focus=-1
 $('design').hidden=!!x;$('current').hidden=!x;$('links').hidden=!!x
 document.querySelector('.head small').textContent=x?'澳门   /   通报条件仿真':'澳门   /   受控布点仿真'
 document.querySelector('.head h1').textContent=x?x.event.simplified+' · '+x.case.n+' 个目标':'异质机队调度'
 if(x)$('scope').textContent='截止 '+x.event.T0.slice(0,16).replace('T',' ')+' · '+(x.mode==='archive'?'双角色归档':x.mode+' 第 '+(x.page+1)+' 批')+' · 路网代理点，未经人工标注'
 configureSamples();sample();fit();lab.close()
}
function paintBounds(){
 const box=$('curve')
 box.replaceChildren();box.hidden=false
 box.append(textEl('div','训练均值 '+fmt(r.mean)+'　CVaR₉₀ '+fmt(r.cvar),'pair'))
 if(c.city){
  const [a,b]=$('links').children
  a.href='/city/runs.csv';a.textContent='等时对照 ↓'
  b.href='/city/risk.csv';b.textContent='风险与留出 ↓';b.hidden=false
  box.append(textEl('div','留出均值 '+fmt(r.test.mean)+'　CVaR₉₀ '+fmt(r.test.cvar),'pair'),
    textEl('small','15 秒风险规避 · 两次平均间隙　固定 '+fmt(c.gaps[0]*100,2)+'% / 协同 '+fmt(c.gaps[1]*100,2)+'%'))
  return
 }
 const data=live?live.trace.map(t=>t.bounds[risk]).filter(t=>t&&t.ub!=null).map(t=>[t.lb,t.ub]):
 c.independent&&risk?stages.filter(v=>+v[0]===c.n&&+v[1]===c.seed).map(v=>[+v[6],+v[7]]):[]
 if(!live){
  const link=$('links').querySelector('a')
  link.href=c.independent?'/paper6_long/bounds.csv':'/advances/bounds.csv'
  link.textContent=(c.independent?'独立组':'开发组')+'风险规避界 ↓'
  $('links').lastElementChild.hidden=c.independent
  if(c.confirm){
   link.href='/confirm/results.csv';link.textContent='独立验证 ↓'
   box.append(textEl('small','100 点 · 独立验证组 · 共同首轮方案'))
  }else if(c.adaptive){
   link.href='/adaptive/results.csv';link.textContent='100 点等时实验 ↓'
   box.append(textEl('small','独立布点 · 首轮检查点 · 在协同搜索中续算'))
  }else if(c.phase){
   link.href='/phase/results.csv';link.textContent='重复等时实验 ↓'
   box.append(textEl('small','复验组 · 首轮检查点 · 可在协同搜索面板续算'))
  }else if(c.independent)box.append(textEl('small',risk?'同深度主实验，不含追加搜索':'复用风险规避搜索的界和路线，按均值重选'))
 }
 if(data.length<2)return
 const lo=Math.min(...data.flat()),scale=Math.max(...data.flat())-lo||1
 const path=k=>data.map((v,i)=>(i*276/(data.length-1)+2)+','+(57-52*(v[k]-lo)/scale)).join(' ')
 const chart=document.createElement('div')
 chart.innerHTML='<svg viewBox="0 0 280 61" aria-label="逐批上下界" role="img"><path d="M2 5H278 M2 31H278 M2 57H278" stroke="#dce6e6" stroke-dasharray="3 3"/><g fill="none" stroke-width="2" stroke-linejoin="round"><polyline points="'+path(1)+'" stroke="#ba550c"/><polyline points="'+path(0)+'" stroke="#007667"/></g></svg>'
 box.append(chart,textEl('small','绿线为下界，橙线为上界 · '+data.length+' 批'))
}
async function post(path,args){
 const resp=await fetch('/mission-'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)})
 const value=await resp.json()
 if(!resp.ok)throw Error(value.error||'请求失败')
 return value
}
const query=()=>({event:$('storm').value,mode:$('channel').value,n:+$('scenarios').value,page:+$('batch').value})
function render(p,done){
 const root=$('items');root.replaceChildren()
 $('labBody').scrollTop=0
 const items=p.rows
 const count=p.jobs.filter(j=>!j.cached).length
 const mode=p.mode==='archive'?'离线归档':p.mode==='M'?'双角色 M':'单角色 S'
 const subtitle=mode+' · '+p.event.simplified+' · 截止 '+p.event.T0.slice(0,16).replace('T',' ')+' UTC+8'+(p.total?' · '+items.length+' / '+p.total+' 条片段':'')
 $('notice').textContent=subtitle
 if(done){
  const pending=Object.values(p.decisions).filter(v=>v.state==='review').length
  const desc=p.reason||p.case.n+' 个目标 · '+p.winds.length+' 个风情景 · '+p.trace.length+' 组驻机 · '+fmt(p.seconds,2)+' 秒求解'
  root.append(textEl('strong',desc,'summary'),textEl('p','证据分歧或格式待核 '+pending+' 条，地理待核 '+p.audit.findings.filter(a=>a.status==='review').length+' 项。仅对已匹配的历史片段做条件仿真，不能代表完整灾情。'))
  for(const u of p.unreachable||[])root.append(textEl('div','情景 '+u.wind+' · '+u.target+' · 最短往返 / 续航上限（分）　'+u.types.map((a,k)=>['A','B'][k]+' '+fmt(a.minimum,2)+' / '+fmt(a.limit,1)).join('　'),'comparison'))
  if(p.case){
   const [a,b]=p.case.policies
   root.append(textEl('p','三个并行进程 · '+p.training.train_ids.length+' 场训练事件 · 域内 '+p.training.inside+' / '+p.training.total+' 条风记录。机队顺序为 A1、A2、B1。'))
   for(const [name,s] of [['风险中性',a],['风险规避',b]])root.append(textEl('div',name+'　'+s.z.map(i=>'B'+(i+1)).join(' / ')+'　训练均值 '+fmt(s.mean)+'　CVaR₉₀ '+fmt(s.cvar)+'　间隙 '+fmt(s.gap*100,4)+'%','comparison'))
  }
  $('bill').textContent='本次估算 '+yuan(p.estimate)+' · '+count+' 次新请求 · 全程 '+fmt(p.elapsed,1)+' 秒'
 }else{
  const v=p.coverage
  const explain=textEl('div','','coverage')
  explain.append(textEl('strong','通报和风场覆盖'),textEl('div','归档 '+v.documents.length+' 篇　准入 '+v.eligible+' 篇　水浸片段 '+p.total+' 条'),
   textEl('div','本场风 '+v.target_hours+' 条（仅评价）　训练风 '+v.training.inside+' 条 · '+v.training.train_ids.length+' 场'),
   textEl('div','请求 '+p.n+' 个情景，实际生成 '+v.winds.length+' 个'+(v.winds.length<p.n?'，受不同风矢量数量限制':'')))
  const wind=document.createElement('details')
  wind.append(textEl('summary','查看训练情景、来源事件与概率'))
  for(const [i,w] of v.winds.entries())wind.append(textEl('div',(i+1)+' · '+w.source.catalog_event_id+' · 东 '+fmt(w.u,2)+' 北 '+fmt(w.v,2)+' m/s · '+fmt(w.p*100,2)+'%'))
  if(v.winds.length)explain.append(wind)
  const docs=document.createElement('details')
  docs.append(textEl('summary','原文目录 · 包含未准入记录'))
  for(const row of v.documents){
   const entry=textEl('div',(row.screen==='pre_T0_candidate'?'准入':'未准入')+' · '+row.published+' '+row.title+' ')
   entry.append(sourceLink(row));docs.append(entry)
  }
  if(v.documents.length)explain.append(docs)
  const save=textEl('button','导出覆盖与训练风 JSON')
  save.onclick=()=>saveJSON({event:p.event,requested:p.n,fragments:p.total,...v},'coverage-'+p.event.event_id+'.json')
  explain.append(save);root.append(explain)
  root.append(textEl('p',p.blocked||(!items.length?v.reason+' 没有可发送的片段，不调用 DeepSeek。可切换到卡努或山竹查看归档任务。':p.mode==='archive'?'读取全部匹配片段及本地双角色归档。不会调用 API。':'每批最多 6 条，仅处理当前批次。相同请求复用本机缓存。新请求将向 DeepSeek 发送下方原句和任务指令。')))
  $('bill').textContent=p.mode==='archive'?'本地 LBBD · 无 API 费用':count+' 次新请求 · 预计预留 '+yuan(p.reserve)+' · 地图累计 '+yuan(p.spent)+' / ¥0.50'
 }
 for(const job of p.jobs){
  const item=document.createElement('details')
  item.append(textEl('summary',(job.role?'另行核验':'事件抽取')+' · '+(job.cached?'缓存':done?'已调用':'待发送')+(done?' · '+job.input+' 输入 / '+job.output+' 输出 tokens':'')+' · 请求内容'),textEl('pre',JSON.stringify(job.request,null,2)))
  root.append(item)
 }
 for(const row of items){
  const line=document.createElement('div');line.className='evidence'
  const d=p.decisions?.[row.id]
  if(d){
   const nodes=p.audit.tasks.filter(a=>a.evidence.includes(row.id))
   line.append(textEl('b',states[d.state]+(nodes.length?'　→ '+nodes.map(a=>a.name).join('、'):d.state==='A'?' · 地理待核':' · 未入模'),nodes.length?'accepted':''))
  }
  line.append(textEl('div',row.quote),textEl('small',row.published+'  ·  '+row.id+'　'),sourceLink(row))
  if(d){
   const audit=p.explanation[row.id]
   line.append(textEl('p',audit.reason+'。'+audit.targets.map(t=>t.id+' · '+t.name+'（'+t.merged+' 条依据）').join('、')))
   const proof=document.createElement('details')
   proof.append(textEl('summary','复核原文与准入规则'),textEl('pre','来源匹配 '+audit.match+'\n发布时间 '+row.published+' ≤ '+p.event.T0+'\n原文 SHA-256 '+row.sha+'\n片段 SHA-256 '+d.hash))
   line.append(proof)
   for(const [k,v] of [['抽取',d.first],['核验',d.second]])if(v)line.append(textEl('p',k+' · '+states[v[0]]+'　'+v[1].join('、')+'　“'+v[2]+'”'))
   for(const a of p.audit.findings.filter(a=>a.evidence===row.id))line.append(textEl('p',a.reason||a.rule+'　'+a.feature.lon+' E　'+a.feature.lat+' N'))
  }
  root.append(line)
 }
 $('download').hidden=!done
 $('analyze').textContent=done?(p.case?'查看航线 →':'返回设置'):p.reserve?'确认付费并求解':'本地求解 →'
 if(!done&&!items.length)$('analyze').textContent='无片段，无法求解'
 $('analyze').disabled=!done&&(!items.length||!!p.blocked)
}
async function refresh(reset=true){
 const ticket=++version
 preview=null;report=null
 $('download').hidden=true;$('analyze').disabled=true;$('items').replaceChildren();$('notice').textContent='校验通报版本…';$('bill').textContent=''
 if(reset)fill('batch',[[0,'1']])
 try{
  const p=await post('preview',query())
  if(ticket!==version)return
  preview=p
  $('pageLabel').hidden=p.pages===1
  fill('batch',Array.from({length:p.pages},(_,i)=>[i,(i+1)+' / '+p.pages]))
  $('batch').value=p.page
  render(p,false)
 }catch(e){if(ticket===version)$('notice').textContent=e.message}
}
$('experiment').onclick=async()=>{
 stop();lab.showModal()
 try{
  if(!$('storm').length){
   const meta=await fetch('/meta').then(x=>x.json())
   const archive=await fetch('/mission_windows.csv').then(r=>r.text())
   const counts=new Map(archive.trim().split('\n').slice(1).map(row=>row.split(',')).map(v=>[v[0],+v[4]]))
   fill('storm',meta.events.map(e=>[e.event_id,e.event_id+' · '+e.simplified+(counts.get(e.event_id)?' · 归档 '+counts.get(e.event_id)+' 点':+e.unique_docs?' · '+e.unique_docs+' 篇':' · 缺通报')]))
   $('storm').value='2017-08'
  }
  await refresh()
 }catch(e){$('notice').textContent=e.message}
}
for(const id of ['storm','scenarios','channel','batch'])$(id).onchange=()=>refresh(id==='storm'||id==='channel')
$('analyze').onclick=async()=>{
 if(report){if(report.case)activate(report);else refresh(false);return}
 const p=preview
 if(!p||busy)return
 if(p.reserve&&!confirm('向 DeepSeek 发送本批公开通报，预计预留 '+yuan(p.reserve)+'。实际扣费以服务商账单为准。继续？'))return
 busy=true
 const lock=v=>lab.querySelectorAll('select,button').forEach(x=>x.disabled=v)
 lock(true);$('notice').textContent=p.reserve?'正在请求 DeepSeek，完成后将并行求解…':'正在校验地理位置并求解各风情景…'
 try{
  report=await post('run',{...query(),signature:p.signature,paid:p.reserve>0})
  render(report,true)
 }catch(e){
  preview=null;$('notice').textContent=e.message+'。请重新预览缓存和费用，未自动重试。'
 }finally{busy=false;lock(false);$('analyze').disabled=!preview&&!report}
}
$('inspect').onclick=()=>{
 stop();++version;report=live
 $('storm').value=live.event.event_id;$('channel').value=live.mode;$('scenarios').value=live.n
 $('pageLabel').hidden=live.pages===1
 fill('batch',Array.from({length:live.pages},(_,i)=>[i,(i+1)+' / '+live.pages]));$('batch').value=live.page
 lab.showModal();render(live,true)
}
$('download').onclick=()=>saveJSON(report,['mission',report.event.event_id,report.mode,report.signature.slice(0,10)].join('-')+'.json')
function saveJSON(value,name){
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}))
 a.download=name
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
$('restore').onclick=()=>activate(null)
$('dismiss').onclick=()=>lab.close()
lab.oncancel=e=>{if(busy)e.preventDefault()}
