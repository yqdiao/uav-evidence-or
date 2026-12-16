"""Render the registered stages and paired policy comparisons from verified records."""
import argparse,csv,statistics
from pathlib import Path
from verify_parallel import validate,manifest,read,run,pr,pf,FRONT
from report import table
mean=statistics.mean
def make(folder,deep=False):
    counts=validate(folder,deep)
    fit=read(folder/'fit.json');data=pr.rows(folder)
    with (FRONT/'final.csv').open(encoding='utf-8-sig') as f:
        prev={int(r['n']):float(r['gap']) for r in csv.DictReader(f) if r['kind']=='1' and r['cap']=='1' and float(r['lam'])==.5}
    bounds=[]
    for t in fit['traces']:
        a=t['stages'];s=a[-1];seed=t['seed'];n=t['n']
        def val(i):return pr.gap(a[min(i,len(a)-1)])
        assert all(u['lb']<=v['lb']+1e-7 and u['ub']>=v['ub']-1e-7 for u,v in zip(a,a[1:]))
        bounds.append(dict(n=n,seed=seed,initial_lb=a[0]['lb'],initial_ub=a[0]['ub'],base=val(0),parallel=val(1),
                           polish=val(2),time_price=val(3),bundle=val(4),gap=val(5),lb=s['lb'],ub=s['ub'],
                           old_42=prev[n] if seed==42 else '',seconds=t['seconds']))
    table(folder,'bounds',bounds)
    stats=[]
    for n in run.SIZES:
        v=[a for a in bounds if a['n']==n]
        stats.append(dict(n=n,**{k:mean(a[k] for a in v) for k in ('base','parallel','polish','time_price','bundle','gap')},
                          minimum=min(a['gap'] for a in v),maximum=max(a['gap'] for a in v)))
    table(folder,'means',stats)
    effects=[]
    for lam,rho in pr.GRID[1:]:
        v=[a for a in data if a['lam']==lam and a['rho']==rho]
        control=[a for a in data if a['lam']==(.5 if rho else 0.) and a['rho']==0.]
        assert [(a['n'],a['seed'],a['cap']) for a in v]==[(a['n'],a['seed'],a['cap']) for a in control]
        diff=[a['test_cvar']-b['test_cvar'] for a,b in zip(v,control)]
        effects.append(dict(lam=lam,rho=rho,vs='nominal' if rho else 'neutral',pairs=len(v),
                            changed=sum(a['home']!=b['home'] for a,b in zip(v,control)),down=sum(d<-1e-8 for d in diff),
                            up=sum(d>1e-8 for d in diff),delta=mean(diff)))
    table(folder,'effects',effects)
    s=dict(seeds=run.SEEDS,sizes=run.SIZES,counts=counts,traces=fit['traces'],rows=data,stats=stats,effects=effects,checksums=manifest(folder))
    run.write(folder/'summary.json',s)
    fmt=lambda a:f'{100*a:.2f}%'
    txt=['# 异质机队并行 LBBD 实验报告','',
         '实验固定 4 个候选基地、两架 A 型与一架 B 型无人机。目标从澳门道路网抽取，五个种子为 42、1729、2026、73、911。机型、容量和任务均为受控设置。每组共用 30 个训练风情景。结果仅用于历史仿真，未引入人工证据标注。','',
         '## 最优性间隙','',
         '下表固定容量 (1,2,1,2)、α = 90%、λ = 0.5、ρ = 0。先逐种子计算 (UB − LB) / UB，再对五个种子等权平均。初始列汇总本轮 24 个部署的点割和第一次路线改进。每一列均保留之前的有效界，计算投入逐步增加。','',
         '|目标数|初始|并行主循环|重点强化|时间下界定价|第一轮列生成|最终|最终范围|',
         '|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in stats:
        txt.append('|'+str(r['n'])+'|'+'|'.join(fmt(r[k]) for k in ('base','parallel','polish','time_price','bundle','gap'))+'|'+fmt(r['minimum'])+' 至 '+fmt(r['maximum'])+'|')
    txt+=['','10 目标每组达到绝对容差 10⁻⁶。20–100 目标仍有非零间隙，所得部署为已验证可行解。阶段改善包含增加的计算量，不能据此推断同等时限下的加速比。','',
          '## 与上一版相同布点的比较','',
          '上一版大规模实验只覆盖种子 42。下表固定该种子、机队、容量、风和风险参数，直接读取[旧版归档](../frontier/final.csv)。','',
          '|目标数|旧版间隙|本轮间隙|缩小百分点|最终下界|最终上界|','|---:|---:|---:|---:|---:|---:|']
    for r in bounds:
        if r['seed']==42 and r['n']>10:
            txt.append(f"|{r['n']}|{fmt(r['old_42'])}|{fmt(r['gap'])}|{100*(r['old_42']-r['gap']):.2f}|{r['lb']:.6f}|{r['ub']:.6f}|")
    txt+=['','## 固定驻机后的留出风评价','',
          '两种容量、五个布点、五档规模共 50 组。第一行以风险中性为对照，后四行以普通均值加 CVaR 为对照。仅扰动 CVaR 的概率分布，期望保持名义权重。差值为新策略减对照。','',
          '|ρ|对照|改变部署|尾损降低|尾损升高|平均留出 CVaR 差|','|---:|---|---:|---:|---:|---:|']
    for e in effects:
        txt.append(f"|{fmt(e['rho'])}|"+('中性' if not e['rho'] else '普通 CVaR')+f"|{e['changed']}|{e['down']}|{e['up']}|{e['delta']:+.6f}|")
    changed=[]
    for a,b in zip(data[::6],data[1::6],strict=True):
        if a['home']!=b['home']:
            changed.append(f"|{a['n']}|{a['seed']}|{'1212' if a['cap'] else '1111'}|{pr.flat([a])[0]['home']}|{pr.flat([b])[0]['home']}|{b['test_cvar']-a['test_cvar']:+.6f}|")
    if changed:
        txt+=['','普通 CVaR 相对风险中性改变驻机的组合如下。同一布点、相同驻机在两种容量下的留出结果按设计复用。','','|目标|种子|容量|风险中性|风险规避|留出尾损差|','|---:|---:|---:|---|---|---:|',*changed]
    txt+=['','共用 5 场 2026 年风暴的 125 个小时。训练策略先冻结，相同实例和驻机组合只回放一次。10 目标采用归档动态规划值，其余用可行路线估计。50 组共享天气样本，不能视为独立风暴。有限求解间隙和路线近似均可能影响排序，结果不证明某种风险设定普遍占优。','',
          '## 验证范围','',
          f"逐条回放 {counts['training']:,} 条训练记录和 {counts['refined']:,} 条强化记录。10 目标与独立动态规划对照 {counts['dp']:,} 次。时间下界定价单机闭合 {counts['time_closed']:,} / {counts['time_prices']:,} 次，两轮列生成合计单机闭合 {counts['bundle_closed']:,} / {counts['bundle_prices']:,} 次。单机闭合只针对给定乘子。留出阶段去重后有 {counts['held_layouts']} 个实例与驻机组合，回放 {counts['test_routes']:,} 条路线，另核对 {counts['test_dp']:,} 个动态规划值。",'',
          '[复现与算法](../PARALLEL.md) · [逐组界](bounds.csv) · [300 个策略](policies.csv) · [风险对照](effects.csv) · [归档与哈希](summary.json)']
    (folder/'REPORT.md').write_text('\n'.join(txt)+'\n')
    print(counts)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=pf.OUT);p.add_argument('--deep',action='store_true')
    a=p.parse_args();make(a.out,a.deep)
