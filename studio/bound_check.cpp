// Recompute each multiplier certificate with an explicit predecessor table.
// No gradient search or path backtracking.
#include <algorithm>
#include <cmath>
#include <vector>
#include <limits>
extern "C" double witness(int n,int m,const double* T,const unsigned char* reach,const double* dual){
    double value=0;
    for(int i=0;i<n;i++)value+=dual[i];
    int stride=n+m;
    const double q=.07/n,inf=1e80;
    // For every suffix length store its best and next best initial neighbours.
    // x(i,j) is the cost of a suffix starting at j coming from i.
    for(int k=0;k<m;k++){
        int h=n+k;
        const double *d=T+k*stride*stride;
        auto t=[&](int a,int b){return d[stride*a+b];};
        double b=.015+dual[n+k],best=0;
        std::vector<double> u(n*(n+1),inf),v(u);
        for(int i=0;i<n;i++)if(reach[k*n+i])
            for(int j=0;j<=n;j++)u[i*(n+1)+j]=b*t(i,h)-dual[i]-2*q;
        for(int r=1;r<=n;r++){
            for(int i=0;i<n;i++)if(reach[k*n+i]){
                int a=i*(n+1);
                best=std::min(best,u[a+n]+(b+q*r)*t(h,i));
                if(r==n)continue;
                double low=inf,alt=inf;
                int ix=-1;
                for(int j=0;j<n;j++)if(i!=j&&reach[k*n+j]){
                    double x=(b+q*r)*t(i,j)+u[j*(n+1)+i];
                    if(x<low){alt=low;low=x;ix=j;}
                    else alt=std::min(x,alt);
                }
                for(int j=0;j<=n;j++)v[a+j]=(j==ix?alt:low)-dual[i]-2*q;
            }
            u.swap(v);
        }
        value+=best;
    }
    return value;
}
