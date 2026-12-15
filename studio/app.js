const glyphs={
 chevron:'M9 6l6 6-6 6',down:'M6 9l6 6 6-6',close:'M6 6l12 12M6 18 18 6',
 file:'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6M9 17h4',
 audit:'M4 3v17h17M8 15v-4m5 4V6m5 9V9',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 sidebar:'M3 4h18v16H3ZM10 4v16',settings:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 pin:'M19 10q0 5-7 12-7-7-7-12a7 7 0 1 1 14 0ZM14 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
 fit:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 expand:'M14 3h7v7m0-7-8 8M10 21H3v-7m0 7 8-8',
 map:'M3 6l6-3 6 3 6-3v15l-6 3-6-3-6 3zM9 3v15M15 6v15',
 drone:'M6 6l12 12M18 6 6 18M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M21 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0M21 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 play:'M6 3L21 12 6 21Z',pause:'M5 4h5v16H5zM14 4h5v16h-5z'
}
const icon=name=>'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="'+glyphs[name]+'"/></svg>'
const $=id=>document.getElementById(id), esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon))
function playState(active){
 $('play').innerHTML=icon(active?'pause':'play')
 $('play').setAttribute('aria-label',active?'暂停':'回放')
}
function chart(plans,index){
 const bars=$('bars')
 bars.replaceChildren()
 bars.classList.toggle('dense',plans.length>12)
 bars.classList.toggle('many',plans.length>30)
 if(plans.length>30)return
 const top=Math.max(...plans.map(p=>p.loss),.00001)
 plans.forEach((p,i)=>{
  const button=document.createElement('button')
  button.style.setProperty('--size',Math.max(3,p.loss/top*(plans.length<=6?60:73))+'%')
  const code=String(i+1).padStart(2,'0')
  button.title='情景 '+code+' · 损失 '+fmt(p.loss)+' · 概率 '+(data.winds[i].p*100).toFixed(2)+'%'
  button.setAttribute('aria-label',button.title)
  button.setAttribute('aria-pressed',i===index)
  button.dataset.amount=plans.length<=6?p.loss.toFixed(3):''
  button.append(document.createElement('i'),plans.length<=12?code:'')
  const describe=()=>{$('loss').textContent='情景 '+code+' · '+fmt(p.loss)+' · '+(data.winds[i].p*100).toFixed(1)+'%'}
  const restore=()=>{$('loss').textContent=fmt(plans[index].loss)+' · 平均迟到 '+clock(plans[index].late)}
  button.onmouseenter=describe;button.onmouseleave=restore
  button.onfocus=()=>{if(button.matches(':focus-visible'))describe()};button.onblur=restore
  button.onclick=()=>{$('scenario').value=i;draw();bars.children[i].focus({preventScroll:true});$('loss').textContent=fmt(plans[i].loss)+' · 平均迟到 '+clock(plans[i].late)}
  bars.append(button)
 })
 bars.hidden=!plans.length
}
function timeline(){
 $('ticks').innerHTML=duration?Array.from({length:5},(_,i)=>'<span>'+clock(duration*i/4)+'</span>').join(''):''
 $('stops').innerHTML=duration?fleet.flatMap(f=>f.nodes.filter(n=>n.id.startsWith('T')).map(n=>'<i style="left:'+n.t*100/duration+'%"></i>')).join(''):''
}

