// Backward ng-route pricing. All arcs are used for certification.
#include <algorithm>
#include <numeric>
#include <cmath>
#include <vector>
#include <cstdint>
using namespace std;
struct Label4 { double val; unsigned mask; int next,idx; };
extern "C" double ng(int n,int width,int arcs,const double *d,const double *pi,double a,int *out){
 const int N=n+1;
 const double q=.07/n;
 vector<vector<int>> adj(n);
 vector<unsigned> bit(n*n);
 for(int i=0;i<n;i++){
    for(int j=0;j<n;j++)if(i!=j)adj[i].push_back(j);
    sort(adj[i].begin(),adj[i].end(),[&](int j,int l){return d[i*N+j]<d[i*N+l];});
    bit[i*n+i]=1;
    for(int k=0;k<min(width,n-1);k++)bit[i*n+adj[i][k]]=2u<<k;
 }
 vector<vector<Label4>> table(n*n);
 double best=0;int initial=-1,len=0;
 vector<Label4> cand;
 for(int r=1;r<=n;r++){
   for(int i=0;i<n;i++){
     auto &row=table[(r-1)*n+i];cand.clear();
     if(r==1)cand.push_back({a*d[i*N+n],1,-1,0});
     else for(int h=0;h<min(arcs,n-1);h++){
       int j=adj[i][h];auto &prev=table[(r-2)*n+j];
       int ix=0;
       for(auto &l:prev){
         int id=ix++;
         if(l.mask&bit[j*n+i])continue;
         unsigned mask=1|bit[i*n+j];
         for(int k=0;k<min(width,n-1);k++)if(l.mask&(2u<<k))mask|=bit[i*n+adj[j][k]];
         cand.push_back({l.val+(a+(r-1)*q)*d[i*N+j],mask,j,id});
         if(mask==1)break;
       }
     }
     sort(cand.begin(),cand.end(),[](auto &x,auto &y){return x.val<y.val;});
     for(auto l:cand){
       bool skip=false;
       for(auto &z:row)if((l.mask&z.mask)==z.mask){skip=true;break;}
       if(skip)continue;
       l.val-=pi[i]+2*q;row.push_back(l);
       if(l.mask==1)break;
     }
     if(!row.empty()){
       double v=(a+r*q)*d[n*N+i]+row[0].val+q*max(0.,2.-d[n*N+i]);
       if(v<best){best=v;initial=i;len=r;}
     }
   }
 }
 int j=initial,id=0;out[0]=len;
 for(int r=len;r>0;r--){
   out[len-r+1]=j;auto x=table[(r-1)*n+j][id];id=x.idx;j=x.next;
 }
 return best;
}
