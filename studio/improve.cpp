// Search for better incumbent columns. Every change is scored with full returns.
// No value obtained here is used as a lower bound.
#include "fleet_search.cpp"
#include <random>
struct Improve : Problem {
 using Plan=vector<Path>;
 double score(const Plan& z)const{
   vector<Cost> s;
   for(int k=0;k<m;k++)s.push_back(duty(k,z[k]));
   return total(s);
 }
 double improve(Plan& z)const{
   vector<Cost> c(m);
   for(int k=0;k<m;k++)c[k]=duty(k,z[k]);
   double best=total(c),before=best;Plan next;
   auto check=[&](int k,int l){
     auto a=c[k],b=c[l];
     c[k]=duty(k,z[k]);
     if(k!=l)c[l]=duty(l,z[l]);
     double f=total(c);
     if(f<best-1.e-10){best=f;next=z;}
     c[k]=a;c[l]=b;
   };
   for(int k=0;k<m;k++){
     auto& x=z[k];
     for(int i=0;i<int(x.size());i++){
       for(int j=i+2;j<=int(x.size());j++){
         reverse(x.begin()+i,x.begin()+j);check(k,k);reverse(x.begin()+i,x.begin()+j);
       }
       for(int l=k+1;l<m;l++)for(int &v:z[l]){
         swap(x[i],v);check(k,l);swap(x[i],v);
       }
       for(int len=1;len<=min(3,int(x.size())-i);len++){
         Path block(x.begin()+i,x.begin()+i+len);
         x.erase(x.begin()+i,x.begin()+i+len);
         for(int l=0;l<m;l++){
           auto &y=z[l];
           int h=n+l,pos=0;double low=1.e50;
           for(int j=0;j<=int(y.size());j++){
             int p=j?y[j-1]:h,q=j==int(y.size())?h:y[j];
             double d=t(l,p,block.front())+t(l,block.back(),q)-t(l,p,q);
             if(d<low){low=d;pos=j;}
           }
           y.insert(y.begin()+pos,block.begin(),block.end());
           check(k,l);y.erase(y.begin()+pos,y.begin()+pos+len);
         }
         x.insert(x.begin()+i,block.begin(),block.end());
       }
     }
   }
   if(best<before)z=next;
   return best;
 }
};
extern "C" double refine(int n,int m,const double* limits,const double* d,int seed,int rounds,int* output){
 Improve p{{n,m,n+m,0,d,limits}};
 Improve::Plan best(m);
 for(int k=0;k<m;k++)for(int i=0;i<n && output[k*n+i];i++)best[k].push_back(abs(output[k*n+i])-1);
 double cost=p.score(best);
 std::mt19937 rng(seed);
 for(int rep=0;rep<rounds;rep++){
   auto trial=best;
   if(rep%3==1)trial=p.start(double(rng()%160)/100.);
   if(rep%3==2)for(int h=0;h<3;h++){
     int k=rng()%m,l=rng()%m;
     if(trial[k].empty())continue;
     int i=rng()%trial[k].size(),x=trial[k][i];
     trial[k].erase(trial[k].begin()+i);
     int j=rng()%(trial[l].size()+1);
     trial[l].insert(trial[l].begin()+j,x);
   }
   double f=p.score(trial);
   for(int it=0;it<18;it++){
     double g=p.improve(trial);
     if(g>=f-1.e-10)break;
     f=g;
   }
   if(f<cost){cost=f;best=trial;}
 }
 std::fill(output,output+n*m,0);
 for(int k=0;k<m;k++)p.duty(k,best[k],output+k*n);
 return cost;
}