const map=L.map('map',{zoomSnap:.25,zoomControl:false}).setView([22.19,113.54],13)
L.control.zoom({position:'topright',zoomInTitle:'放大地图',zoomOutTitle:'缩小地图'}).addTo(map)
const osm=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'})
const offline=localMap(map)
const paths=L.layerGroup().addTo(map),points=L.layerGroup().addTo(map),fac=L.layerGroup(),draft=L.layerGroup().addTo(map)
L.control.scale({imperial:false}).addTo(map)
let data,meta,features=[],mapping={},pending=false
const ll=([x,y])=>[22.18+y/111320,113.53+x/103083]
const xy=p=>[Math.round((p.lng-113.53)*103083),Math.round((p.lat-22.18)*111320)]
const fmt=x=>x==null?'—':x.toFixed(4)
function mark(layer,p,s,c,text){
 return L.marker(p,{icon:L.divIcon({className:'',iconSize:[28,28],html:'<div class="marker" style="background:'+c+'">'+s+'</div>'})}).addTo(layer).bindPopup(esc(text))
}
function feature(type,coordinates,properties){
 features.push({type:'Feature',geometry:{type,coordinates},properties:{event:data.event.event_id,simulated:true,scenario:+$('scenario').value+1,...properties}})
}
const colors=['#236bdc','#db5826']
let fleet=[],focus=-1,playing=false,elapsed=0,duration=0,frame,placing=false,stamp=0
const planes=L.layerGroup().addTo(map)
const clock=t=>[Math.floor(Math.round(t*60)/60),Math.round(t*60)%60].map(x=>String(x).padStart(2,'0')).join(':')
const decor=(p,html,size,cls)=>L.marker(p,{interactive:false,keyboard:false,icon:L.divIcon({className:cls,html,iconSize:[size,size]})})
function layer(label,group){
 const el=document.createElement('label'),box=document.createElement('input')
 box.type='checkbox';box.checked=map.hasLayer(group)
 box.onchange=()=>box.checked?group.addTo(map):map.removeLayer(group)
 el.append(box,label);$('panel').append(el)
}
for(const [label,l] of [['基地与目标',points],['航线与方向',paths],['回放航空器',planes],['登记设施 · 代理点',fac],['点选位置',draft]])layer(label,l)
$('panel').insertAdjacentHTML('beforeend','<label><input id="eta" type="checkbox" checked>到达时间（分秒）</label>')
$('eta').onchange=()=>$('map').classList.toggle('noeta',!$('eta').checked)
$('style').onchange=()=>{
 const i=$('style').selectedIndex
 $('map').classList.toggle('natural',i===1);$('map').classList.toggle('night',i===2)
 if(i===4)offline.addTo(map);else offline.remove()
 if(i>=3)osm.remove();else osm.addTo(map)
}
$('layers').onclick=()=>{ $('panel').hidden=!$('panel').hidden;$('layers').setAttribute('aria-expanded',!$('panel').hidden) }
function expand(){
 const active=document.body.classList.toggle('expanded')
 $('expand').title=active?'还原布局':'专注地图'
 map.invalidateSize();fit()
}
$('expand').onclick=expand
document.addEventListener('keydown',e=>{if(e.key==='Escape'){
 if(!$('drawer').hidden)return drawer('')
 if(!$('exports').hidden)return menu(false)
 if(!$('panel').hidden)$('layers').click()
 else if(placing)setPlace(false)
 else if(document.body.classList.contains('expanded'))expand()
}})

