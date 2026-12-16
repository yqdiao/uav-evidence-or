// Elementary pricing with an arrival-time dependent relaxed suffix.
// A return between two visits can only increase time by triangle inequality.
// Negative target indices encode a new sortie. Every unused length is allowed.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
namespace {
struct Rank {
    double a=1e40,b=1e40;
    int first=-1;
    void push(double v,int j){
        if(v<a){b=a;a=v;first=j;}else if(v<b)b=v;
    }
    double cost(int i)const{return first==i?b:a;}
};
struct Move {double lb,c,t,used;int visit;};
struct Price {
    int n,budget;
    const double *d,*pi;
    const unsigned char *ok;
    double B,a,q;
    int seen=0;
    double best=0,live=1e38;
    vector<int> path,result;
    vector<char> used;
    vector<Rank> cache;
    double arc(int i,int j)const{return d[i*(n+1)+j];}
    void prepare(){
        used.resize(n);
        cache.resize(n*n);
        for(int i=0;i<n;i++)cache[i*n].push(a*arc(i,n),n);
        for(int r=1;r<n;r++){
            for(int i=0;i<n;i++)if(ok[i]){
                Rank y;
                for(int j=0;j<n;j++)if(i!=j && ok[j])
                    y.push((a+q*r)*arc(i,j)-pi[j]-2*q+cache[j*n+r-1].cost(i),j);
                cache[i*n+r]=y;
            }
        }
    }
    double suffix(int prev,int i,double t)const{
        auto row=cache.data()+i*n;
        double v=row[0].a;
        for(int r=1;r<n-int(path.size());r++)
            v=min(v,row[r].cost(prev)+q*r*t);
        return v;
    }
    void visit(int last,double t,double usedB,double c){
        double val=c+a*arc(last,n);
        if(val<best){best=val;result=path;}
        vector<Move> moves;
        for(int i=0;i<n;i++)if(ok[i]&&!used[i]){
            for(int reset=0;reset<=(last!=n);reset++){
                double leg=reset?arc(last,n)+arc(n,i):arc(last,i);
                double u=reset?arc(n,i):usedB+leg;
                if(u+arc(i,n)>B+1e-9)continue;
                double time=t+leg,cost=c+a*leg+q*max(time-2.,0.)-pi[i];
                double lb=cost+suffix(last,i,time);
                if(lb<best-1e-10)moves.push_back({lb,cost,time,u,(reset||last==n)?-i-1:i+1});
            }
        }
        sort(moves.begin(),moves.end(),[](Move x,Move y){return x.lb<y.lb;});
        for(auto x:moves){
            if(x.lb>=best-1e-10)break;
            if(seen>=budget){live=min(live,x.lb);break;}
            int i=abs(x.visit)-1;used[i]=1;path.push_back(x.visit);seen++;
            visit(i,x.t,x.used,x.c);
            path.pop_back();used[i]=0;
        }
    }
};
}
extern "C" int price(int n,int limit,const double*d,const double*pi,const unsigned char*ok,double B,double coeff,int*out,double*ret){
    Price s{n,limit,d,pi,ok,B,coeff,.07/n};
    s.prepare();
    s.visit(n,0,0,0);
    copy(s.result.begin(),s.result.end(),out);
    ret[0]=s.best;ret[1]=min(s.best,s.live)-1e-9;ret[2]=s.seen;
    return s.live>=s.best-1e-10;
}
