// Exact elementary pricing if exhausted. Otherwise report a safe frontier bound.
// Labels visit each target at most once. Negative IDs mark a new sortie.
// All times are minutes. The suffix relaxation allows repetitions but no immediate reversal.
#include <vector>
#include <cmath>
#include <algorithm>
#include <limits>
using namespace std;
namespace {
struct SuffixCost{
 double best=1e60, second=1e60; int next=-1;
 void push(double x,int j){if(x<best){second=best;best=x;next=j;}else if(x<second)second=x;}
};
struct Price{
 int n,budget;
 const double *t,*dual;
 const unsigned char *allowed;
 double B,a,q;
 vector<SuffixCost> memo;
 vector<int> path,choice;
 vector<unsigned char> used;
 int seen=0;
 double best=0,live=1e60;
 const double *triples=nullptr;
 int cutCount=0;
 double arc(int i,int j)const{return t[i*(n+1)+j];}
 struct Step{double bound,cost,arrival,spent;int target;};
 double suffix(int prev,int i)const{
   auto &v=memo[i];return prev!=n&&v.next==prev?v.second:v.best;
 }
 void expand(int last,double time,double spent,double cost){
   double back=cost+a*arc(last,n);
   if(back<best){best=back;choice=path;}
   vector<Step> options;
   for(int i=0;i<n;i++)if(!used[i]&&allowed[i]){
     for(int reset=0;reset<=(last==n?0:1);reset++){
       double leg=reset?arc(last,n)+arc(n,i):arc(last,i);
       double s=reset?arc(n,i):spent+leg;
       if(s+arc(i,n)>B+1e-9)continue;
       double arr=time+leg;
       double c=cost+a*leg+q*max(0.,arr-2)-dual[i];
       // Charge each triple once on entering its second distinct member.
       // The suffix bound safely omits all nonnegative future charges.
       for(int b=0;b<cutCount;b++){
        auto v=triples+4*b;
        if(v[0]==i||v[1]==i||v[2]==i)
         if(used[int(v[0])]+used[int(v[1])]+used[int(v[2])]==1)c+=v[3];
       }
       // Memoized suffix ignores capacity. Further lateness is nonnegative.
       double low=c+suffix(last,i);
       if(low<best-1e-10)options.push_back({low,c,arr,s,reset||last==n?-i-1:i+1});
     }
   }
   sort(options.begin(),options.end(),[](const Step &l,const Step &r){return l.bound<r.bound;});
   for(auto x:options){
     if(x.bound>=best-1e-10)break;
     if(seen>=budget){live=min(live,x.bound);break;}
     int i=abs(x.target)-1;seen++;
     used[i]=1;path.push_back(x.target);
     expand(i,x.arrival,x.spent,x.cost);
     used[i]=0;path.pop_back();
   }
 }
 // lower envelope across all remaining path lengths at start time zero.
 void build(){
    vector<SuffixCost> before(n),current(n);
    for(int i=0;i<n;i++)memo[i].push(a*arc(i,n),n);
    // For each next target, minimize over suffix lengths. Store just two distinct next indices.
    vector<double> dest(n*n,1e60);
    for(int r=1;r<n;r++){
       for(int i=0;i<n;i++){
          current[i]=SuffixCost{};
          if(!allowed[i])continue;
          for(int j=0;j<n;j++)if(i!=j&&allowed[j]){
             double rest=r==1?a*arc(j,n):(before[j].next==i?before[j].second:before[j].best);
             double v=(a+q*r)*arc(i,j)-dual[j]-2*q+rest;
             current[i].push(v,j);
             dest[i*n+j]=min(dest[i*n+j],v);
          }
       }
       before.swap(current);
    }
    for(int i=0;i<n;i++)for(int j=0;j<n;j++)memo[i].push(dest[i*n+j],j);
 }
};
}
extern "C" int price(int n,int budget,const double *t,const double *dual,const unsigned char *allowed,double B,double a,int *out,double *ret){
 Price p{n,budget,t,dual,allowed,B,a,.07/n,vector<SuffixCost>(n),{},{},vector<unsigned char>(n)};
#ifdef WEB_ORACLE_ONLY
 p.triples=tripleData;p.cutCount=tripleCount;
#endif
 p.build();p.expand(n,0,0,0);
 copy(p.choice.begin(),p.choice.end(),out);
 ret[0]=p.best;ret[1]=min(p.live,p.best)-1e-9;ret[2]=p.seen;
 return p.live>=p.best-1e-10;
}

#ifndef WEB_ORACLE_ONLY
#include "duty_bound.cpp"
#include "fleet_search.cpp"
#endif
