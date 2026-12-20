"""Convert verified paired observations into manuscript tables. Run after report.py."""
from pathlib import Path
import csv
here=Path(__file__).resolve().parent
def load(name):
    with (here/name).open() as f:return list(csv.DictReader(f))
S={(int(r['limit']),r['mode'],r['design']):r for r in load('summary.csv')}
P={(int(r['limit']),r['reference'],r['design']):r for r in load('pairs.csv')}
cols=('focus','deficit','fixed','weak','noD','keepPrice')
names=('竞争调度基准','完整协调器','固定接收范围','沿用旧路径界','取消不足量反馈','关闭新增回收')
time=(15,60,120)
assert len(S)==54 and len(P)==45
a=[r'''\subsection{累计下界不足量能否改善限时部署}\label{sec:deficit-test}

我们把每个布局的初始部署及其全部情景航线固定，检验协调器如何使用相同起点之后的搜索时间。另取四个未参与开发的布点种子 $19372189$、$42596821$、$62743093$ 和 $95483077$，各生成一个随机布局和一个聚集布局。每个布局从同一全澳路网按四区 $40/25/15/20$ 的配额抽取一百个目标。八个目标集合均与此前全域实验不同，部分路口可重合。十二处候选基地、两架 A 型和两架 B 型无人机、三十个方向风情景及其概率沿用全域配置。各机驻地互异，机型内部不区分编号，共有 $\binom{12}{2}\binom{10}{2}=2970$ 个待筛部署。实验检验空间布局变化，不涉及新风暴样本。

以第\ref{sec:deficit}节的完整协调器为中心设置五组对照。竞争调度基准采用旧路径界、原角色分配与定价规则，并向下界最低的十六个部署重算结构界。另四组分别只改变一项机制。固定接收范围组仍动态派发任务，只把接收对象固定为下界最低的前十六个部署。旧路径界组取消活跃机组与到达次序强化。取消不足量反馈组在角色配额、情景评分和宽度收益比较中移除不足量反馈，仍按缺口分布选取基础范围。关闭新增回收组保留原有的定价降频。各组都使用相同的精英路线池、共享割有效性规则和计时方法。

每组在 $15$、$60$ 和 $120$ 秒下各独立启动两次，共 $288$ 次。每批八个容器各绑定不同的虚拟 CPU，协调器和三个工作线程共用该核。第二次重复对调前后四个核，并反转策略顺序。宿主机物理核心和内存带宽仍可能受到其他进程影响。共同起点的生成不计时，部署筛选、初始航线复核、线程初始化及搜索均计时。程序为回传分别预留 $0.825$、$0.95$ 和 $0.95$ 秒，记录末次界值至预算结束。首次可行时间只反映初始方案的复核与发布。等时结果以布局为比较单位，先平均同一布局的两次重复，再等权平均八个布局。

\begin{table}[htbp]\centering\small
\caption{相同初始解下的独立限时求解。间隙以百分数计，原始对偶积分以秒计，均为越小越好。}\label{tab:deficit}
\begin{tabular}{lrrrrrr}
\toprule
&\multicolumn{3}{c}{平均相对间隙}&\multicolumn{3}{c}{平均原始对偶积分}\\
\cmidrule(lr){2-4}\cmidrule(lr){5-7}
配置 & 15 秒&60 秒&120 秒&15 秒&60 秒&120 秒\\
\midrule''']
for key,label in zip(cols,names):
    a.append(label+' & '+' & '.join(f"{float(S[t,key,'all'][m]):.3f}" for m in ('gap','pdi') for t in time)+r'\\')
a.append(r'''\bottomrule
\end{tabular}
\end{table}

表\ref{tab:deficit-effect}将两种策略的终点间隙差分解为上下界的变化。令 $(L_0,U_0)$ 和 $(L_1,U_1)$ 分别表示基准与完整协调器的终点界。对相同布局、预算和重复，先换入完整协调器的下界，再换入其上界。按此顺序，
\[
 100\left(\frac{L_1}{U_1}-\frac{L_0}{U_0}\right)
 =100\frac{L_1-L_0}{U_0}
 +100L_1\left(\frac{1}{U_1}-\frac{1}{U_0}\right).
\]
正值表示完整协调器缩小了间隙。两项分别反映下界与上界的变化。分解依赖替换顺序，不能据此推断单个机制的因果效应。

\begin{table}[htbp]\centering\small
\caption{完整协调器相对竞争调度基准的配对结果。随机和聚集两列为完整协调器的间隙（\%），三项差值以百分点计，胜平负按八个布局统计。}\label{tab:deficit-effect}
\begin{tabular}{rrrrrrc}\toprule
预算（秒）&随机&聚集&下界分量&上界分量&合计&胜/平/负\\\midrule''')
for t in time:
    p=P[t,'focus','all']
    a.append(str(t)+' & '+' & '.join(f"{float(S[t,'deficit',d]['gap']):.3f}" for d in ('random','cluster'))+' & '+
        ' & '.join(f"{float(p[k]):+.3f}" for k in ('lb_pp','ub_pp','advantage_pp'))+' & '+ '/'.join(p[k] for k in ('wins','ties','losses'))+r'\\')
a.append(r'''\bottomrule
\end{tabular}
\end{table}''')
(here/'paper_results.tex').write_text('\n'.join(a)+'\n\n'+(here/'interpretation.tex').read_text())
