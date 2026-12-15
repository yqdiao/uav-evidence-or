"""Generate machine-readable summaries and the Chinese research report."""
from verify_frontier import OUT,read,run,pl,tm,mix,csvrows,manifest,validate,close
from risk_path import metrics
from statistics import mean
from pathlib import Path
import argparse
from report import table
def generate(folder):
    counts=validate(folder)
    price=read(folder/'price.json');risk=read(folder/'risk.json');cds=read(folder/'cds.json')
    data=read(folder/'large.json')['records'];vals=read(folder/'multipliers.json')['values']
    pl.init(folder)
    import improve
    sol=read(folder/'incumbents.json')
    post=read(folder/'reprice.json')
    large=improve.summary(data,post+vals[len(post):],sol)
    baseline=improve.summary(data,vals,sol)
    for r,b in zip(large,baseline,strict=True):
        r['dual_gap']=b['dual_gap'];r['route_gap']=b['gap']
    table(folder,'final',large)
    improved=sum(b['ub']<a['ub']-1e-8 for a,b in zip(data,sol,strict=True))
    assert len(large)==40
    exact=[]
    for kind in (0,1):
        for cap in (0,1):
            pool=[]
            for v in mix.patterns(kind,mix.CAPS[cap]):
                rows=[r for r in price if r['source']=='mixed' and r['seed']==42 and r['z']==list(v[:3]) and r['types'][-1]==kind]
                assert [x['j'] for x in rows]==list(range(30))
                pool.append(dict(status='VERIFIED',z=list(v[:3]),loss=[x['ub'] for x in rows],lb=[x['lb'] for x in rows]))
            for lam in (0.,.5):
                opt=run.choose(pool,pl.wind,lam)
                ref=next(r for r in csvrows(folder,'capacity') if (int(r['seed']),int(r['kind']),int(r['cap']),float(r['alpha']),float(r['lam']))==(42,kind,cap,.9,lam))
                close(opt['ub'],ref['obj'])
                assert opt['ub']-opt['lb']<(1+lam)*2.1e-7
                exact.append(dict(kind=kind,cap=cap,lam=lam,home='+'.join('B'+str(i+1) for i in opt['z']),count=len(pool),
                    lb=opt['lb'],ub=opt['ub'],gap=opt['relative_gap'],dp=float(ref['obj'])))
    table(folder,'exact',exact)
    scale=csvrows(folder,'scale')
    assert len(scale)==150
    groups=[]
    for n in run.SIZES:
        for j,m in ((6,3),(8,3),(8,4)):
            r=[a for a in scale if int(a['n'])==n and int(a['j'])==j and int(a['m'])==m and float(a['lam'])==.5]
            assert len(r)==5
            groups.append(dict(n=n,j=j,m=m,old=mean(float(a['old_gap']) for a in r),new=mean(float(a['new_gap']) for a in r)))
    storms=csvrows(folder,'storms')
    for row in risk['examples']:
        if row['source']!='archive':continue
        loo=[r for r in storms if int(r['year'])==row['year']]
        row.update(low=min(float(x['leave_out']) for x in loo),high=max(float(x['leave_out']) for x in loo),
                   flips=[x['sid'] for x in loo if int(x['flip'])])
    demo=[dict(ix=i,home='+'.join('B'+str(k+1) for k in z[:3]),kind=z[3]) for i,z in enumerate(pl.m['patterns'])]
    d=dict(**risk,counts=counts,scale=groups,exact=exact,large=large,patterns=demo,storms=cds['storms'],cross=cds['cross_max'],
           discrepancy=max(abs(r['ub']-r['reference']) for r in price),nodes=sum(r['nodes'] for r in price),
           improved=sum(r['ub']<r['initial']-1e-8 for r in data),calls=sum(r['calls'] for r in data),
           closed=sum(r['exact_prices'] for r in data),checksums=manifest(folder))
    run.write(folder/'summary.json',d)
    report=['# 多基地分支定价与风险敏感性实验','',
    '固定时点历史模拟。道路目标、设备和基地容量为受控设置。以下主比较采用 α = 90%、λ = 0.5。差值均为规避减中性，负值表示损失降低。详见[实验设计与复现方法](../FRONTIER.md)。',
    '', '## 为什么风险权重很少改变部署','',
    '先对每组比较所有候选部署的训练期望和尾部损失。若风险中性部署同时最小化两者，任意非负权重都保留它为最优解。其余组可计算首次切换的临界权重。下表每行使用相同的 125 组十目标实例，改变数与升降数均为组数。','',
    '|置信水平|中性也达到最低尾损|改变部署|样本外降低|样本外升高|平均尾损变化|','|---:|---:|---:|---:|---:|---:|']
    report.extend(f"|{r['alpha']:g}|{r['dominant']}|{r['changed']}|{r['down']}|{r['up']}|{r['test_dt']:+.6f}|" for r in risk['sweep'] if r['lam']==.5)
    report+=['','90% 下，权重从 0.5 提高到 10 仍仅 3 组改变。99% 下，权重 10 有 26 组改变，其中 17 组留出尾损升高。30 个代表风的极端尾部可能仅由一个原子决定。5,000 条网格记录共享布局和风暴，不能当成独立样本。','',
    '[40 组参数汇总](sensitivity.csv) · [逐组临界权重与留出差值](sweep.csv) · [冻结选择](fit.json) · [逐时补救值](outcomes.json)','',
    '## 风况改变后，尾部排序如何反转','',
    '下表仅列主设置下改变驻机的三组。将留出风映射到最近的训练风，保持训练代表不变，再按映射频数重算尾部。最后一列每次删去一整场风暴，两种策略都不重新选址。','',
    '|年份与种子|候选地 / 机数|临界 λ|训练差|重赋权差|留出差|逐场剔除范围|','|---|---|---:|---:|---:|---:|---|']
    report.extend(f"|{r['year']} · {r['seed']}|{r['j']} / {r['m']}|{r['threshold']:.4f}|{r['train_dt']:+.6f}|{r['mapped_dt']:+.6f}|{r['test_dt']:+.6f}|{r['low']:+.6f} 至 {r['high']:+.6f}|" for r in risk['examples'] if r['source']=='archive')
    report+=['','2022 年重赋权后优势仍在，换成实际留出风矢量后才反转。2025 年重赋权已经使差值变号。2026 年剔除 SAUDEL 后差值转正。该分解依赖最近邻映射，只用于解释这一组样本。','',
    '[风向量分布距离与分量均值](shift.csv) · [逐场剔除](storms.csv) · [逐策略尾部小时与概率贡献](tail_hours.csv)','',
    '## 同型与异质机队','',
    '四个候选基地、三架机，10 个目标，5 个种子等权。每组用 30 个训练风选址，固定部署后用 125 个 CDS 小时重新优化路线。“共址”计有两架机驻同一基地的布局数。','',
    '|机队|容量|可选组合|共址|训练目标|留出均值|留出 CVaR|','|---|---|---:|---:|---:|---:|---:|']
    report.extend(f"|{['AAA','AAB'][r['kind']]}|{['1111','1212'][r['cap']]}|{r['count']}|{r['shared']}/5|{r['obj']:.5f}|{r['test_mean']:.5f}|{r['test_tail']:.5f}|" for r in risk['capacity'])
    report+=['','A 和 B 同时改变空速、电池和功率。此对照不单独识别异质性、速度或电池的效应。详见[800 条对照](capacity.csv)和[所有组合的补救值](mixed.json)。','',
    '## 精确与预算受限分支定价','',
    f"10 目标的 1,224 个定驻地、定风况子问题均在容差内求解，合计 {d['nodes']:,} 个分支节点。与子集动态规划的最大目标差为 {d['discrepancy']:.3g}。两者共用单机非支配标签。另用 31 个独立小例检验可行性和最优值，用 448 次定价对照检验截断界及完整定价。",'',
    '种子 42 对全部 34 种驻机与机型组合、30 个风完成精确分支定价。先按情景汇总期望与 CVaR，再在规则允许的组合内求最小。','',
    '|机队|容量|部署|下界|上界|DP|','|---|---|---|---:|---:|---:|']
    report.extend(f"|{['AAA','AAB'][x['kind']]}|{['1111','1212'][x['cap']]}|{x['home']}|{x['lb']:.9f}|{x['ub']:.9f}|{x['dp']:.9f}|" for x in exact if x['lam']==.5)
    report+=['','[精确第一阶段](exact.csv) · [逐子问题定价记录和路线](price.json)','',
    f"预算受限版本另跑 5,100 个子问题，{d['calls']:,} 次单机定价中 {d['closed']:,} 次搜索完成，{d['improved']} 个子问题在初始解后改善上界。下表固定种子 42、AAB 机队和容量 1212，比较追加 240 轮乘子优化前后的间隙。乘子优化固定可行上界，最后单独改进可行路线，{improved:,} 个子问题的损失进一步降低。10 目标专用精确结果见上表。20 目标进一步用固定乘子做完整单机定价。",'',
    '|目标|可行部署|下界|上界|初始间隙|强化下界后|再优化路线后|最终间隙|','|---:|---|---:|---:|---:|---:|---:|---:|']
    report.extend(f"|{x['n']}|{x['home']}|{x['lb']:.6f}|{x['ub']:.6f}|{x['first_gap']:.2%}|{x['dual_gap']:.2%}|{x['route_gap']:.2%}|{x['gap']:.2%}|" for x in large if x['lam']==.5 and x['cap']==x['kind']==1 and x['n']>10)
    report+=['','10 和 20 目标在 240 轮的固定乘子下共 6,120 次单机定价均穷尽。完整定价可改善对偶界，无法单独证明多机整数最优。30 至 100 目标没有做这一轮完整定价。','',
    '[最终结果](final.csv) · [完整单机定价](reprice.csv) · [路线改进](refined.csv) · [改进路线](incumbents.json) · [单独强化下界](tightened.csv) · [初始界与路线](large.json) · [240 轮乘子](multipliers.json)','',
    '## 更多基地的同型配置','',
    '单独对原扩容实验中 94,500 个不同的布点、规模、驻机、风况组合强化下界，不改可行解。每组为 5 个种子的相对间隙均值。这里使用松弛定价。','',
    '|目标|基地 / 机数|旧间隙|新间隙|','|---:|---|---:|---:|']
    report.extend(f"|{x['n']}|{x['j']} / {x['m']}|{x['old']:.2%}|{x['new']:.2%}|" for x in groups)
    report+=['','[逐配置上下界](scale.csv) · [与原始 fleet.json 同序的逐情景下界](scale.json)','',
    '## ERA5 原始数据核对','',
    f"CDS 单点时序含 1,512 小时。五个事件合计 125 小时全部匹配，和原 Open-Meteo ERA5 归档相比最大矢量差 {max(r['maximum'] for r in cds['storms']):.5f} m/s，10 m/s 域内外判断无变化。与已有区域 NetCDF 重叠 25 小时的最大差为 {cds['cross_max']:.5f} m/s。2026 年重复计算 1,000 条策略记录，CVaR 最大绝对变化 {risk['check']['max_tail_diff']:.6f}，差值变号 {risk['check']['switches']} 次。两种来源共享 ERA5，不构成独立气象观测。",'',
    '原区域请求的 2×2 格点已用四份官方单点时序补齐。五场各取 48 个 UTC 小时，共 960 个格点小时。与 MAYSAK 原区域文件重叠的 48 小时、4 个格点、两项风分量全部核对。各场派生文件以 derived_ 开头。详见[原始文件和派生切片索引](grid.json)。','',
    '[CDS 产品](https://doi.org/10.24381/1cf1ad76) · [原始压缩响应](era5.zip) · [原始 NetCDF](era5.nc) · [请求、哈希及逐时分量](cds.json)']
    (folder/'REPORT.md').write_text('\n'.join(report)+'\n')
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=OUT)
    generate(parser.parse_args().out)
