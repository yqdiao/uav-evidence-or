const $=id=>document.getElementById(id), esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const map=L.map('map').setView([22.19,113.54],13)
const osm=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'}).addTo(map)
const paths=L.layerGroup().addTo(map),points=L.layerGroup().addTo(map),fac=L.layerGroup(),draft=L.layerGroup().addTo(map)
L.control.layers({}, {'街道底图':osm,'基地和目标':points,'飞行路线':paths,'登记设施 · 代理点':fac,'待计算位置':draft},{collapsed:false}).addTo(map)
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
function fit(){if(data?.result)map.fitBounds([...data.result.points,...data.result.bases].map(ll),{padding:[42,42]})}
function draw(){
 paths.clearLayers();points.clearLayers();features=[]
 const r=data.result,b=r?.best,i=+$('scenario').value,w=data.winds[i],plan=b?.plans[i]
 if(w){
   const a=ll([1200,1650]),c=ll([1200+80*w.u,1650+80*w.v])
   feature('LineString',[a.slice().reverse(),c.slice().reverse()],{type:'wind',east_ms:w.u,north_ms:w.v,probability:w.p,scale_seconds:80})
   L.polyline([a,c],{color:'#6040b8',weight:3}).addTo(paths)
   L.marker(c,{icon:L.divIcon({className:'',iconSize:[28,28],html:'<div style="color:#6040b8;text-align:center;font:bold 24px/28px Arial;transform:rotate('+Math.atan2(w.u,w.v)+'rad)">↑</div>'})}).bindTooltip('风吹向 · 80 秒位移示意').addTo(paths)
 }
 $('plans').innerHTML=''
 $('wind').textContent=w?'吹向 · '+Math.hypot(w.u,w.v).toFixed(2)+' m/s　概率 '+(w.p*100).toFixed(2)+'%':'无风情景'
 $('arrow').style.transform='rotate('+Math.atan2(w?.u||0,w?.v||0)+'rad)'
 if(!r)return
 const name=j=>data.source==='linked'?data.places[j]:'T'+(Number(j)+1)
 r.bases.forEach((p,j)=>{
   const num=b?.z.filter(z=>z===j).length||0
   mark(points,ll(p),'B'+(j+1),num?'#142f54':'#8798ab','仿真基地 '+(j+1)+' · 驻机 '+num)
   feature('Point',ll(p).reverse(),{base:j+1,drones:num})
 })
 r.points.forEach((p,j)=>{
   const t=plan?.drones.find(d=>Object.hasOwn(d.arrivals,j))?.arrivals[j]
   mark(points,ll(p),'T'+(j+1),'#a96413',name(j)+' · 到达 '+fmt(t)+' 分钟')
   feature('Point',ll(p).reverse(),{target:name(j),arrival_min:t})
 })
 if(!plan)return
 plan.drones.forEach((d,k)=>{
   const base=ll(r.bases[d.base]),seq=Object.entries(d.arrivals).sort((a,b)=>a[1]-b[1])
   let line=[base],desc=['B'+(d.base+1)]
   for(const [j,t] of seq){
      line.push(ll(r.points[j]));desc.push(esc(name(j))+' ('+t.toFixed(2)+')')
      const leg=d.sorties.find(l=>l.last===+j)
      if(leg){line.push(base);desc.push('B'+(d.base+1)+' ('+leg.back.toFixed(2)+')')}
   }
   if(seq.length){
     L.polyline(line,{color:k?'#ce5137':'#00776c',weight:4,dashArray:k?'7 6':null}).addTo(paths).bindTooltip('机 '+(k+1))
     feature('LineString',line.map(([a,b])=>[b,a]),{drone:k+1,finish_min:d.finish})
   }
   $('plans').innerHTML+='<div>机 '+(k+1)+'　'+desc.join(' → ')+(seq.length?' 分钟':' 待命')+'</div>'
 })
 $('plans').innerHTML+='<small>本情景完成 '+plan.finish.toFixed(2)+' 分钟　平均迟到 '+plan.late.toFixed(2)+' 分钟　损失 '+fmt(plan.loss)+'</small>'
}
function render(){
 const d=data,r=d.result,b=r?.best
 $('case').textContent=d.event.simplified+' · '+d.event.event_id+'　空间回放'
 $('warning').textContent=!d.winds.length?'截止前合格风样本不足，已停止求解。':(d.source==='demo'?'独立算例 · 4 个假设目标，与通报地点无关。':'通报联动 · 使用点选假设坐标，未核实真实位置。')+(b?' 仅供历史仿真。':' 当前配置不可行或缺少目标。')
 $('stats').innerHTML=[['分析片段 / 命中',d.records.length+' / '+d.count],['期望损失',fmt(b?.mean)],['CVaR',fmt(b?.cvar)],['风险目标值',fmt(b?.value)]].map(([s,v])=>'<div><small>'+s+'</small><b>'+v+'</b></div>').join('')
 $('scenario').replaceChildren(...d.winds.map((w,i)=>new Option('风情景 '+(i+1)+' · '+(100*w.p).toFixed(1)+'%',i)))
 $('summary').textContent=d.mode+' · 仅筛查截止前候选，最多 6 句。日期主题匹配仍需复核。DeepSeek 用量 '+d.usage.reduce((a,x)=>a+x.usage.total_tokens,0)+' tokens'
 $('records').innerHTML=d.records.map(x=>'<div class="record"><b>'+esc(x.state)+'　'+esc(x.place||'地点未定')+'</b>　'+esc(x.verdict)+' · '+(x.location?'登记代理点':'未唯一定位')+'<br>'+esc(x.quote)+'<br><small>'+esc(x.reason)+'　'+esc(x.match)+'　'+esc(x.published)+'</small>　<a target="_blank" rel="noopener" href="'+esc(x.url)+'">'+esc(x.title)+'</a></div>').join('')||'无可分析片段，不能推断无需求。'
 $('audit').textContent='截止 '+d.event.T0+' · '+d.event.cutoff_basis+'。域内 '+d.stats.inside+' / '+d.stats.total+' 小时。成对抽样 5000 次，800 条选择池。仿真点割主问题只覆盖 6 个驻机组合。'
 $('trace').innerHTML=r?'<table><tr><th>驻机</th><th>割</th><th>下界</th><th>上界</th></tr>'+r.trace.map(x=>'<tr><td>'+x.z.map(z=>'B'+(z+1)).join(' / ')+'</td><td>'+x.cut+'</td><td>'+fmt(x.lb)+'</td><td>'+fmt(x.ub)+'</td></tr>').join('')+'</table>':''
 $('link').innerHTML=d.places.length&&d.places.length<=4&&d.winds.length?'<hr><h3>将实况地名用于条件仿真</h3><p class="sub">按顺序点击地图指定位置。所有点仅代表研究假设，未定位记录不自动进入算例。</p><div id="chosen"></div><button id="clear">重置点位</button> <button id="apply">按点位重算 · 离线</button>':'<p class="sub">联动需要 1–4 个实况地名和可用训练风。</p>'
 mapping={};draft.clearLayers()
 if($('clear')){
 $('clear').onclick=()=>{mapping={};draft.clearLayers();show()}
 $('apply').onclick=()=>post('/link',{created:data.created,mapping})
 show()
 }
 draw();fit()
}
function show(){
 $('chosen').textContent=data.places.map(p=>p+(mapping[p]?' ✓':' 待点选')).join('　')
 $('apply').disabled=data.places.some(p=>!mapping[p])
}
map.on('click',e=>{
 if(!$('chosen')||pending)return
 const p=data.places.find(p=>!mapping[p])
 if(!p)return
 mapping[p]=xy(e.latlng);mark(draft,e.latlng,'+','#7a42b0',p);show()
})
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
