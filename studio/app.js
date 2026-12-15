const $=id=>document.getElementById(id), esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const map=L.map('map',{zoomSnap:.25}).setView([22.19,113.54],13)
const osm=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map)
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
const colors=['#0763ca','#ce481b']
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
$('panel').insertAdjacentHTML('beforeend','<label><input id="eta" type="checkbox" checked>到达时间（分钟）</label>')
$('eta').onchange=()=>$('map').classList.toggle('noeta',!$('eta').checked)
$('style').onchange=()=>{
 const i=$('style').selectedIndex
 $('map').classList.toggle('natural',i===1);$('map').classList.toggle('night',i===2)
 if(i===3)osm.remove();else osm.addTo(map)
}
$('layers').onclick=()=>{ $('panel').hidden=!$('panel').hidden;$('layers').setAttribute('aria-expanded',!$('panel').hidden) }
function expand(){
 const active=document.body.classList.toggle('expanded')
 $('expand').querySelector('span').textContent=active?'还原':'放大'
 map.invalidateSize();fit()
}
$('expand').onclick=expand
document.addEventListener('keydown',e=>{if(e.key==='Escape'){
 if(!$('panel').hidden)$('layers').click()
 else if(placing)setPlace(false)
 else if(document.body.classList.contains('expanded'))expand()
}})

