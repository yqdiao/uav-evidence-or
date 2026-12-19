from pathlib import Path
from statistics import mean
import csv,json
root=Path(__file__).parent
data=list(csv.DictReader((root/'factorial/results.csv').open()))
assert len(data)==480
# Narrative below interprets the published run only. Reassess it for new timings.
import hashlib
if hashlib.sha256((root/'factorial/results.csv').read_bytes()).hexdigest()!='6643e511c6dd2164643d1b0e8c59858e0bf4c39c3cf1e896faa3b6d5773d0fe7':
    raise ValueError('New timings require reviewing the discussion before updating the manuscript')
modes=['plain2','dynamic2','tail2','joint2']
times=[15,60,300]
def group(t,m):
    a=[r for r in data if int(r['budget'])==t and r['mode']==m]
    assert len(a)==40
    return sorted(a,key=lambda v:(v['n'],v['seed']))
def metric(t,m,k='gap'):return mean(float(v[k]) for v in group(t,m))
def pct(t,m,k='gap'):return f'{metric(t,m,k)*100:.3f}'
def effect(t,a,b):return 100*(metric(t,a)-metric(t,b))
def gain(t,a,b):
    v=effect(t,a,b)
    return ('降低' if v>=0 else '提高')+f'{abs(v):.3f} 个百分点'
def timecap(r):
    return float(r['first_hit']) if r['first_hit'] else 300.
def hits(t,m):return sum(int(r['hit']) for r in group(t,m))
def fmtrow(k):
    m=modes[k]
    return ['固定配额、普通排序','动态配额、普通排序','固定配额、尾部排序','动态配额、尾部排序'][k]+' & '+' & '.join([pct(t,m) for t in times]+[pct(300,m,'mean_gap'),str(hits(300,m)),f'{mean(map(timecap,group(300,m))):.1f}'])+r'\\'
def comparison(t):
    a,b=modes[0],modes[3]
    d=[float(v['gap'])-float(w['gap']) for v,w in zip(group(t,a),group(t,b))]
    x=sum(g>1e-8 for g in d);y=sum(g< -1e-8 for g in d)
    return f'{t} 秒时，联合策略的平均间隙比固定配额、普通排序{gain(t,a,b)}，逐例比较有 {x} 例更小、{y} 例更大、{40-x-y} 例相当'
effects=list(csv.DictReader((root/'factorial/effects.csv').open()))
assert len(effects)==120
def breakdown(t,n=0,k='total_pp'):
    vals=[float(r[k]) for r in effects if int(r['budget'])==t and (not n or int(r['n'])==n)]
    assert len(vals)==(10 if n else 40)
    return f'{mean(vals):.3f}'
def bysize(n):
    return str(n)+' & '+' & '.join(breakdown(t,n) for t in times)+r'\\'
