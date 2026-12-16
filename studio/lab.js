'use strict'
const $=id=>document.getElementById(id), all=s=>Array.from(document.querySelectorAll(s))
const f=(x,n=4)=>x==null?'—':Number(x).toFixed(n)
const sign=x=>(x>0?'+':'')+f(x)
const base=z=>z.map(i=>'B'+(i+1)).join(' · ')
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const pct=x=>f(100*x,1)+'%'
const table=(header,rows)=>'<div class="table"><table><thead><tr>'+header.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const desc=x=>'<p class="desc">'+x+'</p>'
const names=['风险中性','风险规避']
const states={A:'已发生',R:'恢复',F:'预报',P:'防备',N:'否认',U:'不明确',review:'待复核'}
const status={OPTIMAL_TOL:'容差内最优',INFEASIBLE:'不可行',TIME_LIMIT:'达到时限',LIMIT:'达到时限',NO_ADMITTED_TARGET:'无准入点',FEASIBLE_LIMIT:'可行 · 未证最优'}
const tabs={parallel:['异质机队与并行 LBBD','summary'],frontier:["风险敏感性与分支定价","summary"],scaleup:['扩容与独立风暴回测','summary'],decision:['风险偏好与部署','training'],evidence:['证据诊断','diagnoses'],history:['历史事件回放','history'],speed:['求解器验证','benchmark']}
let train,test,hist,perf,check,diag,dp,ablation,paired,evidence,current,which=1,page=0,layer,map
const load=async url=>{
 const r=await fetch(url)
 if(!r.ok)throw Error('无法打开 '+url)
 return r.json()
}
function download(data,name,type='application/json'){
 const a=document.createElement('a')
 a.download=name;a.href=URL.createObjectURL(new Blob([data],{type}));a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),2000)
}
function show(tab){
 if(!Object.hasOwn(tabs,tab))tab='decision'
 all('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab))
 all('section').forEach(el=>el.hidden=el.id!==tab)
 $('heading').textContent=tabs[tab][0]
 $('export').href='/results/'+(tab==='decision'&&$('sample').value!=='train'?'holdout':tabs[tab][1])+'.json'
 if(tab==='decision'){map.invalidateSize();render()}
 if(tab==='parallel'){
   $('export').href='/parallel/summary.json'
   initParallel().catch(e=>{$('notice').textContent=e.message})
 }
 if(tab==='frontier'){
   $('export').href='/frontier/summary.json'
   initFrontier().catch(e=>{$('notice').textContent=e.message})
 }
 if(tab==='scaleup'){
   $('export').href='/extension/summary.json'
   initStudy().catch(e=>{$('notice').textContent=e.message})
 }
}
const coords=p=>[22.18+p[1]/111320,113.53+p[0]/103083]
function initializeMap(){
 map=L.map('map',{zoomSnap:.25,zoomControl:false,scrollWheelZoom:false,preferCanvas:true})
 L.control.zoom({position:'topright'}).addTo(map)
 localMap(map)
 layer=L.layerGroup().addTo(map)
}
function paint(i){
 const {a,indices,winds,patterns}=current
 const j=indices[i],p=patterns[which],w=winds[j]
 $('position').textContent=(i+1)+' / '+indices.length
 $('windIndex').value=i
 $('prev').disabled=!i;$('next').disabled=i===indices.length-1
 all('#plot button').forEach((b,k)=>b.classList.toggle('selected',k===i))
 all('[data-k]').forEach((b,k)=>b.classList.toggle('active',which===k))
 layer.clearLayers()
 const pts=a.nodes.map(g=>[g.lat,g.lon])
 const homes=p.z.map(k=>coords(train.bases[k]))
 const colors=['#006b62','#914b27']
 const detail=[]
 for(const [k,order] of p.routes[j]){
  const course=[homes[k],...order.map(x=>pts[x]),homes[k]]
  L.polyline(course,{color:'#fff',weight:6,opacity:.8}).addTo(layer)
  L.polyline(course,{color:colors[k],weight:3}).bindTooltip('无人机 '+(k+1)+' · '+order.length+' 个目标').addTo(layer)
  order.forEach((x,m)=>{detail[x]=[k,m]})
 }
 pts.forEach((point,h)=>{
  const [k,m]=detail[h]
  L.circleMarker(point,{radius:a.n>50?3.6:5.3,weight:1.6,color:'white',fillColor:colors[k],fillOpacity:1})
    .bindTooltip('T'+(h+1)+' · '+esc(a.nodes[h].names.join(' × '))+'<br>无人机 '+(k+1)+' · 架次内第 '+(m+1)+' 点').addTo(layer)
 })
 homes.forEach((g,k)=>L.marker(g,{icon:L.divIcon({className:'',html:'<span class="homePin" style="background:'+colors[k]+'">B'+(p.z[k]+1)+'</span>',iconSize:[32,32]})}).addTo(layer))
 $('wind').innerHTML=(w.source.in_archive_holdout==='True'?esc(w.source.timestamp.slice(5,16))+' UTC':'代表风 '+(j+1)+' · '+pct(w.p))+'<br>'+f(Math.hypot(w.u,w.v),2)+' m/s　损失 '+f(p.loss[j])
}
function render(){
 const n=+$('size').value,s=+$('seed').value
 const idx=train.cases.findIndex(c=>c.n===n&&c.seed===s)
 const a=train.cases[idx],b=test.cases[idx],key=$('sample').value
 const data=key==='train'?a:b,winds=key==='train'?train.winds:test.winds
 const patterns=data.policies.map(p=>data.patterns.find(v=>base(p.z)===base(v.z)))
 const indices=winds.map((_,j)=>j).filter(j=>['all','train'].includes(key)||winds[j].source.catalog_event_id===key)
 current={a,b,indices,winds,patterns}
 $('export').href='/results/'+(key==='train'?'training':'holdout')+'.json'
 const same=base(patterns[0].z)===base(patterns[1].z)
 $('switch').textContent=same?'驻机相同':'驻机改变'
 const values=data.policies.map(p=>key==='train'?p:p[key])
 $('numbers').innerHTML=table(['策略','驻机基地','期望损失','CVaR 90%'],values.map((v,k)=>['<span class="key '+(k?'alt':'')+'">'+names[k]+'</span>',base(patterns[k].z),f(v.mean),f(v.cvar)]))
 const max=Math.max(...patterns.flatMap(p=>indices.map(j=>p.loss[j])))
 $('plot').replaceChildren(...indices.map((j,i)=>{
   const b=document.createElement('button')
   b.title='情景 '+(i+1)+' · '+patterns.map((p,k)=>names[k]+' '+f(p.loss[j])).join(' / ')
   b.setAttribute('aria-label',b.title)
   b.innerHTML=patterns.map(p=>'<i style="height:'+pct(p.loss[j]/max)+'"></i>').join('')
   b.onclick=()=>paint(i)
   return b
 }))
 $('axis').innerHTML='<span>0 – '+f(max,3)+'</span><span>'+(key==='all'?'风神　1–25　/　凤凰　26–50':key==='train'?'代表情景顺序':'按观测时间排列')+'</span>'
 $('note').textContent=(key==='train'?'训练':'留出')+'风下，规避策略的期望损失变化 '+sign(values[1].mean-values[0].mean)+'，尾部损失变化 '+sign(values[1].cvar-values[0].cvar)+'。'+(same?'两种策略复用相同路线。':'负值表示损失下降。')
 $('windIndex').max=indices.length-1
 map.fitBounds([...a.nodes.map(g=>[g.lat,g.lon]),...train.bases.map(coords)],{padding:[42,42],animate:false})
 paint(0)
 $('bounds').innerHTML=table(['策略','风险权重 λ','有效下界','可行上界','相对间隙','定价新增列','结论'],a.policies.map((p,k)=>[names[k],p.lam,f(p.lb),f(p.ub),pct(p.relative_gap),a.patterns[p.index].stats.added,status[p.status]]))+
 desc('从 '+a.population.toLocaleString()+' 个地图交点抽取嵌套样本。到达即完成巡检。每个子问题搜索 5 个分支节点，每节点最多 6 轮定价。两种策略分别比较各自目标的上下界。定价新增列数按选定部署的 30 个情景合计。')+
 desc('完整风资料截止于 2025 年 10 月 18 日零时（UTC+8）。实验固定三个候选基地、两架同型机与两个开启基地。路口仅用于控制计算规模，未经水浸确认。')
 const enhanced=summary2.bounds.filter(r=>r.n===n&&r.seed===s)
 $('bounds').insertAdjacentHTML('beforeend',desc('上表为首版。保持同一组路线并强化下界后，'+enhanced.map((r,k)=>names[k]+'下界 '+f(r.new_lb,5)+'，间隙 '+pct(r.new_gap)).join('　/　')+'。'))
 if(n===10){
   const oracle=dp.cases.find(v=>v.seed===s)
   $('bounds').insertAdjacentHTML('beforeend',desc('独立动态规划给出的精确值　'+oracle.policies.map((p,i)=>names[i]+' '+f(p.ub,6)+'，当前解偏差 '+f(100*(a.policies[i].ub/p.ub-1),2)+'%').join('　/　')))
 }
 $('confirmation').replaceChildren()
}
function totals(){
 const rows=train.cases.map((c,i)=>{
  const [a,b]=test.cases[i].policies
  return [c.seed,c.n,base(a.z),base(b.z),a.all.mean,b.all.mean,a.all.cvar,b.all.cvar,b.all.cvar-a.all.cvar,c.policies[1].relative_gap]
 })
 const titles=['种子','目标','中性基地','规避基地','中性期望','规避期望','中性尾部','规避尾部','尾部变化','规避间隙']
 $('overall').innerHTML=desc('按相同的 50 条留出小时风比较。共 '+rows.filter(r=>r[2]!==r[3]).length+' 组改变驻机，尾部损失下降 '+rows.filter(r=>r[8]<0).length+' 组，上升 '+rows.filter(r=>r[8]>0).length+' 组。点击目标数可在上方查看对应路线。')+
 table(titles,rows.map(r=>[r[0],'<button class="link" data-view="'+r[0]+'-'+r[1]+'">'+r[1]+' ↗</button>',r[2],r[3],...r.slice(4,8).map(v=>f(v)),sign(r[8]),pct(r[9])]))
 all('[data-view]').forEach(b=>b.onclick=()=>{
   const [seed,n]=b.dataset.view.split('-')
   $('seed').value=seed;$('size').value=n;$('sample').value='all';render();scrollTo(0,0)
 })
 $('csv').onclick=()=>download('\ufeff'+[titles,...rows].map(r=>r.join(',')).join('\r\n'),'holdout-pairs.csv','text/csv;charset=utf-8')
}
function evidenceView(){
 const s=$('state').value,id=$('event').value,q=$('keyword').value.trim()
 const rows=evidence.filter(r=>(!s||r.state===s)&&(!id||r.event===id)&&(!q||[r.quote,r.id,r.title].some(x=>x.includes(q))))
 const pages=Math.ceil(rows.length/10)
 page=Math.max(0,Math.min(page,pages-1))
 $('back').disabled=!page;$('forward').disabled=page+1>=pages
 $('total').textContent=rows.length+' 条'
 $('page').textContent=(pages?page+1:0)+' / '+pages
 const note=(p,k)=>'<div><b>'+['抽取','核验'][k]+'</b>　'+(p?states[p[0]]+'　'+esc(p[1].join('、')||'无地名')+'<br>「'+esc(p[2])+'」':'原文未对齐')+'</div>'
 $('eRows').innerHTML=rows.slice(page*10,page*10+10).map(r=>'<div class="record"><small>'+esc(r.event)+'　'+esc(r.id)+'　'+esc(r.published)+'　'+states[r.state]+'</small><a target="_blank" rel="noopener" href="'+esc(r.url)+'">'+esc(r.title)+' ↗</a><p>'+esc(r.quote)+'</p><div class="dual">'+[r.first,r.second].map(note).join('')+'</div></div>').join('')||'<p>没有匹配的片段。</p>'
}
function historyView(){
 const rows=hist.events.filter(r=>$('empty').checked||r.tasks.length)
 $('hRows').innerHTML=desc('共 65 个窗口，12 个生成条件任务。区域代理不代表该设施发生水浸。点击事件可按原始风参数重新求解，耗时约 1 至 50 秒。')+table(['事件','片段','实况一致','目标','路线 LBBD','下界','上界','独立对照','对照值'],rows.map(r=>[
 '<a href="/?event='+encodeURIComponent(r.event)+'">'+esc(r.event+' '+r.name)+' ↗</a>',r.count,r.observed,r.tasks.length,status[r.status],f(r.certificate?.lb),f(r.certificate?.ub),r.comparison==='duty_pricing'?'精确定价':r.comparison?'完整 MILP':'—',f(r.comparison_value)]))+
 desc('马鞍窗口的路环目标在当前电池和基地设定下超出单架次航程。山竹窗口的全路线 LBBD 到时停止，精确定价另得下界 '+f(hist.events.find(r=>r.event==='2018-06').pricing_lb,8)+'。无准入点只说明证据不足。')
}
function extra(){
 const repeats=[10,20].map(n=>{
   const groups=['arc_milp','price1','price2'].map(method=>paired.rows.filter(r=>r.n===n&&r.method===method))
   const times=groups.map(group=>group.map(r=>r.wall_s).sort((a,b)=>a-b)[1])
   return [n,...groups.map((g,i)=>f(times[i],3)+' s　('+g.filter(r=>r.ub!=null).length+'/3)'),f(times[1]/times[2],2)+' ×']
 })
 const exact=dp.cases.map(v=>{
   const c=train.cases.find(c=>c.n===10&&c.seed===v.seed)
   return [v.seed,...v.policies.flatMap((p,i)=>[base(p.z),f(p.ub,5),f(100*(c.policies[i].ub/p.ub-1),2)+'%'])]
 })
 const ab=ablation.cases
 const effect=[0,1,2].map(i=>{
    const elapsed=ab.reduce((s,c)=>s+c.variants[i].seconds,0)
    const diff=ab.map(c=>1-c.variants[i].policies[1].ub/c.variants[0].policies[1].ub)
    return [['初始方案与局部搜索','加入根节点定价','继续分支定价'][i],f(elapsed,2),diff.filter(v=>v>1e-7).length+' / '+ab.length,f(diff.reduce((s,v)=>s+v,0)*100/ab.length,3)+'%']
 })
 $('extra').innerHTML='<h2>10 与 20 目标重复计时</h2>'+desc('轮换顺序运行三次。括号内为得到整数可行解的次数。完整航段 MILP 限时 30 秒。定价 LBBD 固定节点预算，加速比仅比较单、双进程的中位耗时。')+
 table(['目标','完整航段 MILP','单进程定价 LBBD','双进程定价 LBBD','并行加速比'],repeats)+
 '<a href="/results/paired_scale.json" download>下载 18 次重复计时 ↗</a><br><br><h2>10 目标精确对照</h2>'+desc('子集动态规划独立重算三个基地对的全部补救值。表内偏差为定价方案相对精确最优值的偏差。')+
 table(['种子','中性最优基地','精确值','中性偏差','规避最优基地','精确值','规避偏差'],exact)+
 '<a href="/results/exact_ten.json" download>下载精确解 ↗</a>　<a href="/results/sensitivity.json" download>下载 150 情景对照 ↗</a><br><br><h2>定价消融</h2>'+
 desc('比较 25 个配对实例的风险规避目标值。以局部搜索为基准，改进为正表示目标值降低。各组耗时不同。')+
 table(['方法','累计秒数','改善组数','平均相对改善'],effect)+'<a href="/results/ablation.json" download>下载消融结果 ↗</a>'
}
function speed(){
 const med=(r,k)=>{const v=r.runs.filter(x=>x.method===k).map(x=>x.seconds).sort((a,b)=>a-b);return v[Math.floor(v.length/2)]}
 $('bench').innerHTML=desc('每个实例运行三轮，轮换顺序。表内为含建模与进程启动的中位秒数，计时预算 25 秒，完整 MILP 采用全路线模型。独立枚举用于核验。')+
 table(['目标 × 情景','基地数','λ','枚举最优值','完整 MILP','单进程 LBBD','双进程 LBBD','双进程加速比','最优次数'],perf.cases.map(r=>[r.n+' × '+r.m,r.p,r.lam,f(r.oracle,6),...['milp','lbbd1','lbbd2'].map(k=>f(med(r,k),3)),f(med(r,'lbbd1')/med(r,'lbbd2'),2)+' ×',r.runs.filter(x=>x.status==='OPTIMAL_TOL').length+' / '+r.runs.length]))+
 desc('4 目标 × 6 情景的完整 MILP 三轮均超时。加速比以单进程 LBBD 为分子。计时包含必要的清理工作，可能超过名义时限。')
 $('scale').innerHTML=desc('布点种子 42，30 个训练情景，λ = 0.5。有限定价返回可行方案和有效下界，未证明全局最优。完整航段 MILP 的时间预算为 30 秒。')+
 table(['目标','LBBD 秒','下界','上界','相对间隙','完整 MILP 秒','MILP 结果'],check.rows.map(r=>[r.n,f(r.lbbd.seconds,2),f(r.lbbd.lb),f(r.lbbd.ub),pct(r.lbbd.gap/r.lbbd.ub),f(r.milp?.seconds,2),r.milp?status[r.milp.status]+(r.milp.ub==null?' · 无解返回':''):'未运行']))+
 '<a href="/results/scale_check.json" download>下载规模验证记录 ↗</a>'
}
async function compute(){
 const a=current.a,k=which,lam=a.policies[k].lam,iterations=+$('strength').value,strong=iterations>0
 const button=$('compute')
 button.disabled=true;button.textContent='本机并行求解中…'
 try{
 const r=await fetch('/rerun',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({seed:a.seed,n:a.n,lam,strong,iterations})})
 const d=await r.json()
 if(!r.ok)throw Error(d.error)
 const line=(strong?(iterations===360?'120 + 360 轮 · ':'120 轮 · '):'首版下界 · ')+'种子 '+a.seed+' · '+a.n+' 点 · '+names[k]+'　'+status[d.status]+'　上下界 ['+f(d.lb,6)+', '+f(d.ub,6)+']　'+f(d.seconds,2)+' 秒　'
 $('confirmation').textContent=line
 const b=document.createElement('button');b.className='link';b.textContent='保存本次路线与割'
 b.onclick=()=>download(JSON.stringify(d),'lbbd-'+a.seed+'-'+a.n+'.json')
 $('confirmation').append(b)
 }catch(e){$('confirmation').textContent=e.message}
 finally{button.disabled=false;button.textContent='重新求解当前部署问题'}
}
async function main(){
 [train,test,hist,perf,check,diag,dp,ablation,paired,evidence]=await Promise.all([...['training','holdout','history','benchmark','scale_check','diagnoses','exact_ten','ablation','paired_scale'].map(x=>load('/results/'+x+'.json')),load('/evidence')])
 if([check,dp,ablation,paired].some(x=>x.train_sha256!==test.train_sha256))throw Error('结果版本不一致，请完成实验后重新加载。')
 initializeMap()
 await loadExtension()
 for(const n of train.sizes)$('size').add(new Option(n+' 个',n))
 for(const s of train.seeds)$('seed').add(new Option(s,s))
 $('size').value='20';$('seed').value='2026'
 for(const id of ['size','seed','sample'])$(id).onchange=render
 $('compute').onclick=compute
 $('verify').onclick=async()=>{
  const b=$('verify')
  b.disabled=true
  $('verified').textContent='正在重算到达、能耗、覆盖和尾部损失…'
  try{
    const r=await fetch('/verify',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'})
    const d=await r.json()
    if(!r.ok)throw Error(d.error)
    $('verified').innerHTML='<div class="memo">已通过　'+d.evidence+' 条片段 · '+d.events+' 个窗口 · '+d.plans+' 套情景方案 · '+d.scales+' 个规模 · 共 '+d.extension.test_storm_ids+' 个回测风暴编号 · '+d.extension.fleet_test.toLocaleString()+' 套扩容留出方案　<button id="saveAudit" class="link">保存校验摘要</button></div>'
    $('saveAudit').onclick=()=>download(JSON.stringify(d,null,2),'verification.json')
  }catch(e){$('verified').textContent=e.message}
  finally{b.disabled=false}
 }
 all('[data-k]').forEach(b=>b.onclick=()=>{which=+b.dataset.k;paint(+$('windIndex').value)})
 $('windIndex').oninput=()=>paint(+$('windIndex').value)
 $('prev').onclick=()=>paint(+$('windIndex').value-1)
 $('next').onclick=()=>paint(+$('windIndex').value+1)
 $('eHead').innerHTML=desc('1,402 个片段对应 766 条不同原文。DeepSeek Flash 分两轮处理。类别与地名均一致才保留判断，分歧转复核。筛查结果尚未与人工标注对照。')
 $('event').add(new Option('全部事件',''));$('state').add(new Option('全部类别',''))
 hist.events.forEach(e=>$('event').add(new Option(e.event+' '+e.name,e.event)))
 for(const [k,v] of Object.entries(states))$('state').add(new Option(v+' · '+diag.meta.states[k],k))
 for(const id of ['event','state','keyword'])$(id).oninput=()=>{page=0;evidenceView()}
 $('back').onclick=()=>{page--;evidenceView()};$('forward').onclick=()=>{page++;evidenceView()}
 $('empty').onchange=historyView
 totals();speed();extra();evidenceView();historyView()
 all('[data-tab]').forEach(b=>b.onclick=()=>{location.hash=b.dataset.tab})
 window.onhashchange=()=>show(location.hash.slice(1))
 $('notice').textContent=''
 show(location.hash.slice(1))
}
main().catch(e=>{$('notice').textContent='读取失败 · '+e.message;console.error(e)})
