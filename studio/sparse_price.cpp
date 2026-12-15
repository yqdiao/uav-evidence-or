// Forward labels for elementary pricing. Keep all nondominated prefixes per
// (last, visited mask). The remaining rewards and return are bounded separately.
#include <cmath>
#include <algorithm>
#include <vector>
#include <unordered_map>
#include <cstdint>
using namespace std;
namespace {
struct Item {double t,spent,c;};
struct Next {double low;int node;bool reset;Item label;};
struct Oracle{
 int n,budget;
 const double *d,*pi;
 const unsigned char *ok;
 double B,a,q;
 int seen=0;
 double best=0,live=1e70;
 vector<int> path,order;
 unordered_map<uint64_t,vector<Item>> cache;
 vector<double> enter;
 double arc(int i,int j)const{return d[i*(n+1)+j];}
 double lower(int i,uint64_t visited,Item p)const{
   double value=p.c;
   // Every future visit needs one incoming leg. The last return can be
   // charged via a telescoping home potential.
   double slack=0.;
   for(int j=0;j<n;j++)if(ok[j] && !(visited>>j&1)){
      double late=q*max(0.,p.t+arc(i,j)-2.);
      value+=min(0.,a*enter[j]+late-pi[j]);
      slack+=min(0.,late-pi[j]);
   }
   double back=arc(i,n);
   for(int j=0;j<n;j++)if(ok[j] && !(visited>>j&1))back=min(back,arc(j,n));
   return max(value+a*back,p.c+a*arc(i,n)+slack);
 }
 void visit(int i,uint64_t visited,Item p){
    double score=p.c+a*arc(i,n);
    if(score<best){best=score;order=path;}
    if(i<n){
       auto &bucket=cache[(visited<<6)+i];
       for(const auto &x:bucket)if(x.t<=p.t && x.spent<=p.spent && x.c<=p.c)return;
       bucket.erase(remove_if(bucket.begin(),bucket.end(),[&](Item x){return p.t<=x.t && p.spent<=x.spent && p.c<=x.c;}),bucket.end());
       bucket.push_back(p);
    }
    vector<Next> cand;
    for(int j=0;j<n;j++)if(ok[j] && !(visited>>j&1)){
       for(int r=0;r<=(i==n?0:1);r++){
          double dt=r?arc(i,n)+arc(n,j):arc(i,j);
          double used=r?arc(n,j):p.spent+dt;
          if(used+arc(j,n)>B+1.e-9)continue;
          double tm=p.t+dt;
          Item x{tm,used,p.c+a*dt+q*max(tm-2.,0.)-pi[j]};
          double lb=lower(j,visited|(1ULL<<j),x);
          if(lb<best-1.e-10)cand.push_back({lb,j,r!=0||i==n,x});
       }
    }
    sort(cand.begin(),cand.end(),[](Next x,Next y){return x.low<y.low;});
    for(auto &c:cand){
       if(c.low>=best-1e-10)break;
       if(seen>=budget){live=min(live,c.low);break;}
       ++seen;path.push_back(c.reset?-c.node-1:c.node+1);
       visit(c.node,visited|(1ULL<<c.node),c.label);
       path.pop_back();
    }
 }
};
}
extern "C" int price(int n,int limit,const double *t,const double *dual,const unsigned char *allow,double B,double a,int *out,double *ret){
 if(n>58)return -1;
 Oracle s{n,limit,t,dual,allow,B,a,.07/n};
 for(int j=0;j<n;j++){
   double v=s.arc(n,j);
   for(int i=0;i<n;i++)if(i!=j && allow[i])v=min(v,s.arc(i,j));
   s.enter.push_back(v);
 }
 s.visit(n,0,{0.,0.,0.});
 copy(s.order.begin(),s.order.end(),out);
 ret[0]=s.best;ret[1]=min(s.best,s.live)-1.e-9;ret[2]=s.seen;
 return s.live>=s.best-1e-10;
}
