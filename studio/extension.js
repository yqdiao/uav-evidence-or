'use strict'
let summary2,fm,external2,fh2,map2,lines2,selection2,mode2=1,pending2

async function loadExtension(){
 summary2=await load('/extension/summary.json')
 if(summary2.source_hash!==test.train_sha256)throw Error('扩容结果与训练集版本不符')
 const solved=(t,n)=>n?t+' / '+n:'—'
 $('strengthTable').innerHTML='<h2>强化下界与完整航段 MILP</h2>'+
 desc('风险权重 0.5，每个规模使用相同的 5 组布点和 30 个训练风。固定原可行航线，比较平均相对间隙。秒数为实测中位数。')+
 table(['目标','首版间隙','强化后','缩小百分点','强化 LBBD 秒','冷启动秒','热启动秒','冷启动可行','热启动可行','热启动改善'],summary2.sizes.map(r=>[
 r.n,pct(r.old),pct(r.new),f(r.gain,2),f(r.seconds,2),f(r.cold_s,2),f(r.warm_s,2),solved(r.cold_sol,r.cold),solved(r.warm_sol,r.warm),r.warm?r.improved:'—']))+
 desc('完整航段 MILP 的冷、热启动名义时限均为 60 秒，退出可能超时。热启动计时不含预先计算初解的时间。时限内未返回整数解，仍不能断定不可行。')+
 '<a href="/extension/bounds.csv" download>上下界明细 ↓</a><a href="/extension/milp.csv" download>限时记录 ↓</a>'
 if(summary2.iterations)$('strengthTable').insertAdjacentHTML('beforeend',
 '<h3>增加下界计算预算</h3>'+table(['目标','原间隙','加强解析界','再加 120 轮','保留 120 与 360 轮最强界','再缩小百分点','额外计算秒'],summary2.iterations.map(r=>[
 r.n,...r.gaps.map(pct),f(r.pp,3),f(r.increment_s,2)]))+
 desc('360 轮另起一次求解。秒数为每组 90 次附加调用耗时之和的中位数，不能和双进程墙钟时间直接相加。')+'<a href="/extension/iterations.csv" download>迭代明细 ↓</a>')
}
const label2=(r,i)=>r.j+' 基地 · '+r.m+' 架'+(i?'':' / 原定价')
async function initStudy(){
 if(map2){map2.invalidateSize();return}
 if(!pending2)pending2=Promise.all(['external','fleet','fleet_hold'].map(k=>load('/extension/'+k+'.json')))
 const results=await pending2
 if(map2)return
 ;[external2,fm,fh2]=results
 if(fm.source_hash!==summary2.source_hash||external2.train_sha256!==fm.source_hash||fh2.source_hash!==summary2.checksums['fleet.json'])throw Error('回测实例与训练记录不匹配')
 map2=L.map('map2',{zoomSnap:.25,zoomControl:false,scrollWheelZoom:false,preferCanvas:true})
 L.control.zoom({position:'topright'}).addTo(map2)
 localMap(map2)
 lines2=L.layerGroup().addTo(map2)
 summary2.methods.forEach((r,i)=>$('design').add(new Option(label2(r,i),i)))
 for(const n of train.sizes)$('n2').add(new Option(n+' 个',n))
 for(const s of train.seeds)$('s2').add(new Option(s,s))
 $('weather').add(new Option('全部 5 场','pool'))
 for(const r of external2.storms)$('weather').add(new Option(r.name+' · '+r.sid.slice(0,7),r.sid))
 $('design').value='5';$('n2').value='20';$('s2').value='2026'
 for(const id of ['design','n2','s2','weather'])$(id).onchange=selectStudy
 $('hour').oninput=()=>drawHour(+$('hour').value)
 $('before').onclick=()=>drawHour(+$('hour').value-1)
 $('after').onclick=()=>drawHour(+$('hour').value+1)
 all('[data-mode]').forEach(b=>b.onclick=()=>{mode2=+b.dataset.mode;drawHour(+$('hour').value)})
 $('resourceTable').innerHTML=desc('每行汇总 25 组布点，每组按 125 小时重排航线。选中配置可在地图查看。首行为原双机定价基线，后五行均用相同的局部搜索。新增基地为仿真点位，每个开启基地配置一架同型机，未计购置成本。')+
 table(['资源配置','组合数','改变驻机','尾部降低','尾部上升','中性 CVaR','规避 CVaR','差值'],summary2.methods.map((r,i)=>[
 '<button class="link" data-resource="'+i+'">'+label2(r,i)+' ↗</button>',r.patterns,r.changed,r.better,r.worse,f(r.cvar0),f(r.cvar5),sign(r.delta_cvar)]))
 all('[data-resource]').forEach(b=>b.onclick=()=>{$('design').value=b.dataset.resource;selectStudy();scrollTo(0,0)})
 $('resourceTable').insertAdjacentHTML('beforeend','<h3>风暴选择会改变结论吗</h3>'+desc('所有布局和策略共用相同的风暴组合。先重算每组 CVaR，再平均。区间跨过零，表示样本选择有可能改变比较方向。')+
 table(['配置','全部五场差值','逐场剔除范围','整场重抽样中间 95%','下降次数 / 3125'],summary2.blocks.map((r,i)=>[
 label2(r,i),sign(r.observed),sign(r.omit_min)+' 至 '+sign(r.omit_max),sign(r.lo)+' 至 '+sign(r.hi),r.below]))+
 desc('枚举从 5 场风暴中有放回抽 5 场的全部组合。分位数用于敏感性分析，不能视为拥有 3,125 个独立样本。')+'<a download href="/extension/storm_blocks.csv">整场重抽样明细 ↓</a>')
 $('foldTable').innerHTML=desc('用动态规划重算 10 目标实例。2022 至 2025 年按年重训，2026 年复用冻结训练集。每年比较 5 个种子和 5 组配置，合计 37 个不同风暴编号。各配置共享测试风，不能按独立风暴累计。')+
 table(['测试年','风暴数','域内小时','域外小时','改变驻机','尾部降低','尾部上升','平均尾部变化'],summary2.years.map(r=>[r.year,r.events,r.hours,r.excluded,r.changed+' / '+r.count,r.better,r.worse,sign(r.delta_cvar)]))+
 desc('所有尾部差值均为风险规避减风险中性。表中按年度汇总，地图仅展示 2026 年的有限搜索方案。')+'<a download href="/extension/exact.csv">10 目标精确解对照 ↓</a>'
 selectStudy()
}
function selectStudy(){
 const d=+$('design').value,n=+$('n2').value,seed=+$('s2').value,key=$('weather').value
 const pick=a=>a.cases.find(c=>c.n===n&&c.seed===seed)
 const a=pick(train),r=summary2.methods[d],data=pick(d?fh2:external2)
 const z=d?pick(fm).designs[d-1].policies.map(p=>p.z):data.policies
 const plans=z.map(h=>data.plans.find(p=>base(p.z)===base(h)))
 const winds=external2.winds,ids=winds.map((_,i)=>i).filter(i=>key==='pool'||winds[i].sid===key)
 const score=plans.map(p=>p.scores[key]),homes=fm.bases.slice(0,r.j).map(coords)
 const delta=ids.map(j=>plans[1].loss[j]-plans[0].loss[j])
 const limit=Math.max(...delta.map(Math.abs))
 const pts=a.nodes.map(g=>[g.lat,g.lon])
 selection2={a,plans,ids,homes,pts}
 $('change').textContent=base(z[0])===base(z[1])?'驻机相同':'驻机改变'
 $('numbers2').innerHTML=table(['策略','驻机基地','期望损失','CVaR 90%'],score.map((s,i)=>[names[i],base(z[i]),f(s.mean),f(s.cvar)]))
 $('bars').replaceChildren(...ids.map((j,i)=>{
  const el=document.createElement('button'),v=delta[i]
  el.title=winds[j].utc+' · 损失差 '+sign(v)
  el.setAttribute('aria-label',el.title)
  el.innerHTML='<i style="'+(v>0?'bottom:50%;background:#b0542c':'top:50%;background:#007b72')+';height:'+pct(limit ? .48*Math.abs(v)/limit:0)+'"></i>'
  el.onclick=()=>drawHour(i)
  return el
 }))
 $('baxis').innerHTML='<span>'+(limit?'± '+f(limit,3):'每小时损失相同')+'</span><span>'+ids.length+' 小时 · 橙色升高 / 绿色降低</span>'
 $('difference').textContent='固定训练选出的基地，按留出的再分析风场重排航线。期望损失变化 '+sign(score[1].mean-score[0].mean)+'，CVaR 变化 '+sign(score[1].cvar-score[0].cvar)+'。负值表示改善。'
 $('hour').max=ids.length-1
 all('#resourceTable tbody tr').forEach((row,i)=>row.classList.toggle('rowChosen',i===d))
 $('savePair').onclick=()=>download(JSON.stringify({source:summary2.checksums,seed,n,method:label2(r,d),weather:key,alpha:.9,coordinate_order:'lat,lon',index_origin:0,homes,targets:a.nodes,winds:ids.map(j=>winds[j]),policies:plans.map((p,k)=>({lam:k*.5,z:p.z,score:score[k],loss:ids.map(j=>p.loss[j]),routes:ids.map(j=>p.routes[j])}))},null,2),'backtest-'+d+'-'+n+'-'+seed+'-'+key+'.json')
 map2.fitBounds([...pts,...homes],{padding:[38,38],animate:false})
 drawHour(0)
}
function drawHour(i){
 const {a,plans,ids,homes,pts}=selection2,j=ids[i],p=plans[mode2],w=external2.winds[j]
 $('position2').textContent=(i+1)+' / '+ids.length
 $('hour').value=i;$('before').disabled=i===0;$('after').disabled=i===ids.length-1
 all('#bars button').forEach((b,h)=>b.classList.toggle('picked',h===i))
 all('[data-mode]').forEach((b,h)=>b.classList.toggle('active',mode2===h))
 const colors=['#006b62','#a44a21','#495cb0','#943b76']
 lines2.clearLayers()
 const legend=[]
 for(const [k,order] of p.routes[j]){
  const origin=homes[p.z[k]],path=[origin,...order.map(t=>pts[t]),origin]
  L.polyline(path,{color:'white',weight:6,opacity:.86}).addTo(lines2)
  L.polyline(path,{color:colors[k],weight:3}).bindTooltip('无人机 '+(k+1)+' · '+order.length+' 个目标').addTo(lines2)
  order.forEach((t,h)=>{legend[t]=[k,h]})
 }
 pts.forEach((point,t)=>{
  const [k,h]=legend[t]
  L.circleMarker(point,{radius:a.n>50?3.6:5.3,weight:1.6,color:'white',fillColor:colors[k],fillOpacity:1})
   .bindTooltip('T'+(t+1)+' · '+esc(a.nodes[t].names.join(' × '))+'<br>无人机 '+(k+1)+' · 架次内第 '+(h+1)+' 点').addTo(lines2)
 })
 homes.forEach((g,h)=>{
  const k=p.z.indexOf(h)
  if(k<0)L.circleMarker(g,{radius:6,color:'#647274',weight:2,fillColor:'white',fillOpacity:.94}).bindTooltip('候选 B'+(h+1)+' · 未开启').addTo(lines2)
  else L.marker(g,{icon:L.divIcon({className:'',html:'<span class="homePin" style="background:'+colors[k]+'">B'+(h+1)+'</span>',iconSize:[32,32]})}).bindTooltip('无人机 '+(k+1)).addTo(lines2)
 })
 $('wind2').innerHTML=esc(external2.storms.find(s=>s.sid===w.sid).name)+' · '+esc(w.utc.slice(5,16).replace('T',' '))+' UTC<br>'+f(w.speed,2)+' m/s　损失 '+f(p.loss[j])
}
