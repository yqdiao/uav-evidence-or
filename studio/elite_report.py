"""Rebuild tables from all paired vCPU checkpoints, rejecting missing runs."""
import json, statistics as st, math, sys
from pathlib import Path
here=Path(__file__).resolve().parent
modes=['baseline','noSRC','fixedNG','noJoin','noElite','static','full']
times=[15,60,300]
cases=[x for x in json.loads((here/'../docs/map/elite.json').read_text())['cases'] if x['n']==100]
raw=here/'elite.jsonl'
if len(sys.argv)>1:
    d=Path(sys.argv[1])
    lines=[line for mode in modes for rep in [1,2] for i in range(8)
           for line in (d/f'{mode}-{rep}-{i}').read_text().splitlines()]
else:
    lines=raw.read_text().splitlines()
data={}
for line in lines:
    r=json.loads(line)
    key=(r['mode'],r['rep'],r['index'],r['budget'])
    assert key not in data
    data[key]=r
assert len(data)==336
for mode in modes:
    for rep in (1,2):
        for i,c in enumerate(cases):
            lb,ub=0,math.inf
            for t in times:
                r=data[mode,rep,i,t]
                assert r['cpu']==str((i+4*(rep-1))%8)
                assert r['seed']==c['seed'] and r['design']==c['design']
                assert lb<=r['lb']<=r['ub']<=ub and r['complete']>0
                lb,ub=r['lb'],r['ub']
                assert math.isclose(100*(1-lb/ub),r['gap'])
                assert r['elapsed']<=t+(1 if t==300 else 0)
                if mode!='baseline' and t==300:
                    assert r['bp']['lps'] and r['bp']['p10']
                    assert sum(r['bp']['p'+str(k)] for k in (8,10,12,14))==r['bp']['subsets']
                    for off,k in [('noSRC','srcRows'),('fixedNG','ngDeep'),('noJoin','joinCalls'),('noElite','crosses')]:
                        if mode==off: assert r['bp'][k]==0
                area=stamp=0
                gap=1
                first=None
                for ts,l,u in r['trace']:
                    assert stamp<=ts<=t
                    area+=(ts-stamp)*gap
                    stamp=ts
                    if u is not None and first is None:first=ts
                    gap=max(0,1-l/u) if u else 1
                assert first==r['first'] and math.isclose(area+(t-stamp)*gap,r['pdi'],abs_tol=1e-7)
                assert math.isclose(100*gap,r['gap'],abs_tol=1e-7)
def series(mode,t,ids=range(8),field='gap'):
    return [st.mean(data[mode,j,i,t][field] for j in (1,2)) for i in ids]
out=['# 全域百点独立布点 · 子集行、定价与精英池','',
     '[实验协议](ELITE.md) · [336 条原始记录](elite.jsonl)','',
     '各布局先平均两次重复，再等权汇总。Gap 为百分比，越低越好。胜负按未舍入值比较。旧版为 fadc1b0。','','|布局|秒|旧版|去子集行|固定 ng|去双向拼接|去精英池|固定|完整动态|动态胜固定|动态低于 10%|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
groups=[('全体',range(8)),('随机',range(4)),('聚集',range(4,8))]
for name,ids in groups:
    for t in times:
        v=[series(m,t,ids) for m in modes]
        wins=sum(a<b for a,b in zip(v[-1],v[-2]))
        out.append(f'|{name}|{t}|'+''.join(f'{st.mean(a):.3f}%|' for a in v)+f'{wins}/{len(ids)}|{sum(a<10 for a in v[-1])}/{len(ids)}|')
out+=['','## 首次可行时间与原始–对偶积分','','按发布轨迹左端阶梯积分，单位秒，越小越好。每次首次可行只统计一次。','','|策略|首次可行均值|首次可行中位数|PDI 15|PDI 60|PDI 300|','|---|---:|---:|---:|---:|---:|']
for m in modes:
    first=[r['first'] for r in data.values() if r['budget']==300 and r['mode']==m]
    out.append(f'|{m}|{st.mean(first):.4f}|{st.median(first):.4f}|'+''.join(f"{st.mean(series(m,t,field='pdi')):.4f}|" for t in times))
out+=['','## 300 秒同布局、同轮次配对','','分别计算对照 Gap 减完整动态 Gap、动态 LB / 对照 LB − 1、1 − 动态 UB / 对照 UB，再取平均。正值表示完整动态较优。','','|布局|对照|Gap 改善（百分点）|下界提升|上界改善|','|---|---|---:|---:|---:|']
for name,ids in groups:
    for m in modes[:-1]:
        pairs=[(data['full',j,i,300],data[m,j,i,300]) for j in (1,2) for i in ids]
        out.append('|{}|{}|{:+.3f}|{:+.3%}|{:+.3%}|'.format(name,m,st.mean(b['gap']-a['gap'] for a,b in pairs),st.mean(a['lb']/b['lb']-1 for a,b in pairs),st.mean(1-a['ub']/b['ub'] for a,b in pairs)))
out+=['','## 逐例 300 秒结果','','|布局|种子|动态一|动态二|固定均值|动态平均 LB|动态平均 UB|动态子集行 / ng 加深 / 双向新列 / 重组派发（两次合计）|','|---|---:|---:|---:|---:|---:|---:|---|']
for i,c in enumerate(cases):
    rows=[data['full',j,i,300] for j in (1,2)]
    counts=' / '.join(str(sum(r['bp'][k] for r in rows)) for k in ['srcRows','ngDeep','joinCols','crosses'])
    out.append('|{}|{}|{:.3f}%|{:.3f}%|{:.3f}%|{:.6f}|{:.6f}|{}|'.format(c['design'],c['seed'],*[r['gap'] for r in rows],series('static',300)[i],*[series('full',300,[i],f)[0] for f in ('lb','ub')],counts))
out+=['','最长终点耗时 {:.4f} 秒。15 秒和 60 秒取截止前最近一次发布状态。'.format(max(r['elapsed'] for r in data.values()))]
print('\n'.join(out))
if len(sys.argv)>1:raw.write_text('\n'.join(lines)+'\n')
(here/'ELITE_RESULTS.md').write_text('\n'.join(out)+'\n')
