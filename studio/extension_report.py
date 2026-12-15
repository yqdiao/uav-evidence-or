"""Rebuild all tables from saved, matched instance records."""
import csv,json,statistics,math
from pathlib import Path
import campaign as run,external_eval as ext,fleet,extension_check
from report import table
from storm_blocks import resample
from statistics import mean,median
def home(z):return '+'.join('B'+str(j+1) for j in z)
def compare(name,a,pair,plans,where='pool',j=3,m=2,year=2026):
    p,q=[next(r['scores'][where] for r in plans if z==r['z']) for z in pair]
    return dict(experiment=name,year=year,n=a.get('n',10),seed=a['seed'],j=j,m=m,wind=where,
        neutral=home(pair[0]),averse=home(pair[1]),changed=int(pair[0]!=pair[1]),
        mean0=p['mean'],mean5=q['mean'],cvar0=p['cvar'],cvar5=q['cvar'],
        delta_mean=q['mean']-p['mean'],delta_cvar=q['cvar']-p['cvar'])
def aggregates(rows):
    return dict(count=len(rows),changed=sum(r['changed'] for r in rows),
        better=sum(r['delta_cvar']<-1e-8 for r in rows),worse=sum(r['delta_cvar']>1e-8 for r in rows),
        **{k:mean(r[k] for r in rows) for k in ['mean0','mean5','cvar0','cvar5','delta_cvar']})
