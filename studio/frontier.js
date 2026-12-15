'use strict'
async function initFrontier(){
 if($('heat').childElementCount)return
 const d=await load('/frontier/summary.json')
 const conf=a=>Number((a*100).toFixed(1))+'%'
 const tag=v=>'<span class="'+(v>1e-8?'rise':v< -1e-8?'fall':'')+'">'+(v>0?'+':'')+f(v,6)+'</span>'
 const list=k=>[...new Set(d.sweep.map(r=>r[k]))]
 const head=x=>'<span>'+x+'</span>'
 $('heat').innerHTML=head('α / λ')+list('lam').map(head).join('')+list('alpha').map(a=>head(conf(a))+d.sweep.map((r,i)=>{
  if(r.alpha!==a)return ''
  const level=Math.ceil(r.changed/5)
  return '<button data-risk="'+i+'" class="level'+level+'" aria-label="α '+conf(a)+' λ '+r.lam+' 改变 '+r.changed+' 组">'+r.changed+'</button>'
 }).join('')).join('')
 function select(i){
  const r=d.sweep[i]
  all('#heat button').forEach(b=>b.setAttribute('aria-pressed',+b.dataset.risk===i))
  $('pairTag').textContent='α '+conf(r.alpha)+'　λ '+r.lam
  $('riskNote').textContent='在 '+conf(r.alpha)+' 置信水平下，'+r.dominant+' 组的中性方案也取得最低训练 CVaR。其余 '+(125-r.dominant)+' 组存在尾部损失更低的备选部署。'
  const nums=[r.down,r.up,125-r.up-r.down]
  $('pairDetail').innerHTML='<div class="riskStats">'+['尾部降低','尾部升高','基本不变'].map((x,k)=>'<div>'+x+'<b>'+nums[k]+' <small>组</small></b></div>').join('')+'</div>'+
    '<div class="stripe">'+nums.map(x=>'<i style="width:'+100*x/125+'%"></i>').join('')+'</div>'+
    table(['125 组等权','平均损失差'],[['训练 CVaR',tag(r.train_dt)],['留出 CVaR',tag(r.test_dt)],['留出期望',tag(r.test_de)]])+
    desc('每组含 10 个目标。5 个验证年份 × 5 个布局 × 5 种资源配置，共用 37 个风暴编号。差值绝对值不超过 10⁻⁸ 计为不变。')
 }
 all('#heat button').forEach(b=>b.onclick=()=>select(+b.dataset.risk))
 select(d.sweep.findIndex(r=>r.alpha===.9&&r.lam===.5))
 $('shiftRows').innerHTML=table(['年份','中性 → 规避','临界 λ','风分布距离 (m/s)','训练差','重赋权差','留出差','逐场剔除范围'],
  d.examples.filter(r=>r.source==='archive').map(r=>[r.year,esc(r.neutral)+' → '+esc(r.z),f(r.threshold),f(d.shift.find(x=>x.year===r.year).w1,2),tag(r.train_dt),tag(r.mapped_dt),tag(r.test_dt),sign(r.low)+' 至 '+sign(r.high)]))+
  desc('按最近训练风重新分配留出小时的权重，2025 年的差值已转正。2022 年换成实际留出风矢量后才反转。2026 年去掉 SAUDEL 后，原有改善消失。')
 $('capRows').innerHTML=desc('10 个目标 · 5 个布局均值 · α 90% · λ 0.5')+
  table(['机队','各基地容量','部署数','共址','留出 CVaR'],d.capacity.map(r=>[r.kind?'AAB':'AAA',r.cap?'1 · 2 · 1 · 2':'1 · 1 · 1 · 1',r.count,r.shared+'/5',f(r.test_tail,5)]))+
  desc('A 型空速 15 m/s，可用 14.4 分钟。B 型空速 18 m/s，可用 9.6 分钟。两种参数均为仿真假设。')
 $('limitRows').innerHTML=desc('种子 42 · AAB 机队 · 容量 1212 · α 90% · λ 0.5')+
  table(['目标','下界','上界','初始','强化下界','最终'],d.large.filter(x=>x.n>10&&x.kind&&x.cap&&x.lam===.5).map(r=>[r.n,f(r.lb),f(r.ub),pct(r.first_gap),pct(r.dual_gap),pct(r.gap)]))+
  desc('先追加 240 轮乘子优化，再改进各机路线。20 点另做完整单机定价。有限搜索尚未证明最优。另见 <a href="/frontier/scale.csv" download>6 至 8 基地同型机对照 ↓</a>')
 for(const r of d.patterns)$('dutyHome').add(new Option((r.kind?'AAB':'AAA')+'　'+r.home,r.ix))
 $('dutyHome').value=String(d.patterns.find(x=>x.kind&&x.home==='B2+B3+B4').ix)
 for(let j=0;j<30;j++)$('dutyWind').add(new Option('情景 '+(j+1),j))
 const out=$('dutyCheck')
 const fields=['dutyHome','dutyWind']
 for(const k of fields)$(k).onchange=()=>out.replaceChildren()
 $('rerunDuty').onclick=async()=>{
  const req={ix:+$('dutyHome').value,j:+$('dutyWind').value}
  const controls=fields.concat('rerunDuty').map($)
  controls.forEach(x=>x.disabled=true)
  out.textContent='正在计算非支配航线并核对…'
  try{
   const res=await fetch('/frontier-solve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(req)})
   const obj=await res.json()
   if(!res.ok)throw Error(obj.error)
   out.innerHTML='<div class="memo">核对通过　下界 '+f(obj.lb,9)+'　上界 '+f(obj.ub,9)+'　动态规划 '+f(obj.reference,9)+'　'+obj.nodes+' 个节点　<button id="dutyDownload" class="link">保存路线 ↓</button></div>'
   $('dutyDownload').onclick=()=>download(JSON.stringify(obj,null,2),'exact-duty.json')
  }catch(error){out.textContent=error.message}
  finally{controls.forEach(x=>x.disabled=false)}
 }
 $('cdsRows').innerHTML=table(['风暴','编号','核对小时','平均矢量差 (m/s)','最大矢量差 (m/s)','域内外变动'],d.storms.map(r=>[esc(r.name),esc(r.sid),r.hours,f(r.mean,5),f(r.maximum,5),r.flips]))+
  desc('CDS 与 Open-Meteo 均取自 ERA5。2026 年以 CDS 原始时序替换归档输入后，1,000 个参数与布局组合的尾部差值变号 '+d.check.switches+' 次。')
}
