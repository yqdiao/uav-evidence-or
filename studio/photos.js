'use strict'
const districts=['澳门半岛','氹仔','路氹城','路环','未注明地点']
let albumData
async function openPhotos(node){
 stop()
 const album=$('album'),grid=$('gallery'),area=$('photoArea')
 const zone=node?.zone??(node?.lat>=22.175?0:null)
 $('photoTitle').textContent=node?node.names.join(' / '):'水浸与应急响应'
 $('photoInfo').textContent='按报道发布日期展示，点击图片查看原文。影像来自外部网站，仅供历史回顾，不参与求解。'
 fill('photoArea',[['all','全部区域'],...districts.map((v,i)=>[i,v])])
 area.value=zone??'all'
 grid.textContent='读取索引…'
 album.showModal()
 try{
  albumData??=await fetch('/photos.json').then(r=>r.json())
 }catch{grid.textContent='影像索引读取失败，请关闭后重试。';return}
 const matches=x=>x.zone===zone&&x.roads.some(v=>node?.names.includes(v))
 function render(){
  grid.replaceChildren()
  const data=albumData.filter(x=>area.value==='all'||x.zone===+area.value).sort((a,b)=>Number(matches(b))-Number(matches(a))||b.published.localeCompare(a.published))
  if(node)grid.append(textEl('div',(data.some(matches)?'同街报道优先':'区域参考')+' · 无该模拟点的确切拍摄坐标。','photoNote'))
  for(const x of data){
   const card=document.createElement('a'),img=new Image()
   card.href=x.url;card.target='_blank';card.rel='noopener noreferrer'
   img.alt=x.title;img.loading='lazy';img.referrerPolicy='no-referrer'
   img.onerror=()=>img.replaceWith(textEl('span','图片暂不可用 · 查看原报道 ↗','fallback'))
   img.src=x.img
   card.append(img,textEl('small',(matches(x)?'同街 · ':'')+districts[x.zone]+'　/　'+x.kind),textEl('strong',x.title),textEl('span',x.published+'　'+x.source+' ↗'))
   grid.append(card)
  }
  album.scrollTop=0
 }
 area.onchange=render;render()
}
$('photoOpen').onclick=()=>openPhotos()
$('photoClose').onclick=()=>$('album').close()
$('album').onclose=()=>$('gallery').replaceChildren()
