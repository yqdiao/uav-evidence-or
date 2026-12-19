// Backward ng relaxation. Labels are sorted by cost, masks use local neighbour bits.
// For distant successors only the cheapest unrestricted transition can survive.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
struct Node6 {double v; unsigned mask; int next,idx;};
extern "C" double memory6(int n,int width,const double *d,const double *u,double a,int *path){
 const int N=n+1;
 const double q=.07/n;
 vector<unsigned> bit(n*n);
 vector<vector<int>> near(n),far(n);
 for(int i=0;i<n;i++){
    vector<int> ord;
    for(int j=0;j<n;j++)if(i!=j)ord.push_back(j);
    sort(ord.begin(),ord.end(),[&](int j,int k){return d[i*N+j]<d[i*N+k];});
    bit[i*n+i]=1;
    for(int j:ord)if(int(near[i].size())<width){
        bit[i*n+j]=2u<<near[i].size();near[i].push_back(j);
    }
 }
 for(int i=0;i<n;i++)for(int j=0;j<n;j++)if(i!=j && !bit[i*n+j])far[i].push_back(j);
 vector<vector<Node6>> table(n*n);
 vector<Node6> cand;
 int root=-1,L=0;double best=0;
 for(int r=1;r<=n;r++)for(int i=0;i<n;i++){
    auto &row=table[(r-1)*n+i];
    if(r==1)row.push_back({a*d[i*N+n],1,-1,0});
    else {
        const double c=a+(r-1)*q;
        cand.clear();
        // Even a distant j may remember a node in N_i. Drop that memory
        // only on distant transitions: this enlarges the feasible walk set.
        Node6 cheap{1.e40,1,-1,0};
        for(int j:far[i]){
            auto &prev=table[(r-2)*n+j];
            for(int h=0;h<int(prev.size());h++){
                if(prev[h].mask&bit[j*n+i])continue;
                double v=prev[h].v+c*d[i*N+j];
                if(v<cheap.v)cheap={v,1,j,h};
                break;
            }
        }
        if(cheap.next!=-1)cand.push_back(cheap);
        for(int j:near[i]){
            auto &prev=table[(r-2)*n+j];
            for(int h=0;h<int(prev.size());h++){
                auto l=prev[h];double v=l.v+c*d[i*N+j];
                if(v>=cheap.v)break;
                if(l.mask&bit[j*n+i])continue;
                unsigned mask=1|bit[i*n+j],bits=l.mask>>1;
                while(bits){mask|=bit[i*n+near[j][__builtin_ctz(bits)]];bits&=bits-1;}
                cand.push_back({v,mask,j,h});
                if(mask==(1|bit[i*n+j]))break;
            }
        }
        sort(cand.begin(),cand.end(),[](auto &x,auto &y){return x.v<y.v;});
        for(auto x:cand){
            bool skip=false;for(auto y:row)if((y.mask&x.mask)==y.mask){skip=true;break;}
            if(!skip)row.push_back(x);
        }
    }
    for(auto &x:row)x.v-=u[i]+2*q;
    if(!row.empty()){
        double v=row.front().v+(a+r*q)*d[n*N+i]+q*max(0.,2.-d[n*N+i]);
        if(v<best){best=v;root=i;L=r;}
    }
 }
 int h=0;path[0]=L;
 for(int r=L;r>0;r--){
    path[L-r+1]=root;auto x=table[(r-1)*n+root][h];h=x.idx;root=x.next;
 }
 return best;
}
