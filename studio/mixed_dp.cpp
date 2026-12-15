// Exact recourse for patterns of three aircraft. First two are identical.
// Cache their merged fronts once per pair, including co-location.
#define main original_oracle_main
#include "fleet_oracle.cpp"
#undef main
int main(){
 int n,m,q; std::cout<<std::setprecision(17);
 while(std::cin>>n>>m>>q){
  if(n<1||n>10||m<1||m>8||q<1)return 1;
  Schedule one[2][8],pair[8][8];
  for(int type=0;type<2;++type){
   double B,a[18][18]{};
   if(!(std::cin>>B)||B<=0)return 1;
   for(int i=0;i<n+m;i++)for(int j=0;j<n+m;j++)
      if(!(std::cin>>a[i][j])||!std::isfinite(a[i][j])||a[i][j]<0)return 2;
   for(int k=0;k<m;k++){
    double d[14][14]{};
    for(int i=0;i<=n;i++)for(int j=0;j<=n;j++)d[i][j]=a[i==n?n+k:i][j==n?n+k:j];
    auto b=duties(n,n,B,d);
    one[type][k].resize(1<<n);
    for(int i=0;i<(1<<n);i++)for(auto& lab:b[i])add(one[type][k][i],lab.time,.015*lab.time+.07*lab.tardy/n);
   }
  }
  for(int r=0;r<q;r++){
   int x,y,z,t;
   if(!(std::cin>>x>>y>>z>>t)||x<0||y<0||z<0||x>=m||y>=m||z>=m||t<0||t>1)return 3;
   auto& b=pair[x][y];
   if(b.empty())b=merge(n,one[0][x],one[0][y]);
   std::cout<<join(n,b,one[t][z])<<' ';
  }
  std::cout<<'\n';
 }
}
