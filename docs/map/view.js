'use strict'
const $=id=>document.getElementById(id),cn=$('overlay'),side=$('flatOverlay'),panel=document.querySelector('aside')
let ctx,mode='three',elapsed=0,total=0,playing=false,last=0,frame,weather
const colors=['#0677cc','#da5909','#008368','#8747bd'],tags=['A1','A2','B1','B2'],zones=['半岛','氹仔','路氹城','路环']
let data,ground,blocks,images,c,r,legs,dots,homes,selected=-1,focus=-1,angle=0,pitch=.88,cx=3050,cy=-1870,zoom=1,W,H,scale,cos,sin,cp,sp,raf
const point=n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320].map(v=>Math.round(v*1000)/1000)
const proj=([x,y],z=0)=>[W/2+scale*((x-cx)*cos-(y-cy)*sin),(H-34)/2-scale*(cp*((x-cx)*sin+(y-cy)*cos)+sp*z)]
function path(pts,fill,stroke,width=1){
 ctx.beginPath()
 for(const [x,y] of pts)ctx.lineTo(x,y)
 if(fill){ctx.fillStyle=fill;ctx.fill()}
 if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke()}
}
function schedule(){if(!raf)raf=requestAnimationFrame(draw)}
function setCamera(el){
 W=el.clientWidth;H=el.clientHeight
 const tilt=el===side?0:pitch
 cos=Math.cos(angle);sin=Math.sin(angle);cp=Math.cos(tilt);sp=Math.sin(tilt)
 scale=Math.min(W/(8350*Math.abs(cos)+13200*Math.abs(sin)),Math.max(110,H-(mode==="split"&&innerWidth<=900?108:148))/(cp*(13200*Math.abs(cos)+8350*Math.abs(sin))+330))*zoom
}
function clear(el){
 const ratio=Math.min(devicePixelRatio,2)
 if(el.width!==Math.round(W*ratio)||el.height!==Math.round(H*ratio)){
  el.width=Math.round(W*ratio);el.height=Math.round(H*ratio)
 }
 ctx=el.getContext('2d');ctx.setTransform(ratio,0,0,ratio,0,0);ctx.clearRect(0,0,W,H)
 ctx.lineJoin=ctx.lineCap='round'
}
function draw(){
 raf=0;if(!c)return
 for(const el of [cn,side])if(!el.hidden){
  setCamera(el);clear(el===cn?$('base'):$('plane'));terrain(el)
 }
 render()
}
function terrain(el){
 const ocean=ctx.createLinearGradient(0,0,0,H)
 ocean.addColorStop(0,'#9bc7d6');ocean.addColorStop(1,'#c2e2e6')
 ctx.fillStyle=ocean;ctx.fillRect(0,0,W,H)
 for(const ring of land)path(ring.map(v=>proj(v)),'#e7e8df')
 for(const [k,fill,line,width] of [['green','#b3d9c5'],['water','#aed9e7'],['coast',null,'#89b9c8',2],['minor',null,'#fff',Math.min(6,scale*5)],['major',null,'#fffdf4',Math.min(15,scale*12)]]){
  for(const ring of ground[k])path(ring.map(v=>proj(v)),fill,line,width)
 }
 const seen=[]
 if(el===cn&&$('build').checked)for(const b of blocks){
  const [x,y]=proj(b)
  if(x>-180&&x<W+180&&y>-120&&y<H+420*scale)seen.push([y,b])
 }
 seen.sort((a,b)=>a[0]-b[0])
 for(const [,b] of seen){
  const roof=b[3].map(v=>proj(v,Math.abs(b[2])||8)),h=(Math.abs(b[2])||8)*sp*scale
  if(h>1)for(let i=0;i<roof.length;i++){
   const a=roof[i],v=roof[(i+1)%roof.length]
   path([a,v,[v[0],v[1]+h],[a[0],a[1]+h]],a[1]>v[1]?'#92adbc':'#7996a7')
  }
  path(roof,b[2]?'#f2f6f7':'#c1d2d9','#a7bbc4',.45)
 }
 if($('labels').checked&&zoom<3){
  ctx.font='600 13px sans-serif';ctx.lineWidth=4;ctx.strokeStyle='#ffffffed';ctx.fillStyle='#284759'
  ;[[30,3490],[4750,-1900],[5360,-4120],[5200,-6900]].forEach((v,i)=>{
   const [x,y]=proj(v);ctx.strokeText(zones[i],x,y);ctx.fillText(zones[i],x,y)
  })
 }
}
const clock=t=>[Math.floor(Math.round(t)/60),Math.round(t)%60].map(v=>('0'+v).slice(-2)).join(':')
function position(route,t){
 const ix=route.findIndex(p=>p.t>t)
 if(ix<1)return {pos:route.at(-1).xy,ix:route.length,done:true}
 const a=route[ix-1],b=route[ix],u=(t-a.t)/(b.t-a.t)
 return {pos:a.xy.map((v,i)=>v+u*(b.xy[i]-v)),ix,done:false}
}
function drone(x,y,heading,color){
 ctx.save();ctx.translate(x,y);ctx.rotate(heading)
 ctx.shadowColor='#17334392';ctx.shadowBlur=4;ctx.shadowOffsetY=3
 ctx.strokeStyle='#132f43';ctx.lineWidth=4
 path([[-8,-8],[8,8]],null,'#132f43',4);path([[8,-8],[-8,8]],null,'#132f43',4)
 ctx.shadowBlur=0;ctx.shadowOffsetY=0
 for(const a of [-8,8])for(const b of [-8,8]){
  ctx.beginPath();ctx.arc(a,b,5,0,2*Math.PI);ctx.fillStyle='#ffffffcf';ctx.fill();ctx.strokeStyle='#183445';ctx.lineWidth=1.4;ctx.stroke()
  const l=Math.cos(elapsed*5)*4,m=Math.sin(elapsed*5)*4
  path([[a-l,b-m],[a+l,b+m]],null,color,2)
 }
 path([[0,-11],[6,6],[0,4],[-6,6],[0,-11]],color,'white',1.6)
 ctx.restore()
}
function paint(){
 ctx.font='bold 11px sans-serif';ctx.textAlign='center'
 for(const [k,route] of legs.entries()){
  if(focus>=0&&k!==focus)continue
  const pts=route.map(v=>proj(v.xy)),p=position(route,elapsed)
  if($('tracks').checked){
   path(pts,null,'#ffffffc9',4.4);ctx.setLineDash([6,4]);path(pts,null,colors[k],2);ctx.setLineDash([])
  }
  const flown=[...pts.slice(0,p.ix),proj(p.pos)]
  path(flown,null,'white',5);path(flown,null,colors[k],3)
 }
 for(const d of dots){
  if(focus>=0&&d.k!==focus)continue
  const [x,y]=proj(d.xy)
  ctx.beginPath();ctx.arc(x,y,d.i===selected?8:zoom>2?5:3.7,0,2*Math.PI)
  ctx.fillStyle=d.i===selected?'#ffc843':elapsed>=d.t?colors[d.k]:'white'
  ctx.fill();ctx.strokeStyle=elapsed>=d.t?'white':colors[d.k];ctx.lineWidth=1.8;ctx.stroke()
 }
 homes.forEach((v,k)=>{
  if(focus>=0&&k!==focus)return
  const [x,y]=proj(v),p=position(legs[k],elapsed)
  ctx.fillStyle=colors[k];ctx.fillRect(x-14,y+14,28,16);ctx.fillStyle='#fff';ctx.fillText('B'+(r.z[k]+1),x,y+26)
  const [a,b]=proj(p.pos),[u,vv]=proj(legs[k][p.ix]?.xy||v)
  drone(a,b,p.done?0:Math.atan2(vv-b,u-a)+Math.PI/2,colors[k])
 })
}
function render(){
 if(!legs)return
 for(const el of [side,cn])if(!el.hidden){setCamera(el);clear(el);paint()}
 $('north').style.transform='rotate('+(-angle)+'rad)'
 $('clock').textContent=clock(elapsed);$('time').value=elapsed
 $('count').textContent=dots.filter(d=>d.t<=elapsed).length+' / '+c.n+' 已到达'
 legs.forEach((route,k)=>{
  const p=position(route,elapsed)
  $('status'+k).textContent=p.done?'已返航':elapsed===0?'待起飞':route[p.ix].home?'返航中':'第 '+route[p.ix].trip+' 架次'
 })
 const dist=[5000,2000,1000,500,200,100,50,20,10,5,1].find(x=>x*scale<=96)||1
 $('scale').hidden=mode==='split';$('scale').textContent=dist+' m';$('scale').style.width=scale*dist+'px'
}
function stop(){
 playing=false;cancelAnimationFrame(frame);$('play').textContent='▶';$('play').ariaLabel='播放'
}
function animate(now){
 if(!playing)return
 elapsed=Math.min(total,elapsed+Math.max(0,now-last)*parseFloat($('speed').value)/1000);last=now
 render()
 if(elapsed>=total)stop();else frame=requestAnimationFrame(animate)
}
$('play').onclick=()=>{
 if(playing)return stop()
 if(elapsed>=total)elapsed=0
 playing=true;last=performance.now();$('play').textContent='Ⅱ';$('play').ariaLabel='暂停';frame=requestAnimationFrame(animate)
}
$('restart').onclick=()=>{stop();elapsed=0;render()}
$('time').oninput=e=>{stop();elapsed=+e.target.value;render()}
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()})
function reset(){
 $('flat').textContent='俯视';zoom=1;angle=0;pitch=.88;cx=3050;cy=-1610;focus=selected=-1;$('point').value=''
 $('popup').hidden=true;panel.classList.remove('open')
 document.querySelectorAll('#fleet button').forEach((b,k)=>b.setAttribute('aria-pressed','false'));schedule()
}
function inspect(i){
 if(i<0)return reset()
 stop();reset()
 selected=i;const d=dots[i],n=c.nodes[i];zoom=7;$('point').value=i
 setCamera(cn.hidden?side:cn)
 const offset=W>670?148:0
 cx=d.xy[0]-offset*cos/scale;cy=d.xy[1]+offset*sin/scale
 $('popup').hidden=false;$('title').textContent=n.names.join(' / ')
 $('detail').textContent=zones[n.zone]+' · '+tags[d.k]+' / B'+(r.z[d.k]+1)+' · 第 '+d.trip+' 架次 · 到达 '+clock(d.t)
 const match=a=>a.roads.some(name=>n.names.includes(name))
 const gallery=images.filter(x=>x.zone===n.zone).sort((a,b)=>+match(b)-+match(a))
 function show(j){
  const a=gallery[j],link=document.createElement('a'),im=new Image(),label=document.createElement('b')
  link.href=a.url;link.target='_blank';link.rel='noopener noreferrer';im.alt=a.title;im.referrerPolicy='no-referrer'
  im.onerror=()=>im.replaceWith('图片暂不可用，点击打开原报道 ↗ ')
  im.src=a.img
  label.textContent=(match(a)?'同街报道':'区域参考')+' · '+a.kind+' · '+(j+1)+' / '+gallery.length
  link.append(im,a.title+' · '+a.source+' ↗',document.createElement('br'),'发布于 '+a.published+'，无该点实拍定位')
  const root=$('photos');root.replaceChildren(label,link,document.createElement('br'))
  for(const dir of [-1,1])if(gallery.length>1){
   const b=document.createElement('button');b.textContent=dir<0?'上一张':'下一张'
   b.onclick=()=>show((j+dir+gallery.length)%gallery.length);root.append(b)
  }
  const b=document.createElement('button');b.textContent='跳至到达';b.onclick=()=>{stop();elapsed=d.t;render()};root.append(b)
 }
 show(0);$('popup').scrollTop=0;schedule()
}
function buildFlight(c,r,j,w,bases){
 const {u,v}=w,dots=[],homes=r.z.map(i=>bases[i])
 const legs=r.plans[j].map((seq,k)=>{
  let t=0,trip=0,prev=homes[k],line=[{xy:prev,t}]
  const D=(k<2?225:324)-u*u-v*v
  function fly(x,home){
   const a=x[0]-prev[0],b=x[1]-prev[1],p=u*a+v*b
   t+=(Math.sqrt(p*p+D*(a*a+b*b))-p)/D;prev=x;line.push({xy:x,t,trip,home})
  }
  for(const val of seq){
   if(val<0){if(trip)fly(homes[k],true);trip++}
   const i=Math.abs(val)-1,xy=point(c.nodes[i]);fly(xy,false);dots[i]={xy,k,i,t,trip}
  }
  fly(homes[k],true);return line
 })
 const ends=legs.map(a=>a.at(-1).t),total=Math.max(...ends)
 const loss=(.015*ends.reduce((a,b)=>a+b,0)+.07*(total+dots.reduce((a,d)=>a+Math.max(0,d.t-120),0)/c.n))/60
 if(Math.abs(loss-r.loss[j])>1e-7||dots.length!==c.n)throw Error('回放损失与归档不一致')
 return {legs,homes,dots,total}
}
function load(){
 stop();elapsed=0
 c=data.cases.find(x=>x.n===+$('n').value&&x.design===$('design').value&&x.seed===+$('seed').value)
 r=c.policies[+$('risk').value]
 const j=+$('wind').value,w=data.winds[j]
 ;({legs,homes,dots,total}=buildFlight(c,r,j,w,data.bases))
 $('time').max=total;$('duration').textContent='/ '+clock(total);$('play').disabled=false
 $('stats').innerHTML=[['训练下界',r.lb.toFixed(3)],['可行上界',r.ub.toFixed(3)],['间隙',(100*r.gap).toFixed(2)+'%']].map(([s,v])=>'<div>'+s+'<b>'+v+'</b></div>').join('')
 $('hint').textContent='风速 '+Math.hypot(w.u,w.v).toFixed(1)+' m/s　·　点击圆点查看历史影像'
 $('fleet').replaceChildren(...tags.map((tag,k)=>{
  const b=document.createElement('button');b.style.setProperty('--c',colors[k])
  b.innerHTML='<b>'+tag+'</b><div>B'+(r.z[k]+1)+' · '+dots.filter(x=>x.k===k).length+' 点</div><span id="status'+k+'"></span>'
  b.onclick=()=>{const old=focus;reset();focus=old===k?-1:k;b.setAttribute('aria-pressed',String(focus===k))};return b
 }))
 $('point').replaceChildren(new Option('选择巡检点 · 全澳 '+c.n+' 点',''),...c.nodes.map((n,i)=>new Option(zones[n.zone]+' · '+n.names.join(' / '),i)))
 reset()
}
let drag,land
function controls(cn){
cn.onpointerdown=e=>{setCamera(cn);cn.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,cx,cy,angle,pitch,e.shiftKey||e.button===2]}
cn.oncontextmenu=e=>e.preventDefault()
cn.onpointermove=e=>{
 if(!drag||!scale)return
 setCamera(cn)
 const dx=e.clientX-drag[0],dy=e.clientY-drag[1]
 if(drag[6]){angle=drag[4]+dx*.008;pitch=Math.max(0,Math.min(1.28,drag[5]+dy*.006))}
 else{cx=drag[2]-(cos*dx-sin*dy/cp)/scale;cy=drag[3]+(sin*dx+cos*dy/cp)/scale}
 schedule()
}
cn.onpointercancel=()=>drag=null
cn.onpointerup=e=>{
 if(!drag)return
 const dist=Math.hypot(e.clientX-drag[0],e.clientY-drag[1]);drag=null
 if(dist>5||!dots)return
 setCamera(cn)
 let best=15,index=-1
 for(const d of dots){
  if(focus>=0&&d.k!==focus)continue
  const [x,y]=proj(d.xy),v=Math.hypot(x-e.offsetX,y-e.offsetY)
  if(v<best){best=v;index=d.i}
 }
 if(index>=0)inspect(index)
}

