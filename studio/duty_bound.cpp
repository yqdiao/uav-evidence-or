// Relax each drone to a non-backtracking walk of at most n visits.
// Lagrange multipliers for exact coverage, simplex weights for makespan.
// Late >= arrival - 2. Battery resets shortcut by the triangle inequality.
#include <algorithm>
#include <cmath>
#include <vector>
#include <limits>
using std::vector;
namespace {
struct State { double a=1e75,b=1e75; int i=-1,j=-1;
 void push(double val,int next) {
  if(val<a){ b=a;j=i;a=val;i=next; }
  else if(val<b){b=val;j=next;}
 }
};
}
static double bound_impl(int n,int m,const double *d,const unsigned char* ok,int rounds,double initial,double *saved, int multi) {
 int stride=n+m;
 vector<double> pi(n), direction(n), nearest(n), load(m), weights(m,.07/m);
 vector<int> count(n);
 vector<State> states(n*n);
 const double q=.07/n;
 for(int i=0;i<n;i++){
   double f=1e70;
   for(int j=0;j<stride;j++)if(j!=i)f=std::min(f,d[j*stride+i]);
   nearest[i]=f;
 }
 double best=-1e70;
 for(int i=0;i<n;i++)pi[i]=(.015+.07/m+.035/m)*nearest[i];
 for(int it=0;it<rounds;it++){
   double value=0;for(double v:pi)value+=v;
   std::fill(count.begin(),count.end(),0);std::fill(load.begin(),load.end(),0);
   for(int k=0;k<m;k++){
     const double *dist=d+(multi?k*stride*stride:0);
     int home=n+k; const double a=.015+weights[k];
     double v=0;int first=-1,L=0;
     for(int r=1;r<=n;r++){
       State* s=states.data()+(r-1)*n;
       for(int i=0;i<n;i++){
         s[i]=State();
         if(!ok[k*n+i])continue;
         if(r==1)s[i].push(a*dist[i*stride+home],home);
         else {
           auto prev=s-n;
           const double coef=a+(r-1)*q;
           for(int j=0;j<n;j++)if(i!=j){
             const auto &x=prev[j];
             s[i].push(coef*dist[i*stride+j]+(x.i==i?x.b:x.a),j);
           }
         }
         s[i].a-=pi[i]+2*q;s[i].b-=pi[i]+2*q;
         double test=(a+r*q)*dist[home*stride+i]+s[i].a;
         if(test<v){v=test;first=i;L=r;}
       }
     }
     value+=v;int prev=home;
     for(int r=L;r>0;r--){
       count[first]++;load[k]+=dist[prev*stride+first];
       const auto &s=states[(r-1)*n+first];
       int next=r==1?home:(s.i==prev?s.j:s.i);
       prev=first;first=next;
     }
     load[k]+=dist[prev*stride+home];
   }
   if(value>best){
     best=value;
     std::copy(pi.begin(),pi.end(),saved);std::copy(weights.begin(),weights.end(),saved+n);
   }
   double g2=0;
   for(int i=0;i<n;i++){double g=1-count[i]; g2+=g*g;}
   double avg=0;for(auto t:load)avg+=t/m;
   double scale=.4*n/std::max(.25,initial/.07);scale=std::min(scale,1.);
   for(auto v:load)g2+=scale*scale*(v-avg)*(v-avg);
   if(g2<1e-14)break;
   double step=(.65*(1.-double(it)/rounds)+.03)*std::max(1e-8,initial-value)/g2;
   for(int i=0;i<n;i++)pi[i]+=step*(1-count[i]);
   for(int i=0;i<m;i++)weights[i]+=step*scale*scale*(load[i]-avg);
   vector<double> sorted=weights;std::sort(sorted.rbegin(),sorted.rend());
   double sum=0,theta=0;
   for(int i=0;i<m;i++){
     sum+=sorted[i];double cut=(sum-.07)/(i+1);
     if(sorted[i]>cut)theta=cut;
   }
   for(double& v:weights)v=std::max(0.,v-theta);
 }
 return best;
}

extern "C" double lower(int n,int m,const double *d,const unsigned char* ok,int rounds,double initial,double *saved){
 return bound_impl(n,m,d,ok,rounds,initial,saved,0);
}
extern "C" double lower_mixed(int n,int m,const double *d,const unsigned char* ok,int rounds,double initial,double *saved){
 return bound_impl(n,m,d,ok,rounds,initial,saved,1);
}
