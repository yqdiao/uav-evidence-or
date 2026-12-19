"""Check all 48 checkpoints, regenerate the public benchmark summary."""
import json, math, statistics
from pathlib import Path
root = Path(__file__).resolve().parent
rows = list(map(json.loads, (root/'web_trials.jsonl').read_text().splitlines()))
data = {(r['mode'], r['index'], r['budget']):r for r in rows}
assert len(rows)==len(data)==48
cases=[x for x in json.loads((root/'../docs/map/cases.json').read_text())['cases'] if x['n']==100]
assert len(cases)==8
for mode in ('base','new'):
    for i,c in enumerate(cases):
        lb,ub=0,math.inf
        for t in (15,60,300):
            r=data[mode,i,t]
            assert c['seed']==r['seed'] and c['design']==r['design']
            assert lb<=r['lb']<=r['ub']<=ub and r['complete']>=1
            lb,ub=r['lb'],r['ub']
            assert math.isclose(100*(1-lb/ub),r['gap'])
            assert r['elapsed']<=t+(0.5 if t==300 else 0)
            if mode=='new':
                assert r['bp']['trees']>=30 and r['bp']['nodes']>0
out=['# 百点算例 · 公网求解内核对照','',
     '[方法与复现](WEB_BOUNDS.md) · [逐例记录](web_trials.jsonl)','',
     '平均 Gap 按各例相对间隙等权计算。每档均来自同一次 300 秒轨迹。两种布局各 4 例，共享 CPU，非独立重复。','',
     '|秒|基线 Gap|新版 Gap|下降百分点|随机新版|聚集新版|新版低于 10%|',
     '|---:|---:|---:|---:|---:|---:|---:|']
for t in (15,60,300):
    old,new=([data[m,i,t]['gap'] for i in range(8)] for m in ('base','new'))
    avg=statistics.mean
    out.append(f'|{t}|{avg(old):.2f}%|{avg(new):.2f}%|{avg(old)-avg(new):.2f}|{avg(new[:4]):.2f}%|{avg(new[4:]):.2f}%|{sum(x<10 for x in new)}/8|')
    print(t,avg(old),avg(new),'better LB/UB/gap',*[sum(sign*data['new',i,t][k]>sign*data['base',i,t][k] for i in range(8)) for k,sign in [('lb',1),('ub',-1),('gap',-1)]])
out.extend(['','## 300 秒逐例结果','','|布局|种子|旧 Gap|新 Gap|新版 LB|新版 UB|分支节点|单机穷尽 / 调用|',
            '|---|---:|---:|---:|---:|---:|---:|---:|'])
for i in range(8):
    old,r=(data[m,i,300] for m in ('base','new'))
    out.append('|{}|{}|{:.2f}%|{:.2f}%|{:.5f}|{:.5f}|{}|{} / {}|'.format(r['design'],r['seed'],old['gap'],r['gap'],r['lb'],r['ub'],r['bp']['nodes'],r['bp']['exact'],r['bp']['prices']))
print('\n'.join(out))
(root/'WEB_RESULTS.md').write_text('\n'.join(out)+'\n')
