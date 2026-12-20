// Dual ascent for heterogeneous duty pricing. Costs are always evaluated
// before a step. No heuristic step or incumbent itself becomes a lower bound.
#include <algorithm>
#include <cmath>
#include <vector>
#include <numeric>
using namespace std;
struct PairMin {
    double f=1e40,g=1e40;
    int a=-1,b=-1;
    void push(double v,int j) {
        if(v<f){ g=f;b=a;f=v;a=j; }
        else if(v<g){g=v;b=j;}
    }
};
// price non-backtracking walks with up to n targets. For a fixed length,
// replace some initial late penalties by zero (a lower bound).
static double oracle(int n,int m,int k,const double *d,const double *dual,
                     double *grad,vector<PairMin>& memo,int prefix,double battery=1e50){
    int N=n+m,h=n+k,L=0,first=-1;
    double best=0,q=.07/n,coef=.015+dual[n+k];
    // A consecutive pair infeasible even with direct approach/return
    // must be split by a depot visit. Never discard a multi-sortie path.
    vector<double> leg;
    vector<int> eligible;
    if(battery<1e40){
        leg.resize(n*n);
        for(int i=0;i<n;i++){
            if(d[h*N+i]+d[i*N+h]>battery+1e-8)continue;
            eligible.push_back(i);
            for(int j=0;j<n;j++)
                leg[i*n+j]=d[h*N+i]+d[i*N+j]+d[j*N+h]>battery+1e-8?
                    d[i*N+h]+d[h*N+j]:d[i*N+j];
        }
    }else for(int i=0;i<n;i++)eligible.push_back(i);
    // max(0,arrival-2) >= arrival-2; the actual first few arrivals
    // can also be bounded by their direct travel times.
    for(int r=1;r<=int(eligible.size());r++){
        PairMin *row=memo.data()+(r-1)*n;
        for(int i:eligible){
            PairMin state;
            if(r==1)state.push(coef*d[i*N+h],h);
            else {
                auto prev=row-n;
                double c=coef+(r-1)*q;
                for(int j:eligible)if(i!=j)
                    state.push(c*(leg.empty()?d[i*N+j]:leg[i*n+j])+(prev[j].a==i?prev[j].g:prev[j].f),j);
            }
            state.f-=dual[i]+2*q;state.g-=dual[i]+2*q;
            row[i]=state;
            double cost=(coef+r*q)*d[h*N+i]+state.f;
            // At least the first target has tardiness max(0,t-2).
            if(prefix)cost+=q*max(0.,2.-d[h*N+i]);
            if(cost<best){best=cost;first=i;L=r;}
        }
    }
    if(grad){
        int prev=h;
        for(int r=L;r>0;r--){
            grad[first]-=1.;grad[n+k]+=(prev==h||leg.empty()?d[prev*N+first]:leg[prev*n+first]);
            auto x=memo[(r-1)*n+first];
            int next=x.a==prev&&r>1?x.b:x.a;
            prev=first;first=next;
        }
        grad[n+k]+=d[prev*N+h];
    }
    return best;
}
// Reprice at each home. Each input matrix has all candidate bases in
// the last b positions. An arbitrary aircraft index can occupy any home.
static double optimizeImpl(bool tighten,int n,int m,int b,const int *z,const double* mat,int rounds,
                           double *saved,double *affine,int warm) {
    int N=n+b;
    vector<double> x(n+m),grad(n+m),dir(n+m),sorted(m);
    vector<PairMin> memo(n*n);
    double best=-1e30;
    if(warm)copy(saved,saved+n+m,x.begin());
    else {
        for(int k=0;k<m;k++)x[n+k]=.07/m;
        for(int i=0;i<n;i++){
            double a=1e30;
            for(int j=0;j<N;j++)if(i!=j)a=min(a,mat[j*N+i]);
            x[i]=(.015+.105/m)*a;
        }
    }
    double unit=.0;
    for(int i=0;i<n;i++)unit+=abs(x[i])/n;
    double norm=0.;
    for(int it=0;it<rounds;it++){
        fill(grad.begin(),grad.begin()+n,1.);
        fill(grad.begin()+n,grad.end(),0.);
        double val=accumulate(x.begin(),x.begin()+n,0.);
        for(int k=0;k<m;k++){
            vector<double> load(N),u(x.begin(),x.begin()+n);u.resize(N,0.);u[n+z[k]]=x[n+k];
            val+=oracle(n,b,z[k],mat+k*N*N,u.data(),load.data(),memo,1,tighten?(k<2?14.4:9.6):1e50);
            for(int i=0;i<n;i++)grad[i]+=load[i];
            grad[n+k]=load[n+z[k]];
        }
        if(val>best){best=val;copy(x.begin(),x.end(),saved);}
        if(rounds==1)break;
        double avg=accumulate(grad.begin()+n,grad.end(),0.)/m;
        double scale=min(1.,.5*sqrt(double(n))/max(.1,avg));
        for(int k=0;k<m;k++)grad[n+k]=scale*(grad[n+k]-avg);
        double sq=inner_product(grad.begin(),grad.end(),grad.begin(),0.);
        if(sq<1e-18)break;
        double mom=.67,progress=double(it)/rounds;
        for(int i=0;i<n+m;i++)dir[i]=mom*dir[i]+grad[i]/sqrt(sq);
        norm=sqrt(inner_product(dir.begin(),dir.end(),dir.begin(),0.));
        double step=unit*(warm?.36:1.25)*sqrt(double(n))*(.015+pow(1-progress,2))/max(.01,norm);
        for(int i=0;i<n+m;i++)x[i]+=step*dir[i]*(i>=n?scale:1.);
        copy(x.begin()+n,x.end(),sorted.begin());sort(sorted.rbegin(),sorted.rend());
        double sum=0,t=0;
        for(int k=0;k<m;k++){
            sum+=sorted[k];double h=(sum-.07)/(k+1);
            if(sorted[k]>h)t=h;
        }
        for(int k=0;k<m;k++)x[n+k]=max(0.,x[n+k]-t);
    }
    for(int k=0;k<m;k++)for(int j=0;j<b;j++){
        vector<double> u(saved,saved+n);u.resize(n+b,0.);u[n+j]=saved[n+k];
        affine[k*b+j]=oracle(n,b,j,mat+k*N*N,u.data(),nullptr,memo,1,tighten?(k<2?14.4:9.6):1e50);
    }
    return best;
}

extern "C" double optimize(int n,int m,int b,const int *z,const double* mat,int rounds,double *saved,double *affine,int warm){
    return optimizeImpl(false,n,m,b,z,mat,rounds,saved,affine,warm);
}
