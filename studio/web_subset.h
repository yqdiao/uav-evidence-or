// Project complete duties onto geographically dispersed mandatory targets.
// For each type/home solve all projected multi-sortie duration subproblems.
template<int R> static double* project(int n,int count,int seed){
 constexpr int M=1<<R,Slots=R<=10?144:16;
 if(n<R)return treeOutput;
 const int N=n+12;
 int id[R]; double near[100];
 for(int i=0;i<n;i++){
  near[i]=1e30;
  for(int h=n;h<N;h++)near[i]=min(near[i],allTimes[(2*N+h)*N+i]+allTimes[(2*N+i)*N+h]);
 }
 for(int j=0;j<R;j++){
  int a=(!j&&seed>=0)?seed%n:int(max_element(near,near+n)-near);
  id[j]=a;
  for(int i=0;i<n;i++)near[i]=min(near[i],allTimes[(2*N+a)*N+i]+allTimes[(2*N+i)*N+a]);
  near[a]=-1;
 }
 static double cost[24][M],dp[M][R],pairSum[2][Slots][M],pairMax[2][Slots][M];
 bool needed[24]={};
 for(int l=0;l<count;l++)for(int k=0;k<4;k++)needed[layouts[4*l+k]+12*(k/2)]=true;
 for(int k=0;k<24;k++)if(needed[k]){
  const double *t=allTimes+(k/12)*2*N*N;
  int h=n+k%12;cost[k][0]=0;
  for(int s=1;s<M;s++){
   int first=__builtin_ctz(s);
   if(cost[k][s&(s-1)]>1e25||t[h*N+id[first]]+t[id[first]*N+h]>(k<12?14.4:9.6)+1.1e-9){
    cost[k][s]=1e30;continue;
   }
   double v=1e30;
   for(int q=s;q;q&=q-1){
    int j=__builtin_ctz(q),rest=s^(1<<j);
    double x=rest?1e30:t[h*N+id[j]];
    for(int u=rest;u;u&=u-1){
     int i=__builtin_ctz(u);
     x=min(x,dp[rest][i]+t[id[i]*N+id[j]]);
    }
    dp[s][j]=x;v=min(v,x+t[id[j]*N+h]);
   }
   if(v>(k<12?14.4:9.6)+1.1e-9){
    v=1e30;
    int rest=s&(s-1);
    for(int u=rest;u;u=(u-1)&rest)v=min(v,cost[k][u]+cost[k][s^u]);
   }
   cost[k][s]=v;
  }
 }
 // Pairwise minima are separate relaxations. Couple them through the
 // partition between types; a pair's maximum and sum need not use the same split.
 int init[2][144]={},slots[2]={};
 for(int l=0;l<count;l++){
  int *z=layouts+4*l,p[2];
  for(int k=0;k<2;k++){
   int a=z[2*k]+12*k,b=z[2*k+1]+12*k;
   int key=12*z[2*k]+z[2*k+1];
   if(init[k][key]){p[k]=init[k][key]-1;continue;}
   int j=p[k]=slots[k]++;init[k][key]=j+1;
   int maskA=0,maskB=0;
   for(int i=0;i<R;i++){
    if(cost[a][1<<i]<1e25)maskA|=1<<i;
    if(cost[b][1<<i]<1e25)maskB|=1<<i;
   }
   for(int s=0;s<M;s++){
    if(s&~(maskA|maskB)){pairSum[k][j][s]=pairMax[k][j][s]=1e30;continue;}
    double f=1e30,g=1e30;
    int freeMask=s&maskA&maskB,must=s&~maskB;
    for(int v=freeMask;;v=(v-1)&freeMask){
     int u=must|v;
     double x=cost[a][u],y=cost[b][s^u];
     f=min(f,x+y);g=min(g,max(x,y));if(!v)break;
    }
    pairSum[k][j][s]=f;pairMax[k][j][s]=g;
   }
  }
  double best=1e30;
  for(int s=0;s<M;s++){
   int r=M-1-s;
   double d=pairSum[0][p[0]][s]+pairSum[1][p[1]][r];
   double m=max(pairMax[0][p[0]][s],pairMax[1][p[1]][r]);
   best=min(best,.015*d+.07*m);
  }
  double late=0;
  for(int i=0;i<n;i++){
   double first=1e30;
   for(int k=0;k<4;k++){
    auto t=allTimes+k*N*N;int h=n+z[k];
    if(t[h*N+i]+t[i*N+h]<=(k<2?14.4:9.6)+1.1e-9)first=min(first,t[h*N+i]);
   }
   late+=max(0.,first-2);
  }
  treeOutput[l]=best+.07*late/n-1e-7;
 }
 return treeOutput;
}

extern "C" double *subsetWeb(int n,int count,int seed){return project<8>(n,count,seed);}
extern "C" double *deepWeb(int n,int count,int seed,int width){
 if(width>n||count>2970||(width>10&&count>16))__builtin_trap();
 if(width==14)return project<14>(n,count,seed);
 if(width==12)return project<12>(n,count,seed);
 return project<10>(n,count,seed);
}
