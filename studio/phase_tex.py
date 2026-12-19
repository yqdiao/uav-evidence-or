"""Create tables from the validated paired archive; leave interpretation to authors."""
import csv
from phase_run import ROOT,MODES,SIZES
from statistics import mean
def readcsv(name):
    with (ROOT/name).open() as f:return list(csv.DictReader(f))
g=readcsv('summary.csv')
r=readcsv('results.csv')
assert len(g)==60 and len(r)==288
labels=['原联合策略','仅分阶段','仅强化定价','分阶段与强化定价']
def record(m,n,t):
    a,=[x for x in g if x['mode']==m and int(x['n'])==n and int(x['budget'])==t]
    return a
def pct(m,n,t,k='gap'):return f"{100*float(record(m,n,t)[k]):.3f}"
def line(values):return ' & '.join(values)+r'\\'
out=r"""
\subsection{新布点上的分阶段调度与强化定价}\label{sec:phase-test}

前一组实验中，路线改善对短时间内间隙缩小的贡献较大，后期贡献则主要来自下界。为检验这一观察能否用于安排计算任务，我们在查看新布点的续算结果前固定分段比例和定价限额。采用三个新种子104729、130363和155921，各从同一道路交叉点库中不放回抽取100个点，并按原顺序截取前20、30、50和100个点。由此形成12个实例。各组共享风情景、基地、机队、首轮结果和分侧尾部权重。每例在同一执行通道内轮换四组策略，第二次按相反顺序重新运行。12条通道在同一机器上并发，各通道内逐项执行任务。

每次续算300秒，共96条轨迹。15秒和60秒均为同一轨迹的中途截点。分阶段策略在派发时按总预算划分阶段，前45秒优先改进可行路线，从第150秒起优先加强定价。若把总时限直接设为15秒或60秒，切换时间会随之改变。每例先对两次运行取平均，再对实例等权汇总。三个种子使用同一地区和风分布，规模之间共享部分目标，重复计时仅衡量运行波动。

\begin{table}[htbp]\centering\small
\caption{新布点的重复续算。各时点相对间隙、全过程时间平均间隙和两次终值的平均绝对差均以百分数表示，达标数按24次运行统计。}\label{tab:phase-budget}
\begin{tabular}{@{}lrrrrrr@{}}\toprule
策略 & 15秒 & 60秒 & 300秒 & 时间均值 & 重复差（百分点） & 达标数\\\midrule
"""
for m,label in zip(MODES,labels):
 a=record(m,0,300)
 out+=line([label]+[pct(m,0,t) for t in (15,60,300)]+[pct(m,0,300,'area'),f"{float(a['repeat_diff_pp']):.3f}",a['hits']])+'\n'
out+=r"""\bottomrule\end{tabular}
\end{table}

\begin{table}[htbp]\centering\small
\caption{各规模300秒平均相对间隙（\%）。每格覆盖三个布点种子，每个布点重复两次。}\label{tab:phase-size}
\begin{tabular}{@{}lrrrr@{}}\toprule
目标数 & 原联合策略 & 仅分阶段 & 仅强化定价 & 分阶段与强化定价\\\midrule
"""
for n in SIZES:out+=line([str(n)]+[pct(m,n,300) for m in MODES])+'\n'
out+=r"""\bottomrule\end{tabular}
\end{table}

"""
p=ROOT.parents[1]/'manuscript/sections/06_experiments.tex'
s=p.read_text()
marker=r'\subsection{可行性判据与多架次的作用}'
s=s.split('% PHASE-START')[0] if '% PHASE-START' in s else s.split(marker)[0]
end=p.read_text()
tail=end.split('% PHASE-END\n',1)[1] if '% PHASE-END' in end else marker+end.split(marker,1)[1]
p.write_text(s+'% PHASE-START\n'+out+'% PHASE-END\n'+tail)
print(out[out.index('策略 &'):])
