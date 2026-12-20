// Fixed storage for the public 10..100 target, AABB, 12-site family only.
#include "exchange.cpp"
#include "stabilized.cpp"
static double allTimes[4*112*112],localTimes[4*104*104],dual[104],coef[48];
static int homes[4],plan[400];
extern "C" {
double* matrices(){return allTimes;}
int* bases(){return homes;}
int* routes(){return plan;}
double* multipliers(){return dual;}
double* cuts(){return coef;}
double priceWeb(int n,int rounds,int warm){
 return optimize(n,4,12,homes,allTimes,rounds,dual,coef,warm);
}
double searchWeb(int n,int rounds,int seed){
 int N=n+12,M=n+4;
 double limits[]={14.4,14.4,9.6,9.6};
 for(int k=0;k<4;k++)for(int i=0;i<M;i++)for(int j=0;j<M;j++){
  int a=i<n?i:n+homes[i-n],b=j<n?j:n+homes[j-n];
  localTimes[(k*M+i)*M+j]=allTimes[(k*N+a)*N+b];
 }
 if(seed<0){fill(plan,plan+4*n,0);return fleet_mixed(n,4,limits,localTimes,rounds,plan);}
 return ::exchange(n,4,limits,localTimes,seed,rounds,plan);
}
}
// Only header-only STL containers are needed in the single-threaded reactor.
#include <cstdlib>
void *operator new(size_t n){void *p=malloc(n?n:1);if(!p)__builtin_trap();return p;}
void operator delete(void* p) noexcept{free(p);}
void operator delete(void* p,size_t) noexcept{free(p);}
namespace std { inline namespace __1 { void __libcpp_verbose_abort(const char*, ...){__builtin_trap();} } }
#define WEB_ORACLE_ONLY
static int tripleCount;
static double tripleData[16];
extern "C" double* triplesWeb(int count){tripleCount=count;return tripleData;}
#include "elementary.cpp"
#include "web_tree.h"
static unsigned char allowed[100];
static double result[3];
extern "C" unsigned char *maskWeb(){return allowed;}
extern "C" double *statsWeb(){return result;}
extern "C" int elementaryWeb(int n,int k,int cap,double beta){
 int N=n+12;
 for(int i=0;i<=n;i++)for(int j=0;j<=n;j++)
  localTimes[i*(n+1)+j]=allTimes[(k*N+(i==n?n+homes[k]:i))*N+(j==n?n+homes[k]:j)];
 fill(plan,plan+n,0);
 return price(n,cap,localTimes,dual,allowed,k<2?14.4:9.6,.015+beta,plan,result);
}
#include "web_subset.h"
#include "ng_walk.cpp"
extern "C" double ngWeb(int n,int k,double beta){
 // elementaryWeb has populated localTimes for this aircraft. Including
 // forbidden targets relaxes both assignment branches, never restricts them.
 int order[101];
 return ng(n,3,n-1,localTimes,dual,.015+beta,order);
}

// Called immediately after searchWeb on the same matrices and plan.
extern "C" double jointWeb(int n,int seed){
 double limits[]={14.4,14.4,9.6,9.6};
 Exchange p{{{n,4,n+4,0,localTimes,limits}}};
 Exchange::Plan z(4);
 for(int k=0;k<4;k++)for(int i=0;i<n&&plan[k*n+i];i++)z[k].push_back(abs(plan[k*n+i])-1);
 double score=p.score(z);mt19937 rng(seed);
 for(int rep=0;rep<96;rep++){
  int order[]={0,1,2,3};shuffle(order,order+4,rng);
  int m=2+rep%3;
  auto trial=z;Path blocks[4];
  for(int a=0;a<m;a++){
   auto &v=trial[order[a]];
   if(v.empty())continue;
   int len=1+rng()%min(7,(int)v.size()),start=rng()%(v.size()-len+1);
   blocks[a].assign(v.begin()+start,v.begin()+start+len);
   v.erase(v.begin()+start,v.begin()+start+len);
  }
  for(int a=0;a<m;a++){
   int k=order[(a+1)%m];auto &v=trial[k],&b=blocks[a];
   if(b.empty())continue;
   double best=1e60;Path keep;
   for(int f=0;f<2;f++){
    reverse(b.begin(),b.end());
    for(int j=0;j<=int(v.size());j++){
     v.insert(v.begin()+j,b.begin(),b.end());
     auto cost=p.duty(k,v);double value=cost.fee+.07*cost.time;
     if(value<best){best=value;keep=v;}
     v.erase(v.begin()+j,v.begin()+j+b.size());
    }
   }
   v.swap(keep);
  }
  if(p.score(trial)<score-1e-10){
   z.swap(trial);score=p.improve(z);
  }
 }
 fill(plan,plan+4*n,0);
 for(int k=0;k<4;k++)p.duty(k,z[k],plan+k*n);
 return score;
}

extern "C" double batteryWeb(int n,int rounds,int warm){
 return optimizeImpl(true,n,4,12,homes,allTimes,rounds,dual,coef,warm);
}
extern "C" double memoryWeb(int n,int k,double beta,int adaptive){
 int order[101];
 // Reachability and forced returns are valid also for the ng relaxation.
 const int N=n+1;
 const double B=k<2?14.4:9.6;
 for(int i=0;i<n;i++)for(int j=0;j<n;j++)if(i!=j){
   double via=localTimes[i*N+n]+localTimes[n*N+j];
   if(localTimes[n*N+i]+localTimes[i*N+j]+localTimes[j*N+n]>B+1e-8)
     localTimes[i*N+j]=via;
 }
 for(int i=0;i<n;i++)if(!allowed[i])dual[i]=min(dual[i],-.14/n);
 double v=ng(n,4,n-1,localTimes,dual,.015+beta,order);
 result[0]=4;
 if(adaptive&&v< -1e-7){
  bool seen[100]={};int repeats=0;
  for(int i=1;i<=order[0];i++){int j=order[i];repeats+=seen[j];seen[j]=true;}
  if(repeats){
   int width=repeats>=4?6:5;result[0]=width;
   v=max(v,ng(n,width,n-1,localTimes,dual,.015+beta,order));
  }
 }
 return v;
}
