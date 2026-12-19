'use strict'
const $=id=>document.getElementById(id),cn=document.querySelector('canvas'),ctx=cn.getContext('2d')
const colors=['#0677cc','#da5909','#008368','#8747bd'],tags=['A1','A2','B1','B2'],zones=['半岛','氹仔','路氹城','路环']
let data,ground,blocks,images,c,r,legs,dots,homes,selected=-1,focus=-1,angle=0,pitch=.88,cx=3050,cy=-1870,zoom=1,W,H,scale,cos,sin,cp,sp,raf
const point=n=>[(n.lon-113.53)*103083,(n.lat-22.18)*111320]
const proj=([x,y],z=0)=>[W/2+scale*((x-cx)*cos-(y-cy)*sin),H/2-scale*(cp*((x-cx)*sin+(y-cy)*cos)+sp*z)]
function path(pts,fill,stroke,width=1){
 ctx.beginPath()
 for(const [x,y] of pts)ctx.lineTo(x,y)
 if(fill){ctx.fillStyle=fill;ctx.fill()}
 if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke()}
}
function schedule(){if(!raf)raf=requestAnimationFrame(draw)}
function draw(){
 raf=0;if(!c)return
 W=cn.clientWidth;H=cn.clientHeight
 const ratio=Math.min(devicePixelRatio,2)
 cn.width=W*ratio;cn.height=H*ratio;ctx.scale(ratio,ratio)
 cos=Math.cos(angle);sin=Math.sin(angle);cp=Math.cos(pitch);sp=Math.sin(pitch)
 scale=Math.min(W/(8150*Math.abs(cos)+12800*Math.abs(sin)),(H-92)/(cp*(12800*Math.abs(cos)+8150*Math.abs(sin))+330))*zoom
 ctx.lineJoin=ctx.lineCap='round'
 for(const [k,fill,line,width] of [['green','#b3d9c5'],['water','#aed9e7'],['coast',null,'#89b9c8',2],['minor',null,'#fff',Math.min(6,scale*5)],['major',null,'#fffdf4',Math.min(15,scale*12)]]){
  for(const ring of ground[k])path(ring.map(v=>proj(v)),fill,line,width)
 }
 const seen=[]
 for(const b of blocks){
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
 for(const [k,route] of legs.entries()){
  const pts=route.map(v=>proj(v))
  ctx.globalAlpha=focus<0||focus===k?1:.12
  path(pts,null,'#ffffffcc',5);path(pts,null,colors[k],2.3)
 }
 ctx.globalAlpha=1;ctx.textAlign='center';ctx.font='bold 12px system-ui'
 for(const d of dots){
  if(focus>=0&&d.k!==focus)continue
  const [x,y]=proj(d.xy)
  ctx.beginPath();ctx.arc(x,y,d.i===selected?8:4.5,0,2*Math.PI)
  ctx.fillStyle=d.i===selected?'#ffca46':colors[d.k];ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=1.6;ctx.stroke()
 }
 homes.forEach((v,k)=>{
  const [x,y]=proj(v)
  ctx.fillStyle=colors[k];ctx.fillRect(x-14,y-10,28,20);ctx.fillStyle='#fff';ctx.fillText('B'+(r.z[k]+1),x,y+4)
 })
 ctx.save();ctx.translate(W-26,64);ctx.rotate(-angle);ctx.fillStyle='#11303f';ctx.fillText('N',0,-15);path([[0,-11],[-6,9],[0,6],[6,9]],'#11303f');ctx.restore()
}
function reset(){$('flat').textContent='俯视';zoom=1;angle=0;pitch=.88;cx=3050;cy=-1870;focus=selected=-1;$('point').value='';$('detail').textContent='点选地图圆点或从上方选择路口，进入街区视角。';$('photos').replaceChildren();schedule()}
function inspect(i){
 if(i<0)return reset()
 selected=i;const d=dots[i],n=c.nodes[i];[cx,cy]=d.xy;zoom=8;focus=-1;$('point').value=i
 $('detail').textContent=zones[n.zone]+' · '+tags[d.k]+' 从 B'+(r.z[d.k]+1)+' 出发，第 '+d.trip+' 架次，预计第 '+d.t.toFixed(2)+' 分钟到达。'
 const more=document.createElement('button')
 more.textContent='查看本区历史影像 ↗'
 $('photos').replaceChildren(more)
 more.onclick=()=>{
  more.remove()
  const match=a=>a.roads.some(name=>n.names.includes(name))
  for(const a of images.filter(x=>x.zone===n.zone).sort((a,b)=>+match(b)-+match(a))){
   const link=document.createElement('a'),im=new Image()
   link.href=a.url;link.target='_blank';link.rel='noopener noreferrer';im.alt=a.title;im.referrerPolicy='no-referrer';im.src=a.img
   im.onerror=()=>im.remove()
   link.append(im,document.createElement('br'),(match(a)?'同街':'区域')+' · '+a.title+' · '+a.kind,document.createElement('br'),a.published+' '+a.source+' ↗')
   $('photos').append(link)
  }
 }
 schedule()
}
function load(){
 c=data.cases.find(x=>x.n===+$('n').value&&x.design===$('design').value&&x.seed===+$('seed').value)
 r=c.policies[+$('risk').value];homes=r.z.map(j=>data.bases[j]);dots=[]
 const j=+$('wind').value,{u,v}=data.winds[j]
 legs=r.plans[j].map((seq,k)=>{
  let t=0,trip=0,prev=homes[k],line=[prev]
  const D=(k<2?225:324)-u*u-v*v
  function fly(x){
   const a=x[0]-prev[0],b=x[1]-prev[1],p=u*a+v*b
   t+=(Math.sqrt(p*p+D*(a*a+b*b))-p)/(60*D);prev=x;line.push(x)
  }
  for(const val of seq){
   if(val<0){if(trip)fly(homes[k]);trip++}
   const i=Math.abs(val)-1,xy=point(c.nodes[i]);fly(xy);dots[i]={xy,k,i,t,trip}
  }
  fly(homes[k]);return line
 })
 $('stats').textContent='训练界 '+r.lb.toFixed(3)+' – '+r.ub.toFixed(3)+'　间隙 '+(100*r.gap).toFixed(2)+'%　风速 '+Math.hypot(u,v).toFixed(1)+' m/s'
 $('fleet').replaceChildren(...tags.map((tag,k)=>{
  const b=document.createElement('button');b.style.setProperty('--c',colors[k]);b.textContent=tag+' · B'+(r.z[k]+1)+' · '+dots.filter(x=>x.k===k).length+' 点'
  b.onclick=()=>{const old=focus;reset();focus=old===k?-1:k};return b
 }))
 $('point').replaceChildren(new Option('全部四区 · '+c.n+' 个目标',''),...c.nodes.map((n,i)=>new Option(zones[n.zone]+' · '+n.names.join(' / '),i)))
 reset()
}
let drag
cn.onpointerdown=e=>{cn.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,cx,cy,angle,pitch,e.shiftKey||e.button===2]}
cn.oncontextmenu=e=>e.preventDefault()
cn.onpointermove=e=>{
 if(!drag||!scale)return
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
 let best=15,index=-1
 for(const d of dots){
  if(focus>=0&&d.k!==focus)continue
  const [x,y]=proj(d.xy),v=Math.hypot(x-e.offsetX,y-e.offsetY)
  if(v<best){best=v;index=d.i}
 }
 if(index>=0)inspect(index)
}
function magnify(m){zoom=Math.min(55,Math.max(.65,zoom*m));schedule()}
cn.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.0015))}
Promise.all(['cases','ground','buildings','photos'].map(k=>fetch('map/'+k+'.json').then(v=>v.json()))).then(a=>{
 ;[data,ground,blocks,images]=a
 const params=new URLSearchParams(location.search)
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
 load();new ResizeObserver(schedule).observe(cn)
}).catch(e=>{$('hint').textContent='场景加载失败 · '+e.message})
