// Valid for the AABB static-wind model only, after pairedWeb.
// For each aircraft k, bucket the number of non-empty sorties as 0, 1,
// 2, >=3. Retain the endurance cap for each exact bucket and account
// for the first r distinct rooted endpoints on the SAME aircraft.
// Precompute tree, endpoint and capacity quantities once per wind.
// This function does not write the buffers of any previous certificate.
extern "C" double *broadcastWeb(int n,int count){
 if(n<1||n>100||count<0||count>2970)__builtin_trap();
 const int N=n+12;
 static double out[2970];
 const auto less=[](double a,double b){return a<b;};
 auto time=[&](int k,int i,int j){return allTimes[(2*k*N+i)*N+j];};
 auto sym=[&](int k,int i,int j){return .5*(time(k,i,j)+time(k,j,i));};
 double ratio=1.e9,restore=0;
 for(int i=0;i<n;i++){
  restore+=2*treeBest[i];
  for(int j=0;j<N;j++)if(i!=j){
   const double fast=sym(1,i,j);
   if(fast>0)ratio=min(ratio,sym(0,i,j)/fast);
  }
 }
 const double slow=1./ratio;
 // Get ordered minimum-forest values for every possible edge count.
 struct Edge{int i,j; double weight;};
 Edge tree[100];
 int prev[100];
 double incoming[100];fill(incoming,incoming+n,1e30);
 double F[2][101]={},U[101]={},tmp[100];
 for(int v=0;v<2;v++){
  double key[100];bool used[100]={};
  fill(key,key+n,1e30);key[0]=0;
  for(int r=0;r<n;r++){
   int i=-1;
   for(int j=0;j<n;j++)if(!used[j]&&(i<0||key[j]<key[i]))i=j;
   used[i]=true;if(r)tmp[r-1]=key[i];
   if(r&&v)tree[r-1]={i,prev[i],key[i]};
   for(int j=0;j<n;j++)if(!used[j])
    {
     double c=sym(1,i,j)-(v?treeBest[i]+treeBest[j]:0.);
     if(c<key[j]){prev[j]=i;key[j]=c;}
    }
  }
  sort(tmp,tmp+n-1,less);
  for(int r=1;r<n;r++)F[v][r]=F[v][r-1]+tmp[r-1];
 }
 auto cheaper=[](const Edge &a,const Edge &b){return a.weight<b.weight;};
 sort(tree,tree+n-1,cheaper);
 for(int i=0;i<n;i++)for(int j=0;j<n;j++)if(i!=j)incoming[i]=min(incoming[i],time(1,j,i));
 copy(treeBest,treeBest+n,tmp);sort(tmp,tmp+n,less);
 for(int i=0;i<n;i++)U[i+1]=U[i]+tmp[i];
 struct Station{
  double fee[4],extra,start[2],go[100];
  double root[100],surcharge;
 };
 Station home[24];
 constexpr double inf=1e20;
 for(int h=0;h<24;h++){
  const int a=h/12,b=n+h%12;
  const double speed=a?1.:slow;
  auto &r=home[h];int q=0;
  double offset=-inf,first=inf;r.surcharge=inf;
  for(int i=0;i<n;i++){
   const double d=sym(a,b,i);
   if(2*d>(a?9.6:14.4)+1.1e-9){r.go[i]=r.root[i]=inf;continue;}
   r.go[i]=time(a,b,i);
   r.surcharge=min(r.surcharge,max(0.,r.go[i]-incoming[i]));
   tmp[q++]=r.root[i]=2*(speed*d-treeBest[i]);
   first=min(first,speed*d);
   offset=max(offset,speed*(d-r.go[i]));
  }
  sort(tmp,tmp+q,less);
  r.fee[0]=0;
  for(int s=1;s<=3;s++)r.fee[s]=s<=q?r.fee[s-1]+tmp[s-1]:inf;
  r.start[0]=first-offset;r.start[1]=r.fee[1]*.5-offset;

  // Min additional cost if >=3 sorties. Convex in extra count.
  r.extra=q>3?tmp[3]:inf;
 }
 // For each bucket vector, express the LP relaxation's objective as
 // max of a small number of affine functions of scaled workload.
 struct Shape{
  int j,s[4],lines;
  double c[4],cost[4];
 };
 Shape patterns[255];int size=0;
 for(int pattern=1;pattern<256;pattern++){
  Shape &x=patterns[size];int a=0,b=0,j=0;
  for(int k=0;k<4;k++){
   int r=x.s[k]=(pattern>>(2*k))&3;
   j+=r;if(r)(k<2?a:b)++;
  }
  if(j>n)continue;
  x.j=j;x.lines=0;size++;
  // Pick a common time threshold at 0 or an exact endurance breakpoint.
  // beta weights spend at most .07 in total. The surplus coefficients
  // for aircraft whose capacities expire first use sortie caps instead.
  for(int step=0;step<4;step++){
   const double T=step==0?0:step==1?9.6:step==2?14.4:19.2;
   int na=a,nb=b;double ca=0,cb=0;
   for(int k=0;k<4;k++)if(x.s[k]&&x.s[k]<3){
    double cap=x.s[k]*(k<2?14.4:9.6);
    if(cap<=T){
     if(k<2){na--;ca+=cap;}else{nb--;cb+=cap;}
    }
   }
   if(na+nb==0)continue;
   double c=(.07+.015*(na+nb))/(na*slow+nb);
   if(nb)c=min(c,.015+.07/nb);
   if(x.lines&&x.c[x.lines-1]==c)continue;
   x.c[x.lines]=c;
   x.cost[x.lines++]=ca*max(0.,c*slow-.015)+cb*max(0.,c-.015);
  }
 }
 for(int row=0;row<count;row++){
  const int *z=layouts+4*row;
  const Station *h[]={home+z[0],home+z[1],home+12+z[2],home+12+z[3]};
  double duration=inf;
  for(int t=0;t<size;t++){
   const Shape &x=patterns[t];double cost=0,extra=inf;
   for(int k=0;k<4;k++){
    cost+=h[k]->fee[x.s[k]];
    if(x.s[k]==3)extra=min(extra,h[k]->extra);
   }
   if(cost>1.e19)continue;
   int edges=n-x.j;
   // Every additional sortie drops the largest remaining MST edge.
   double corrected=F[1][edges];
   while(edges>0&&F[1][edges]-F[1][edges-1]>extra){
    corrected+=extra-(F[1][edges]-F[1][edges-1]);edges--;
   }
   const double demand=restore+cost+corrected;
   double best=0;
   for(int l=0;l<x.lines;l++)best=max(best,x.c[l]*demand-x.cost[l]);
   duration=min(duration,best);
  }
  // A single augmented MST restores connectivity of the first relaxation.
  // It is safe to omit every non-tree target link (cycle property).
  Edge roots[100];int parent[101];
  iota(parent,parent+n+1,0);
  auto find=[&](int i){while(i!=parent[i]){parent[i]=parent[parent[i]];i=parent[i];}return i;};
  for(int i=0;i<n;i++)roots[i]={i,n,min(min(h[0]->root[i],h[1]->root[i]),min(h[2]->root[i],h[3]->root[i]))};
  sort(roots,roots+n,cheaper);
  double full=restore;
  for(int i=0,j=0,joins=0;joins<n;){
   Edge &e=i<n-1&&(j==n||tree[i].weight<roots[j].weight)?tree[i++]:roots[j++];
   int a=find(e.i),b=find(e.j);if(a!=b){parent[a]=b;full+=e.weight;joins++;}
  }
  duration=max(duration,full*min(.05,.13/(2*slow+2)));
  // For arrival rank r, relax the active set only within identical types.
  double arrival[100];fill(arrival,arrival+n,inf);
  for(int a=0;a<=2;a++)for(int b=0;b<=2;b++)if(a+b&&a+b<=n){
   const int m=a+b;
   const double scale=1./(a*slow+b);
   double opening[2]={};
   for(int v=0;v<2;v++)for(int k:{0,2}){
    const int take=k?b:a;
    if(!take)continue;
    const double x=h[k]->start[v],y=h[k+1]->start[v];
    opening[v]+=take==1?min(x,y):x+y;
   }
   for(int r=m;r<=n;r++){
    double capacity=max(opening[0]+F[0][r-m],opening[1]+F[1][r-m]+U[r]+U[r-m]);
    arrival[r-1]=min(arrival[r-1],capacity*scale);
   }
  }
  for(int i=0;i<n;i++)tmp[i]=min(min(h[0]->go[i],h[1]->go[i]),min(h[2]->go[i],h[3]->go[i]));
  sort(tmp,tmp+n,less);
  double in[100],surcharge[4];
  for(int i=0;i<n;i++)in[i]=min(incoming[i],min(min(h[0]->go[i],h[1]->go[i]),min(h[2]->go[i],h[3]->go[i])));
  for(int k=0;k<4;k++)surcharge[k]=h[k]->surcharge;
  sort(in,in+n,less);sort(surcharge,surcharge+4,less);
  double now=0,late=0,elapsed=0;
  for(int i=0;i<n;i++){
   elapsed+=in[i];double add=0,early=inf;
   for(int k=0;k<4&&k<=i;k++){
    add+=surcharge[k];early=min(early,(elapsed+add)/(k+1));
   }
   now=max(now,max(early,max(tmp[i],arrival[i])));late+=max(0.,now-2.);
  }
  out[row]=duration+.07*late/n-2e-7;
 }
 return out;
}
