"""Rebuild tables from all paired vCPU checkpoints, rejecting missing runs."""
import json, statistics as st, math, sys
from pathlib import Path
here=Path(__file__).resolve().parent
modes=['baseline','eight','static','full']
times=[15,60,300]
cases=[x for x in json.loads((here/'../docs/map/held.json').read_text())['cases'] if x['n']==100]
raw=here/'holdout.jsonl'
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
assert len(data)==192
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
                    assert r['bp']['lps'] and r['bp']['p8' if mode=='eight' else 'p10']
                    assert sum(r['bp']['p'+str(k)] for k in (8,10,12,14))==r['bp']['subsets']
def series(mode,t,ids=range(8),field='gap'):
    return [st.mean(data[mode,j,i,t][field] for j in (1,2)) for i in ids]
out=['# 独立布点百点重复对照 · 虚拟 CPU 绑定','',
     '[复现步骤及限制](HOLDOUT.md) · [192 条记录](holdout.jsonl)','',
     '先对每个实例的两次运行取平均，再对 8 例等权平均。Gap 越小越好。每次运行取三个时间检查点。','',
     '|秒|旧版|动态八点|固定分配|动态分配|动态比旧版下降（百分点）|动态低于 10%|',
     '|---:|---:|---:|---:|---:|---:|---:|']
for t in times:
    g=[st.mean(series(m,t)) for m in modes]
    out.append('|{}|{:.2f}%|{:.2f}%|{:.2f}%|{:.2f}%|{:+.2f}|{}/8|'.format(t,*g,g[0]-g[-1],sum(a<10 for a in series('full',t))))
out+=['','## 空间分布和消融','','最后两列为对照 Gap 减动态 Gap，正值表示动态版较好。固定分配仍使用风险权重。','',
      '|分布|秒|旧版|动态八点|固定分配|动态分配|扩点收益（百分点）|调度收益（百分点）|','|---|---:|---:|---:|---:|---:|---:|---:|']
for name,ids in [('随机',range(4)),('聚集',range(4,8))]:
    for t in times:
        g=[st.mean(series(m,t,ids)) for m in modes]
        out.append('|{}|{}|{:.2f}%|{:.2f}%|{:.2f}%|{:.2f}%|{:+.2f}|{:+.2f}|'.format(name,t,*g,g[1]-g[3],g[2]-g[3]))
out+=['','## 300 秒逐例结果','','|布局|种子|旧版均值|动态第 1 次|动态第 2 次|动态平均 LB|动态平均 UB|','|---|---:|---:|---:|---:|---:|---:|']
for i,c in enumerate(cases):
    out.append('|{}|{}|{:.2f}%|{:.2f}%|{:.2f}%|{:.5f}|{:.5f}|'.format(c['design'],c['seed'],series('baseline',300)[i],*[data['full',j,i,300]['gap'] for j in (1,2)],*[series('full',300,[i],f)[0] for f in ('lb','ub')]))
out+=['','## 同布局配对','','按两次均值比较，胜负以未舍入值判定。两种布局共享种子，检查点共享轨迹。','','|秒|动态胜固定|动态持平|动态负固定|固定减动态（百分点）|动态 10 / 12 / 14 点完成批次总数|','|---:|---:|---:|---:|---:|---|']
for t in times:
    delta=[a-b for a,b in zip(series('static',t),series('full',t))]
    counts=[sum(r['bp']['p'+str(k)] for r in data.values() if r['mode']=='full' and r['budget']==t) for k in (10,12,14)]
    out.append('|{}|{}|{}|{}|{:+.3f}|{}|'.format(t,sum(x>0 for x in delta),delta.count(0),sum(x<0 for x in delta),st.mean(delta),' / '.join(map(str,counts))))
out+=['','## 300 秒界值分解','','先逐次与相同布局和轮次的对照比较，再对组内取平均。下界提升为 LB动态 / LB对照 − 1，上界改善为 1 − UB动态 / UB对照。两列正值都表示改善。','','|布局|动态相对对照|下界提升|上界改善|','|---|---|---:|---:|']
for name,ids in [('随机',range(4)),('聚集',range(4,8))]:
    for m in modes[:-1]:
        pairs=[(data['full',j,i,300],data[m,j,i,300]) for j in (1,2) for i in ids]
        out.append('|{}|{}|{:+.3%}|{:+.3%}|'.format(name,m,st.mean(a['lb']/b['lb']-1 for a,b in pairs),st.mean(1-a['ub']/b['ub'] for a,b in pairs)))
out+=['','最长终点耗时 {:.4f} 秒。15 秒和 60 秒取截止前最新状态。'.format(max(r['elapsed'] for r in data.values()))]
print('\n'.join(out))
if len(sys.argv)>1:raw.write_text('\n'.join(lines)+'\n')
(here/'HOLDOUT_RESULTS.md').write_text('\n'.join(out)+'\n')