new ResizeObserver(()=>{map.invalidateSize();fit()}).observe($('map'))
const coord=p=>$('coords').textContent=p.lat.toFixed(5)+'° N   '+p.lng.toFixed(5)+'° E'
map.on('mousemove',e=>coord(e.latlng)).on('moveend',()=>coord(map.getCenter()))
function fit(){
 const r=data?.result
 if(!r){map.setView([22.19,113.54],13);return}
 const wide=innerWidth>1024&&!document.body.classList.contains('expanded')
 const left=wide&&!document.body.classList.contains('hideleft')?$('config').offsetWidth+58:44
 const right=wide&&!document.body.classList.contains('hideright')?$('results').offsetWidth+58:44
 map.fitBounds([...r.points,...r.bases].map(ll),{paddingTopLeft:[left,innerWidth<700?103:122],paddingBottomRight:[right,146],animate:false})
}
function stop(){
 playing=false;cancelAnimationFrame(frame);$('play').textContent='▶ 回放'
}
function update(t){
 elapsed=Math.min(duration,t)
 $('seek').value=elapsed
 $('clock').textContent=clock(elapsed)+' / '+clock(duration)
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
 if(elapsed>=duration)stop()
}
function tick(now){
 update(elapsed+(now-stamp)*parseInt($('speed').value)/60000);stamp=now
 if(playing)frame=requestAnimationFrame(tick)
}
$('play').onclick=()=>{
 if(playing)return stop()
 if(elapsed>=duration)elapsed=0
 stamp=performance.now();playing=true;$('play').textContent='Ⅱ 暂停';frame=requestAnimationFrame(tick)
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
 $('seek').max=duration||1;$('play').disabled=$('seek').disabled=!duration
 update(0)
 $('badge').textContent=data.source==='demo'?'独立仿真 · 假设坐标':'通报联动 · 假设坐标'
 $('weather').hidden=!w;$('weather').style.display=w?'flex':'none'
 if(w){
   const a=ll([1200,1650]),c=ll([1200+80*w.u,1650+80*w.v]),deg=(Math.atan2(w.u,w.v)*180/Math.PI+360)%360
   feature('LineString',[a.reverse(),c.reverse()],{type:'wind',east_ms:w.u,north_ms:w.v,probability:w.p,scale_seconds:80})
   $('wind').innerHTML='<b>'+Math.hypot(w.u,w.v).toFixed(2)+'</b> m/s<br>'+(w.u||w.v?'吹向 '+['北','东北','东','东南','南','西南','西','西北'][Math.round(deg/45)%8]+' '+Math.round(deg)%360+'°':'静风')
   $('arrow').style.transform='rotate('+deg+'deg)'
   $('arrow').style.visibility=w.u||w.v?'visible':'hidden'
 }
 $('plans').innerHTML=''
 $('loss').textContent=plan?'平均迟到 '+plan.late.toFixed(2)+' 分钟　情景损失 '+fmt(plan.loss):'暂无可行路线'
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
   const name=data.source==='linked'?esc(data.places[j]):'巡检目标'
   const m=pin(p,'T'+(j+1),'target',t==null?'':'<div class="eta '+(t>2?'late':'')+'">'+t.toFixed(2)+'′</div>',name+(t==null?'':'<br>机 '+(k+1)+' · 到达 '+clock(t)+' · 迟到 '+Math.max(0,t-2).toFixed(2)+' 分钟'))
   m.on('add',()=>m.getElement().style.setProperty('--route',colors[k]||'#5f7182'))
   m.getElement()?.style.setProperty('--route',colors[k]||'#5f7182')
   feature('Point',ll(p).reverse(),{target:data.source==='linked'?data.places[j]:'T'+(j+1),arrival_min:t,drone:k==null?null:k+1})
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
   card.className='routeCard';card.style.setProperty('--route',color);card.title='点击突出显示该航线'
   card.innerHTML='<span>'+d.sorties.length+' 架次　'+d.sorties.reduce((s,l)=>s+l.wh,0).toFixed(1)+' Wh</span><strong>无人机 0'+(k+1)+'</strong><div>'+nodes.map(n=>n.id+' <em>'+clock(n.t)+'</em>').join('<i>→</i>')+(nodes.length===1?'　待命':'')+'</div>'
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
 layout()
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
 $('case').textContent=d.event.simplified+' · '+d.event.event_id+' · 仿真'
 $('warning').textContent=!d.winds.length?'截止前合格风样本不足，已停止求解。':(d.source==='demo'?'独立算例 · 4 个假设目标，与通报地点无关。':'通报联动 · 使用点选假设坐标，未核实真实位置。')+(b?' 仅供历史仿真。':' 当前配置不可行或缺少目标。')
 $('stats').innerHTML=[['分析片段 / 命中',d.records.length+' / '+d.count],['期望损失',fmt(b?.mean)],['CVaR',fmt(b?.cvar)],['风险目标值',fmt(b?.value)]].map(([s,v])=>'<div><small>'+s+'</small><b>'+v+'</b></div>').join('')
 $('scenario').replaceChildren(...d.winds.map((w,i)=>new Option('风情景 '+(i+1)+' · '+(100*w.p).toFixed(1)+'%',i)))
 $('summary').textContent=d.mode+' · 仅筛查截止前候选，最多 6 句。日期主题匹配仍需复核。DeepSeek 用量 '+d.usage.reduce((a,x)=>a+x.usage.total_tokens,0)+' tokens'
 $('records').innerHTML=d.records.map(x=>'<div class="record"><b>'+esc(x.state)+'　'+esc(x.place||'地点未定')+'</b>　'+esc(x.verdict)+' · '+(x.location?'登记代理点':'未唯一定位')+'<br>'+esc(x.quote)+'<br><small>'+esc(x.reason)+'　'+esc(x.match)+'　'+esc(x.published)+'</small>　<a target="_blank" rel="noopener" href="'+esc(x.url)+'">'+esc(x.title)+'</a></div>').join('')||'无可分析片段，不能推断无需求。'
 $('audit').textContent='截止 '+d.event.T0+' · '+d.event.cutoff_basis+'。域内 '+d.stats.inside+' / '+d.stats.total+' 小时。成对抽样 5000 次，800 条选择池。仿真点割主问题只覆盖 6 个驻机组合。'
 $('trace').innerHTML=r?'<table><tr><th>驻机</th><th>割</th><th>下界</th><th>上界</th></tr>'+r.trace.map(x=>'<tr><td>'+x.z.map(z=>'B'+(z+1)).join(' / ')+'</td><td>'+x.cut+'</td><td>'+fmt(x.lb)+'</td><td>'+fmt(x.ub)+'</td></tr>').join('')+'</table>':''
 $('link').innerHTML=d.places.length&&d.places.length<=4&&d.winds.length?'<hr><h3>将实况地名用于条件仿真</h3><p class="sub">按顺序点击地图指定位置。所有点仅代表研究假设，未定位记录不自动进入算例。</p><div id="chosen"></div><button id="place">地图选点</button><button id="clear">重置点位</button> <button id="apply">按点位重算 · 离线</button>':'<p class="sub">联动需要 1–4 个实况地名和可用训练风。</p>'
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
  if(innerWidth<=1024)tab('map')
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
 if(!placing&&innerWidth<=1024)tab('result')
})
function tab(name){
 document.body.dataset.tab=name
 document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===name))
}
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>tab(b.dataset.view))
for(const id of ['left','right']){
 $('toggle'+id).onclick=()=>{
  document.body.classList.toggle('hide'+id);fit()
 }
}
function drawer(name){
 const open=!!name
 $('drawer').hidden=!open
 $('shade').hidden=!open
 $('evidence').hidden=name!=='evidence'
 $('auditbox').hidden=name!=='auditbox'
}
$('evidenceBtn').onclick=()=>drawer('evidence')
$('auditBtn').onclick=()=>drawer('auditbox')
$('shade').onclick=$('close').onclick=()=>drawer('')
document.addEventListener('keydown',e=>{if(e.key==='Escape')drawer('')})
async function post(path,args){
 if(pending)return
 pending=true;$('run').disabled=true;$('status').textContent='处理中…'
 try{
 const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(args)})
 const d=await res.json()
 if(!res.ok)throw Error(d.error||'请求失败')
 if(path==='/check'){$('key').textContent=d.message;$('status').textContent='检查完成'}
 else{data=d;render();$('status').textContent='已完成 · '+d.event.event_id+' / '+d.mode+' · 修改设置后请重新运行'}
 }catch(e){$('status').textContent=e.message+'，未替换原结果'}
 finally{pending=false;$('run').disabled=false}
}
$('scenario').onchange=draw;$('fit').onclick=fit;$('check').onclick=()=>post('/check',{})
$('run').onclick=()=>{
 const mode=$('mode').value
 if(mode!=='R'&&!confirm('将向 DeepSeek 发送至多 6 条公开通报片段，产生至多 '+(mode==='S'?1:2)+' 次付费调用。继续？'))return
 post('/run',{mode,event:$('event').value,...Object.fromEntries(['n','seed','alpha','lam','battery'].map(k=>[k,Number($(k).value)]))})
}
function save(g){
 if(!data)return
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(g?{type:'FeatureCollection',features}:data,null,2)],{type:'application/json'}))
 a.download=data.event.event_id+'-'+data.mode+(g?'-wind'+(+$('scenario').value+1)+'.geojson':'.json')
 a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
$('save').onclick=()=>save(false);$('gis').onclick=()=>save(true)
fetch('/meta').then(r=>r.json()).then(m=>{
 meta=m
 for(const e of m.events)$('event').add(new Option(e.event_id+'　'+e.simplified,e.event_id))
 $('event').value='2023-01'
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
