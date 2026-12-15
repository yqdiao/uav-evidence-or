// Independent of the fleet heuristic: exhaustive nondominated subset DP
// for 10 targets, 2..4 aircraft. Airborne reserve is replayed at each restart.
#define WINDTRACE_DUTIES_ONLY
#include "duty_dp.cpp"
#undef WINDTRACE_DUTIES_ONLY
#include <stdexcept>
struct Pair {
  double last,fee;
};
using Frontier=std::vector<Pair>;
using Schedule=std::vector<Frontier>;
static void add(Frontier& a,double t,double fee){
  for(const Pair &p:a)if(p.last<=t && p.fee<=fee)return;
  a.erase(std::remove_if(a.begin(),a.end(),[&](const Pair &p){return t<=p.last && fee<=p.fee;}),a.end());
  a.push_back({t,fee});
}
static Schedule merge(int n,const Schedule& a,const Schedule& b){
  Schedule out(1<<n);
  for(int mask=0;mask<(1<<n);mask++)for(int p=mask;;p=(p-1)&mask){
     for(const auto &x:a[p])for(const auto& y:b[mask^p])
       add(out[mask],std::max(x.last,y.last),x.fee+y.fee);
     if(p==0)break;
  }
  return out;
}
static double join(int n,const Schedule& a,const Schedule& b){
  double best=1e30;
  for(int p=0;p<(1<<n);p++)for(auto& x:a[p])for(auto& y:b[((1<<n)-1)^p])
    best=std::min(best,.07*std::max(x.last,y.last)+x.fee+y.fee);
  return best;
}
int main(){
  int n,m,q;
  std::cout<<std::setprecision(17);
  while(std::cin>>n>>m>>q){
    if(n<1||n>10||m<2||m>8||q<1)return 1;
    double a[18][18]{};
    for(int i=0;i<n+m;i++)for(int j=0;j<n+m;j++)
      if(!(std::cin>>a[i][j])||!std::isfinite(a[i][j])||a[i][j]<0)return 2;
    Schedule one[8],pair[8][8];
    for(int k=0;k<m;k++){
      double d[14][14]{};
      for(int i=0;i<=n;i++)for(int j=0;j<=n;j++)d[i][j]=a[i==n?n+k:i][j==n?n+k:j];
      auto b=duties(n,n,14.4,d);
      one[k].resize(1<<n);
      for(int i=0;i<(1<<n);i++)for(auto& lab:b[i])add(one[k][i],lab.time,.015*lab.time+.07*lab.tardy/n);
    }
    auto get=[&](int i,int j)->Schedule&{
      auto& b=pair[i][j];
      if(b.empty())b=merge(n,one[i],one[j]);
      return b;
    };
    for(int r=0;r<q;r++){
      int k,v[4];if(!(std::cin>>k)||k<2||k>4)return 3;
      for(int j=0;j<k;j++)if(!(std::cin>>v[j])||v[j]<0||v[j]>=m)return 4;
      double val= k==2?join(n,one[v[0]],one[v[1]]):
        k==3?join(n,get(v[0],v[1]),one[v[2]]):join(n,get(v[0],v[1]),get(v[2],v[3]));
      std::cout<<val<<' ';
    }
    std::cout<<'\n';
  }
  return 0;
}