cn.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.0015))}
}
function magnify(m){zoom=Math.min(55,Math.max(.65,zoom*m));schedule()}
controls(cn);controls(side)
function display(m){
 mode=m
 for(const id of ['two','three','split'])$(id).setAttribute('aria-pressed',String(m===id))
 $('plane').hidden=side.hidden=m==='three';$('base').hidden=cn.hidden=m==='two'
 $('division').hidden=m!=='split';$('flat').hidden=m==='two'
 cn.parentElement.classList.toggle('dual',m==='split')
 schedule()
}
for(const id of ['two','three','split'])$(id).onclick=()=>display(id)
for(const id of ['build','labels','tracks'])$(id).onchange=schedule
$('options').onclick=()=>panel.classList.toggle('open')
$('north').onclick=()=>{angle=0;schedule()}
$('close').onclick=()=>{$('popup').hidden=true;selected=-1;$('point').value='';schedule()}
document.onkeydown=e=>{if(e.key==='Escape'){$('close').click();panel.classList.remove('open')}}
Promise.all(['cases','ground','buildings','photos'].map(k=>fetch('map/'+k+'.json').then(v=>v.json()))).then(a=>{
 ;[data,ground,blocks,images]=a
 land=[]
 const parts=ground.coast.slice()
 while(parts.length){
  let ring=parts.pop().slice()
  while(String(ring[0])!==String(ring.at(-1))){
   const ix=parts.findIndex(a=>[a[0],a.at(-1)].some(q=>String(q)===String(ring.at(-1))))
   if(ix<0)break
   const next=parts.splice(ix,1)[0];ring.push(...(String(next[0])===String(ring.at(-1))?next:next.slice().reverse()).slice(1))
  }
  if(String(ring[0])===String(ring.at(-1)))land.push(ring)
  else if(ring.length>500){
   if(ring[0][1]>ring.at(-1)[1])ring.reverse()
   land.push([...ring,[-1500,4835],[-1500,-7028]])
  }
 }
 const params=new URLSearchParams(location.search)
 display(['two','split'].includes(params.get('view'))?params.get('view'):'three')
 for(const k of ['n','seed'])$(k).replaceChildren(...Array.from(new Set(data.cases.map(v=>v[k])),i=>new Option(i,i)))
 $('wind').replaceChildren(...data.winds.map((w,i)=>new Option('风 '+(i+1)+' · '+(w.p*100).toFixed(1)+'%',i)))
 $('n').value=100
 for(const k of ['design','n','seed','wind','risk']){
  if([...$(k).options].some(o=>o.value===params.get(k)))$(k).value=params.get(k)
  $(k).onchange=load
 }
 $('point').onchange=e=>inspect(e.target.value===''?-1:+e.target.value)
 $('reset').onclick=reset;$('flat').onclick=()=>{pitch=pitch?0:.88;$('flat').textContent=pitch?'俯视':'倾斜';schedule()}
 $('left').onclick=()=>{angle-=.35;schedule()};$('right').onclick=()=>{angle+=.35;schedule()}
 $('plus').onclick=()=>magnify(1.6);$('minus').onclick=()=>magnify(.625)
 $('hint').textContent='拖动平移 · 右键拖动旋转倾斜 · 滚轮缩放 · 点选街区'
 load();new ResizeObserver(schedule).observe(cn.parentElement)
}).catch(e=>{$('hint').textContent='场景加载失败 · '+e.message})
