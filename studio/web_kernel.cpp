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