new ResizeObserver(()=>{map.invalidateSize();fit()}).observe($('map'))
const coord=p=>$('coords').textContent=p.lat.toFixed(5)+'° N   '+p.lng.toFixed(5)+'° E'
map.on('mousemove',e=>coord(e.latlng)).on('moveend',()=>coord(map.getCenter()))
function fit(){
 map.stop();map.closePopup()
 const r=data?.result
 if(!r){map.setView([22.19,113.54],13);return}
 const narrow=$('map').clientWidth<550
 map.fitBounds([...r.points,...r.bases].map(ll),{paddingTopLeft:narrow?[37,104]:[95,117],paddingBottomRight:narrow?[55,99]:[106,93],animate:false})
}
function stop(){
 playing=false;cancelAnimationFrame(frame);playState(false)
}
function update(t){
 elapsed=Math.min(duration,t)
 $('seek').value=elapsed
 $('clock').innerHTML=clock(elapsed)+' <span>/ '+clock(duration)+'</span>'
 $('progress').style.width=(duration?elapsed/duration*100:0)+'%'
 for(const f of fleet){
  const idx=f.nodes.findIndex(n=>n.t>elapsed)
  const icon=f.craft
  if(idx<1||elapsed===0){icon.setOpacity(0);continue}
  const a=f.nodes[idx-1],b=f.nodes[idx],q=(elapsed-a.t)/(b.t-a.t)
  const pos=a.p.map((x,j)=>x+(b.p[j]-x)*q)
  const clearance=Math.min(...f.nodes.map(n=>map.latLngToLayerPoint(n.p).distanceTo(map.latLngToLayerPoint(pos))))
  icon.setLatLng(pos).setOpacity((focus<0||focus===f.k?1:.16)*Math.min(1,Math.max(0,(clearance-16)/14)))
  const node=icon.getElement()?.firstElementChild
  if(node)node.style.transform='rotate('+angle(a.p,b.p)+'deg)'
 }
 if(elapsed>=duration&&playing)stop()
}
function tick(now){
 update(elapsed+(now-stamp)*parseInt($('speed').value)/60000);stamp=now
 if(playing)frame=requestAnimationFrame(tick)
}
$('play').onclick=()=>{
 if(playing)return stop()
 if(elapsed>=duration)elapsed=0
 stamp=performance.now();playing=true;playState(true);frame=requestAnimationFrame(tick)
}
$('seek').oninput=()=>{stop();update(+$('seek').value)}
function angle(a,b){return Math.atan2((b[1]-a[1])*103083,(b[0]-a[0])*111320)*180/Math.PI}
function highlight(k){
 focus=k===focus?-1:k
 for(const f of fleet){
   const active=focus<0||focus===f.k
   f.line?.setStyle({opacity:active?1:.12});f.halo?.setStyle({opacity:active?.93:.2})
   f.arrows.forEach(m=>m.setOpacity(active?1:.1))
   f.card.setAttribute('aria-pressed',focus===f.k)
 }
 update(elapsed)
}
function draw(){
 stop();fleet=[];focus=-1;paths.clearLayers();points.clearLayers();planes.clearLayers();features=[]
 const r=data.result,b=r?.best,i=+$('scenario').value,w=data.winds[i],plan=b?.plans[i]
 duration=plan?.finish||0
 chart(b?.plans||[],i)
 $('scenarioName').innerHTML=w?'<b>风情景 '+String(i+1).padStart(2,'0')+icon('down')+'</b><small>概率 '+(w.p*100).toFixed(2)+'%</small>':'无可用风情景'
 $('scenario').disabled=!w
 $('gis').disabled=!w
 $('fleetInfo').textContent=plan?plan.drones.length+' 架 · '+r.points.length+' 个目标':''
 $('plans').innerHTML=''
 playState(false);timeline()
 $('seek').max=duration||1;$('play').disabled=$('seek').disabled=!duration
 update(0)
 $('badge').textContent=data.audit?(data.source==='paper'?'固定四点 · LBBD':'通报代理 · LBBD'):(data.source==='demo'?'独立仿真 · 假设坐标':'通报联动 · 假设坐标')
 $('weather').hidden=!w;$('weather').style.display=w?'flex':'none'
 if(w){
   const a=ll([1200,1650]),c=ll([1200+80*w.u,1650+80*w.v]),deg=(Math.atan2(w.u,w.v)*180/Math.PI+360)%360
   feature('LineString',[a.reverse(),c.reverse()],{type:'wind',east_ms:w.u,north_ms:w.v,probability:w.p,scale_seconds:80})
   $('wind').innerHTML='<b>'+Math.hypot(w.u,w.v).toFixed(2)+'</b> m/s<br>'+(w.u||w.v?'吹向 '+['北','东北','东','东南','南','西南','西','西北'][Math.round(deg/45)%8]+' '+Math.round(deg)%360+'°':'静风')
   $('arrow').style.transform='rotate('+deg+'deg)'
   $('arrow').style.visibility=w.u||w.v?'visible':'hidden'
 }
 $('plans').innerHTML=''
 $('loss').textContent=plan?fmt(plan.loss)+' · 平均迟到 '+clock(plan.late):'暂无可行路线'
 if(!r)return
 function pin(p,label,cls,extra,info){
   const html='<div class="'+cls+'">'+label+'</div>'+extra
   return L.marker(ll(p),{title:label,icon:L.divIcon({className:'pin',html,iconSize:[34,34]})}).addTo(points)
   .bindPopup('<b>'+label+'</b>　'+info+'<br><small>仿真位置 · '+ll(p).map(x=>x.toFixed(5)).join(', ')+'</small>')
 }
 r.bases.forEach((p,j)=>{
   const num=b?.z.filter(z=>z===j).length||0
   pin(p,'B'+(j+1),'base'+(num?'':' idle'),'','驻机 '+num+' 架')
   feature('Point',ll(p).reverse(),{base:j+1,drones:num})
 })
 r.points.forEach((p,j)=>{
   const k=plan?.drones.findIndex(d=>Object.hasOwn(d.arrivals,j)),t=plan?.drones[k]?.arrivals[j]
   const name=['linked','archive','roads','diagnosed'].includes(data.source)?esc(data.places[j]):'巡检目标'
   const m=pin(p,'T'+(j+1),'target',t==null?'':'<div class="eta '+(t>2?'late':'')+'">'+clock(t)+'</div>',name+(t==null?'':'<br>机 '+(k+1)+' · 到达 '+clock(t)+' · 迟到 '+Math.max(0,t-2).toFixed(2)+' 分钟'))
   m.on('add',()=>m.getElement().style.setProperty('--route',colors[k]||'#5f7182'))
   m.getElement()?.style.setProperty('--route',colors[k]||'#5f7182')
   feature('Point',ll(p).reverse(),{target:['linked','archive','roads','diagnosed'].includes(data.source)?data.places[j]:'T'+(j+1),rule:data.audit?.tasks[j]?.rule,evidence:data.audit?.tasks[j]?.evidence,osm:data.audit?.tasks[j]?.feature.osm,arrival_min:t,drone:k==null?null:k+1})
 })
 if(!plan)return
 plan.drones.forEach((d,k)=>{
   const base=ll(r.bases[d.base]),home='B'+(d.base+1),color=colors[k]
   const nodes=[{p:base,t:0,id:home}]
   for(const [j,t] of Object.entries(d.arrivals).sort((a,b)=>a[1]-b[1])){
     nodes.push({p:ll(r.points[j]),t,id:'T'+(+j+1)})
     const leg=d.sorties.find(l=>l.last===+j)
     if(leg)nodes.push({p:base,t:leg.back,id:home})
   }
   const card=document.createElement('button')
   card.className=nodes.length===1?'routeCard idle':'routeCard';card.style.setProperty('--route',color);card.title='点击突出显示该航线'
   card.innerHTML='<div class="row"><strong>'+icon('drone')+'无人机 0'+(k+1)+'</strong><small>'+d.sorties.length+' 架次 · '+d.sorties.reduce((s,l)=>s+l.wh,0).toFixed(1)+' Wh</small></div><div class="route">'+nodes.map(n=>'<span><b class="'+(n.id[0]==='B'?'home':'')+'">'+n.id+'</b><em class="'+(n.id[0]==='T'&&n.t>2?'late':'')+'">'+clock(n.t)+'</em></span>').join('')+'</div>'
   card.setAttribute('aria-pressed','false')
   card.onmouseenter=()=>preview(k);card.onmouseleave=()=>preview(focus);card.onclick=()=>highlight(k);$('plans').append(card)
   const f={k,nodes,card,arrows:[],craft:decor(base,'<svg viewBox="0 0 32 32"><path fill="'+color+'" stroke="white" stroke-width="2" d="M16 2 29 29 16 23 3 29Z"/></svg>',32,'craft').setZIndexOffset(900).setOpacity(0).addTo(planes)}
   fleet.push(f)
   if(nodes.length<2)return
   const line=nodes.map(n=>n.p)
   feature('LineString',line.map(([a,b])=>[b,a]),{drone:k+1,finish_min:d.finish,minutes:nodes.map(n=>n.t)})
   f.halo=L.polyline(line,{color:'white',weight:8,opacity:.93,interactive:false}).addTo(paths)
   f.line=L.polyline(line,{color,weight:4,opacity:1,dashArray:k?'10 6':null,bubblingMouseEvents:false}).addTo(paths).bindTooltip('无人机 0'+(k+1)+' · '+clock(d.finish)+' 返航').on('click',()=>highlight(k))
   f.line.on('mouseover',()=>preview(k)).on('mouseout',()=>preview(focus))
   line.slice(1).forEach((p,j)=>{
     const a=line[j],mid=a.map((x,h)=>x+.38*(p[h]-x))
     const m=decor(mid,'<svg viewBox="0 0 18 18" style="transform:rotate('+angle(a,p)+'deg)"><path d="M3 15 9 4 15 15" stroke="white" stroke-width="6" fill="none"/><path d="M3 15 9 4 15 15" stroke="'+color+'" stroke-width="3" fill="none"/></svg>',18,'routeArrow').setZIndexOffset(-700).addTo(paths)
     f.arrows.push(m)
   })
 })
 timeline();layout()
}
function layout(){
 const boxes=[]
 points.eachLayer(m=>{
  const el=m.getElement()
  if(!el)return
  const {x,y}=map.latLngToContainerPoint(m.getLatLng())
  boxes.push({x,y,el})
 })
 for(const b of boxes){
  const badge=b.el.querySelector('.eta')
  const near=boxes.find(o=>o!==b&&Math.hypot(o.x-b.x,o.y-b.y)<46)
  const target=b.el.querySelector('.target')
  if(target){
   const shift=near?(near.x>b.x?-23:23):0
   target.style.transform='translateX('+shift+'px)'
   target.style.zIndex=1
   target.style.position='relative'
   b.el.style.background=near?'linear-gradient(#23475a,#23475a) '+(shift<0?'left':'right')+' center/50% 2px no-repeat':''
   if(near&&badge){badge.hidden=true;continue}
  }
  if(!badge)continue
  const clear=x=>x>23&&x<map.getSize().x-23&&!boxes.some(o=>Math.abs(o.x-x)<43&&Math.abs(o.y-b.y)<32)
  const right=clear(b.x+46),left=clear(b.x-46)
  b.el.classList.toggle('lefteta',!right&&left)
  badge.hidden=!right&&!left||map.getZoom()<13
 }
}
map.on('moveend overlayadd layeradd',e=>{if(e.type==='moveend'||e.layer===points)layout()})
function render(){
 const d=data,r=d.result,b=r?.best
 $('taskList').replaceChildren()
 $('case').textContent=d.event.simplified+' · '+d.event.event_id
 $('warning').textContent=!d.winds.length?'截止前合格风样本不足，已停止求解。':(d.source==='demo'?'独立算例 · 4 个假设目标，与通报地点无关。':'通报联动 · 使用点选假设坐标，未核实真实位置。')+(b?' 仅供历史仿真。':' 当前配置不可行或缺少目标。')
 $('stats').innerHTML=[['风险目标值',fmt(b?.value)],['期望损失',fmt(b?.mean)],['CVaR · '+Math.round(d.params.alpha*100)+'%',fmt(b?.cvar)]].map(([s,v])=>'<div><small>'+s+'</small><b>'+v+'</b></div>').join('')
 $('scenario').replaceChildren(...d.winds.map((w,i)=>new Option('风情景 '+(i+1)+' · '+(100*w.p).toFixed(1)+'%',i)))
 $('summary').textContent='命中 '+d.count+' 句，分析 '+d.records.length+' 句 · '+d.mode+' · 仅筛查截止前候选，最多 6 句。日期主题匹配仍需复核。DeepSeek 用量 '+d.usage.reduce((a,x)=>a+x.usage.total_tokens,0)+' tokens'
 $('records').innerHTML=d.records.map(x=>'<div class="record"><b>'+esc(x.state)+'　'+esc(x.place||'地点未定')+'</b>　'+esc(x.verdict)+' · '+(x.location?'登记代理点':'未唯一定位')+'<br>'+esc(x.quote)+'<br><small>'+esc(x.reason)+'　'+esc(x.match)+'　'+esc(x.published)+'</small>　<a target="_blank" rel="noopener" href="'+esc(x.url)+'">'+esc(x.title)+'</a></div>').join('')||'无可分析片段，不能推断无需求。'
 $('audit').textContent='截止 '+d.event.T0+' · '+d.event.cutoff_basis+'。域内 '+d.stats.inside+' / '+d.stats.total+' 小时。成对抽样 5000 次，800 条选择池。仿真点割主问题只覆盖 6 个驻机组合。'
 $('trace').innerHTML=r?'<table><tr><th>驻机</th><th>割</th><th>下界</th><th>上界</th></tr>'+r.trace.map(x=>'<tr><td>'+x.z.map(z=>'B'+(z+1)).join(' / ')+'</td><td>'+x.cut+'</td><td>'+fmt(x.lb)+'</td><td>'+fmt(x.ub)+'</td></tr>').join('')+'</table>':''
 $('link').innerHTML=d.places.length&&d.places.length<=4&&d.winds.length?'<hr><h3>将实况地名用于条件仿真</h3><p class="sub">按顺序点击地图指定位置。所有点仅代表研究假设，未定位记录不自动进入算例。</p><div id="chosen"></div><button id="place">地图选点</button><button id="clear">重置点位</button> <button id="apply">按点位重算 · 离线</button>':'<p class="sub">联动需要 1–4 个实况地名和可用训练风。</p>'
 if(d.audit)researchView(d)
 mapping=Object.create(null);draft.clearLayers();setPlace(false)
 if($('clear')){
 $('place').onclick=()=>setPlace(!placing)
 $('clear').onclick=()=>{mapping=Object.create(null);draft.clearLayers();setPlace(false);show()}
 $('apply').onclick=()=>post('/link',{created:data.created,mapping})
 show()
 }
 draw();fit()
}
function setPlace(on){
 placing=on
 $('map').classList.toggle('placing',on)
 if($('place'))$('place').textContent=on?'结束选点':'地图选点'
 $('notice').hidden=!on
 if(on){
  if(!map.hasLayer(draft))draft.addTo(map)
  $('notice').textContent='请点选 '+data.places.find(p=>!mapping[p])+' 的仿真位置'
  drawer('');tab('map')
 }
}
function show(){
 const done=data.places.every(p=>mapping[p])
 $('chosen').textContent=data.places.map(p=>p+(mapping[p]?' ✓':' 待选')).join('　')
 $('apply').disabled=!done
 $('place').disabled=done
 setPlace(placing&&!done)
}
map.on('click',e=>{
 if(!$('panel').hidden){$('layers').click();return}
 if(!placing||pending)return
 const p=data.places.find(p=>!mapping[p])
 if(!p)return
 const coord=xy(e.latlng)
 if(coord.some(x=>Math.abs(x)>10000)||Object.values(mapping).some(v=>v.join()===coord.join())){$('notice').textContent='位置重复或超出仿真范围，请重新选择';return}
 mapping[p]=coord;mark(draft,e.latlng,'+','#7a42b0',p);show()
 if(!placing)drawer('locations')
})
function tab(name){
 document.body.dataset.tab=name
 document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===name))
}
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{
 const name=b.dataset.view
 if(name==='settings'||name==='locations')drawer(name==='settings'?'config':name)
 else tab(name)
})
$('toggleleft').onclick=()=>drawer('config')
$('locate').onclick=()=>drawer('locations')
$('toggleright').onclick=$('reopen').onclick=expand
function menu(open){
 $('exports').hidden=!open
 $('export').setAttribute('aria-expanded',open)
}
$('export').onclick=()=>menu($('exports').hidden)
document.addEventListener('click',e=>{if(!e.target.closest('#export'))menu(false)})
function drawer(name){
 const open=!!name
 $('drawer').scrollTop=0
 $('config').hidden=name!=='config'
 $('locations').hidden=name!=='locations'
 if(open){if(placing)setPlace(false);stop();$('panel').hidden=true;$('layers').setAttribute('aria-expanded','false')}
 $('drawer').hidden=!open
 $('shade').hidden=!open
 $('evidence').hidden=name!=='evidence'
 $('auditbox').hidden=name!=='auditbox'
}
$('evidenceBtn').onclick=()=>drawer('evidence')
$('auditBtn').onclick=()=>drawer('auditbox')
$('shade').onclick=$('close').onclick=()=>drawer('')

