"""Generate CSV tables and a compact Markdown report directly from verified JSON."""
from pathlib import Path
import csv,json,statistics
import campaign
from verify_lab import verify_archive

def table(folder,name,rows):
    with (folder/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as stream:
        out=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n')
        out.writeheader()
        out.writerows(rows)

def report(folder):
    verify_archive(folder)
    load=lambda name:json.loads((folder/(name+'.json')).read_bytes())
    seeds=load('training')
    hold=load('holdout')
    ablation=load('ablation')
    oracle=load('exact_ten')
    records=[]
    def home(z):return '+'.join('B'+str(k+1) for k in z)
    for a,b in zip(seeds['cases'],hold['cases']):
        for p,q in zip(a['policies'],b['policies']):
            dp=next((r['policies'][int(p['lam']>0)] for r in oracle['cases'] if r['seed']==a['seed'] and a['n']==10),None)
            records.append(dict(seed=a['seed'],n=a['n'],alpha=.9,lam=p['lam'],bases=home(p['z']),train_mean=p['mean'],
                train_cvar=p['cvar'],ub=p['ub'],lb=p['lb'],relative_gap=p['relative_gap'],status=p['status'],
                holdout_mean=q['all']['mean'],holdout_cvar=q['all']['cvar'],fengshen_mean=q['2025-13']['mean'],
                fengshen_cvar=q['2025-13']['cvar'],fung_wong_mean=q['2025-14']['mean'],fung_wong_cvar=q['2025-14']['cvar'],
                exact=dp and dp['ub'],exact_relative_error=dp and (p['ub']/dp['ub']-1)))
    table(folder,'policies',records)
    perf=load('benchmark')['cases']
    rows=[]
    for c in perf:
        for x in c['runs']:
            rows.append(dict(n=c['n'],m=c['m'],p=c['p'],lam=c['lam'],method=x['method'],rep=x['rep'],seconds=x['seconds'],
                status=x['status'],lb=x['lb'],ub=x['ub'],oracle=c['oracle'],checked=x['checked'],instance=c['id']))
    table(folder,'timing',rows)
    mean=statistics.mean
    lines=['# 计算结果摘要','',
        '两架无人机、三个候选基地、两个开启基地，λ 分别取 0 和 0.5，CVaR 置信水平为 90%。每种规模有五组嵌套布点。表中间隙使用规避策略的有效下界，留出指标按 50 个小时等权。越低越好。','',
        '|目标数|训练相对间隙均值|改变驻机组数|中性留出期望|规避留出期望|中性留出尾部|规避留出尾部|','|---:|---:|---:|---:|---:|---:|---:|']
    for n in seeds['sizes']:
        x=[r for r in records if r['n']==n]
        change=sum(a['bases']!=b['bases'] for a,b in zip(x[::2],x[1::2]))
        sums=[mean(r[k] for r in x[i::2]) for k in ('holdout_mean','holdout_cvar') for i in (0,1)]
        lines.append(f"|{n}|{mean(r['relative_gap'] for r in x[1::2]):.2%}|{change}|"+'|'.join(f'{s:.4f}' for s in sums)+'|')
    lines+=['','## 驻机改变的实例','','|目标|种子|中性基地|规避基地|留出期望变化|留出尾部变化|','|---:|---:|---|---|---:|---:|']
    for a,b in zip(records[::2],records[1::2]):
        if a['bases']!=b['bases']:
            lines.append(f"|{a['n']}|{a['seed']}|{a['bases']}|{b['bases']}|{b['holdout_mean']-a['holdout_mean']:+.4f}|{b['holdout_cvar']-a['holdout_cvar']:+.4f}|")
    changes=sum(a['bases']!=b['bases'] for a,b in zip(records[::2],records[1::2]))
    lines+=['',f'变化按规避减中性计算。仅有两场留出风暴，{changes} 组发生驻机变化，无法据此推断普遍收益。其余 {len(records)//2-changes} 组保留零差异。','',
        '## 10 目标与定价消融','']
    for k in [0.,.5]:
        gaps=[r['exact_relative_error'] for r in records if r['lam']==k and r['n']==10]
        lines.append(f'λ = {k} 时，相对动态规划精确值的平均偏差为 {mean(gaps):.3%}，最大偏差为 {max(gaps):.3%}。')
        lines.append('')
    lines+=['|方法|25 组总耗时（秒）|规避目标改善组数|平均相对改善|','|---|---:|---:|---:|']
    for j,name in enumerate(('局部搜索','根节点定价','继续分支定价')):
        cases=ablation['cases']
        gains=[1-c['variants'][j]['policies'][1]['ub']/c['variants'][0]['policies'][1]['ub'] for c in cases]
        elapsed=sum(c['variants'][j]['seconds'] for c in cases)
        lines.append(f'|{name}|{elapsed:.2f}|{sum(v>1e-7 for v in gains)}|{mean(gains):.3%}|')
    lines+=['','相对改善以局部搜索解为基准。定价组有额外搜索与局部改进，不能单独归因于生成的列。','',
        '## 同一实例的墙钟时间中位数（秒）','','|目标|情景|基地|λ|完整 MILP|单进程 LBBD|双进程 LBBD|最优次数（共 9）|','|---:|---:|---:|---:|---:|---:|---:|---:|']
    for c in perf:
        t=[statistics.median(r['seconds'] for r in c['runs'] if r['method']==k) for k in ['milp','lbbd1','lbbd2']]
        lines.append(f"|{c['n']}|{c['m']}|{c['p']}|{c['lam']}|"+'|'.join(f'{v:.3f}' for v in t)+f"|{sum(r['status']=='OPTIMAL_TOL' for r in c['runs'])}|")
    lines+=['','表中最优次数指在容差内完成证明的次数。计时含建模、进程启动与清理。较小实例的进程开销明显。完整结果见 [63 次计时](timing.csv) 与 [50 个策略](policies.csv)。','',
            '## 规模验证','','|目标|并行定价 LBBD 秒|有效下界|可行上界|完整航段 MILP|','|---:|---:|---:|---:|---|']
    for r in load('scale_check')['rows']:
        d=r['lbbd'];m=r.get('milp')
        lines.append(f"|{r['n']}|{d['seconds']:.3f}|{d['lb']:.6f}|{d['ub']:.6f}|"+(f"{m['status']}，{m['seconds']:.2f} 秒" if m else '未运行')+'|')
    lines+=['','布点种子 42，30 个情景。完整航段 MILP 在 10、20 目标下限时 30 秒。大规模 LBBD 只证实可行性与上述界。精确最优与时间限制必须分开报告。','']
    if (folder/'paired_scale.json').exists():
        paired=load('paired_scale')
        table(folder,'paired_scale',paired['rows'])
        lines+=['## 10 与 20 目标重复计时','','每种方法运行三次，轮换顺序。时间为墙钟秒数中位数，括号内为返回整数可行解的次数。加速比为单进程与双进程耗时中位数之比。','',
            '|目标|完整航段 MILP|单进程定价 LBBD|双进程定价 LBBD|并行加速比|','|---:|---:|---:|---:|---:|']
        for n in (10,20):
            groups=[[r for r in paired['rows'] if r['n']==n and r['method']==k] for k in ('arc_milp','price1','price2')]
            times=[statistics.median(r['wall_s'] for r in g) for g in groups]
            cells=[f"{v:.3f} ({sum(r['ub'] is not None for r in g)}/3)" for v,g in zip(times,groups)]
            lines.append(f'|{n}|'+ '|'.join(cells)+f'|{times[1]/times[2]:.2f}×|')
        lines+=['','[18 次求解记录](paired_scale.csv) 包含方法、状态、上下界和用时。航段 MILP 使用 30 秒求解器时限。两种 LBBD 共用相同搜索预算，时间包含建模与清理。该比较不衡量到达相同最优性间隙的速度。','']
    (folder/'REPORT.md').write_text('\n'.join(lines))

if __name__=='__main__':report(campaign.OUT)
