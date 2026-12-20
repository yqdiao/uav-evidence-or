// Static regional wind. Aggregate the unknown number of sorties and the
// active aircraft explicitly. Also certify open arrival prefixes, independently.
extern "C" double *deficitWeb(int n,int count){
 if(n<1||n>100||count<0||count>2970)__builtin_trap();
 const int N=n+12;
 double *ans=supportWeb(n,count);
 static double sym[2][100][112];
 double rho=1e10, incoming[100];fill(incoming,incoming+n,1e30);
 for(int i=0;i<n;i++)for(int j=0;j<N;j++)if(i!=j){
  for(int a=0;a<=1;a++){
   const double *t=allTimes+2*a*N*N;
   if(j<n)incoming[i]=min(incoming[i],t[j*N+i]);
   sym[a][i][j]=.5*(t[i*N+j]+t[j*N+i]);
  }
  if(sym[1][i][j]>0)rho=min(rho,sym[0][i][j]/sym[1][i][j]);
 }
 // An acyclic set of l edges costs at least the sum of the l smallest
 // MST weights. Reuse certificates at all receivers.
 auto less=[](double x,double y){return x<y;};
 double prefix[2][101]={}; // unmodified, degree potential
 for(int version=0;version<2;version++){
  double key[100],cost[100];bool taken[100]={};
  fill(key,key+n,1e30);key[0]=0;
  for(int h=0;h<n;h++){
   int i=-1;
   for(int j=0;j<n;j++)if(!taken[j]&&(i<0||key[j]<key[i]))i=j;
   taken[i]=true;if(h)cost[h-1]=key[i];
   for(int j=0;j<n;j++)if(!taken[j]){
    double x=sym[1][i][j]-(version?treeBest[i]+treeBest[j]:0.);
    key[j]=min(key[j],x);
   }
  }
  sort(cost,cost+n-1,less);
  for(int i=1;i<n;i++)prefix[version][i]=prefix[version][i-1]+cost[i-1];
 }
 double u[100],pot[101]={};
 copy(treeBest,treeBest+n,u);sort(u,u+n,less);
 for(int i=0;i<n;i++)pot[i+1]=pot[i]+u[i];
 double restore=0;for(int i=0;i<n;i++)restore+=2*treeBest[i];
 for(int row=0;row<count;row++){
  const int *z=layouts+4*row;
  double starts[4],ends[4],root[4],cheapest[100],direct[100];
  fill(cheapest,cheapest+n,1e30);fill(direct,direct+n,1e30);
  double in[100],surcharge[4];
  for(int k=0;k<4;k++){
   const int home=n+z[k],a=k/2;
   const double *t=allTimes+k*N*N;
   const double speed=a?1.:1./rho;
   starts[k]=root[k]=1e30;ends[k]=-1e30;
   for(int i=0;i<n;i++){
    const double d=sym[a][i][home];
    if(2*d>(a?9.6:14.4)+1.1e-9)continue;
    const double scaled=d*speed;
    root[k]=min(root[k],2*(scaled-treeBest[i]));
    cheapest[i]=min(cheapest[i],2*(scaled-treeBest[i]));
    direct[i]=min(direct[i],t[home*N+i]);
    starts[k]=min(starts[k],scaled);
    // Antisymmetric part telescopes, even over intermediate battery swaps.
    ends[k]=max(ends[k],speed*(d-t[home*N+i]));
   }
  }
  sort(cheapest,cheapest+n,less);

  double roots[101]={};
  for(int i=0;i<n;i++)roots[i+1]=roots[i]+cheapest[i];
  for(int i=0;i<n;i++)in[i]=min(direct[i],incoming[i]);
  for(int k=0;k<4;k++){
   const int home=n+z[k],a=k/2;
   const double *t=allTimes+k*N*N;
   surcharge[k]=1e30;
   for(int i=0;i<n;i++)if(2*sym[a][i][home]<=(a?9.6:14.4)+1.1e-9)
     surcharge[k]=min(surcharge[k],max(0.,t[home*N+i]-in[i]));
  }
  sort(direct,direct+n,less);sort(in,in+n,less);sort(surcharge,surcharge+4,less);
  double arrival[100];fill(arrival,arrival+n,1e30);
  double lower=1e30;
  for(int mask=1;mask<16;mask++){
   double opening=0,small=1e30,offset=0,modified=0;
   int a=0,b=0;
   for(int k=0;k<4;k++)if(mask&(1<<k)){
    opening+=root[k];small=min(small,root[k]);
    offset+=starts[k]-ends[k];modified+=root[k]/2-ends[k];
    if(k<2)a++;else b++;
   }
   const int m=a+b;if(m>n||opening>=1e20)continue;
   const double rate=a/rho+b;
   // m paths in an open prefix, deleting intermediate depot calls by shortcut.
   for(int r=m;r<=n;r++){
    // r-m internal vertices contribute twice their potential, m endpoints once.
    const double e=prefix[1][r-m]+modified+pot[r]+pot[r-m];
    arrival[r-1]=min(arrival[r-1],max(prefix[0][r-m]+offset,e)/rate);
   }
   // Each of m active aircraft requires at least one rooted sortie.
   // Additional root edges may use any active aircraft.
   const double c=b?min(.015+.07/b,(.015*m+.07)/rate):(.015*m+.07)/rate;
   for(int s=m;s<=n;s++){
    const double x=restore+prefix[1][n-s]+max(roots[s],opening+(s-m)*small);
    if(x>a*14.4/rho+b*9.6+(s-m)*max(a?14.4/rho:0.,b?9.6:0.)+2e-7)continue;
    lower=min(lower,c*x);
   }
  }
  double late=0,now=0,oldLate=0,elapsed=0;
  for(int r=0;r<n;r++){
   elapsed+=in[r];double add=0,old=1e30;
   for(int m=1;m<=4&&m<=r+1;m++){
    add+=surcharge[m-1];old=min(old,(elapsed+add)/m);
   }
   old=max(old,direct[r]);oldLate+=max(0.,old-2);
   now=max(now,max(old,arrival[r]));
   late+=max(0.,now-2);
  }
  // The existing support's direct-only sum never exceeds oldLate;
  // its formula is recovered exactly by the sorted first-leg terms.
  ans[row]=max(ans[row],ans[row]+.07*(late-oldLate)/n-1e-8);
  if(lower<1e20)ans[row]=max(ans[row],lower+.07*late/n-2e-7);
 }
 return ans;
}
