"""Offline policy selection. Hold out both designs for each seed together."""
from pathlib import Path
from statistics import mean
from collections import Counter
import argparse,csv

def save(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def run(path):
    endpoints=list(csv.DictReader((path/'endpoints.csv').open()))
    data={(int(r['limit']),int(r['seed']),r['design'],int(r['rep']),r['mode']):r for r in endpoints}
    modes=('deficit','staticJ','joint')
    seeds=sorted({k[1] for k in data})
    designs=['random','cluster']
    budgets=sorted({k[0] for k in data})
    assert len(seeds)==4 and len(endpoints)==len(data)==72*len(budgets)
    assert not any(float(r['callback'])>int(r['limit']) for r in endpoints),'handle late callbacks explicitly'
    def score(t,train,d,mode,field):
        return mean(float(data[t,s,layout,j,mode][field]) for s in train for layout in d for j in (1,2,3))
    rows=[]
    for metric in ('gap','pdi'):
        for t in budgets:
            for s in seeds:
                fit=[a for a in seeds if a!=s]
                for d in designs:
                    for gran,train_d in [('budget',designs),('budget+design',[d])]:
                        def cost(m):return (score(t,fit,train_d,m,metric),modes.index(m))
                        winner=min(modes,key=cost)
                        rows.append(dict(metric=metric,level=gran,limit=t,held_seed=s,design=d,policy=winner,
                                         training=cost(winner)[0],held_gap=score(t,[s],[d],winner,'gap'),
                                         held_pdi=score(t,[s],[d],winner,'pdi')))
    save(path/'folds.csv',rows)
    md=['# 预算能否帮助选择搜索策略','',
        '这是看过部分主实验结果后设计的探索性检验。每次留出同一种子的随机和聚集布局及其全部重复。只用另三个种子比较三种策略的平均间隙或平均间隙积分，同分时依次优先旧基线、联合固定、联合自适应。分别按时间预算、按时间预算与已知布点类型选择。每个留出布局仅取所选策略的三个重复的均值，不在三条轨迹中择优。四折训练集存在重合。','',
        '按布点类型选择时使用的是已知的实验生成类别，实际地点未必带有此标签。追加复验有不同的策略集合，未纳入本表。','',
        '|训练指标|时限|选择依据|留出 Gap (%)|留出 PDI (秒)|所选布局数（基线 / 联合固定 / 联合自适应）|',
        '|---|---:|---|---:|---:|---|']
    for metric in ('gap','pdi'):
        for t in budgets:
            for gran,name in [('budget','时限'),('budget+design','时限与布局')]:
                part=[x for x in rows if (x['level'],x['limit'],x['metric'])==(gran,t,metric)]
                assert len(part)==8
                count=Counter(x['policy'] for x in part)
                md.append('|{}|{}|{}|{:.4f}|{:.4f}|{}|'.format(metric,t,name,
                  mean(r['held_gap'] for r in part),mean(r['held_pdi'] for r in part),
                  ' / '.join(str(count[m]) for m in modes)))
    md+=['','以下各列均固定策略，不进行选择。每格依次报告平均终点 Gap（%）和 PDI（秒）。','',
         '|时限|基线|联合固定|联合自适应|','|---:|---:|---:|---:|']
    for t in budgets:
        md.append('|'+str(t)+'|'+'|'.join('%.4f / %.4f'%(score(t,seeds,designs,m,'gap'),score(t,seeds,designs,m,'pdi')) for m in modes)+'|')
    md+=['','[各折的训练结果、选择与留出表现](folds.csv) · [原始对照](RESULTS.md)']
    body='\n'.join(md)+'\n'
    (path/'POLICY.md').write_text(body)
    print('\n'.join(md[8:8+4*len(budgets)]))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',nargs='?',type=Path,default=Path(__file__).resolve().parent)
    run(p.parse_args().root)