async function post(path,args){
 if(pending)return
 $('feedback').hidden=true;pending=true;$('run').disabled=true;$('status').textContent='处理中…'
 try{
 const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)})
 const d=await res.json()
 if(!res.ok)throw Error(d.error||'请求失败')
 if(path==='/check'){$('key').textContent=d.message;$('status').textContent='检查完成'}
 else{data=d;render();drawer('');tab('map');$('status').textContent='已完成 · '+d.event.event_id+' / '+d.mode+' · 修改设置后请重新运行'}
 }catch(e){
  $('feedback').textContent=$('status').textContent=e.message+'，未替换原结果'
  $('feedback').hidden=false
  clearTimeout(post.timer);post.timer=setTimeout(()=>$('feedback').hidden=true,6500)
 }
 finally{pending=false;$('run').disabled=false}
}
$('scenario').onchange=draw;$('fit').onclick=fit;$('check').onclick=()=>post('/check',{})
$('run').onclick=()=>{
 const mode=$('source').value==='diagnosed'?'R':$('mode').value
 if(mode!=='R'&&!confirm('将向 DeepSeek 发送至多 6 条公开通报片段，产生至多 '+(mode==='S'?1:2)+' 次付费调用。继续？'))return
 post('/run',{mode,source:$('source').value,p:+$('p').value,event:$('event').value,...Object.fromEntries(['n','seed','alpha','lam','battery'].map(k=>[k,Number($(k).value)]))})
}
function save(g){
 if(!data)return
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(g?{type:'FeatureCollection',features}:data,null,2)],{type:'application/json'}))
 a.download=data.event.event_id+'-'+data.source+'-'+data.mode+(g?'-wind'+(+$('scenario').value+1)+'.geojson':'.json')
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
$('save').onclick=()=>save(false);$('gis').onclick=()=>save(true)
drawer('');playState(false)
fetch('/meta').then(r=>r.json()).then(m=>{
 meta=m
 for(const e of m.events)$('event').add(new Option(e.event_id+'　'+e.simplified,e.event_id))
 const args=new URLSearchParams(location.search)
 const chosen=args.get('event')
 $('event').value=m.events.some(e=>e.event_id===chosen)?chosen:'2023-01'
 if(chosen&&$('event').value===chosen){$('source').value='diagnosed';$('source').onchange()}
 $('event').onchange=()=>{const e=m.events.find(x=>x.event_id===$('event').value);$('time').textContent=e.T0+' · '+(e.cutoff_basis.includes('exploratory')?'探索时点':'开发时点')+' · '+e.pre_candidates+' 篇候选'}
 $('event').onchange()
 $('key').textContent=m.configured?'已读取本地配置':'尚未配置密钥'
 for(const g of m.geo)L.circleMarker([g.latitude,g.longitude],{color:'#8154b6'}).bindPopup(esc(g.name)+' · OSM 代理位置').addTo(fac)
 $('run').click()
})

