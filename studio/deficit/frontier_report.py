"""Explain the conditional effect of applying one frozen family of lower bounds at multiple widths."""
from pathlib import Path
import csv,json,gzip,sys
from statistics import mean
home=Path(__file__).resolve().parent
work=Path(sys.argv[1]) if len(sys.argv)>1 else home
data=list(csv.DictReader((work/'frontier.csv').open()))
with gzip.open(work/'frontier.json.gz','rt') as f:archive=json.load(f)
cases=json.loads((home/'cases.json').read_bytes())['cases']
assert len(archive)==len(cases)==8
for i,case in enumerate(cases):
    record=archive[i];rows=record['risks']
    assert record['sha']==case['sha']
    assert len({tuple(r[0]) for r in rows})==len(rows)
    assert all(r[1]<=r[2]+1e-9 and r[2]<=r[3]+1e-9 for r in rows)
    assert rows==sorted(rows,key=lambda x:x[1])
    for r in [d for d in data if int(d['index'])==i]:
        k=len(rows) if r['width']=='all' else int(r['width'])
        x=[row[(3 if r['mode']=='plusF' else 2) if j<k else 1] for j,row in enumerate(rows)]
        h=1.005*rows[0][1]
        assert abs(float(r['lb'])-min(x))<1e-8
        assert abs(float(r['D'])-sum(max(0,h-y) for y in x))<1e-8
lines=['# 固定下界输入后，覆盖多少部署才有用','',
'本次离线诊断不参与等时排名。每个布局使用共同初始部署，在每个风情景运行一次 180 轮目标势更新、全表森林计算和 100 轮双驻地边更新。取初筛与两种森林界的逐情景最大值，重算 CVaR 后按风险下界升序排定全部部署。以当前最低风险下界的 1.005 倍为固定目标。','',
'保持排序、风情景、初始部署和势完全相同，对前 k 个部署分别叠加旧支撑界或新机组与到达顺序界。完整覆盖会计算每个部署的每个风情景，远比 120 秒实算时选择性更新昂贵。共享宽度包含整套 30 个情景，在实际运行中宽度逐个任务决定，两者不能按时间等同。','',
'下表的不足量消除比例取每个布局的 100(1 − Φ更新后/Φ更新前) 再平均。LB 变化是全局下界相对基准的百分比。达标表示该布局的 LB 达到本阶段目标，与全局 Gap 低于 10% 无直接对应关系。','',
'|布局|接收部署数|初始竞争数均值|旧界消除 (%)|新界消除 (%)|旧界 LB 变化 (%)|新界 LB 变化 (%)|新界达标|',
'|---|---:|---:|---:|---:|---:|---:|---:|']
for design,label in [('random','随机'),('cluster','聚集')]:
    for w in ['0','8','16','32','64','128','256','512','1024','all']:
        sub=[r for r in data if r['design']==design and r['width']==w]
        assert len(sub)==8
        def avg(mode,col):return mean(float(r[col]) for r in sub if r['mode']==mode)
        n=sum(r['mode']=='plusF' and float(r['D'])==0 for r in sub)
        lines.append(f"|{label}|{w}|{avg('oldF','initialActive'):.2f}|{avg('oldF','eliminated'):.3f}|{avg('plusF','eliminated'):.3f}|{avg('oldF','relativeLB'):.4f}|{avg('plusF','relativeLB'):.4f}|{n}/4|")
lines+=['','[逐布局数据](frontier.csv) · [各部署风险下界](frontier.json.gz) · [WASM 复算](frontier.cjs) · [汇总核对](frontier_report.py)','',
'压缩文件按案例顺序保存目标集合摘要、共同部署和各行的驻地、基准风险下界、旧支撑风险下界及强化风险下界。Python 独立检查接收行的最小值和不足量。要重建逐情景下界需运行 Node 脚本。']
(work/'FRONTIER.md').write_text('\n'.join(lines)+'\n')
