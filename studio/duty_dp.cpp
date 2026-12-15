// Exact subset DP for the two-homogeneous-drone paper specialization.
// Input is numeric only: n, usable minutes, then (n+3)^2 arc times.
#include <algorithm>
#include <array>
#include <cmath>
#include <iomanip>
#include <iostream>
#include <limits>
#include <vector>

struct Label {
    double time, used, tardy;
    std::array<int, 11> path{};
    int length=0;
};
using Bucket=std::vector<Label>;
using Closed=std::vector<Bucket>;

static bool dominates(const Label& a,const Label& b) {
    return a.time<=b.time && a.used<=b.used && a.tardy<=b.tardy;
}
static void insert(Bucket& bucket,const Label& x) {
    for(const auto& y:bucket) if(dominates(y,x))return;
    bucket.erase(std::remove_if(bucket.begin(),bucket.end(),
                 [&](const Label& y){return dominates(x,y);}),bucket.end());
    bucket.push_back(x);
}
static Closed duties(int n,int h,double limit,const double d[][14]) {
    const int count=1<<n;
    std::vector<Bucket> dp(n*count);
    Closed complete(count);
    complete[0].push_back({0,0,0});
    for(int mask=0;mask<count;mask++) {
        for(int i=0;i<n;i++) if(mask&(1<<i)) {
            auto& b=dp[mask*n+i];
            for(const auto& p:b) {
                Label back=p;
                back.time+=d[i][h];back.used=0;
                insert(complete[mask],back);
                for(int j=0;j<n;j++) if(!(mask&(1<<j))) {
                    if(p.used+d[i][j]+d[j][h]>limit+1e-9)continue;
                    Label x=p;
                    x.time+=d[i][j];x.used+=d[i][j];
                    x.tardy+=std::max(0.,x.time-2.);
                    x.path[x.length++]=j+1;
                    insert(dp[(mask|(1<<j))*n+j],x);
                }
            }
            Bucket().swap(b);
        }
        // Every preceding duty at home has the same full battery.
        for(const auto& p:complete[mask]) {
            for(int j=0;j<n;j++) if(!(mask&(1<<j))) {
                if(d[h][j]+d[j][h]>limit+1e-9)continue;
                Label x=p;x.time+=d[h][j];x.used=d[h][j];
                x.tardy+=std::max(0.,x.time-2.);
                x.path[x.length++]=-j-1; // new sortie
                insert(dp[(mask|(1<<j))*n+j],x);
            }
        }
    }
    return complete;
}
#ifndef WINDTRACE_DUTIES_ONLY
int main() {
    int n=0;
    double limit=0,d[14][14]{};
    std::cout<<std::setprecision(17);
    while(std::cin>>n>>limit) {
        if(n<1||n>11||limit<=0)return 2;
        for(int i=0;i<n+3;i++)for(int j=0;j<n+3;j++)
            if(!(std::cin>>d[i][j])||!std::isfinite(d[i][j])||d[i][j]<0)return 3;
        Closed sets[3];
        for(int k=0;k<3;k++)sets[k]=duties(n,n+k,limit,d);
        for(int a=0;a<3;a++)for(int b=a+1;b<3;b++) {
            Label x{},y{};
            double opt=std::numeric_limits<double>::infinity();
            for(int mask=0;mask<(1<<n);mask++)
                for(auto& p:sets[a][mask])for(auto& q:sets[b][((1<<n)-1)^mask]) {
                    double loss=.07*(std::max(p.time,q.time)+(p.tardy+q.tardy)/n)+.015*(p.time+q.time);
                    if(loss<opt){opt=loss;x=p;y=q;}
                }
            std::cout<<a<<" "<<b<<" "<<opt;
            for(auto& p:{x,y}) {
                std::cout<<" "<<p.length;
                for(int j=0;j<p.length;j++)std::cout<<" "<<p.path[j];
            }
            std::cout<<"\n";
        }
        std::cout<<std::flush;
    }
}
#endif