function preview(k){
 for(const f of fleet){
  const active=k<0||k===f.k
  f.card.classList.toggle('lit',k===f.k)
  f.line?.setStyle({opacity:active?1:.21})
  f.halo?.setStyle({opacity:active?.95:.15})
  f.arrows.forEach(m=>m.setOpacity(active?1:.2))
 }
}

const statusText={BOUND_CONFLICT:'上下界异常，需检查',SUBPROBLEM_LIMIT:'子问题未认证',NO_ADMITTED_TARGET:'没有通过筛查的目标，未求解',NO_TRAINING_WIND:'训练风不足',INFEASIBLE:'当前配置不可行',OPTIMAL_TOL:'容差内最优',TIME_LIMIT:'求解达到时限',NUMERICAL_LIMIT:'数值停止',SIZE_LIMIT:'超出当前路线规模限制'}
function researchView(d){
 const c=d.result?.certificate,a=d.audit,items=d.source==='paper'?[]:a.tasks
 const display=t=>({area_sentinel:'区域设施代理',district_sentinel:'区域代理',landmark_segment:'地标路段代理',junction:'道路交点',facility:'设施代理'})[t.rule]||'道路代理'
 const scope=d.source==='paper'?'固定四个假设点':items.length?items.map(display).filter((s,i,v)=>v.indexOf(s)===i).join('、'):'无准入点'
 items.forEach((t,j)=>{
  const button=document.createElement('button')
  button.innerHTML='<b>T'+(j+1)+'</b>'+esc(t.name)+'<small>'+display(t)+'</small>'
  button.onclick=()=>{tab('map');map.closePopup();map.setView(ll(t.xy),18,{animate:false})}
  $('taskList').append(button)
 })
 $('warning').textContent='LBBD · '+statusText[d.status]+'。'+scope+'。基地为假设。'+(c?.ub!=null?' 绝对间隙 '+c.gap.toExponential(2):'')
 $('summary').textContent=(d.source==='diagnosed'?'双轮离线诊断 ':'全量规则扫描 ')+a.scanned+' 句 · 留下 '+d.records.length+' 句供核查。2026 年地图代理，不能推断完整需求。'
 $('records').innerHTML=d.records.map(x=>'<div class="record"><b>'+esc(x.place)+'</b> · '+esc(x.state)+' · '+(items.some(t=>t.evidence.includes(x.id))?'关联代理任务':'未纳入')+'<br>'+esc(x.quote)+'<br><small>'+esc(x.id)+' · '+esc(x.published)+' · '+esc(x.match)+'</small><a target="_blank" rel="noopener" href="'+esc(x.url)+'">'+esc(x.title)+'</a></div>').join('')||'没有符合实况规则的记录。'
 $('link').innerHTML='<p>'+esc(scope)+'。区域代理不代表设施发生水浸。请在实验设置中切换筛选政策。</p>'+items.map((t,j)=>'<div class="record"><b>T'+(j+1)+' · '+esc(t.name)+'</b><br>'+display(t)+' · '+t.feature.lat+', '+t.feature.lon+'<br><small>'+esc(t.evidence.join(' · '))+'</small></div>').join('')
 $('audit').textContent='截止 '+d.event.T0+' · '+d.event.cutoff_basis+'。域内 '+d.stats.inside+' / '+d.stats.total+' 小时。'+statusText[d.status]
 if(c){
  $('audit').textContent+='\n开启 '+d.params.p+' 个基地 · '+c.workers+' 个进程 · '+c.cuts+' 条割\n已核可行 '+c.verified_scenarios+' / '+c.scenarios+' 个情景 · '+c.seconds.toFixed(2)+' 秒\n下界 '+fmt(c.lb)+' · 上界 '+fmt(c.ub)+' · 绝对间隙 '+(c.gap==null?'—':c.gap.toExponential(3))+'\n实例 '+c.instance_sha256.slice(0,16)+'…'
  $('trace').insertAdjacentHTML('afterbegin','<p>下表为各轮求解记录，最终界见上方。完整实例、割与来源可从实验 JSON 导出。</p>')
 }
}
$('source').onchange=()=>{
 const s=$('source').value,active=s!=='demo'
 const large=['roads','archive'].includes(s)
 $('large').hidden=$('large').disabled=!large
 if(!large&&$('n').value==='150')$('n').value='6'
 $('pField').hidden=!active
 if(active||$('mode').value==='cached')$('mode').value=s==='diagnosed'?'cached':'R'
 $('mode').disabled=active
 $('policy').textContent=({diagnosed:'只读双轮诊断，无 API 费用。卡努可查看地标路段，山竹包含五个目标。',demo:'独立布局支持 R/S/M 与手动布点。',archive:'建议选泰利 2023-01。内港区域按泵站代理，非水浸实测点。',roads:'建议选卡努 2017-08。只取事件关联明确的道路代理。',paper:'按固定基地数求解四点算例。需等待情景整数求解。'})[s]
}
let searchMarker
$('findForm').onsubmit=async e=>{
 e.preventDefault()
 const results=await fetch('/places?q='+encodeURIComponent($('query').value)).then(r=>r.json())
 $('hits').textContent=results.length?'最多显示 12 条':'未找到记录'
 for(const r of results){
  const button=document.createElement('button')
  button.textContent=r.name+' · '+(r.kind==='road'?'道路':'设施或地名')+' · '+r.lat.toFixed(5)+', '+r.lon.toFixed(5)
  button.onclick=()=>{
    drawer('');tab('map');searchMarker?.remove()
    map.setView([r.lat,r.lon],16,{animate:false})
    searchMarker=L.circleMarker([r.lat,r.lon],{color:'#7440a4',radius:9}).addTo(map)
    searchMarker.bindPopup(esc(r.name)+' · 代理位置<br>© OpenStreetMap contributors').openPopup()
    searchMarker.on('popupclose',()=>searchMarker.remove())
  }
  $('hits').append(button)
 }
}