def report(folder=ext.OUT,partial=False):
    stats=extension_check.validate(folder,partial,include_matched=not partial or len(list((folder/'matched').glob('n*.json')))==15)
    load=lambda n:json.loads((folder/(n+'.json')).read_bytes())
    result=dict(stats=stats,bounds=[],milp=[],comparison=[],rolling=[],exact=[],sizes=[],methods=[])
    control='matched' if stats.get('matched')==15 else 'cold'
    t=load('tight');x=load('external');ff=load('fleet');fh=load('fleet_hold');dp=load('fleet_exact')
    tr=load('rolling_train');ho=load('rolling_hold')
    old=json.loads((run.OUT/'training.json').read_bytes())
    ids=['pool']+[r['sid'] for r in x['storms']]
    for a,b,c,d,h in zip(old['cases'],t['cases'],x['cases'],ff['cases'],fh['cases']):
        for p,q in zip(a['policies'],b['policies']):
            result['bounds'].append(dict(seed=a['seed'],n=a['n'],lam=p['lam'],bases=home(p['z']),old_lb=p['lb'],new_lb=q['lb'],
                ub=p['ub'],old_gap=p['relative_gap'],new_gap=q['relative_gap'],gain_pp=100*(p['relative_gap']-q['relative_gap']),seconds=b['seconds']))
        if a['n']>=30:
            for phase in (['cold','matched','warm'] if control=='matched' else ['cold','warm']):
                path=folder/phase/f"n{a['n']}_s{a['seed']}.json"
                if not path.exists() and partial:continue
                r=json.loads(path.read_bytes())
                result['milp'].append(dict(n=a['n'],seed=a['seed'],phase=phase,solver=r.get('version','SciPy 1.17.1 / HiGHS 1.12.0'),status=r['status'],limit_s=r['limit'],wall_s=r['wall_s'],lb=r['lb'],
                    ub=r['ub'],given_ub=r.get('archived_ub'),improved=int(phase=='warm' and r['ub'] is not None and r['ub']<r['archived_ub']-1e-7),
                    lbbd_seconds=b['seconds'],lbbd_lb=b['lb'],lbbd_ub=b['ub'],instance=r['instance']))
        for sid in ids:
            result['comparison'].append(compare('original',c,c['policies'],c['plans'],sid))
            for v in d['designs']:
                result['comparison'].append(compare('fleet',d,[p['z'] for p in v['policies']],h['plans'],sid,v['j'],v['m']))
    for a,b in zip(tr['cases'],ho['cases']):
        for v in a['decisions']:
            for sid in b['plans'][0]['scores']:
                result['rolling'].append(compare('exact',a,[p['z'] for p in v['policies']],b['plans'],sid,v['j'],v['m'],a['year']))
    for a in dp['cases']:
        for v in a['decisions']:
            for r in v['decisions']:
                result['exact'].append(dict(j=v['j'],m=v['m'],seed=a['seed'],lam=r['opt']['lam'],z=home(r['z']),optimal=home(r['opt']['z']),
                   optimum=r['opt']['ub'],total_error=r['ratio'],deployment_error=r['deployment'],routing_error=r['ratio']-r['deployment']))
    for name in ['bounds','milp','comparison','rolling','exact']:
        table(folder,name,result[name])
    for n in run.SIZES:
        rs=[r for r in result['bounds'] if r['n']==n and r['lam']==.5]
        c=[r for r in result['milp'] if r['n']==n and r['phase']==control]
        h=[r for r in result['milp'] if r['n']==n and r['phase']=='warm']
        result['sizes'].append(dict(n=n,old=mean(r['old_gap'] for r in rs),new=mean(r['new_gap'] for r in rs),
            gain=mean(r['gain_pp'] for r in rs),seconds=median(r['seconds'] for r in rs),cold=len(c),warm=len(h),
            cold_s=median(r['wall_s'] for r in c) if c else None,warm_s=median(r['wall_s'] for r in h) if h else None,
            cold_sol=sum(r['ub'] is not None for r in c),warm_sol=sum(r['ub'] is not None for r in h),improved=sum(r['improved'] for r in h)))
    for name,j,m in [('original',3,2)]+[('fleet',*z) for z in fleet.DESIGNS]:
        rs=[r for r in result['comparison'] if r['wind']=='pool' and (r['experiment'],r['j'],r['m'])==(name,j,m)]
        result['methods'].append(dict(experiment=name,j=j,m=m,patterns=math.comb(j,m),**aggregates(rs)))
    result['years']=[]
    for year,v in ho['folds'].items():
        rs=[r for r in result['rolling'] if str(r['year'])==year and r['wind']=='pool']
        result['years'].append(dict(year=int(year),events=len({w['sid'] for w in v['test']}),hours=len(v['test']),excluded=v['excluded'],**aggregates(rs)))
    result['storms']=x['storms']
    result['source_hash']=t['train_sha256']
    if stats.get('iteration_pairs'):
        import bound_study
        result['iterations']=bound_study.audit(folder,old,t)
        table(folder,'iterations',[r for c in load('bound_study')['cases'] for r in c['rows']])
    result['blocks']=resample(folder)
    for a,b in zip(result['blocks'],result['methods']):
        assert abs(a['observed']-b['delta_cvar'])<1.e-9
    result['cold_source']=control
    paths=sorted(p for p in folder.rglob('*') if p.is_file() and p.suffix in ('.json','.csv','.nc','.gz') and p.name!='summary.json')
    result['checksums']={str(p.relative_to(folder)):run.engine.digest(p.read_bytes()) for p in paths if control=='matched' or p.parent.name!='matched'}
    run.write(folder/'summary.json',{k:v for k,v in result.items() if k not in ['rolling','comparison']})
    import verify_blocks
    verify_blocks.verify(folder)
    lines=['# 大规模部署与风险回测','',
        '固定风场代理、两分钟到达期限和原模型损失。所有结果仅供回溯仿真。下表按 5 个布点种子取平均，风险权重 0.5，CVaR 置信水平 90%。','',
        '## 强化定价下界与限时求解','','|目标|原间隙|新间隙|缩小百分点|强化 LBBD 秒|冷启动秒|热启动秒|冷启动可行|热启动可行|热启动改善|',
        '|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in result['sizes']:
        prefix=f"|{r['n']}|{r['old']:.2%}|{r['new']:.2%}|{r['gain']:.2f}|{r['seconds']:.2f}|"
        lines.append(prefix+(f"{r['cold_s']:.2f}|{r['warm_s']:.2f}|{r['cold_sol']}/{r['cold']}|{r['warm_sol']}/{r['warm']}|{r['improved']}|" if r['warm'] else '—|—|—|—|—|'))
    timing=[r for r in result['milp'] if r['phase'] in (control,'warm')]
    if control=='matched':
        initial=[r for r in result['milp'] if r['phase']=='cold']
        lines+=['',f"表内冷、热启动均使用 highspy {timing[0]['solver']} 同一建模接口。CSV 中 matched 与 warm 是这两组。另保留首轮 SciPy 冷启动 cold 的 {len(initial)} 次记录，返回整数解 {sum(r['ub'] is not None for r in initial)} 次，最长 {max(r['wall_s'] for r in initial):.2f} 秒。"]
    if control=='matched':
        lines+=['','|目标|冷启动下界中位数|热启动下界中位数|强化 LBBD 下界中位数|强化 LBBD 上界中位数|','|---:|---:|---:|---:|---:|']
        for n in [30,50,100]:
            a=[r for r in timing if r['n']==n and r['phase']=='matched']
            b=[r for r in timing if r['n']==n and r['phase']=='warm']
            med=lambda rr,k:'—' if any(r[k] is None for r in rr) else f'{median(r[k] for r in rr):.5f}'
            lines.append(f"|{n}|{med(a,'lb')}|{med(b,'lb')}|{med(a,'lbbd_lb')}|{med(a,'lbbd_ub')}|")
        lines+=['','上下界按同一规模 5 个种子分别取中位数。任一记录缺少该项时该列标为破折号。逐例间隙要用同一行上下界计算。']
    lines+=['',f"秒数为每组墙钟时间中位数。完整航段 MILP 保留全部 30 个风情景，名义时限 60 秒，实测最长 {max(x['wall_s'] for x in timing):.2f} 秒。热启动使用原双机方案，表中耗时不含预先生成初解。冷启动未返回整数解不能推断不可行。间隙缩小来自下界，未替换原可行路线。不同线程数、同时运行的其他任务和时限退出开销均影响墙钟时间。",'',
        '[50 个上下界](bounds.csv) · [限时记录](milp.csv) · [每次强化求解](tight.json)','',
        '## 2026 年新增五场风暴','','固定训练部署，逐小时重新排路线，每组先计算 125 小时的期望与尾部，再对 25 组等权平均。下降与上升均按规避减中性的尾部损失统计。','',
        '|方法|候选基地|飞机|组合数|改变驻机|尾部下降|尾部上升|中性期望|规避期望|中性 CVaR|规避 CVaR|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in result['methods']:
        lines.append('|'+('原双机定价' if r['experiment']=='original' else '统一局部搜索')+f"|{r['j']}|{r['m']}|{r['patterns']}|{r['changed']}|{r['better']}|{r['worse']}|{r['mean0']:.4f}|{r['mean5']:.4f}|{r['cvar0']:.4f}|{r['cvar5']:.4f}|")
    lines+=['','原双机定价和局部搜索采用不同的整数补救近似。扩容对照只能在统一局部搜索的五行内进行。每个开启基地驻一架同型机，未计增加机队的购置成本。','',
        '[按风暴和布点查看差值](comparison.csv) · [10 目标部署与路线误差](exact.csv)','',
        '## 尾部差异对风暴选择的敏感性','',
        '差值为风险规避减风险中性，负值表示改善。每次对所有布局和两种策略使用相同的风暴组合，按每个布局重新计算尾部，再取 25 组均值。','',
        '|方法|基地 / 机队|全部五场|逐一删去一场的范围|整场重抽样 2.5% 至 97.5% 分位|负差次数 / 3125|',
        '|---|---:|---:|---:|---:|---:|']
    for a in result['blocks']:
        lines.append('|'+('原双机定价' if a['experiment']=='original' else '统一局部搜索')+f"|{a['j']}/{a['m']}|{a['observed']:+.5f}|{a['omit_min']:+.5f} 至 {a['omit_max']:+.5f}|{a['lo']:+.5f} 至 {a['hi']:+.5f}|{a['below']}|")
    lines+=['','逐一剔除时保留四场风暴。整场有放回重抽五次，枚举 126 种计数组合并按排列数加权。仅有五个来源风暴，分位范围用于敏感性分析，不能据此声称统计显著。详见[整场配对计算](storm_blocks.csv)。','',
        '## 精确补救下的 10 目标年度回测' ,'','|年份|风暴编号|域内小时|域外小时|改变驻机 / 25|尾部降低|尾部上升|平均尾部变化|','|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in result['years']:
        lines.append(f"|{r['year']}|{r['events']}|{r['hours']}|{r['excluded']}|{r['changed']}|{r['better']}|{r['worse']}|{r['delta_cvar']:+.6f}|")
    lines+=['','2022–2025 年是按年向前回测，每年只用当年之前的风况。2026 年使用原 2025 年 10 月 18 日截止的训练分布。各年均复用 5 个种子和 5 种资源配置。不同年份共享训练信息，小时风存在相关性，不能将配对数量当作独立样本数。','',
        '### 精确解中发生驻机变化的组合','','|年|种子|基地 / 机队|中性|规避|留出期望变化|留出 CVaR 变化|','|---:|---:|---:|---|---|---:|---:|']
    for r in result['rolling']:
        if r['wind']=='pool' and r['changed']:
            lines.append(f"|{r['year']}|{r['seed']}|{r['j']}/{r['m']}|{r['neutral']}|{r['averse']}|{r['delta_mean']:+.6f}|{r['delta_cvar']:+.6f}|")
    lines+=['','[逐年和逐风暴配对结果](rolling.csv) · [模型、假设与复现](../EXTENSION.md)','']
    if result.get('iterations'):
        gap=[mean(r['gaps'][k] for r in result['iterations']) for k in (0,2,3)]
        times=[r['seconds'] for r in result['bounds'] if r['lam']==.5 and r['n']>=30]
        changes=sum(r['changed'] for r in result['years'])
        lines[4:4]=['## 主要结果','',
            f"- 按 25 组实例等权，原间隙 {gap[0]:.2%}，120 轮后 {gap[1]:.2%}，追加 360 轮后 {gap[2]:.2%}。可行上界保持不变。",
            f"- 30–100 目标的 {len(times)} 组强化 LBBD 均给出全情景可行解与有效下界，最慢 {max(times):.2f} 秒。限时搜索仍有未闭合间隙。",
            f"- 十目标逐年精确回测的 125 组配置中，{125-changes} 组未改变驻机。五场新增风暴的重抽样结果不支持风险规避稳定降低尾部损失。",'']
        idx=lines.index('## 2026 年新增五场风暴')
        lines[idx:idx]=['## 继续增加定价迭代的边际收益','','|目标|原间隙|仅加强森林等解析界|再加 120 轮|再保留 360 轮较优界|额外缩小百分点|额外计算秒|','|---:|---:|---:|---:|---:|---:|---:|']+[
            '|'+str(r['n'])+'|'+''.join(f'{v:.2%}|' for v in r['gaps'])+f"{r['pp']:.3f}|{r['increment_s']:.2f}|" for r in result['iterations']]+['',
            '以上均固定首版上界。360 轮从头运行并与 120 轮结果取较强者。额外时间为每组 90 个情景与基地对的额外定价调用耗时之和，再取 5 个种子的中位数。不可与双进程整机墙钟时间相加。详见[逐种子迭代记录](iterations.csv)。','']
    (folder/'REPORT.md').write_text('\n'.join(lines))
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('--partial',action='store_true')
    p.add_argument('--out',type=Path,default=ext.OUT)
    a=p.parse_args()
    report(a.out,a.partial)
