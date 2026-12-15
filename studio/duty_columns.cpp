// Complete nondominated duty fronts for exact pricing; signs encode sortie breaks.
#define WINDTRACE_DUTIES_ONLY
#include "duty_dp.cpp"
int main(){
 int n,m;
 std::cout<<std::setprecision(17);
 if(!(std::cin>>n>>m)||n<1||n>11||m<1||m>8)return 1;
 for(int k=0;k<m;k++){
   double d[14][14]{},b;
   if(!(std::cin>>b)||b<=0)return 2;
   for(int i=0;i<=n;i++)for(int j=0;j<=n;j++)
     if(!(std::cin>>d[i][j])||d[i][j]<0||!std::isfinite(d[i][j]))return 3;
   auto all=duties(n,n,b,d);
   for(int mask=0;mask<(1<<n);mask++)for(auto& p:all[mask]){
     std::cout<<k<<" "<<mask<<" "<<p.time<<" "<<p.tardy;
     for(int i=0;i<p.length;i++)std::cout<<" "<<p.path[i];
     std::cout<<"\n";
   }
 }
}
