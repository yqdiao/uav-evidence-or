// Joint support for the duration and latency terms of the same deployment.
// Wind is static. Round-trip time equals the sum of symmetric leg times.
// Eligibility is a necessary condition only. All multipliers are shared
// within a wind, but arc costs are evaluated at the receiving deployment.
extern "C" double *supportWeb(int n, int count){
 const int N=n+12;
 static double first[24][100],sym[2][100][112],incoming[100];
 static bool ok[24][100];
 static double alt[2970];
 static double cutCost[100][100];
 double ratio=1e9;
 for(int i=0;i<n;i++){
  incoming[i]=1e40;
  for(int j=0;j<N;j++)if(i!=j){
   for(int a=0;a<2;a++){
    const double *t=allTimes+2*a*N*N;
    sym[a][i][j]=.5*(t[i*N+j]+t[j*N+i]);
    if(j>=n){
     int h=12*a+j-n;
     first[h][i]=t[j*N+i];
     ok[h][i]=2*sym[a][i][j]<=(a?9.6:14.4)+1.1e-9;
    }else incoming[i]=min(incoming[i],t[j*N+i]);
   }
   if(sym[1][i][j]>0)ratio=min(ratio,sym[0][i][j]/sym[1][i][j]);
  }
 }
 // c/ratio and c are cost weights, including .015 per minute.
 // Two identical aircraft of each type; unused makespan weight is allowed.
 const double c=min(.05,.13/(2+2/ratio));
 const double wt[2]={max(.015,c/ratio),c};
 if(2*(wt[0]+wt[1])>.1300000001)__builtin_trap();
 // Starting potentials are from pairedWeb. Under any assignment each
 // internal edge i--j costs at least c*sym_fast. If neither fast aircraft
 // can visit i or j, the slower type's actual cost is a stronger proxy.
 for(int i=0;i<n;i++)for(int j=0;j<n;j++)if(i!=j)
   cutCost[i][j]=sym[1][i][j]-treeBest[i]-treeBest[j];
 for(int s=0;s<count;s++){
  const int *z=layouts+4*s;
  int h[4]={z[0],z[1],12+z[2],12+z[3]};
  double direct=0,key[100],earliest[100],in[100],val=0;
  unsigned mask[100]={};bool used[100]={};
  for(int i=0;i<n;i++){
   double u=1e40,home=1e40;
   for(int k=0;k<4;k++)if(ok[h[k]][i]){
    mask[i]|=1u<<k;u=min(u,first[h[k]][i]);
    home=min(home,wt[k/2]/c*sym[k/2][i][n+z[k]]);
   }
   if(!mask[i])__builtin_trap();
   key[i]=2*(home-treeBest[i]);val+=2*treeBest[i];
   earliest[i]=u;direct+=max(0.,u-2);in[i]=min(u,incoming[i]);
  }
  // Prim with optional doubled depot edges. One minimum reduced endpoint
  // per sortie, even for one-target sorties. Internal links require a
  // common eligible vehicle; relaxing the battery of a longer path is safe.
  double firstCost[4]={1e40,1e40,1e40,1e40};
  for(int k=0;k<4;k++)for(int i=0;i<n;i++)if(mask[i]&(1u<<k))
    firstCost[k]=min(firstCost[k],max(0.,first[h[k]][i]-in[i]));
  sort(firstCost,firstCost+4,[](double a,double b){return a<b;});
  for(int a=0;a<n;a++){
   int i=-1;
   for(int j=0;j<n;j++)if(!used[j]&&(i<0||key[j]<key[i]))i=j;
   used[i]=true;val+=key[i];
   for(int j=0;j<n;j++)if(!used[j]&&(mask[i]&mask[j])){
    // A feasible sortie through i,j shortcuts to a feasible triangle.
    // The two orientations have the same total time in constant wind.
    const unsigned common=mask[i]&mask[j];
    int k=3;
    for(;k>=0;k--)if((common&(1u<<k))&&
       sym[k/2][i][n+z[k]]+sym[k/2][i][j]+sym[k/2][j][n+z[k]]<=(k<2?14.4:9.6)+1.1e-9)break;
    if(k<0)continue;
    double e=cutCost[i][j];
    if(k<2)e+=(wt[0]/c*sym[0][i][j]-sym[1][i][j]);
    if(e<key[j])key[j]=e;
   }
  }
  // Each used aircraft must pay the first-leg surcharge at least once.
  // For any r first arrivals the sum of their incoming legs is <= 4*t_(r).
  auto less=[](double a,double b){return a<b;};sort(earliest,earliest+n,less);sort(in,in+n,less);
  double elapsed=0,late=0;
  for(int i=0;i<n;i++){
   elapsed+=in[i];
   double add=0,arrival=1e40;
   for(int m=1;m<=4&&m<=i+1;m++){
    add+=firstCost[m-1];arrival=min(arrival,(elapsed+add)/m);
   }
   late+=max(0.,max(earliest[i],arrival)-2);
  }
  alt[s]=val*c+.07*max(late,direct)/n-1e-7;
 }
 return alt;
}
