"""Service-level sensitivity, including missing and late responses."""
from collections import defaultdict
from pathlib import Path
import gzip,json,sys
from statistics import mean
base=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent
ts=defaultdict(dict)
for line in gzip.open(base/'records.jsonl.gz','rt'):
    r=json.loads(line)
    if r['budget']==r['limit']:
        g=ts[r['limit'],r['mode']]
        key=r['index'],r['rep']
        assert key not in g
        g[key]=r
modes=['full','quota','lift','focus','broad']
keys=[(i,j) for i in range(8) for j in [1,2]]
def ok(r): return r['callback']<=r['limit'] and r['ub'] is not None
def strict(r):return r['gap'] if ok(r) else 100.
def detail(r):
    return f"|{r['limit']}|{r['mode']}|{r['design']}|{r['seed']}|{r['rep']}|{r['finished']:.6f}|{r['callback']:.6f}|{(r['callback']-r['limit'])*1000:.1f}|{r['trace'][-1][0]:.6f}|"
parts=['# 时限和发布口径的敏感性','',
'从调用协调器开始计时。协调器的内部计时包含实例筛选、冷启动和搜索，终点回调计时还包含协调器记下终点后汇总统计量等工作。容器启动、外部网络、结果的第二次独立复核和界面渲染均不在内。仅回调时间在预算内且有可行解才记为按时交付。','',
'第一列 Gap 用预算内最后发布的内部值。保守列规定每个迟交任务的 Gap 记为 100%，用于模拟严格交付失败的代价，不能解释为实际的数学间隙。配对列只保留该预算下四个主组均按时的布局与重复组合。宽覆盖独立与共享增强作配对。去掉迟交会引入选择偏差，因此三种口径并列呈现。','',
'|秒|模式|按时/全部|内部 Gap|迟交计 100%|配对数|同组按时 Gap|回调最长秒|','|---:|---|---:|---:|---:|---:|---:|---:|']
def done(t,m):return set(keys)==set(ts[t,m])
for t in (5,15,60,120):
    ms=[m for m in modes if done(t,m)]
    for m in ms:
        rows=list(ts[t,m].values())
        eligible=[k for k in keys if all(ok(ts[t,j][k]) for j in (['lift','broad'] if m=='broad' else ms[:4]))]
        v=mean(ts[t,m][k]['gap'] for k in eligible) if eligible else None
        value=f'{v:.4f}%' if v is not None else '—'
        parts.append(f"|{t}|{m}|{sum(map(ok,rows))}/16|{mean(x['gap'] for x in rows):.4f}%|{mean(map(strict,rows)):.4f}%|{len(eligible)}|{value}|{max(x['callback'] for x in rows):.6f}|")
if done(120,'broad') and done(120,'lift'):
    ids=[k for k in keys if ok(ts[120,'broad'][k]) and ok(ts[120,'lift'][k])]
    if ids:
        parts+=['',f"宽覆盖与共享增强共有 {len(ids)} 个按时配对，平均 Gap 分别为 {mean(ts[120,'broad'][k]['gap'] for k in ids):.4f}% 和 {mean(ts[120,'lift'][k]['gap'] for k in ids):.4f}%。"]
parts+=['','## 所有迟交或缺失可行方案的终点','','末次变化记录上下界在内部发布时发生改变的最后时刻，无法推出当时外部已收到完整航线。','',
'|秒|模式|布局|种子|重复|协调器秒|回调秒|回调超时毫秒|末次变化秒|','|---:|---|---|---:|---:|---:|---:|---:|---:|']
parts.extend(detail(r) for group in ts.values() for r in group.values() if not ok(r))
parts+=['','## 启动预算与长运行前缀的差异','','同一策略和布局下，比较单独申请 t 秒与 120 秒启动后第 t 秒的状态，均取内部时钟。后者由完整轨迹按时间截断。由于任务次序、剩余时间条件、启动开销及机器负载可不同，差值不识别预算本身的因果作用。不同预算的均值可能非单调。','',
'|秒|模式|独立 Gap|120 秒前缀 Gap|独立 − 前缀（百分点）|平均绝对配对差|','|---:|---|---:|---:|---:|---:|']
for t in (5,15,60):
    for m in modes[:4]:
        if not (done(t,m) and done(120,m)):continue
        delta=[]
        for k in keys:
            r=ts[120,m][k]
            a=ts[t,m][k]
            assert a['sha']==r['sha']
            stamp,l,u=[v for v in r['trace'] if v[0]<=t][-1]
            pref=100*(1-l/u) if u else 100.
            delta.append((a['gap'],pref,a['gap']-pref,abs(a['gap']-pref)))
        x,y,d,e=map(mean,zip(*delta))
        parts.append(f'|{t}|{m}|{x:.4f}%|{y:.4f}%|{d:+.4f}|{e:.4f}|')
(base/'DEADLINE.md').write_text('\n'.join(parts)+'\n')
