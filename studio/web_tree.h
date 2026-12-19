// All depots contract to a root. Loop-free routes become a rooted forest
// after removing the last arc of each sortie. Relax the extra incident
// edge per component via the degree-2 Lagrangian relaxation.
#include <utility>
static double treeBest[100],treeOutput[2970];
static int layouts[4*2970];
extern "C" double treeWeb(int n,int rounds){
 int N=n+12;
 // On closed tours the antisymmetric term telescopes. Convert each type
 // to a shared symmetric length in fast-aircraft minutes.
 static double d[101][101];double ratio=1e10,home[100];double pot[100]={},dir[100]={};
 auto len=[&](int k,int i,int j){
  auto t=allTimes+k*N*N;
  return .5*(t[i*N+j]+t[j*N+i]);
 };
 for(int i=0;i<n;i++){
  home[i]=1e10;
  for(int j=0;j<N;j++)if(i!=j){
   double x=len(2,i,j);
   if(x>0)ratio=min(ratio,len(0,i,j)/x);
   if(j<n)d[i][j]=x;else for(int k=0;k<4;k++)if(j==n+homes[k])home[i]=min(home[i],x);
  }
 }
 // Remove the root from every sortie: remaining edges form a forest.
 // Each component has exactly two root arcs. Relax target degrees using
 // potentials. Keep one root edge per component in the spanning tree.
 double best=-1e30,scale=0;
 for(int i=0;i<n;i++){
  double a=home[i],b=a;
  for(int j=0;j<n;j++)if(i!=j){
   double x=d[i][j];if(x<a){b=a;a=x;}else b=min(b,x);
  }
  scale+=b/n;pot[i]=.45*b;
 }
 for(int r=0;r<rounds;r++){

  double val=0,key[100];int degree[100]={};int parent[100];bool used[100]={};
  for(int i=0;i<n;i++){
   val+=2*pot[i];key[i]=home[i]-pot[i];parent[i]=-1;
  }
  // Prim on root and targets.
  // Count the optional second root edge separately, not as Prim links.
  for(int i=0;i<n;i++){
   if(key[i]<0){val+=key[i];degree[i]++;}

  }
  for(int k=0;k<n;k++){
   int i=-1;
   for(int j=0;j<n;j++)if(!used[j]&&(i<0||key[j]<key[i]))i=j;
   used[i]=true;
   degree[i]++;val+=key[i];if(parent[i]>=0)degree[parent[i]]++;
   for(int j=0;j<n;j++)if(!used[j]){
    double c=d[i][j]-pot[i]-pot[j];
    if(c<key[j]){key[j]=c;parent[j]=i;}
   }
  }
  if(val>best){best=val;copy(pot,pot+n,treeBest);}
  double step=scale*.14*pow(.01,double(r)/rounds);
  for(int i=0;i<n;i++){
   dir[i]=.55*dir[i]+2-degree[i];
   pot[i]+=step*dir[i];
  }
 }
 // The first r arrivals consume at least the r smallest incoming legs.
 // Use direct lower bounds on the first visit to every target as well.
 double inc[100],direct=0,prefix=0,late=0;
 for(int i=0;i<n;i++){
  double a=1e10;
  for(int k:{0,2})for(int j=n;j<N;j++)a=min(a,allTimes[(k*N+j)*N+i]);
  direct+=max(0.,a-2);
  for(int k:{0,2})for(int j=0;j<n;j++)if(i!=j)a=min(a,allTimes[(k*N+j)*N+i]);
  inc[i]=a;
 }
 sort(inc,inc+n,[](double a,double b){return a<b;});
 for(int i=0;i<n;i++){prefix+=inc[i];late+=max(0.,prefix/4-2);}
 // If L is total fast length, L <= sum(T_fast)+sum(T_slow)/ratio.
 // Minimize .015 sum T + .07 max T with two aircraft of each type.
 return .07*max(late,direct)/n+best*min(.1/2,.13/(2+2/ratio))-1e-7;
}
// The target-only MST is a certificate sparsifier for every set of
// additional depot links (cycle property). Reprice it at each deployment.
extern "C" double *treePot(){return treeBest;}
extern "C" int *layoutsWeb(){return layouts;}
static double *forestImpl(int n,int count,bool paired){
 int N=n+12;
 auto len=[&](int k,int i,int j){
  auto t=allTimes+k*N*N;
  return .5*(t[i*N+j]+t[j*N+i]);
 };
 struct Edge{double x;int i,j;};
 auto less=[](const Edge&a,const Edge&b){return a.x<b.x;};
 static Edge edges[5050],tree[100],root[100];
 double ratio=1e10,offset=0,inc[100],link[12][100];
 int parent[101],m=0;
 auto find=[&](int i){while(i!=parent[i]){parent[i]=parent[parent[i]];i=parent[i];}return i;};
 for(int i=0;i<n;i++){
  offset+=2*treeBest[i];inc[i]=1e10;
  for(int j=0;j<N;j++)if(i!=j){
   double d=len(2,i,j);
   if(d>0)ratio=min(ratio,len(0,i,j)/d);
   if(j<i)edges[m++]={d-treeBest[i]-treeBest[j],i,j};
   if(j>=n){
    link[j-n][i]=d-treeBest[i];
   }else {
    inc[i]=min(inc[i],allTimes[2*N*N+j*N+i]);
   }
  }
 }
 sort(edges,edges+m,less);iota(parent,parent+n+1,0);
 int q=0;
 for(int j=0;j<m&&q<n-1;j++){
  auto e=edges[j];int a=find(e.i),b=find(e.j);
  if(a!=b){parent[a]=b;tree[q++]=e;}
 }
 for(int s=0;s<count;s++){
  int* z=layouts+4*s;double val=offset,direct=0,times[100],weights[100];
  for(int i=0;i<n;i++){
   double x=1e10,first=1e10;
   for(int k=0;k<4;k++){
    x=min(x,link[z[k]][i]);
    const double *t=allTimes+k*N*N;
    int h=n+z[k];
    if(t[h*N+i]+t[i*N+h]<=(k<2?14.4:9.6)+1.1e-9)
      first=min(first,t[h*N+i]);
   }
   direct+=max(0.,first-2);
   times[i]=min(first,inc[i]);
   weights[i]=2*treeBest[i];
   root[i]={paired?2*x:x,i,n};if(!paired)val+=min(0.,x);
  }
  sort(root,root+n,less);iota(parent,parent+n+1,0);
  int a=0,b=0;double costs[100];
  for(int joined=0;joined<n;){
   auto e=a<q&&(b==n||tree[a].x<root[b].x)?tree[a++]:root[b++];
   int l=find(e.i),r=find(e.j);
   if(l!=r){parent[l]=r;val+=e.x;costs[joined++]=e.x;}
  }
  // Sorted arrival bound using distinct incoming legs.
  sort(times,times+n,[](double x,double y){return x<y;});
  // Prefix of r arrivals: min r-edge modified forest, restore degrees
  // except up to four open endpoints. Remove intermediate returns by
  // shortcutting each aircraft's prefix to one path. Symmetric length
  // <= (1+wind ratio) * elapsed summed over four aircraft.
  auto cmp=[](double x,double y){return x<y;};
  sort(weights,weights+n,cmp);
  double penalty=0;
  for(int j=max(0,n-4);j<n;j++)penalty+=max(0.,weights[j]*.5);
  double stretch=1.;
  for(int k=0;k<4;k++){
   auto t=allTimes+k*N*N;
   int h=n+z[k];
   for(int j=0;j<n;j++)if(t[h*N+j]>0)
    stretch=max(stretch,len(k,h,j)/t[h*N+j]);
  }
  double late=0,elapsed=0,modified=0;
  for(int i=0;i<n;i++){
   elapsed+=times[i];modified+=weights[i]+costs[i];
   late+=max(0.,max(elapsed,paired?0.:(modified-penalty)/stretch)/4-2);
  }
  treeOutput[s]=val*min(.05,.13/(2+2/ratio))+.07*max(late,direct)/n-1e-7;
 }
 return treeOutput;
}