decomposition=r'''
\begin{table}[htbp]\centering\small
\caption{联合策略相对固定配额普通排序的平均间隙降幅（百分点）。每个规模包含10个配对实例，负值表示联合策略的间隙较大。}\label{tab:coord-size}
\begin{tabular}{@{}lrrr@{}}\toprule
目标数 & 15秒 & 60秒 & 300秒\\\midrule
'''+'\n'.join(bysize(n) for n in [20,30,50,100])+r'''
\bottomrule\end{tabular}
\end{table}

为区分可行解改善与下界收紧，令 $(L_0,U_0)$ 和 $(L_1,U_1)$ 分别为普通固定策略与联合策略在同一时点的界。各例上界均为正。将先替换下界和先替换上界两种顺序等权平均，得到相对间隙差的恒等分解
\[
 g_0-g_1=\frac{L_1-L_0}{2}\left(\frac1{U_0}+\frac1{U_1}\right)
 +\frac{L_0+L_1}{2}\left(\frac1{U_1}-\frac1{U_0}\right).
\]
第一项衡量下界变化，第二项衡量可行损失变化。'''+''.join(f'{t}秒时，两项的平均贡献依次为{breakdown(t,k="lb_pp")}和{breakdown(t,k="ub_pp")}个百分点。' for t in [15,300])+r'''两项是对已观测差值的分解，不能分别解释为两个角色的独立因果效应。动态策略中的尾部权重还参与收益更新，因此与普通排序的差异同时包含排序和反馈的影响。

表\ref{tab:coord-size}显示了不同规模的差异。15秒时，联合策略相对普通固定策略的平均降幅为0.733个百分点，中位降幅为0.178个百分点，少数较大的改进拉高了均值。两项机制单独引入的平均降幅之和超过联合降幅，因而没有观察到超加性的收益。到300秒，联合策略的配对降幅中位数为零，固定配额配合尾部排序的平均间隙反而略小。四组在三个时点的达标数分别均为8、11和14。联合策略的截断平均时间较普通固定策略缩短约3秒，仍有26例未达标。证据主要支持短时内更快缩小间隙，尚不足以说明动态配额能普遍缩短达标时间。

按20、30、50和100目标划分，联合策略在300秒的平均间隙分别为6.643\%、7.474\%、9.734\%和11.157\%。只有50目标组的均值低于对应门槛。后续提高精度仍需加强下界和路线搜索本身。

'''
text=r'''
\subsection{动态配额和风险排序的等时消融}\label{sec:factorial}

为了判断时间用在何处更有效，我们让四组方法读取同一实例首轮的24组驻机结果，每组含30个风情景，保留全部有效界、定价乘子及可行路线。四组均按期望损失加0.5倍90\% CVaR求解。第\ref{sec:coord}节的普通排序和尾部排序分别与固定、动态配额交叉。所有组合均保留耗时折扣和低访问轮次。比较对象是同一求解器内的计算分配规则。

10个种子各对应一条并发执行线。每条线内，同一轮至多四项任务依次在一个进程中执行，各方法顺序随规模和种子轮换。每个实例与策略组合运行一次，每次追加300秒，取15、60及300秒前最后一次提交的界，共160条轨迹和480个截点。运行中断时尚未完成的10条轨迹从原始检查点重新开始，未拼接中断前的结果。起点读取、预热及最终复核另计。机器负载、缓存和同期核验会影响墙钟计时，三个截点也共享同一次运行。这组实验只能识别给定工作进程配置下的调度表现，无法据此计算多核加速比。公开归档中的新增布点已用于前期诊断，在本次调度比较中按配对样本处理。

\begin{table}[htbp]\centering\small
\caption{40个受控实例的限时续算。三个时点及时间均值列的单位为百分比，达标数为300秒内首次低于门槛的实例数，末列为截断于300秒的平均首次达标时间（秒）。}\label{tab:coord-compare}
\begin{tabular}{@{}lrrrrrr@{}}\toprule
配额与情景选择 & 15秒 & 60秒 & 300秒 & 时间均值 & 达标数 & 截断时间\\\midrule
'''+ '\n'.join(fmtrow(k) for k in range(4))+r'''
\bottomrule\end{tabular}
\end{table}

令 $g(t)$ 为已提交的相对间隙，按分段常数计算 $300^{-1}\int_0^{300}g(t)\,dt$，再跨实例等权平均。20、30目标的门槛为5\%，50、100目标为10\%。未达标者在截断指标中计300秒，不视为已经达标。表\ref{tab:coord-compare}按相对间隙差不超过 $10^{-8}$ 判为相当。'''+comparison(15)+'。'+comparison(300)+'。\n\n'+f'在普通排序下，动态配额使15秒平均间隙{gain(15,modes[0],modes[1])}。在动态配额下，引入分侧尾部权重使该间隙{gain(15,modes[1],modes[3])}。固定配额时，引入分侧尾部权重使其{gain(15,modes[0],modes[2])}。这些配对差值衡量相同时间内的认证质量。即使平均间隙较小，仍须分别检查达到指定精度的时间和可行损失，才能判断是否更早满足精度要求或改变了部署质量。\n\n'+decomposition+r'''\paragraph{困难实例的独立追加搜索。}
对前述追加后仍未达标的两个30目标实例，沿用各自长时检查点，按当前下界行的尾部权重及未闭合区间排序，将每机枚举上限提高至140万个标签。种子4253用314.1秒将下界从0.683311提高到0.690797，间隙从5.92\%降至4.89\%。种子6827用209.1秒先降至5.40\%，随后将上限提高至320万个标签，再用8.9秒将下界提高到0.657886，间隙降至4.94\%。两例上界分别保持0.726319和0.692075。复核时重算取得改进的阈值定价及可行路线。收益来自收紧下界，两例均未降低部署损失。该事后搜索不计入表\ref{tab:coord-compare}。
'''
path=root.parent/'manuscript/sections/06_experiments.tex'
s=path.read_text()
s=s[:s.index('% FACTORIAL')]+'% FACTORIAL\n'+text+'\n'+s[s.index('% PHASE-START') if '% PHASE-START' in s else s.index('\\subsection{可行性判据'):]
path.write_text(s.rstrip()+'\n')
main=root.parent/'manuscript/main.tex'
s=main.read_text()
if '在另外12个新布点实例上' in s:raise SystemExit(0)
s=s[:s.index('安排风情景。')+len('安排风情景。')]+f'在40个受控实例上，联合调度与固定配额普通排序在15秒时的平均相对间隙分别为{pct(15,modes[3])}\\%和{pct(15,modes[0])}\\%，在300秒时分别为{pct(300,modes[3])}\\%和{pct(300,modes[0])}\\%。各时间均从共同的首轮检查点起算。四种策略在300秒时均有14例达到预设精度，收益集中在搜索早期。澳门历史通报回放得到12个带条件任务的窗口。优化证书只对冻结实例及有限风情景有效。\n'+s[s.index('\\end{abstract}'):]
main.write_text(s)
