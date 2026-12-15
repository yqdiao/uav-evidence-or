/* Local vector backdrop from the pinned OSM extract. No tile requests. */
function localMap(map){
 const pane=map.createPane('offline')
 pane.style.zIndex=220
 pane.style.pointerEvents='none'
 const group=L.layerGroup().addTo(map)
 const canvas=L.canvas({pane:'offline',padding:.4})
 const opts={renderer:canvas,pane:'offline',interactive:false,smoothFactor:.5}
 const attribution='© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · 2026-01'
 const labelLayer=L.layerGroup()
 const refresh=()=>{
   const on=map.hasLayer(group)
   if(on&&!map.hasLayer(labelLayer))labelLayer.addTo(map)
   if(!on)labelLayer.remove()
   map.getContainer().style.background=on?'#e8edec':'#f1f3f4'
 }
 group.on('add',()=>{map.attributionControl.addAttribution(attribution);refresh()})
 group.on('remove',()=>{map.attributionControl.removeAttribution(attribution);refresh()})
 map.attributionControl.addAttribution(attribution)
 refresh()
 fetch('/basemap.json').then(r=>r.json()).then(d=>{
   for(const [kind,fill] of [['water','#bcd9df'],['green','#cfdfd1']])
     L.polygon(d[kind].map(r=>[r]),{...opts,stroke:false,fillColor:fill,fillOpacity:1}).addTo(group)
   for(const [kind,color,weight] of [['coast','#9fc7d0',2.3],['minor','#fcfdfb',1.25],['major','#c6cfcf',3.5],['major','#fffef8',2.1]])
     L.polyline(d[kind],{...opts,color,weight,opacity:1}).addTo(group)
   function label(){
     labelLayer.clearLayers()
     const seen=[]
     for(const [name,lat,lon] of d.labels){
       const pt=map.latLngToLayerPoint([lat,lon])
       if(seen.some(q=>Math.abs(q.x-pt.x)<64&&Math.abs(q.y-pt.y)<32))continue
       seen.push(pt)
       const text=document.createElement('span')
       text.textContent=name
       L.marker([lat,lon],{pane:'offline',interactive:false,keyboard:false,icon:L.divIcon({className:'town',html:text,iconSize:[82,18]})}).addTo(labelLayer)
     }
   }
   map.on('zoomend',label);label()
 }).catch(()=>{map.attributionControl.addAttribution('本地底图未加载')})
 return group
}