// An actual sortie is a path after removing its two depot legs. Keep
// twice the cheaper reduced depot leg; charge two units to its vertex.
// Optimise these potentials separately from the open-prefix relaxation.
extern "C" double *pairedWeb(int n,int count,int rounds){
 int N=n+12;
 auto sym=[&](int i,int j,int k=2){
  auto t=allTimes+k*N*N;
  return (t[i*N+j]+t[j*N+i])*.5;
 };
 static double d[100][100];double home[100],u[100],dir[100]={},opt[100];
 double scale=0,best=-1e40;
 for(int i=0;i<n;i++){
  home[i]=1e20;u[i]=treeBest[i];scale+=abs(u[i])/n;
  for(int k=0;k<4;k++)home[i]=min(home[i],sym(i,n+homes[k]));
  for(int j=0;j<N;j++)if(j!=i){
   double v=sym(i,j);

   if(j<n)d[i][j]=v;
  }
 }
 for(int r=0;r<rounds;r++){
  double key[100],val=0;int par[100],deg[100]={};bool used[100]={};
  for(int i=0;i<n;i++){key[i]=2*(home[i]-u[i]);par[i]=-1;val+=2*u[i];}
  for(int a=0;a<n;a++){
   int i=-1;
   for(int j=0;j<n;j++)if(!used[j]&&(i<0||key[j]<key[i]))i=j;
   val+=key[i];used[i]=true;deg[i]++;
   if(par[i]<0)deg[i]++;else deg[par[i]]++;
   for(int j=0;j<n;j++)if(!used[j]){
    double c=d[i][j]-u[i]-u[j];
    if(c<key[j]){key[j]=c;par[j]=i;}
   }
  }
  if(val>best){best=val;copy(u,u+n,opt);}
  double step=.4*scale*pow(.008,double(r)/rounds);
  for(int i=0;i<n;i++){dir[i]=.5*dir[i]+2-deg[i];u[i]+=step*dir[i];}
 }
 // Reuse the target MST and open-prefix bound by repricing the doubled
 // root links in forestWeb. Keep the strongest complete bound.
 static double prev[2970];copy(treeOutput,treeOutput+count,prev);
 copy(opt,opt+n,treeBest);
 forestImpl(n,count,true);
 for(int s=0;s<count;s++)treeOutput[s]=max(prev[s],treeOutput[s]);
 return treeOutput;
}

extern "C" double *forestWeb(int n,int count){return forestImpl(n,count,false);}
