// Fractional support supplies candidate five-sets, never their violation.
// Each column is elementary. The exact coefficient is floor(|S intersect d|/2).
function quintRows(cols,values,n){
 const weights=Array.from({length:n},()=>new Float64Array(n)),fraction=[]
 for(let j=0;j<cols.length;j++)if(values[j]>1e-8&&values[j]<1-1e-8){
  const s=new Set(cols[j].path.map(v=>Math.abs(v)-1))
  fraction.push([s,values[j]])
  for(const i of s)for(const h of s)if(i!==h)weights[i][h]+=values[j]
 }
 if(!fraction.length||n<5)return []
 const seen=new Set(),ranked=[]
 const supports=cols.map(c=>new Set(c.path.map(v=>Math.abs(v)-1)))
 for(let i=0;i<n;i++){
  const v=Array.from(weights[i].keys()).filter(h=>h!==i&&weights[i][h]>1e-8)
   .sort((a,b)=>weights[i][b]-weights[i][a]||a-b).slice(0,6)
  // Include two-hop neighbors so an isolated fractional 5-cycle is detectable.
  if(v.length>=2&&v.length<4)for(const middle of v.slice())
   for(let h=0;h<n&&v.length<6;h++)
    if(h!==i&&!v.includes(h)&&weights[middle][h]>1e-8)v.push(h)
  for(let a=0;a<v.length;a++)for(let b=a+1;b<v.length;b++)
   for(let c=b+1;c<v.length;c++)for(let d=c+1;d<v.length;d++){
    const s=[i,v[a],v[b],v[c],v[d]].sort((l,r)=>l-r)
    if(seen.has(s.join()))continue
    seen.add(s.join())
    // Mass on columns of odd intersection must be at least one.
    let odd=0
    for(const [set,y] of fraction){
     if(s.reduce((r,h)=>r+set.has(h),0)%2)odd+=y
     if(odd>=.999999)break
    }
    if(odd>=.999999)continue
    let lhs=0
    for(let j=0;j<cols.length;j++)if(values[j]>0)lhs+=values[j]*Math.floor(s.reduce((r,h)=>r+supports[j].has(h),0)/2)
    if(lhs>2.000001)ranked.push({s,lhs})
   }
 }
 return ranked.sort((a,b)=>b.lhs-a.lhs).slice(0,3).map(x=>x.s)
}
