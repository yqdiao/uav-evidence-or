// Enumerate all reduced-cost-eligible elementary duties. Search marked incomplete
// on a label limit; in that event only primal combinations can improve the answer.
#include "labels.cpp"
#include <array>
struct Duty {
    uint64_t mask;
    double fee,tm,red;
    vector<int> seq;
};
struct Collect : Price {
    double cutoff;
    bool complete=true;
    vector<Duty> pool;
    void dfs(int last,double t,double b,double c){
        if(++seen>budget){complete=false;return;}
        double time=t+arc(last,n),v=c+a*arc(last,n);
        if(last<n){
            auto &L=labels[Key{mask[0],0,last}];
            for(auto &x:L)if(x.t<=t&&x.b<=b&&x.c-(a-.015)*x.t<=c-(a-.015)*t)return;
            L.erase(remove_if(L.begin(),L.end(),[&](Label x){return t<=x.t&&b<=x.b&&c-(a-.015)*t<=x.c-(a-.015)*x.t;}),L.end());
            L.push_back({t,b,c});
        }
        if(v<=cutoff+1e-9){
            double fee=v-(a-.015)*time;
            for(auto j:path)fee+=pi[abs(j)-1];
            pool.push_back({mask[0],fee,time,v,path});
        }
        vector<Move> moves;
        for(int i=0;i<n;i++)if(!used[i]){
            for(int reset=0;reset<=(last!=n);reset++){
                double leg=reset?arc(last,n)+arc(n,i):arc(last,i);
                double u=reset?arc(n,i):b+leg;
                if(u+arc(i,n)>B+1e-9)continue;
                double time=t+leg,cost=c+a*leg+q*max(time-2.,0.)-pi[i];
                double lb=cost+suffix(last,i,time);
                if(lb<=cutoff+1e-9)moves.push_back({lb,cost,time,u,(reset||last==n)?-i-1:i+1});
            }
        }
        sort(moves.begin(),moves.end(),[](Move x,Move y){return x.lb<y.lb;});
        for(auto x:moves){
            if(!complete)break;
            int i=abs(x.visit)-1;used[i]=1;path.push_back(x.visit);
            mask[0]|=1ULL<<i;
            dfs(i,x.t,x.used,x.c);
            mask[0]^=1ULL<<i;
            path.pop_back();used[i]=0;
        }
    }
};
extern "C" int join3(int n,int lim,const double*d,const double*B,const double*u,const double*low,double target,int*out,double*info){
    if(n>60)return -1;
    // The original pass has a fixed pair budget. Enable the stronger
    // mask frontier only for the second, deeper pass (negative flag).
    bool frontier=lim<0;
    lim=abs(lim);
    double base=low[0]+low[1]+low[2];
    for(int i=0;i<n;i++)base+=u[i];
    vector<unsigned char> all(n,1);
    array<vector<Duty>,3> cols;
    bool done=true;
    for(int k=0;k<3;k++){
        Collect p{{n,lim,d+k*(n+1)*(n+1),u,all.data(),B[k],.015+u[n+k],.07/n}};
        p.prepare();p.cutoff=target-base+low[k]+1e-7;
        p.dfs(n,0,0,0);
        done=done&&p.complete;info[k]=p.seen;info[k+3]=p.pool.size();
        // A truncated pool cannot certify the three-aircraft threshold.
        if(!done)return 0;
        if(!frontier){cols[k].swap(p.pool);continue;}
        // For a fixed covered set the joint objective depends only on fee and
        // duration. Keep the efficient frontier across all last vertices.
        sort(p.pool.begin(),p.pool.end(),[](const Duty &x,const Duty &y){
            return x.mask!=y.mask ? x.mask<y.mask : x.tm!=y.tm ? x.tm<y.tm : x.fee<y.fee;
        });
        double minfee=1e40;
        for(auto &r:p.pool){
            if(cols[k].empty() || cols[k].back().mask!=r.mask)minfee=1e40;
            if(r.fee>=minfee)continue;
            minfee=r.fee;cols[k].push_back(std::move(r));
        }
        sort(cols[k].begin(),cols[k].end(),[](const Duty &x,const Duty &y){return x.red<y.red;});
    }
    array<int,3> ids{0,1,2};
    sort(ids.begin(),ids.end(),[&](int i,int j){return cols[i].size()<cols[j].size();});
    unordered_map<uint64_t,vector<Duty*>> dest;
    for(auto &p:cols[ids[2]])dest[p.mask].push_back(&p);
    double best=target;
    uint64_t full=(1ULL<<n)-1;
    int pairs=0;
    for(auto &x:cols[ids[0]])for(auto &y:cols[ids[1]]){
        if(frontier && x.red-low[ids[0]]+y.red-low[ids[1]]>best-base+1.e-7)break;
        if(++pairs>(frontier?18000000:3000000))return 0;
        if(x.mask&y.mask)continue;
        auto it=dest.find(full^x.mask^y.mask);
        if(it==dest.end())continue;
        for(auto z:it->second){
            double cost=x.fee+y.fee+z->fee+.07*max({x.tm,y.tm,z->tm});
            if(cost<best){
                best=cost;fill(out,out+n*3,0);
                array<Duty*,3> sol{&x,&y,z};
                for(int k=0;k<3;k++)copy(sol[k]->seq.begin(),sol[k]->seq.end(),out+n*ids[k]);
            }
        }
    }
    info[6]=best;
    return 1;
}
