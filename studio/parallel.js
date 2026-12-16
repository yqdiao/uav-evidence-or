'use strict'
async function initParallel(){
 if($('fleetSeed').childElementCount)return
 const d=await load('/parallel/summary.json')
 const opt=(a,b)=>'<option value="'+a+'">'+b+'</option>'
 const risk=r=>!r.lam?'风险中性':r.rho?'稳健尾部 · ρ '+pct(r.rho):'均值 + 0.5 CVaR'
 const options=d.rows.slice(0,6)
 $('fleetRisk').innerHTML=options.map((r,i)=>opt(i,risk(r))).join('')
 $('fleetSeed').innerHTML=d.seeds.map(i=>opt(i,i)).join('')
 $('fleetSize').innerHTML=d.sizes.map(i=>opt(i,i)).join('')
 $('fleetRisk').value='1';$('fleetSize').value='100'
 const config=()=>({seed:+$('fleetSeed').value,n:+$('fleetSize').value,cap:+$('fleetCap').value,ix:+$('fleetRisk').value})
 function plot(a){
  const pts=a.trace, hi=Math.max(...pts.map(p=>p.ub||0))*1.04
  const X=i=>46+463*i/(pts.length-1), Y=y=>180-157*y/hi
  const svg=(tag,attrs,body='')=>'<'+tag+' '+attrs+'>'+body+'</'+tag+'>'
  const line=(x,y,u,v,extra='')=>svg('line','x1="'+x+'" y1="'+y+'" x2="'+u+'" y2="'+v+'" stroke="#d3dfe2" '+extra)
  const label=(x,y,t)=>svg('text','x="'+x+'" y="'+y+'" fill="#556a74" font-size="12"',t)
  let chart=''
  for(let i=0;i<5;i++){
    const v=hi*i/4
    chart+=line(46,Y(v),510,Y(v))+label(4,Y(v)+4,f(v,2))
  }
  if(pts.length>25)chart+=line(X(24),20,X(24),180,'stroke-dasharray="5 4"')
  for(const j of [0,6,12,18,24])chart+=label(X(j)-5,201,j)
  if(pts.length>25)chart+=label(487,201,'强化')
  for(const [k,color] of [['lb','#3369aa'],['ub','#027766']]){
    const seq=pts.map((p,i)=>p[k]==null?'':X(i)+','+Y(p[k])).filter(Boolean)
    chart+=svg('polyline','fill="none" stroke="'+color+'" stroke-width="2.5" points="'+seq.join(' ')+'"')
    chart+=svg('circle','cx="509" cy="'+Y(pts.at(-1)[k])+'" r="4" fill="'+color+'"')
  }
  const s=a.stages.at(-1)
  $('fleetChart').innerHTML='<div class="boundsKey"><b>上界 '+f(s.ub)+'</b><b>下界 '+f(s.lb)+'</b></div><svg role="img" aria-label="基准设置下的上下界随轮次变化" viewBox="0 0 525 210">'+chart+'</svg>'
 }
 function draw(){
  const {seed,n,cap,ix}=config()
  $('enhanced').href='/fleet?seed='+seed+'&n='+Math.max(20,n)+'&risk='+(ix?1:0)
  $('enhanced').textContent='强化版 · 容量 1212 · '+Math.max(20,n)+' 目标 · λ='+(ix?'0.5':'0')+' →'
  const series=s=>d.rows.filter(r=>r.seed===s&&r.n===n&&r.cap===cap)
  const rows=series(seed),pick=rows[ix]
  $('fleetTitle').textContent='A 型两架、B 型一架　·　'+base(pick.home)
  $('fleetState').textContent=pick.ub-pick.lb<=1e-6?'容差内最优':'已有可行解，未证最优'
  $('fleetStats').innerHTML=[['下界',f(pick.lb,5)],['可行上界',f(pick.ub,5)],['相对间隙',f(100*pick.gap,2)+'%'],['留出 CVaR',f(pick.test_cvar,5)]].map(([k,v])=>'<div>'+k+'<strong>'+v+'</strong></div>').join('')
  $('fleetNote').textContent='驻机顺序为 A、A、B。共 '+pick.count+' 个候选组合，其中 '+pick.possible+' 个按现有界仍可能最优。目标为受控道路布点。'
  const gaps=d.seeds.map(s=>series(s)[ix].gap),max=Math.max(.01,...gaps)
  $('fleetBars').innerHTML=d.seeds.map((s,i)=>'<button aria-pressed="'+(s===seed)+'" data-seed="'+s+'">'+s+'<span><i style="width:'+100*gaps[i]/max+'%"></i></span><b>'+f(gaps[i]*100,2)+'%</b></button>').join('')
  all('#fleetBars button').forEach(el=>el.onclick=()=>{$('fleetSeed').value=el.dataset.seed;draw()})
  $('fleetRange').textContent='五种子平均间隙 '+f(gaps.reduce((a,b)=>a+b,0)*20,2)+'%。选择横条可切换布点。'
  plot(d.traces.find(a=>a.seed===seed&&a.n===n))
  $('fleetRows').innerHTML=table(['风险设定','驻机顺序','相对间隙','训练期望','训练尾损','留出期望','留出 CVaR'],rows.map(r=>[risk(r),base(r.home),pct(r.gap),f(r.mean),f(r.worst),f(r.test_mean),f(r.test_cvar)]))
  all('#fleetRows tbody tr')[ix].className='fleetPick'
  $('fleetReply').textContent=''
 }
 for(const id of ['fleetSeed','fleetSize','fleetRisk','fleetCap'])$(id).onchange=draw
 $('fleetRun').onclick=async()=>{
  const btn=$('fleetRun'),reply=$('fleetReply'),args=config()
  btn.disabled=true;reply.textContent='正在本机运行并行求解…'
  try{
   const r=await fetch('/fleet-solve',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)})
   const data=await r.json()
   if(!r.ok)throw Error(data.error)
   reply.textContent='种子 '+args.seed+' · '+args.n+' 目标 · 容量 '+(args.cap?'1212':'1111')+' · '+risk(options[args.ix])+' · 下界 '+f(data.result.lb)+' · 上界 '+f(data.result.ub)+'　'
   const save=document.createElement('button');save.id='fleetSave';save.textContent='下载两轮记录'
   save.onclick=()=>download(JSON.stringify(data),'fleet-'+args.seed+'-'+args.n+'.json')
   reply.append(save)
  }catch(e){reply.textContent=e.message}finally{btn.disabled=false}
 }
 draw()
}
