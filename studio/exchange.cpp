// Iterated local search. All accepted plans are decoded and scored again in Python.
#include "improve.cpp"
struct Exchange: Improve {
 double descend(Plan& z)const{
    vector<Cost> costs(m);
    for(int k=0;k<m;k++)costs[k]=duty(k,z[k]);
    double initial=total(costs),best=initial;Plan save;
    for(int k=0;k<m;k++)for(int l=k+1;l<m;l++){
        auto &a=z[k],&b=z[l];auto ca=costs[k],cb=costs[l];
        auto check=[&](){
            costs[k]=duty(k,a);costs[l]=duty(l,b);
            double v=total(costs);
            if(v<best-1e-10){save=z;best=v;}
        };
        for(int i=0;i<=int(a.size());i++)for(int j=0;j<=int(b.size());j++){
            auto u=a,v=b;
            a.resize(i);b.resize(j);
            a.insert(a.end(),v.begin()+j,v.end());
            b.insert(b.end(),u.begin()+i,u.end());check();
            // Reconnect opposite orientations while preserving the target partition.
            a.assign(u.begin(),u.begin()+i);
            a.insert(a.end(),v.rbegin()+v.size()-j,v.rend());
            b.assign(u.rbegin(),u.rbegin()+u.size()-i);
            b.insert(b.end(),v.begin()+j,v.end());check();
            a.swap(u);b.swap(v);
        }
        costs[k]=ca;costs[l]=cb;
    }
    if(best<initial)z=save;
    return best;
 }
};
extern "C" double exchange(int n,int m,const double* limits,const double* d,int seed,int rounds,int* output){
    Exchange p{{{n,m,n+m,0,d,limits}}};
    Exchange::Plan best(m);
    for(int k=0;k<m;k++)for(int i=0;i<n&&output[k*n+i];i++)best[k].push_back(abs(output[k*n+i])-1);
    double score=p.score(best);mt19937 rng(seed);auto cur=best;double f=score;
    for(int rep=0;rep<rounds;rep++){
        auto trial=cur;
        if(rep){
            int removals=2+rng()%min(12,n/3);
            vector<int> gone;
            int center=rng()%n;
            for(int h=0;h<removals;h++){
                int k=-1,j=-1;double mincost=1e70;
                for(int l=0;l<m;l++)for(int i=0;i<int(trial[l].size());i++){
                    double value=(rep%3?p.t(l,center,trial[l][i]):1.)*(.2+(rng()%1000)*.001);
                    if(value<mincost){mincost=value;k=l;j=i;}
                }
                gone.push_back(trial[k][j]);trial[k].erase(trial[k].begin()+j);
            }
            shuffle(gone.begin(),gone.end(),rng);
            for(int x:gone){
                double low=1.e99;int who=-1,where=-1;
                for(int k=0;k<m;k++){
                    auto &a=trial[k];
                    for(int j=0;j<=int(a.size());j++){
                        a.insert(a.begin()+j,x);
                        double w=p.score(trial);
                        if(w<low){low=w;who=k;where=j;}
                        a.erase(a.begin()+j);
                    }
                }
                trial[who].insert(trial[who].begin()+where,x);
            }
        }
        double v=p.score(trial);
        for(int it=0;it<12;it++){
            double g=p.improve(trial);
            if(g>=v-1e-10)g=p.descend(trial);
            if(g>=v-1e-10)break;
            v=g;
        }
        if(v<score){score=v;best=trial;}
        if(v<=f+score*.003){cur=trial;f=v;}
        if(rep%7==6){cur=best;f=score;}
    }
    fill(output,output+n*m,0);
    for(int k=0;k<m;k++)p.duty(k,best[k],output+k*n);
    return score;
}
