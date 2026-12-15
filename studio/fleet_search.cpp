// Fixed homes. Greedy parallel dispatch, then exact best-improvement moves
// within the nearest-insertion relocate and short reversal neighbourhoods.
// Battery splits are greedy. All returned routes are independently replayed.
#include <vector>
#include <limits>
#include <cmath>
#include <algorithm>
#include <numeric>
using namespace std;
using Path=vector<int>;
struct Cost {double time=0,fee=0;};
struct Problem {
 int n,m,N;
 double B;
 const double *d;
 double t(int i,int j)const{return d[i*N+j];}
 Cost duty(int k,const Path& order, int* output=nullptr)const {
   int h=n+k,prev=h;
   double now=0,used=0,late=0;
   for(int a:order){
     if(t(h,a)+t(a,h)>B+1.e-9)return {1e30,1e30};
     if(used+t(prev,a)+t(a,h)>B+1.e-9){
        now+=t(prev,h);prev=h;used=0;
     }
     if(output)*output++=prev==h?-(a+1):a+1;
     double leg=t(prev,a);used+=leg;now+=leg;prev=a;
     late+=max(0.,now-2.);
   }
   now+=t(prev,h);
   return {now,.015*now+.07*late/n};
 }
 double total(const vector<Cost>& s)const{
   double f=0,last=0;
   for(auto x:s){last=max(last,x.time);f+=x.fee;}
   return f+.07*last;
 }
 vector<Path> start(double weight)const{
   vector<Path> a(m);
   vector<double> free(m),used(m);
   vector<int> last(m);
   iota(last.begin(),last.end(),n);
   vector<bool> done(n,false);
   for(int step=0;step<n;step++){
     double best=1e50;int ii=-1,kk=-1;bool reset=false;
     for(int k=0;k<m;k++){
       int h=n+k;
       for(int i=0;i<n;i++)if(!done[i]&&t(h,i)+t(i,h)<=B+1.e-9){
         bool r=used[k]+t(last[k],i)+t(i,h)>B+1.e-9;
         double leg=r?t(last[k],h)+t(h,i):t(last[k],i);
         double score=leg+weight*free[k]+.1*t(i,h);
         if(score<best){best=score;kk=k;ii=i;reset=r;}
       }
     }
     if(kk<0)return {};
     if(reset){free[kk]+=t(last[kk],n+kk);last[kk]=n+kk;used[kk]=0;}
     free[kk]+=t(last[kk],ii);used[kk]+=t(last[kk],ii);
     a[kk].push_back(ii);last[kk]=ii;done[ii]=true;
   }
   return a;
 }
 double solve(int rounds,int* output)const{
   vector<Path> a;
   vector<Cost> costs(m);
   double best=1.e50;
   for(double w:{0.,.12,.5,1.}){
     auto b=start(w);if(b.empty())return -1;
     vector<Cost> scores(m);
     for(int k=0;k<m;k++)scores[k]=duty(k,b[k]);
     double v=total(scores);
     if(v<best){best=v;costs=scores;a=b;}
   }
   for(int step=0;step<rounds;step++){
     double before=best;auto changed=a;
     for(int k=0;k<m;k++){
       int len=a[k].size();
       Path v=a[k];auto old=costs[k];
       for(int i=0;i<len;i++){
         for(int j=i+2;j<=min(i+12,len);j++){
           reverse(v.begin()+i,v.begin()+j);
           costs[k]=duty(k,v);
           double f=total(costs);
           if(f<best-1.e-10){best=f;changed=a;changed[k]=v;}
           reverse(v.begin()+i,v.begin()+j);
         }
         int x=a[k][i];
         v.erase(v.begin()+i);costs[k]=duty(k,v);
         for(int l=0;l<m;l++)if(l!=k){
           auto old2=costs[l];Path w=a[l];int h=n+l;
           double added=1.e30;int pos=-1;
           for(int j=0;j<=int(w.size());j++){
              int p=j?w[j-1]:h,q=j==int(w.size())?h:w[j];
              double delta=t(p,x)+t(x,q)-t(p,q);
              if(delta<added){added=delta;pos=j;}
           }
           w.insert(w.begin()+pos,x);costs[l]=duty(l,w);
           double f=total(costs);
           if(f<best-1.e-10){best=f;changed=a;changed[k]=v;changed[l]=w;}
           costs[l]=old2;
         }
         v.insert(v.begin()+i,x);costs[k]=old;
       }
     }
     if(best>=before-1.e-10)break;
     a=changed;
     for(int k=0;k<m;k++)costs[k]=duty(k,a[k]);
   }
   for(int k=0;k<m;k++)duty(k,a[k],output+k*n);
   return best;
 }
};
extern "C" double fleet(int n,int m,double limit,const double* d,int rounds,int* out){
  return Problem{n,m,n+m,limit,d}.solve(rounds,out);
}
