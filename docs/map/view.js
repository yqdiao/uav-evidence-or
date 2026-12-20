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
// Local perspective camera. All vertical offsets are presentation-only.
let pilot=-1,range=1,heading=0,previousFrame=0,arrival=-1,visibleStops=[],world,facades
function follow(k){
 pilot=k;arrival=-1;previousFrame=0;selected=-1;focus=-1
 $('follow').value=k;$('point').value='';$('popup').hidden=true
 $('telemetry').hidden=k<0
 cn.parentElement.classList.toggle('chasing',k>=0)
 panel.classList.remove('open')
 document.querySelectorAll('#fleet button').forEach((b,i)=>b.setAttribute('aria-pressed',String(i===k)))
 if(k>=0&&mode==='two')display('split')
 schedule()
}
function updateArrival(){
 const hit=dots.filter(d=>d.k===pilot&&d.t<=elapsed).sort((a,b)=>b.t-a.t)[0]
 const index=hit?.i??-1
 if(index===arrival)return
 arrival=index;selected=index
 if(index<0||!$('autoPhoto').checked){$('popup').hidden=true;$('point').value='';return}
 $('point').value=index;showReport(index,true)
}
// Draw the same height classes in the oblique overview and follow camera.
// Only the roof colour encodes height. Side tones are fixed in world space.
const cityPaint={
 land:'#F1EFE8',water:'#AFD8EB',park:'#BBDAC2',coast:'#84B6CC',
 roofs:['#E9D8AF','#9FC9BB','#70A9C7','#817FB6','#E1E6E7']
}
const wallTones=cityPaint.roofs.map(hex=>{
 const rgb=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16))
 return Array.from({length:17},(_,i)=>{
  const light=.50+i*.025
  return 'rgb('+rgb.map((v,k)=>Math.round(v*light+[32,58,88][k]*(1-light))).join(',')+')'
 })
})
function makeGround(){
 // Precompute a metric texture. Draw one depth strip at a time in the moving view.
 world=document.createElement('canvas');world.width=2900;world.height=3500
 ctx=world.getContext('2d');ctx.fillStyle=cityPaint.water;ctx.fillRect(0,0,2900,3500)
 const uv=([x,y])=>[(x+2700)/4,(5200-y)/4]
 for(const ring of land)path(ring.map(uv),cityPaint.land)
 for(const [key,fill,stroke,width] of [['green',cityPaint.park],['water',cityPaint.water],['coast',null,cityPaint.coast,1.4],['minor',null,'#D0CEC4',3],['minor',null,'#FFFFFF',2],['major',null,'#BFBDB0',5.5],['major',null,'#FFF8DD',4.2],['major',null,'#D3B77D',.4]]){
  for(const ring of ground[key])path(ring.map(uv),fill,stroke,width)
 }
 facades=blocks.map(([x,y,h,ring])=>{
  let area=0
  ring.forEach(([u,v],i)=>{const [a,b]=ring[(i+1)%ring.length];area+=u*b-a*v})
  if(area<0)ring=ring.slice().reverse()
  const height=Math.abs(h)||8
  const light=ring.map(([u,v],j)=>{
   const next=ring[(j+1)%ring.length],dx=next[0]-u,dy=next[1]-v
   return Math.round(8-8*(.83*dy+.55*dx)/Math.max(1,Math.hypot(dx,dy)))
  })
  return {x,y,h:height,ring,light,tone:height<15?0:height<30?1:height<60?2:3}
 })
}
function chase(){
 const route=legs[pilot],target=position(route,elapsed),[x,y]=target.pos
 const [vx,vy]=route[Math.min(target.ix,route.length-1)].xy
 const [ax,ay]=route[Math.max(0,Math.min(route.length-2,target.ix-1))].xy
 const yaw=Math.atan2(vx-ax,vy-ay),now=performance.now()
 const delta=Math.atan2(Math.sin(yaw-heading),Math.cos(yaw-heading))
 heading+=delta*(previousFrame?1-Math.exp(-(now-previousFrame)/260):1)
 previousFrame=now
 const turn=Math.abs(delta)>.01
 if(turn&&!playing)schedule()
 const C=Math.cos(heading),S=Math.sin(heading),f=Math.max(210,Math.min(W*1.14,H*.99))
 const eye=210*range,back=250*range,down=.40,cs=Math.cos(down),sn=Math.sin(down)
 const center=H*(mode==='split'&&innerWidth<=900?.35:.46)
 const view=([u,v],z=0)=>{
  const dx=u-x,dy=v-y,t=back+S*dx+C*dy,z0=eye-z
  const d=t*cs+z0*sn
  return [W/2+f*(dx*C-dy*S)/Math.max(1,d),center+f*(z0*cs-t*sn)/Math.max(1,d),d]
 }
 const sky=ctx.createLinearGradient(0,0,0,H)
 sky.addColorStop(0,'#8BBFE2');sky.addColorStop(.20,'#E1F0F7');sky.addColorStop(.48,cityPaint.water);sky.addColorStop(1,cityPaint.water)
 ctx.fillStyle=sky;ctx.fillRect(0,0,W,H)
 const horizon=center-f*sn/cs
 // Texture-to-screen affine transformation per horizontal strip.
 for(let row=Math.max(0,Math.floor(horizon+10));row<H;row+=3){
  const q=(row+1.5-center)/f,depth=eye/(sn+q*cs),t=depth*(cs-q*sn)-back
  if(t>4400)continue
  const a=4*f/depth,b=a*eye/depth,u=(x+S*t+2700)/4,v=(5200-y-C*t)/4
  ctx.save();ctx.beginPath();ctx.rect(0,row,W,3);ctx.clip()
  ctx.transform(a*C,a*0-b*S,a*S,b*C,W/2-a*(C*u+S*v),row+1.5+b*(S*u-C*v))
  ctx.drawImage(world,0,0);ctx.restore()
 }
 const near=[]
 if($('build').checked)for(const b of facades){
  const dx=b.x-x,dy=b.y-y,t=back+dx*S+dy*C
  if(t<22||t>1900*range||Math.abs(dx*C-dy*S)>W*.55*(t+eye*.45)/f+90)continue
  const v=view([b.x,b.y],b.h)
  if(v[1]>H+95)continue
  near.push([t,b])
 }
 near.sort((a,b)=>b[0]-a[0])
 for(const [t,b] of near)if(t<920){
  path(b.ring.map(([u,v])=>view([u+b.h*.46,v-b.h*.31])),'#30465C35')
 }
 const colored=$('heightColors')?.checked!==false
 for(const [t,b] of near){
  const top=b.ring.map(v=>view(v,b.h)),foot=b.ring.map(v=>view(v)),tone=colored?b.tone:4
  if(top.some(v=>v[2]<10))continue
  for(let j=0;j<top.length;j++){
   const l=(j+1)%top.length,A=top[j],B=top[l],D=foot[j],E=foot[l]
   if((B[0]-A[0])*(D[1]-A[1])-(B[1]-A[1])*(D[0]-A[0])<=0)continue
   const dx=b.ring[l][0]-b.ring[j][0],dy=b.ring[l][1]-b.ring[j][1]
   path([A,B,E,D],wallTones[tone][b.light[j]])
   const n=Math.floor(b.h/3.4),len=Math.hypot(dx,dy)
   if(n>1&&Math.abs(B[0]-A[0])>5&&t<720&&len>3){
    const floors=Math.min(n,Math.ceil(Math.abs(D[1]-A[1])/3))
    ctx.beginPath()
    for(let m=0;m<floors;m++){
     const u=(m+.46)/floors
     ctx.moveTo(A[0]+u*(D[0]-A[0]),A[1]+u*(D[1]-A[1]))
     ctx.lineTo(B[0]+u*(E[0]-B[0]),B[1]+u*(E[1]-B[1]))
    }
    ctx.lineWidth=Math.min(4,Math.abs(D[1]-A[1])/floors*.48);ctx.strokeStyle='#1F395E77';ctx.stroke()
    if(t<420&&len>6){
     ctx.beginPath()
     for(let m=1;m<len/4;m++){
      const u=4*m/len
      ctx.moveTo(A[0]+u*(B[0]-A[0]),A[1]+u*(B[1]-A[1]))
      ctx.lineTo(D[0]+u*(E[0]-D[0]),D[1]+u*(E[1]-D[1]))
     }
     ctx.strokeStyle='#F0F7F99A';ctx.lineWidth=1;ctx.stroke()
    }
   }
  }
  if(b.h<eye)path(top,cityPaint.roofs[tone],t<650?'#FFFFFFAB':null,.75)
 }
 const haze=ctx.createLinearGradient(0,0,0,H)
 haze.addColorStop(0,'#EDF6F9CD');haze.addColorStop(.38,'#E3EFF512');haze.addColorStop(1,'#FFFFFF00')
 ctx.fillStyle=haze;ctx.fillRect(0,0,W,H)
 const color=colors[pilot],height=115*range
 const origin=view([x,y],height),groundPos=view([x,y])
 if($('tracks').checked){
  let prev=origin;ctx.setLineDash([9,7])
  for(const item of route.slice(target.ix)){
   const next=view(item.xy,height)
   if(next[2]<25)break
   path([prev,next],null,'#ffffffee',5);path([prev,next],null,color,2.8);prev=next
  }
  ctx.setLineDash([])
 }
 visibleStops=[]
 ctx.textAlign='center';ctx.font='bold 12px sans-serif'
 for(const d of dots)if(d.k===pilot&&d.t>=elapsed-1){
  const v=view(d.xy,height)
  if(v[2]<60||v[2]>1350||v[1]<0||v[1]>H)continue
  visibleStops.push([d.i,v])
  path([v,view(d.xy)],null,'#ffffff90',1)
  ctx.beginPath();ctx.arc(v[0],v[1],5,0,2*Math.PI);ctx.fillStyle=color;ctx.fill();ctx.lineWidth=2;ctx.strokeStyle='white';ctx.stroke()
 }
 path([origin,groundPos],null,'#132f4366',1)
 airframe(origin[0],origin[1],color,yaw-heading,target.done)
 const next=dots.filter(d=>d.k===pilot&&d.t>elapsed).sort((a,b)=>a.t-b.t)[0]
 const state=target.done?'已返航':route[target.ix].home?'返航 B'+(r.z[pilot]+1):next?'下一站 '+c.nodes[next.i].names[0]+' · '+clock(next.t):'返航中'
 $('telemetry').textContent=tags[pilot]+'　'+state
}
function airframe(x,y,color,angle,done){
 ctx.save();ctx.translate(x,y);ctx.scale(Math.min(1.15,W/510,H/440),Math.min(1.15,W/510,H/440))
 const cs=Math.cos(angle),sn=Math.sin(angle)
 function pt(a,b,z){return [a*cs-b*sn,(a*sn+b*cs)*.43-z]}
 const line=(a,b,w,c)=>path([pt(...a),pt(...b)],null,c,w)
 function oval(a,b,z,w,h,c){
  ctx.beginPath();ctx.ellipse(...pt(a,b,z),w,h,0,0,Math.PI*2);ctx.fillStyle=c;ctx.fill()
 }
 const shell=ctx.createLinearGradient(0,-13,0,11)
 shell.addColorStop(0,'white');shell.addColorStop(.45,'#eeeeea');shell.addColorStop(.6,'#a2b5be');shell.addColorStop(1,'#344755')
 for(const i of [-1,1]){
  line([i*9,-8,-5],[i*14,-8,-18],3,'#253746')
  line([i*14,-16,-18],[i*14,16,-18],3,'#182c38')
  for(const j of [-1,1]){
   const a=i*37,b=j*29
   line([0,0,1],[a,b,3],7,'#1b3447')
   line([0,0,3],[a,b,5],3,'#b0c4ce')
   oval(a,b,4,7,5,'#0f2029');oval(a,b,7,7,3,shell)
   oval(a,b,1,3,2,j>0?'#ff6652':'#52ffcf')
   const t=elapsed*9*i*j
   oval(a,b,11,22,9,done?'#ffffff22':'#dee7efa1')
   line([a-21*Math.cos(t),b-21*Math.sin(t),11],[a+21*Math.cos(t),b+21*Math.sin(t),11],2,'#1d303eaa')
   oval(a,b,12,3,2,'#172934')
  }
 }
 oval(0,-15,-10,7,6,'#172c39');oval(0,-16,-10,4,3,'#4b8190')
 oval(0,0,0,15,11,'#1a3443')
 oval(0,0,4,16,10,shell)
 line([0,-16,6],[0,17,6],7,color)
 oval(0,9,10,4,2,'#182e40')
 ctx.restore()
}
let stage=1,pool=[],required=[],generation=0
const includesSites=v=>required.every(i=>v.z.includes(i))
function baseLayer(){
 ctx.textAlign='center';ctx.font='bold 11px sans-serif'
 for(const d of dots){
  const [x,y]=proj(d.xy)
  ctx.beginPath();ctx.arc(x,y,3,0,Math.PI*2);ctx.fillStyle='#667f89';ctx.fill();ctx.strokeStyle='white';ctx.lineWidth=1;ctx.stroke()
 }
 data.bases.forEach((v,i)=>{
  const [x,y]=proj(v),k=r.z.indexOf(i)
  ctx.fillStyle=required.includes(i)?'#f9ad24':'white'
  ctx.shadowColor='#17485A65';ctx.shadowBlur=7;ctx.shadowOffsetY=2
  ctx.beginPath();ctx.roundRect(x-17,y-13,34,26,6);ctx.fill()
  ctx.shadowBlur=ctx.shadowOffsetY=0;ctx.fillStyle=k>=0?colors[k]:'#25455b'
  ctx.beginPath();ctx.roundRect(x-14,y-10,28,20,4);ctx.fill();ctx.fillStyle='white';ctx.fillText('B'+(i+1),x,y+4)
 })
}
function toggleBase(i){
 if(running)return
 if(required.includes(i))required=required.filter(x=>x!==i)
 else if(required.length<4)required.push(i)
 else{$('note').textContent='四架飞机最多驻四处。请先取消一个锁定基地。';return}
 shortlist()
}
function shortlist(){
 if(!c||running)return
 const choices=pool.filter(includesSites);$('actions').hidden=!choices.length
 $('deployment').replaceChildren(...choices.map((v,i)=>new Option((i+1)+'　'+v.z.map(x=>'B'+(x+1)).join(' / ')+'　'+v.ub.toFixed(3),pool.indexOf(v))))
 $('pinCount').textContent=required.length+' / 4 已锁定'
 $('note').textContent=(required.length?'已锁定 '+required.map(i=>'B'+(i+1)).join('、')+'。':'留空自动选址。')+(choices.length?'彩色为归档预览。':'无匹配归档，可在线求解。')
 $('confirm').disabled=!choices.length
 $('archive').hidden=!choices.length
 $('solve').disabled=false
 $('runSummary').hidden=true
 $('monitor').hidden=true
 choose(choices[0]||{z:[]})
}
function choose(v){
 r=v
 const L=v.lb??c.policies?.[+$('risk').value]?.lb??0
 $('stats').innerHTML=!v.z.length?'等待在线求解':[[v.lb!=null&&required.length?'条件下界':'全局下界',L.toFixed(3)],['方案上界',v.ub.toFixed(3)],['间隙',(Math.max(0,1-L/v.ub)*100).toFixed(2)+'%']].map(([s,x])=>'<div>'+s+'<b>'+x+'</b></div>').join('')
 $('sites').replaceChildren(...data.bases.map((_,i)=>{
  const k=v.z.indexOf(i),b=document.createElement('button');b.textContent='B'+(i+1)+(k>=0?' · '+tags[k]:'')
  b.title=(required.includes(i)?'解除锁定 ':'锁定 ')+'B'+(i+1);b.onclick=()=>toggleBase(i);b.style.background=k>=0?colors[k]:'white';b.style.color=k>=0?'white':'#193646'
  b.setAttribute('aria-pressed',String(required.includes(i)));return b
 }))
 schedule()
}
function prepare(){
 parked?.terminate();parked=null;$('extend').hidden=true
 stage=1;stop();follow(-1);reset();display(mode==='two'?'two':'three');required=[];elapsed=0
 $('wind').disabled=true;document.body.classList.add('planning')
 $('stageTitle').textContent='基地部署'
 $('hint').textContent='12 处候选基地　/　4 架无人机　/　30 个风情景'
 $('review').hidden=true
 $('confirm').disabled=!pool.length;panel.scrollTop=0
 if(c)shortlist()
}
$('deployment').onchange=e=>choose(pool[+e.target.value])
$('unlock').onclick=()=>{required=[];shortlist()}
$('back').onclick=prepare
$('confirm').onclick=()=>enterFlight(false)
function enterFlight(auto){
 stage=2;document.body.classList.remove('planning');$('wind').disabled=false;reset()
 $('stageTitle').textContent='风情景巡检'
 display('split');loadRoute();follow(0);panel.scrollTop=0
 if(auto)$('play').click()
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
 for(const el of [cn,side])if(!el.hidden&&!(pilot>=0&&el===cn)){
  setCamera(el);clear(el===cn?$('base'):$('plane'));terrain(el)
 }
 render()
}
function terrain(el){
 const ocean=ctx.createLinearGradient(0,0,0,H)
 ocean.addColorStop(0,'#9ECDE6');ocean.addColorStop(.56,cityPaint.water);ocean.addColorStop(1,'#C5E7F2')
 ctx.fillStyle=ocean;ctx.fillRect(0,0,W,H)
 for(const ring of land)path(ring.map(v=>proj(v)),cityPaint.land)
 for(const [k,fill,line,width] of [['green',cityPaint.park],['water',cityPaint.water],['coast',null,cityPaint.coast,1.4],['minor',null,'#FFFFFF',Math.min(6,scale*5)],['major',null,'#D0C9B7',Math.min(16,scale*15)],['major',null,'#FFF9E8',Math.min(14,scale*12)]]){
  for(const ring of ground[k])path(ring.map(v=>proj(v)),fill,line,width)
 }
 const seen=[],colored=$('heightColors')?.checked!==false
 if(el===cn&&$('build').checked)for(const b of facades){
  const [x,y]=proj([b.x,b.y])
  if(x>-180&&x<W+180&&y>-120&&y<H+420*scale)seen.push([y,b])
 }
 seen.sort((a,b)=>a[0]-b[0])
 for(const [,b] of seen)if(sp>0&&b.h*scale>3){
  path(b.ring.map(([u,v])=>proj([u+b.h*.46,v-b.h*.31])),'#273E5B2C')
 }
 for(const [,b] of seen){
  const roof=b.ring.map(v=>proj(v,b.h)),h=b.h*sp*scale,tone=colored?b.tone:4
  if(h>.5)for(let i=0;i<roof.length;i++){
   const a=roof[i],v=roof[(i+1)%roof.length]
   if(a[0]>=v[0])continue
   path([a,v,[v[0],v[1]+h],[a[0],a[1]+h]],wallTones[tone][b.light[i]])
  }
  path(roof,cityPaint.roofs[tone],scale>.45?'#FFFFFFAA':'#334D6D46',scale>.45?.65:.3)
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
 if(stage===1){
  $('north').querySelector('svg').style.transform='rotate('+(-angle)+'rad)'
  if(dots&&r)for(const el of [side,cn])if(!el.hidden){setCamera(el);clear(el);baseLayer()}
  return
 }
 if(!legs)return
 if(pilot>=0)updateArrival()
 for(const el of [side,cn])if(!el.hidden){setCamera(el);clear(el);if(el===cn&&pilot>=0)chase();else paint()}
 $('north').querySelector('svg').style.transform='rotate('+(-angle)+'rad)'
 $('clock').textContent=clock(elapsed);$('time').value=elapsed
 $('count').textContent=dots.filter(d=>d.t<=elapsed).length+' / '+c.n+' 已到达'
 legs.forEach((route,k)=>{
  const p=position(route,elapsed)
  $('status'+k).textContent=p.done?'已返航':elapsed===0?'待起飞':route[p.ix].home?'返航中':'第 '+route[p.ix].trip+' 架次'
 })
 const dist=[5000,2000,1000,500,200,100,50,20,10,5,1].find(x=>x*scale<=96)||1
 $('scale').hidden=mode==='split'||pilot>=0;$('scale').textContent=dist+' m';$('scale').style.width=scale*dist+'px'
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
 if(pilot>=0)follow(-1)
 highlightZone(-1);$('flat').textContent='俯视';zoom=1;angle=0;pitch=.88;cx=3050;cy=-1610;focus=selected=-1;$('point').value=''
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
 showReport(i,false);schedule()
}
function showReport(i,auto){
 const d=dots[i],n=c.nodes[i];$('popup').classList.toggle('auto',auto)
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
 show(0);$('popup').scrollTop=0
}
function buildFlight(c,r,j,w,bases){
 const {u,v}=w,dots=[],homes=r.z.map(i=>bases[i])
 if(homes.length!==4||new Set(r.z).size!==4||!homes.every(Boolean)||r.plans[j]?.length!==4)throw Error('驻机与航线数量不符')
 const legs=r.plans[j].map((seq,k)=>{
  const battery=60*(k<2?14.4:9.6)
  let launch=0
  if(seq.length&&seq[0]>=0)throw Error('缺少首架次标记')
  let t=0,trip=0,prev=homes[k],line=[{xy:prev,t}]
  const D=(k<2?225:324)-u*u-v*v
  function fly(x,home){
   const a=x[0]-prev[0],b=x[1]-prev[1],p=u*a+v*b
   t+=(Math.sqrt(p*p+D*(a*a+b*b))-p)/D;prev=x;line.push({xy:x,t,trip,home})
   if(home){
    if(t-launch>battery+1e-6)throw Error('航线超过单架次续航')
    launch=t
   }
  }
  for(const val of seq){
   if(val<0){if(trip)fly(homes[k],true);trip++}
   const i=Math.abs(val)-1
   if(!Number.isInteger(val)||i<0||i>=c.n||dots[i])throw Error('巡检点编号无效或重复')
   const xy=point(c.nodes[i]);fly(xy,false);dots[i]={xy,k,i,t,trip}
  }
  fly(homes[k],true);return line
 })
 if(dots.filter(Boolean).length!==c.n)throw Error('巡检点覆盖不完整')
 const ends=legs.map(a=>a.at(-1).t),total=Math.max(...ends)
 const loss=(.015*ends.reduce((a,b)=>a+b,0)+.07*(total+dots.reduce((a,d)=>a+Math.max(0,d.t-120),0)/c.n))/60
 if(!Number.isFinite(loss)||!Number.isFinite(r.loss[j])||Math.abs(loss-r.loss[j])>1e-7)throw Error('回放损失与归档不一致')
 return {legs,homes,dots,total}
}
// A result-page link refers to an archived, common-start run. Never substitute an online result.
async function archiveRun(params,ticket){
 if(c?.reserveStudy||$('strategy').value==='reserve'){
  $('note').textContent='15 秒追加复验只提供在线试算，不读取主实验归档。';return
 }
 const joint=c?.jointStudy
 const codes=joint?{joint:'联合共享 · 预算自适应',staticJ:'联合共享 · 固定深度与范围',deficit:'累计不足量'}:{focus:'原竞争调度',deficit:'完整不足量调度',weak:'原路径下界',fixed:'固定共享范围',noD:'关闭缺口评分',keepPrice:'保留定价'}
 const code=params.get('replay'),rep=+params.get('rep'),limit=+params.get('budget')
 if(!(joint||c?.deficit)||!Object.hasOwn(codes,code)||!(joint?[1,2,3]:[1,2]).includes(rep)||![15,60,120].includes(limit)||$('risk').value!=='1'){
  $('note').textContent='归档参数不符。可从实验报告重新选择一条轨迹。';return
 }
 const untouched=()=>ticket===generation&&!running&&stage===1&&!required.length&&$('budget').value===String(limit)
 $('note').textContent='正在读取本次实验的 30 个情景方案…'
 try{
  const response=await fetch(joint?'map/joint-routes.json?v=joint1':'map/deficit-routes.json')
  if(!response.ok)throw Error('未取得归档')
  const archive=await response.json()
  if(!untouched())return
  const a=archive.find(x=>x.sha===c.sha&&x.mode===code&&x.rep===rep&&x.limit===limit&&x.design===c.design&&x.seed===c.seed)
  if(!a||a.plans.length!==30||a.loss.length!==30||a.z.length!==4||new Set(a.z).size!==4||a.z.some(i=>!Number.isInteger(i)||!data.bases[i])||!Number.isFinite(a.lb)||!Number.isFinite(a.ub)||a.lb>a.ub+1e-7)throw Error('记录不完整')
  data.winds.forEach((w,j)=>buildFlight(c,a,j,w,data.bases))
  const {mean,cvar}=decomposeRisk(a.loss,data.winds.map(w=>w.p))
  if(Math.abs(mean+.5*cvar-a.ub)>1e-7)throw Error('归档目标值错误')
  choose(a)
  $('runSummary').hidden=false
  $('runSummary').textContent='实验回放 · '+codes[code]+' · '+limit+' 秒 · 第 '+rep+' 次'+(a.callback>limit?' · 迟交':'')+'。返回部署可重新求解。'
  $('note').textContent='共同初始解实验的归档航线，在线求解会从头开始。'
  enterFlight(false)
 }catch(e){if(untouched())$('note').textContent='未能核对这条归档记录。可返回实验报告，或在线重新求解。'}
}
const studyStrategies={
 reserve:{name:'预留调度',option:'联合共享 · 15 秒预留调度',description:'限 15 秒。减缓后续部署的启动节奏，为现有部署预留搜索机会。',worker:'reserve'},
 deficit:{name:'累计不足量',option:'累计不足量 · 自适应共享',description:'按竞争部署的下界缺口调整共享范围。',worker:'deficit_solver'},
 joint:{name:'联合自适应',option:'联合共享 · 预算自适应',description:'按预算调整定价深度和共享范围。',worker:'joint_solver'},
 staticJ:{name:'联合固定',option:'联合共享 · 固定深度与范围',description:'定价深度固定为 12，局部结构界最多选 16 个接收部署。',worker:'joint_solver'}
}
const studyMode=mode=>Object.hasOwn(studyStrategies,mode)
const jointMode=mode=>mode==='reserve'||studyStrategies[mode]?.worker==='joint_solver'
let budgetBeforeReserve=null
function syncStrategy(){
 const large=+$('n').value===100
 const selected=$('strategy').value
 const reserve=large&&selected==='reserve'
 const budget=$('budget')
 if(reserve){
  budgetBeforeReserve??=budget.value
  budget.value='15'
 }else if(budgetBeforeReserve!==null){
  budget.value=budgetBeforeReserve
  budgetBeforeReserve=null
 }
 for(const option of budget.options)option.disabled=reserve&&option.value!=='15'
 $('budgetLabel').textContent=reserve?'固定 15 秒':'上限 120 秒'
 for(const [k,config] of Object.entries(studyStrategies)){
  $(k+'Option').disabled=!large
  $(k+'Option').textContent=large?config.option:config.name+' · 仅限 100 目标'
 }
 $('strategyHint').hidden=!studyMode(selected)
 if(!studyMode(selected))return
 if(!large){
  $('strategy').value='full'
  $('strategyHint').textContent='所选实验策略仅适用于 100 目标，已切回双池动态分配。'
 }else{
  $('strategyHint').textContent='实验模式 · '+studyStrategies[selected].description+'可锁定基地，单次求解不续算。'
 }
}
function seedLabel(row){
 for(const [key,label] of [['reserveStudy','15 秒追加复验'],['jointStudy','联合共享验证集'],['deficit','不足量验证集'],['audit','双池验证集'],['elite','双池开发集'],['portfolio','多部署独立'],['joint','新独立'],['held','独立']]){
  if(row[key])return row.seed+' · '+label
 }
 return String(row.seed)
}
$('strategy').onchange=syncStrategy
async function load(){
 syncStrategy()
 const oldSeed=$('seed').value
 const choices=data.cases.filter(v=>v.n===+$('n').value&&v.design===$('design').value)
 $('seed').replaceChildren(...choices.map(v=>new Option(seedLabel(v),v.seed)))
 if(choices.some(row=>row.seed===+oldSeed))$('seed').value=oldSeed
 const ticket=++generation;pool=[];prepare();$('note').textContent='正在核对部署档案…';$('sites').replaceChildren();$('deployment').replaceChildren();$('stats').replaceChildren();dots=null
 stop();elapsed=0
 c=data.cases.find(x=>x.n===+$('n').value&&x.design===$('design').value&&x.seed===+$('seed').value)
 dots=c.nodes.map(n=>({xy:point(n)}));r={z:[]};shortlist();schedule()
 try{
  if(c.held){$('note').textContent=(c.reserveStudy?'追加复验布点，仅在线试算':c.elite?'开发集':'独立布点')+' · 可锁定基地或留空自动选址。';return}
  const obj=await fetch('map/deployments/'+c.design+'_'+c.seed+'_'+c.n+'.json').then(res=>res.json())
  if(ticket!==generation||running||stage!==1)return
  if(obj.sha!==c.sha)throw Error('部署版本不匹配')
  pool=obj.rows.map(v=>({...v,ub:v.mean+(+$('risk').value)*.5*v.cvar})).sort((a,b)=>a.ub-b.ub)
  if(Math.abs(pool[0].ub-c.policies[+$('risk').value].ub)>1e-7)throw Error('归档上界不匹配')
  shortlist()
 }catch(e){if(ticket===generation&&!running&&stage===1){pool=[];shortlist();$('note').textContent='归档不可用，仍可在线求解'}}
}
// Fractional mass at the 90th percentile mirrors the coordinator's risk().
function decomposeRisk(loss,weights){
 if(!loss?.length||loss.length!==weights.length||!loss.every(Number.isFinite))throw Error('风情景损失不完整')
 const mean=loss.reduce((v,x,i)=>v+weights[i]*x,0)
 const tail=[]
 let cvar=0,left=.1
 for(const o of loss.map((_,i)=>i).sort((i,j)=>loss[j]-loss[i])){
  const mass=Math.min(weights[o],left)
  if(mass>1e-12)tail.push({o,mass})
  cvar+=10*mass*loss[o]
  left-=mass
  if(left<=0)break
 }
 return {mean,cvar,tail}
}
function renderRisk(j){
 const {mean,cvar,tail}=decomposeRisk(r.loss,data.winds.map(w=>w.p))
 const active=tail.find(v=>v.o===j),w=data.winds[j]
 $('riskSplit').textContent='均值 '+mean.toFixed(4)+'　·　CVaR₉₀ '+cvar.toFixed(4)
 $('riskText').textContent='风 '+(j+1)+' 的损失为 '+r.loss[j].toFixed(4)+(active?'，占尾部 '+(1000*active.mass).toFixed(1)+'%。':'，未计入本次尾部。')+'原概率 '+(100*w.p).toFixed(2)+'%。'+(w.source?.timestamp?' '+w.source.timestamp.slice(0,16)+' UTC。':'')+'下列比例为最坏 10% 中的份额，点击查看航线。'
 $('tailWinds').replaceChildren(...tail.map(({o,mass})=>{
  const b=document.createElement('button')
  b.textContent='风 '+(o+1)+' · '+(1000*mass).toFixed(1)+'%'
  b.setAttribute('aria-pressed',String(o===j))
  b.onclick=()=>{$('wind').value=o;$('wind').onchange()}
  return b
 }))
}
function loadRoute(){
 stop();elapsed=0
 const j=+$('wind').value,w=data.winds[j]
 ;({legs,homes,dots,total}=buildFlight(c,r,j,w,data.bases))
 renderRisk(j)
 $('time').max=total;$('duration').textContent='/ '+clock(total);$('play').disabled=false
 $('hint').textContent='风速 '+Math.hypot(w.u,w.v).toFixed(1)+' m/s　·　点击圆点查看历史影像'
 $('fleet').replaceChildren(...tags.map((tag,k)=>{
  const b=document.createElement('button');b.style.setProperty('--c',colors[k])
  b.innerHTML='<b>'+tag+'</b><div>B'+(r.z[k]+1)+' · '+dots.filter(x=>x.k===k).length+' 点</div><span id="status'+k+'"></span>'
  b.onclick=()=>{reset();follow(k)};return b
 }))
 $('point').replaceChildren(new Option('选择巡检点 · 全澳 '+c.n+' 点',''),...c.nodes.map((n,i)=>new Option(zones[n.zone]+' · '+n.names.join(' / '),i)))
 reset()
}
let drag,land
$('follow').onchange=e=>{const k=+e.target.value;reset();follow(k)}
$('autoPhoto').onchange=()=>{arrival=-1;$('popup').hidden=true;schedule()}
function controls(cn){
cn.onpointerdown=e=>{setCamera(cn);cn.setPointerCapture(e.pointerId);drag=[e.clientX,e.clientY,cx,cy,angle,pitch,e.shiftKey||e.button===2]}
cn.oncontextmenu=e=>e.preventDefault()
cn.onpointermove=e=>{
 if(!drag||!scale||pilot>=0)return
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
 if(stage===1){
  const i=data.bases.findIndex(v=>{const [x,y]=proj(v);return Math.abs(x-e.offsetX)<18&&Math.abs(y-e.offsetY)<15})
  if(i>=0&&!running)toggleBase(i)
  return
 }
 if(pilot>=0&&cn!==side){
  const v=visibleStops.find(([,p])=>Math.hypot(p[0]-e.offsetX,p[1]-e.offsetY)<12)
  if(v){stop();arrival=selected=v[0];showReport(selected,false)}
  return
 }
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
function magnify(m){if(pilot>=0){range=Math.max(.72,Math.min(2,range/m));schedule();return}zoom=Math.min(55,Math.max(.65,zoom*m));schedule()}
controls(cn);controls(side)
// Each neighbourhood shortcut centres on a recorded street cluster.
// Coordinates use the same local metre conversion as the flight simulator.
const neighbourhoods=[[1480,2030],[3020,-2690],[3450,-3970],[3320,-5730]]
function highlightZone(zone){
 for(const b of $('regions').children)b.setAttribute('aria-pressed',String(+b.dataset.zone===zone))
}
for(const b of $('regions').children)b.onclick=()=>{
 const z=+b.dataset.zone
 reset()
 if(z<0)return
 highlightZone(z);display('three')
 ;[cx,cy]=neighbourhoods[z];zoom=[6.5,7.2,5.9,6.6][z];angle=-.43;pitch=1.02
 schedule()
}
function showLegend(){
 $('heightColors').disabled=!$('build').checked
 $('heightLegend').hidden=mode==='two'||!$('build').checked||!$('heightColors').checked
 $('legend').hidden=stage!==1&&$('heightLegend').hidden
}
function display(m){
 if(stage===1&&m==='split')m='three'
 if(m==="two"&&pilot>=0)follow(-1)
 mode=m
 for(const id of ['two','three','split'])$(id).setAttribute('aria-pressed',String(m===id))
 $('plane').hidden=side.hidden=m==='three';$('base').hidden=cn.hidden=m==='two'
 $('division').hidden=m!=='split';$('flat').hidden=m==='two'
 cn.parentElement.classList.toggle('dual',m==='split');showLegend()
 schedule()
}
for(const id of ['two','three','split'])$(id).onclick=()=>display(id)
for(const id of ['build','labels','tracks','heightColors'])$(id).onchange=()=>{showLegend();schedule()}
$('options').onclick=()=>panel.classList.toggle('open')
$('north').onclick=()=>{angle=0;schedule()}
$('close').onclick=()=>{$('popup').hidden=true;selected=-1;$('point').value='';schedule()}
document.onkeydown=e=>{if(e.key==='Escape'){$('close').click();panel.classList.remove('open')}}
// Treat the additional experiment as optional so old map files still work offline.
const extraStudies=[['deficit','deficit','deficit1'],['joint-layouts','jointStudy','joint1'],['reserve-layouts','reserveStudy','hold1']]
const extraFiles=extraStudies.map(([file,,version])=>fetch('map/'+file+'.json?v='+version).then(r=>r.json()).catch(()=>null))
Promise.all(['cases','ground','buildings','photos','held','joint','portfolio','elite','audit'].map(k=>fetch('map/'+k+'.json').then(v=>v.json())).concat(extraFiles)).then(a=>{
 ;[data,ground,blocks,images]=a
 data.cases.push(...a[4].cases,...a[5].cases,...a[6].cases,...a[7].cases,...a[8].cases)
 extraStudies.forEach(([file,tag],i)=>{
  const extra=a[i+9]
  if(extra?.cases?.length&&['winds','bases'].every(k=>JSON.stringify(extra[k])===JSON.stringify(data[k]))){
   data.cases.push(...extra.cases.map(x=>({...x,held:true,[tag]:true})))
  }else console.warn('未载入 '+file+' 验证集，请检查文件与基础数据版本。')
 })
 land=[]
 const parts=ground.coast.slice()
 while(parts.length){
  let ring=parts.pop().slice()
  while(String(ring[0])!==String(ring.at(-1))){
   const ix=parts.findIndex(a=>[a[0],a.at(-1)].some(q=>String(q)===String(ring.at(-1))))
   if(ix<0){
    if(parts.some(a=>[a[0],a.at(-1)].some(q=>String(q)===String(ring[0])))){ring.reverse();continue}
    break
   }
   const next=parts.splice(ix,1)[0];ring.push(...(String(next[0])===String(ring.at(-1))?next:next.slice().reverse()).slice(1))
  }
  if(String(ring[0])===String(ring.at(-1)))land.push(ring)
  else if(ring.length>500){
   if(ring[0][1]>ring.at(-1)[1])ring.reverse()
   land.push([...ring,[2624,19000],[-20000,19000],[-20000,-19000],[1707,-19000]])
  }
 }
 makeGround()
 const params=new URLSearchParams(location.search)
 display(['two','split'].includes(params.get('view'))?params.get('view'):'three')
 for(const k of ['n','seed'])$(k).replaceChildren(...Array.from(new Set(data.cases.map(v=>v[k])),i=>new Option(i,i)))
 $('wind').replaceChildren(...data.winds.map((w,i)=>new Option('风 '+(i+1)+' · '+(w.p*100).toFixed(1)+'%',i)))
 $('n').value=100
 for(const k of ['design','n','seed','wind','risk']){
  if([...$(k).options].some(o=>o.value===params.get(k)))$(k).value=params.get(k)
  $(k).onchange=k==='wind'?()=>{const current=pilot;loadRoute();follow(current)}:load
 }
 for(const id of ['strategy','budget']){
  const v=params.get(id)
  if(v&&Array.from($(id).options).some(o=>o.value===v))$(id).value=v
 }
 if(!params.has('seed')&&jointMode($('strategy').value)&&$('n').value==='100'){
  const row=data.cases.find(v=>$('strategy').value==='reserve'?v.reserveStudy:v.jointStudy)
  if(row)$('seed').value=row.seed
 }
 const unavailable=params.has('seed')&&!data.cases.some(x=>x.seed===+params.get('seed')&&x.n===+$('n').value&&x.design===$('design').value)
 $('point').onchange=e=>inspect(e.target.value===''?-1:+e.target.value)
 $('reset').onclick=reset;$('flat').onclick=()=>{pitch=pitch?0:.88;$('flat').textContent=pitch?'俯视':'倾斜';schedule()}
 $('left').onclick=()=>{angle-=.35;schedule()};$('right').onclick=()=>{angle+=.35;schedule()}
 $('plus').onclick=()=>magnify(1.6);$('minus').onclick=()=>magnify(.625)
 $('hint').textContent='拖动平移 · 右键拖动旋转倾斜 · 滚轮缩放 · 点选街区'
 if(unavailable){
  $('note').textContent='链接指定的布点不可用，请检查目标数与种子。'
  $('hint').textContent='未自动替换布点。可手动选择可用种子。'
  $('seed').replaceChildren(...[...new Set(data.cases.filter(x=>x.n===+$('n').value).map(x=>x.seed))].map(seed=>new Option(seed,seed)))
  $('seed').selectedIndex=-1
 }else if(params.has('replay')){
  load().then(()=>archiveRun(params,generation))
 }else load()
 const region=params.get('zone')
 if(['0','1','2','3'].includes(region))$('regions').querySelector('[data-zone="'+region+'"]').click()
 new ResizeObserver(schedule).observe(cn.parentElement)
}).catch(e=>{$('hint').textContent='场景加载失败 · '+e.message})

// No archive or selected realization enters an online optimization problem.
let parked=null,running=null,historyLog=[],input,finalLog,guard,priorRounds=[]
function showDeficit(b){
 const joint=jointMode(input.mode)
 $('jointExplain').hidden=$('jointMetrics').hidden=!joint
 $('deficitExplain').hidden=$('deficitPanel').hidden=!studyMode(input.mode)
 if($('deficitPanel').hidden)return
 const fmt=v=>Number.isFinite(v)?v.toFixed(5):'—'
 $('studyLink').href=input.mode==='reserve'?$('reserveProtocol').href:joint?'map/joint-results.html':'map/deficit-results.html'
 $('studyLink').textContent=input.mode==='reserve'?'查看追加复验 ↗':'查看等时实验 ↗'
 if(joint){
  $('jointScope').textContent=input.pins.length?'条件':'全局'
  $('jointLift').textContent=fmt(b?.jointLift)
  $('jointGain').textContent=fmt(b?.jointGain)
  for(const key of ['jointHits','priceDepth','lpCuts'])$(key).textContent=b?.[key]??'—'
 }
 $('deficitTarget').textContent=fmt(b?.horizon)
 $('deficitValue').textContent=fmt(b?.deficit)
 $('deficitCount').textContent=b?.eligible!=null?b.eligible+' 个部署未达标。':''
 $('deficitWidth').textContent=b?.width??'—'
 $('deficitClosed').textContent=b?.closed??'—'
 $('deficitReclaimed').textContent=b?.reclaimed??'—'
}
function memoryStats(b){
 const line=(k,v)=>'<div>'+k+'<b>'+v+'</b></div>'
 return '<div class="memUpper"><strong>上界 · 精英部署</strong><em>'+b.eliteSize+'</em>'+
  line('综合 / 尾部',b.eliteBest+' / '+b.eliteRisk)+
  line('多样 / 历史',b.eliteDiverse+' / '+b.eliteHistory)+line('重组派发',b.crosses)+'</div>'+
  '<div class="memLower"><strong>下界 · 保留割</strong><em>'+b.cutSize+'</em>'+
  line('改善局部界',b.cutUseful)+line(input.pins.length?'抬高条件界':'抬高全局界',b.cutHits)+line('复用乘子',b.cutReplays)+'</div>'
}
const names={subset:'点群投影',branch:'分支定价',tree:'生成树下界',price:'对偶定价',route:'构造路线',exchange:'机间交换',idle:'等待派发',init:'初始化'}
function freeze(on){
 for(const id of ['n','seed','risk','design','strategy','deployment','unlock','solve','budget','confirm'])$(id).disabled=on
 $('confirm').disabled=on||!pool.some(includesSites);document.body.classList.toggle('searching',on)
 $('halt').hidden=!on;$('dismiss').hidden=on
 $('archive').hidden=on||!pool.some(includesSites);$('actions').hidden=$('archive').hidden
 for(const b of $('sites').children)b.disabled=on
}
function shutdown(msg,keep=false){
 clearTimeout(guard)
 if(keep)parked=running
 else running?.terminate()
 $('extend').hidden=!keep
 running=null;freeze(false)
 $('message').textContent=msg
}
// Count busy worker snapshots only. No inferred task duration or CPU quota.
function workMix(events){
 let route=0,bound=0
 for(const e of events){
  if(e.type==='done')continue
  for(const s of e.states){
   if(s.kind==='exchange'||s.kind==='route')route++
   if(['price','branch','tree','subset'].includes(s.kind))bound++
  }
 }
 const all=route+bound
 if(!all)return '等待工作线程报告'
 const u=Math.round(route*100/all)
 return '<div>路线与重组 '+u+'% <span>定价与下界 '+(100-u)+'%</span></div>'+
  '<i style="--route:'+u+'%"></i>已采集 '+all+' 个工作线程快照'
}
function showSearch(m){
 const gap=m.ub==null?null:Math.max(0,1-m.lb/m.ub)
 const progress={...m,gap};delete progress.solution;delete progress.proof
 historyLog.push(progress)
 const baseList=z=>z?z.map(x=>'B'+(x+1)).join(' / '):'待认证'
 $('timerBar').max=m.budget;$('timerBar').value=Math.min(m.budget,m.elapsed)
 $('activity').textContent='本轮 '+m.elapsed.toFixed(1)+' / '+m.budget.toFixed(1)+' 秒'+(input.keep?' · 累计 '+m.usedTotal.toFixed(1)+' / 120 秒':'')+' · 可行驻机 '+m.feasible+' / '+m.all
 const metric=(text,v)=>'<b>'+text+'<strong>'+v+'</strong></b>'
 $('values').innerHTML=metric(input.pins.length?'条件下界 LB':'下界 LB',m.lb.toFixed(4))+metric('上界 UB',m.ub?.toFixed(4)??'—')+metric('相对间隙',gap===null?'—':(gap*100).toFixed(2)+'%')
 const max=Math.max(.01,...historyLog.map(x=>x.ub??x.lb)),min=Math.min(...historyLog.map(x=>x.lb)),span=Math.max(.001,max-min)
 const line=(k,col)=>{
  const points=historyLog.filter(x=>x[k]!=null)
  if(!points.length)return ''
  const x=v=>(5+330*Math.min(v.elapsed/m.budget,1)).toFixed(1),y=v=>(77-70*(v[k]-min)/span).toFixed(1)
  const d=points.map((v,i)=>i?'H'+x(v)+'V'+y(v):'M'+x(v)+' '+y(v)).join('')
  return '<path d="'+d+'" stroke="'+col+'" stroke-width="2" fill="none"/><circle cx="'+x(m)+'" cy="'+y(m)+'" r="3" fill="'+col+'"/>'
 }
 $('chart').innerHTML='<path d="M5 7H335 M5 42H335 M5 77H335" stroke="#dce8ec" stroke-dasharray="4 3"/>'+line('lb','#00786f')+line('ub','#c65b12')+
  '<g font-size="10" fill="#5b7180"><text x="5" y="96">0 s</text><text x="170" y="96" text-anchor="middle">'+ +(m.budget/2).toFixed(1)+' s</text><text x="335" y="96" text-anchor="end">'+ +m.budget.toFixed(1)+' s</text></g>'
 const b=m.bp
 showDeficit(b)
 if(b&&b.cutUnique!=null)$('memoryStats').innerHTML=memoryStats(b)
 if(b&&b.cutUnique!=null)$('bpStats').innerHTML='<span>定价批次 <b>'+m.cuts+'</b></span><span>重复割 <b>'+b.cutDup+'</b></span><span>不同割 <b>'+b.cutUnique+'</b></span><span>'+(input.pins.length?'条件界增量':'全局增量')+' <b>'+b.cutLift.toFixed(5)+'</b></span><span>本轮首次可行 <b>'+(m.firstFeasible==null?'—':m.firstFeasible.toFixed(3)+' s')+'</b></span><span>本轮 PDI <b>'+m.area.toFixed(3)+' s</b></span><span>子集行累计 <b>'+b.srcRows+'</b></span><span>ng 加深 <b>'+b.ngDeep+'</b></span><span>双向新列 <b>'+b.joinCols+'</b></span><span>精英部署 <b>'+b.eliteSize+'</b></span><span>重组派发 <b>'+b.crosses+'</b></span><span>LP 增强行累计 <b>'+b.ineq+'</b></span><span>电池定价批次 <b>'+b.battery+'</b></span><span>双部署启动 <b>'+b.parallel+'</b></span><span>成对返航界 <b>'+b.paired+'</b></span><span>联合换点 <b>'+b.joint+'</b></span><span>回收调度 <b>'+b.recycled+'</b></span><span>近邻中位距 <b>'+m.median.toFixed(0)+' m</b></span><span>10 点投影 <b>'+b.p10+'</b></span><span>12 点投影 <b>'+b.p12+'</b></span><span>14 点投影 <b>'+b.p14+'</b></span><span>HiGHS LP <b>'+b.lps+'</b></span><span>分支树续算 <b>'+b.resumes+'</b></span><span>点群投影 <b>'+b.subsets+'</b></span><span>ng 定价 <b>'+b.ng+'</b></span><span>分支节点 <b>'+b.nodes+'</b></span><span>生成树批次 <b>'+b.trees+'</b></span><span>单机定价穷尽 <b>'+b.exact+' / '+b.prices+'</b></span><span>扩展标签 <b>'+b.labels.toLocaleString()+'</b></span>'
 const first=historyLog.find(x=>x.ub!=null)
 $('gainReadout').textContent='本轮下界提升 '+(m.lb-historyLog[0].lb).toFixed(4)+'　/　上界下降 '+(first?(first.ub-m.ub).toFixed(4):'—')
 if($('workDetails').open||m.type==='done')$('assignment').innerHTML=workMix(historyLog)
 $('agents').innerHTML='<div>主问题　'+baseList(m.leader)+'</div><div>当前最佳　'+baseList(m.z)+'</div>'+m.states.map((s,i)=>'<div>智能体 '+(i+1)+'　'+(m.type==='done'?'已停止':names[s.kind]||'等待派发')+(s.o!=null&&s.kind!=='idle'&&m.type!=='done'?' · 风 '+(s.o+1)+' · '+s.depth+(s.kind==='branch'?' 节点上限':s.kind==='subset'?' 点':' 轮'):'')+'<small>已完成 '+s.count+'</small></div>').join('')
 $('message').textContent='已完成 '+m.complete+' 个部署的全部 30 个情景。'+(m.ub==null?'首个部署已核验 '+m.covered+' / 30。':(studyMode(input.mode)?studyStrategies[input.mode].description:input.mode==='static'?'固定调度对照。':input.mode==='quota'?'常规角色按派发序号交替。':input.mode==='blind'?'按概率排序，关闭尾部优先。':'按尾部风险和界改善率派发任务。'))
 if(m.z&&String(m.z)!==String(r?.z)){
  r={z:m.z}
  Array.from($('sites').children).forEach((b,i)=>{
   const k=m.z.indexOf(i);b.textContent='B'+(i+1)+(k<0?'':' · '+tags[k]);b.style.background=k<0?'white':colors[k];b.style.color=k<0?'#193646':'white'
  })
  schedule()
 }
 if(m.type!=='done')return
 finalLog={input,events:historyLog,result:m.solution,priorRounds,...(m.proof?{pricingProof:m.proof}:{})}
 $('downloadLog').hidden=false
 if(!m.solution){shutdown('本次时限内尚未取得全情景可行上界。');return}
 const v=m.solution
 checkOnline(v)
 const more=input.keep&&m.remaining>=.5&&gap>1e-7
 if(more)$('extend').textContent='续算 '+Math.min(+$('budget').value,m.remaining).toFixed(1)+' 秒'
 shutdown(gap<=1e-7?'上下界已在容差内闭合':'已取得可行解，仍有间隙。单机定价穷尽次数不代表全局最优。',more)
 choose(v)
 $('runSummary').hidden=false
 $('runSummary').textContent=(studyMode(input.mode)?studyStrategies[input.mode].name+' · '+m.bp.closed+' 轮达标':'在线 LBBD')+' · 累计 '+m.usedTotal.toFixed(2)+' 秒 · 本轮 '+m.bp.cutHits+' 批提升'+(input.pins.length?'条件':'全局')+'下界 · '+(gap<=1e-7?'界已闭合':'可行解，仍有间隙')
 $('monitor').hidden=true
 $('review').hidden=false
 enterFlight(true)
}
function checkOnline(v){
 if(!input.pins.every(x=>v.z.includes(x))||new Set(v.z).size!==4||v.plans.length!==30)throw Error('部署或情景数不符')
 data.winds.forEach((w,j)=>buildFlight(c,v,j,w,data.bases))
 const {mean,cvar}=decomposeRisk(v.loss,data.winds.map(w=>w.p))
 if(!Number.isFinite(v.ub)||Math.abs(mean+input.lam*cvar-v.ub)>1e-7||!Number.isFinite(v.lb)||v.lb>v.ub+1e-7)throw Error('风险目标与优化界不一致')
}
$('workDetails').ontoggle=()=>{if($('workDetails').open)$('assignment').innerHTML=workMix(historyLog)}
$('solve').onclick=()=>startSolve(false)
$('extend').onclick=()=>{if(parked)startSolve(true)}
function startSolve(resume){
 if(running||!c)return
 generation++
 const mode=resume?input.mode:$('strategy').value
 if(studyMode(mode)&&(c.n!==100||resume))return
 const available=resume?historyLog.at(-1)?.remaining:120
 if(!(available>=.5))return
 const seconds=mode==='reserve'?15:Math.min(120,available,+$('budget').value)
 if(!resume){parked?.terminate();parked=null}
 if(resume){
  stop();stage=1;follow(-1);document.body.classList.add('planning');display('three')
  $('stageTitle').textContent='部署续算'
  $('wind').disabled=true
 }
 $('extend').hidden=true
 $('runSummary').hidden=true
 priorRounds=resume&&finalLog?[...priorRounds,{input:finalLog.input,events:historyLog}]:[]
 historyLog=[];finalLog=null
 input={mode,logProof:jointMode(mode),resume,keep:!studyMode(mode),sha:c.sha,nodes:c.nodes.map(point),bases:data.bases,winds:data.winds,pins:required.slice(),lam:+$('risk').value*.5,budget:seconds}
 $('timerBar').value=0;$('note').textContent='彩色标记为搜索中已验证的最佳部署。';$('monitor').hidden=false;$('message').textContent='正在加载计算核心并筛选驻机方案…'
 showDeficit(null);$('monitor').scrollTop=0
 for(const k of ['memoryStats','gainReadout','assignment','bpStats','agents','values','activity','chart','stats'])$(k).replaceChildren()
 $('downloadLog').hidden=$('review').hidden=true
 $('sites').querySelectorAll('button').forEach((b,i)=>{b.textContent='B'+(i+1);b.style.background='white';b.style.color='#183547'})
 r={z:[]};schedule();freeze(true)
 try{
  const workerFile=studyMode(mode)?studyStrategies[mode].worker:['quota','blind'].includes(mode)?'solver_audit':'solver'
  const w=running=resume?parked:new Worker('map/'+workerFile+'.js?v='+(mode==='reserve'?'hold1':jointMode(mode)?'joint1':'deficit1'));parked=null
  w.onerror=e=>shutdown(e.message||'无法启动计算进程，请刷新后重试。')
  w.onmessage=({data:m})=>{
   if(w!==running)return
   try{
    if(m.type==='infeasible')return shutdown('所选组合的 '+m.all+' 个驻机方案均未通过全情景单点往返检验。请更换基地。')
    if(m.type==='error')return shutdown(m.message)
    if(!historyLog.length&&m.type!=='done'){
     guard=setTimeout(()=>{
      if(w===running)shutdown('求解已按预算停止。未收到完整路线，未生成回放。')
     },Math.max(0,(seconds-m.elapsed)*1000))
    }
    showSearch(m)
   }catch(e){shutdown(e.message)}
  }
  // Stop a stalled coordinator too. The worker keeps a mode-specific return allowance.
  // Start counting only once the worker has loaded and begun execution.
  w.postMessage({problem:input})
 }catch(e){shutdown(e.message)}
}
$('halt').onclick=()=>running?.postMessage({stop:true})
$('dismiss').onclick=()=>{$('monitor').hidden=true;if(stage===1)shortlist()}
$('review').onclick=()=>{stop();$('monitor').hidden=false;panel.classList.remove('open')}
$('downloadLog').onclick=()=>{
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([JSON.stringify(finalLog)],{type:'application/json'}))
 a.download='lbbd-'+input.sha.slice(0,10)+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000)
}
