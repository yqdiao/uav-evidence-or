'use strict'
const $=id=>document.getElementById(id), fmt=(x,d=4)=>x.toFixed(d)
const clock=t=>[Math.floor(Math.round(60*t)/60),Math.round(t*60)%60].map(x=>String(x).padStart(2,'0')).join(':')
const colors=['#006ebd','#c4560e','#008364','#8149b0'], tags=['A-1','A-2','B-1','B-2']
const map=L.map('map',{zoomSnap:.25,zoomControl:false,preferCanvas:true}).setView([22.19,113.54],13)
localMap(map)
L.control.zoom({position:'topright',zoomInTitle:'放大',zoomOutTitle:'缩小'}).addTo(map)
L.control.scale({imperial:false}).addTo(map)
const layer=L.layerGroup().addTo(map), param=new URLSearchParams(location.search)
const ll=xy=>[22.18+xy[1]/111320,113.53+xy[0]/103083]
const mm=x=>Math.round(x*1000)/1000
const fill=(id,list)=>$(id).replaceChildren(...list.map(([v,s])=>new Option(s,v)))
const stats=rows=>rows.map(([s,x])=>'<div>'+s+'<strong>'+x+'</strong></div>').join('')
const marker=(pos,html,style,size,order=0)=>L.marker(pos,{icon:L.divIcon({className:style,iconSize:size,html}),zIndexOffset:order}).addTo(layer)
let city
const bases=()=>c?.city?city.bases:f.bases
let live=null,stages=[],f,h,c,r,w,held,plan,j,cost,routes,end,focus=-1,risk=param.get('risk')==='0'?0:1,frame,last,time=0
function materialize(c,r,w,plan){
 const nodes=c.nodes.map(a=>[mm((a.lon-113.53)*103083),mm((a.lat-22.18)*111320)])
 return plan.map((seq,k)=>{
  const home=bases()[r.z[k]],va=f.types[k>=2?1:0][0],D=va*va-w.u*w.u-w.v*w.v
  let t=0,sortie=0,prev=home
  const path=[{ll:ll(home),t:0}]
  function leg(x,i){
   const dx=x[0]-prev[0],dy=x[1]-prev[1],dot=dx*w.u+dy*w.v
   t+=(Math.sqrt(dot*dot+D*(dx*dx+dy*dy))-dot)/(60*D)
   path.push({ll:ll(x),t,i,sortie});prev=x
  }
  for(const a of seq){
   if(a<0){if(sortie)leg(home);sortie++}
   const i=Math.abs(a)-1
   leg(nodes[i],i)
  }
  leg(home)
  return {path,k,sortie,t,targets:path.filter(a=>a.i!=null),col:colors[k]}
 })
}
function objective(routes){
 const a=routes.flatMap(d=>d.targets)
 return .015*routes.reduce((s,d)=>s+d.t,0)+.07*(Math.max(...routes.map(d=>d.t))+a.reduce((s,p)=>s+Math.max(0,p.t-2),0)/a.length)
}
function stop(){
 cancelAnimationFrame(frame);frame=null;$('play').textContent='▶'
}
function seek(v){
 time=Math.min(end,Math.max(0,v));$('clock').value=time;$('now').textContent=clock(time)
 let count=0
 for(const d of routes){
  for(const p of d.targets){
   const done=time>=p.t
   count+=Number(done)
   if(p.dot&&p.done!==done){
    p.dot.setStyle({fillColor:done?d.col:'white',color:$('late').checked&&p.t>2?'#ce4529':d.col})
    p.done=done
   }
  }
  if(!d.plane)continue
  const path=d.path,ix=path.findIndex((p,i)=>i&&p.t>=time)
  d.plane.setOpacity(ix<0||time===0||time>=d.t?0:1)
  if(ix<0)continue
  const a=path[ix-1],b=path[ix],u=(time-a.t)/(b.t-a.t||1)
  d.plane.setLatLng(a.ll.map((v,i)=>v+u*(b.ll[i]-v)))
  d.plane.getElement().querySelector('svg').style.transform='rotate('+Math.atan2(b.ll[1]-a.ll[1],(b.ll[0]-a.ll[0])*1.08)+'rad)'
 }
 $('progress').textContent=count+' / '+c.n+' 已达'
 if(time>=end)stop()
}
function animate(now){
 const dt=Math.min(.3,(now-last)/1000);last=now
 seek(time+dt*parseInt($('speed').value)/60)
 if(time<end)frame=requestAnimationFrame(animate)
}
function fit(){
 map.fitBounds([...bases().map(ll),...routes.flatMap(d=>d.path.map(x=>x.ll))],{padding:[40,54],maxZoom:16,animate:false})
}
function draw(){
 layer.clearLayers()
 $('delayKey').hidden=!$('late').checked
 const chosen=routes.filter(d=>focus<0||focus===d.k)
 for(const d of routes){
  const visible=chosen.includes(d)
  d.plane=null
  for(const p of d.targets){p.done=null;p.dot=null}
  if(!d.targets.length)continue
  const path=d.path.map(p=>p.ll)
  if(visible)L.polyline(path,{weight:7,color:'#fff',opacity:.94,interactive:false}).addTo(layer)
  L.polyline(path,{weight:visible?3.6:2.5,color:d.col,opacity:visible?.97:.17,interactive:visible})
   .addTo(layer).bindTooltip(tags[d.k]+' · '+clock(d.t)+' 返航').on('click',()=>highlight(d.k))
 }
 for(const d of chosen){
  if(!d.targets.length)continue
  const k=d.k
  for(const [ix,p] of d.targets.entries()){
   const node=c.nodes[p.i],late=p.t>2
   p.dot=L.circleMarker(p.ll,{radius:c.n>50&&focus<0?4:5.5,weight:late&&$('late').checked?3:2.4,fillOpacity:1,color:d.col}).addTo(layer)
   const info=document.createElement('div')
   info.style.whiteSpace='pre-line'
   info.textContent=node.names.join(' / ')+'\n'+tags[k]+' · 第 '+p.sortie+' 架次 · 第 '+(ix+1)+' 站\n到达 '+clock(p.t)+(late?' · 迟到 '+clock(p.t-2):' · 按时')+'\n'+node.id
   if(live) for(const id of node.evidence){
    const row=live.rows.find(v=>v.id===id)
    info.append(document.createTextNode('\n'+row.published+'\n'+row.quote+'\n'),sourceLink(row))
   }
   p.dot.bindPopup(info,{maxHeight:235})
   if($('eta').checked)p.dot.bindTooltip(clock(p.t),{permanent:true,direction:'top',offset:[0,-6],className:'eta'})
   else p.dot.bindTooltip(info.cloneNode(true))
   const photos=textEl('button','查看区域历史影像 ↗','photoLink')
   photos.onclick=()=>openPhotos(node)
   info.append(photos)
  }
  d.plane=marker(d.path[0].ll,'<svg width="32" height="32" viewBox="0 0 32 32"><path d="M16 2 29 28 16 22 3 28Z" stroke="white" stroke-width="2.4" fill="'+d.col+'"/></svg>','craft',[32,32],2000)
  d.plane.getElement().style.pointerEvents='none'
 }
 bases().forEach((v,i)=>{
  const names=tags.filter((_,k)=>r.z[k]===i)
  marker(ll(v),'<span>B'+(i+1)+'</span>','base'+(names.length?'':' idle'),[32,27],1000)
   .bindTooltip('B'+(i+1)+' · '+(names.join('、')||'未驻机')+' · 容量 '+(c.city?1:[1,2,1,2][i]))
 })
 seek(time)
 document.querySelectorAll('#routes button').forEach((b,i)=>b.setAttribute('aria-pressed',String(focus===i)))
}
function highlight(k){focus=focus===k?-1:k;draw()}
function selectWind(){
 stop();j=+$('wind').value;held=$('sample').value!=='train'
 c=live?live.case:f.cases.find(x=>x.n===+$('size').value&&x.seed===+$('seed').value);r=selectedPolicy(c,risk,held)||c.policies[risk]
 w=(held?h:(live||f)).winds[j]
 const result=held?(c.city?c.held:h.results).find(x=>(c.city||x.n===c.n&&x.seed===c.seed)&&x.z.join()===r.z.join()):r
 plan=result.plans[j];cost=result.loss[j]
 routes=materialize(c,r,w,plan)
 if(Math.abs(objective(routes)-cost)>1e-7)throw Error('回放损失与记录不符')
 end=Math.max(...routes.map(d=>d.t));time=0
 $('max').textContent='/ '+clock(end);$('clock').max=end
 const points=routes.flatMap(d=>d.targets)
 $('ticks').innerHTML=routes.flatMap(d=>d.targets.map(p=>'<i style="left:'+p.t/end*100+'%;background:'+d.col+'"></i>')).join('')
 $('bounds').innerHTML=stats([['训练下界',fmt(r.lb)],['可行上界',fmt(r.ub)],['相对间隙',fmt(100*r.gap,2)+'%']])
 $('weight').textContent=risk?'均值 + 0.5 CVaR (90%)':'期望损失'
 $('certificate').textContent=c.city?'四区目标 '+city.zones.map((v,i)=>v+c.nodes.filter(x=>x.zone===i).length).join(' · ')+'。可行部署 '+c.feasible+' / 2970。界值合并四轮记录。':'24 种驻机方案中，仍有 '+r.possible+' 种可能最优。'
 $('routes').innerHTML=routes.map(d=>'<button style="--c:'+d.col+'"><b>'+tags[d.k]+'</b><div>基地 B'+(r.z[d.k]+1)+'<small>'+d.targets.length+' 个目标 · '+d.sortie+' 架次</small></div><strong>'+clock(d.t)+'<small>返航时间</small></strong></button>').join('')
 document.querySelectorAll('#routes button').forEach((b,k)=>b.onclick=()=>highlight(k))
 $('caption').textContent='点击机号单独查看航线。A 型空速 15 m/s，B 型 18 m/s。迟到按到达目标超过 2 分钟计算。'
 $('stats').innerHTML=stats([['情景损失',fmt(cost)],['迟到目标',points.filter(p=>p.t>2).length+' 个'],['全部返航',clock(end)]])
 $('source').textContent=(held?'留出回放仅重排航线，沿用训练部署。':'训练权重 '+fmt(w.p*100,2)+'%。')+' ERA5 · '+(w.utc||w.source.timestamp.slice(0,16)+' UTC')
 $('windTag').textContent=held?'样本外 · 近似路线':'训练 · 可行路线'
 const dir=(Math.atan2(w.u,w.v)*180/Math.PI+360)%360
 $('compass').innerHTML='<svg viewBox="0 0 44 44"><circle cx="22" cy="22" r="20" fill="#e3f3ef"/><path transform="rotate('+dir+' 22 22)" fill="#00695e" d="M22 5 30 34 22 29 14 34Z"/></svg><div><strong>'+fmt(Math.hypot(w.u,w.v),2)+' m/s</strong><small>风吹向 '+Math.round(dir)%360+'° · 北向上</small></div>'
 document.querySelectorAll('[data-risk]').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===risk)))
 $('open3d').hidden=!!live
 $('open3d').onclick=()=>window.open('/scene/?'+new URLSearchParams({n:c.n,seed:c.city?c.seed:610031,design:c.design||'random',wind:held?0:j,risk}),'_blank','noopener')
 paintBounds();syncCoop()
 draw()
}
function sample(){
 const s=$('sample').value,training=s==='train'
 const list=(training?(live||f):h).winds.map((w,i)=>[i,w]).filter(([i,w])=>training||s==='all'||s===w.sid)
 fill('wind',list.map(([i,w])=>[i,training?'情景 '+String(i+1).padStart(2,'0')+' · '+w.source.timestamp.slice(0,13)+'h':w.utc.replace('T',' ').replace('Z',' UTC')]))
 selectWind()
}
function exportMap(){
 const features=[],meta={design:c.design||'original',search:r===coopResult?.policy?coopResult.mode:'archive_or_event',event:live?.event.event_id,cutoff:live?.event.T0,mode:live?.mode,lb:r.lb,ub:r.ub,mean:r.mean,cvar90:r.cvar,seed:c.seed,targets:c.n,instance:c.sha,lambda:r.lam,sample:$('sample').value,wind:j+1,u:w.u,v:w.v,loss:cost,utc:w.utc||w.source.timestamp}
 function feature(type,coordinates,props){features.push({type:'Feature',geometry:{type,coordinates},properties:{...meta,...props}})}
 for(const d of routes){
  const p={aircraft:tags[d.k],base:r.z[d.k]+1}
  if(d.targets.length)feature('LineString',d.path.map(a=>[...a.ll].reverse()),{...p,return_min:d.t})
  for(const [ix,x] of d.targets.entries())feature('Point',[...x.ll].reverse(),{...p,evidence:c.nodes[x.i].evidence,name:c.nodes[x.i].names.join(" / "),id:c.nodes[x.i].id,order:ix+1,sortie:x.sortie,arrival_min:x.t,late_min:Math.max(0,x.t-2)})
 }
 bases().forEach((v,i)=>feature('Point',ll(v).reverse(),{base:i+1,assigned:tags.filter((t,k)=>r.z[k]===i)}))
 const href=URL.createObjectURL(new Blob([JSON.stringify({type:'FeatureCollection',features})],{type:'application/geo+json'}))
 const a=document.createElement('a');a.href=href;a.download=['fleet',c.design||'original',live?.event.event_id||c.seed,c.n,r.lam,held?'test':'train',j+1].join('-')+'.geojson';a.click()
 setTimeout(()=>URL.revokeObjectURL(href),2000)
}
async function init(){
 ;[f,h]=await Promise.all(['frozen','field'].map(x=>fetch('/advances/'+x+'.json').then(r=>r.json())))
 const add=await fetch('/map_cases.json').then(r=>r.json())
 const phase=await fetch('/phase/map.json').then(r=>{if(!r.ok)throw Error('复验数据不可用');return r.json()})
 if(phase.windHash!==add.windHash)throw Error('复验风数据版本冲突')
 const adaptive=await fetch('/adaptive/map.json').then(r=>r.json())
 if(adaptive.windHash!==add.windHash)throw Error('独立布点风数据版本冲突')
 const confirmSet=await fetch('/confirm/map.json').then(r=>r.json())
 if(confirmSet.windHash!==add.windHash)throw Error('新布点风数据版本冲突')
 adaptive.cases.push(...confirmSet.cases);adaptive.results.push(...confirmSet.results)
 add.cases.push(...adaptive.cases);add.results.push(...adaptive.results)
 add.cases.push(...phase.cases);add.results.push(...phase.results)
 f.cases.push(...add.cases);h.results.push(...add.results)
 stages=(await fetch('/paper6_long/stages.csv').then(r=>r.text())).trim().split('\n').slice(1).map(s=>s.split(','))
 const area=$('area')
 area.value=param.has('area')?(['random','cluster'].includes(param.get('area'))?param.get('area'):''):(param.has('seed')&&![610031,620039,630043,640049].includes(+param.get('seed'))?'':'random')
 area.onchange=()=>{location.search=new URLSearchParams({area:area.value,n:$('size').value,seed:area.value?(city?$('seed').value:610031):911,risk})}
 if(area.value){
  city=await fetch('/city/map.json').then(r=>r.json())
  f.cases=city.cases.filter(a=>a.design===area.value)
 }
 for(const [id,key,def] of [['size','n',city?100:30],['seed','seed',city?610031:911]]){
  const choices=[...new Set(f.cases.map(a=>a[key]))]
  fill(id,choices.map(i=>[i,key==='n'?i+' 个':city?'全域 · '+i:(confirmSet.cases.some(x=>x.seed===i)?'验证 · ':adaptive.cases.some(x=>x.seed===i)?'100 点 · ':phase.cases.some(x=>x.seed===i)?'复验 · ':add.cases.some(x=>x.seed===i)?'独立 · ':'开发 · ')+i]))
  $(id).value=choices.includes(+param.get(key))?param.get(key):def
  $(id).onchange=()=>{
   if(adaptive.cases.some(x=>x.seed===+$('seed').value)&&+$('size').value!==100){
    if(id==='seed')$('size').value='100'
    else $('seed').value='911'
   }
   focus=-1;selectWind();fit()
  }
 }
 if(adaptive.cases.some(x=>x.seed===+$('seed').value))$('size').value='100'
 configureSamples()
 $('sample').onchange=sample;$('wind').onchange=selectWind
 document.querySelectorAll('[data-risk]').forEach((b,i)=>b.onclick=()=>{risk=i;selectWind()})
 for(const [id,v] of [['prev',-1],['next',1]])$(id).onclick=()=>{
  const a=$('wind');a.selectedIndex=(a.selectedIndex+v+a.length)%a.length;selectWind()
 }
 $('reset').onclick=()=>highlight(-1);$('fit').onclick=fit;$('late').onchange=draw;$('eta').onchange=draw
 $('clock').oninput=()=>{stop();seek(+$('clock').value)}
 $('play').onclick=()=>{
  if(frame){stop();return}
  if(time>=end)seek(0)
  last=performance.now();frame=requestAnimationFrame(animate);$('play').textContent='Ⅱ'
 }
 sample();fit();$('save').disabled=false;$('save').onclick=exportMap;$('loading').hidden=true;$('experiment').disabled=false;$('coopOpen').disabled=false
 new ResizeObserver(()=>{map.invalidateSize();fit()}).observe($('map'))
}
window.addEventListener("DOMContentLoaded",()=>init().catch(e=>{$('loading').textContent='地图加载失败 · '+e.message;console.error(e)}))
