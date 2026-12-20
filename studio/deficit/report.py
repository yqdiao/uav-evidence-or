"""Build audited endpoint and paired diagnostics. No time checkpoints enter shorter-budget comparisons."""
import argparse,csv,gzip,json
from pathlib import Path
from statistics import mean,median
from collections import defaultdict
import audit
here=Path(__file__).resolve().parent
modes=('focus','deficit','fixed','weak','noD','keepPrice')
labels=dict(zip(modes,('原竞争调度','完整不足量调度','固定前16个部署','原路径松弛','取消收益反馈','保留原定价频率')))
def avg(rows,key):
    return mean(r[key] if key in r else r['bp'][key] for r in rows)
def name(key):
    return {'all':'全部','random':'随机','cluster':'聚集'}[key]
def writecsv(path,rows):
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
def rollup(rows,lim,design,mode):
    d=dict(limit=lim,design=design,mode=mode,runs=len(rows))
    for key in ('lb','ub','expected','cvar','gap','pdi','first','cpuSec','callback','near','rows','prices','reclaimed',
                'reclaimedUpper','closed','w8','w16','w32','w64','supportCalls','supportRows','supportHits','supportLift',
                'cutUnique','cutUseful','cutHits','cutLift','pricedMass','treeMass','subsetMass','branchMass','winUpper','winLower'):
        d[key]=avg(rows,key)
    d.update(below10=sum(r['gap']<10 for r in rows),misses=sum(r['callback']>lim for r in rows),
             maxcallback=max(r['callback'] for r in rows),
             normalized_pdi=100*d['pdi']/lim,
             gap_after_misses=mean(r['gap'] if r['callback']<=lim else 100 for r in rows),
             support_pp=mean(100*r['bp']['supportLift']/r['ub'] for r in rows),
             cut_pp=mean(100*r['bp']['cutLift']/r['ub'] for r in rows),
             required_lb_pct=mean(100*(.9*r['ub']/r['lb']-1) for r in rows))
    return d
def compute(records,limits):
    summary=[];pairs=[];matched=[]; diagnostic=[]
    for lim in limits:
        for design in ('all','random','cluster'):
            cell=[r for r in records if r['limit']==lim and (design=='all' or r['design']==design)]
            g={m:{(r['index'],r['rep']):r for r in cell if r['mode']==m} for m in modes}
            for m in modes:
                summary.append(rollup(list(g[m].values()),lim,design,m))
            for m in modes:
                if m=='deficit':continue
                layouts=defaultdict(list);seeds=defaultdict(list)
                for k,r in sorted(g['deficit'].items()):
                    # Exact sequential decomposition. Positive numbers favor the candidate.
                    b=g[m][k]
                    lower=100*(r['lb']-b['lb'])/b['ub']
                    upper=100*r['lb']*(1/r['ub']-1/b['ub'])
                    delta=b['gap']-r['gap']
                    assert abs(delta-(lower+upper))<1e-7
                    layouts[k[0]].append(delta);seeds[r['seed']].append(delta)
                    if design=='all':
                        matched.append(dict(limit=lim,reference=m,index=k[0],rep=k[1],seed=r['seed'],design=r['design'],
                          advantage_pp=delta,lb_pp=lower,ub_pp=upper,pdi_gain=b['pdi']-r['pdi'],on_time=max(b['callback'],r['callback'])<=lim))
                changes=[mean(x) for x in layouts.values()]
                w=sum(x>1e-7 for x in changes);l=sum(x< -1e-7 for x in changes)
                diffs=[mean(x) for x in seeds.values()]
                leave=[(sum(diffs)-x)/(len(diffs)-1) for x in diffs]
                pairs.append(dict(limit=lim,design=design,reference=m,advantage_pp=mean(changes),
                  median_layout_pp=median(changes),wins=w,ties=len(changes)-w-l,losses=l,
                  lb_pp=mean(100*(r['lb']-g[m][k]['lb'])/g[m][k]['ub'] for k,r in g['deficit'].items()),
                  ub_pp=mean(100*r['lb']*(1/r['ub']-1/g[m][k]['ub']) for k,r in g['deficit'].items()),
                  pdi_gain=avg(list(g[m].values()),'pdi')-avg(list(g['deficit'].values()),'pdi'),
                  min_leave_one_seed=min(leave),max_leave_one_seed=max(leave)))
            # This post-hoc envelope is a diagnostic only. It spends six budgets per case.
            for k,r in g['deficit'].items():
                lb=max(x[k]['lb'] for x in g.values())
                ub=min(x[k]['ub'] for x in g.values())
                assert lb<=ub+1e-7
                if design=='all':diagnostic.append(dict(limit=lim,index=k[0],rep=k[1],seed=r['seed'],design=r['design'],
                    best_lb=lb,best_ub=ub,pooled_gap=100*(1-lb/ub),lower_gain=100*(lb-r['lb'])/r['ub'],
                    upper_gain=100*lb*(1/ub-1/r['ub']),lb_needed_for_10pct=.9*ub-lb))
    return summary,pairs,matched,diagnostic
def markdown(rows,summary,pairs,diagnostic,limits):
    lines=['# 百目标部署的协同搜索与共享范围','',
      '每组均从同一布局的同一部署和 30 个风情景航线开始，各预算独立启动。下表以每个布局的两次重复等权计算，再对布局等权平均。Gap 为各次相对间隙的均值，PDI 为间隙积分，单位为秒，二者越小越好。首解栏只包含共同解复核及初始化。超时处罚列将迟交记为 100%，只作交付敏感性分析。','',
      '|预算|配置|LB|UB|Gap (%)|PDI|首解|CPU 秒|最长回调|迟交|超时处罚 (%)|低于 10%|',
      '|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in summary:
        if r['design']=='all':
            lines.append('|{limit}|{mode}|{lb:.5f}|{ub:.5f}|{gap:.4f}|{pdi:.4f}|{first:.3f}|{cpuSec:.2f}|{maxcallback:.4f}|{misses}/{runs}|{gap_after_misses:.4f}|{below10}/{runs}|'.format(**r))
    lines+=['','## 等时消融','',
      '表中正值表示完整协调器更好。对照 Gap 减完整 Gap，先固定对照上界、换入完整下界，然后固定完整下界、换入完整上界。两个分量之和严格等于总差。该顺序给出记账分解，不能识别因果效应。胜平负以布局两次重复的平均差计，平局阈值为 10⁻⁷ 个百分点。逐次去掉同一种子下的两类布局，给出剩余三种子的平均差范围，仅衡量敏感性。','',
      '|秒|布局|对照|Gap 差 (百分点)|下界分量|上界分量|PDI 节省 (秒)|胜/平/负|去一种子范围|',
      '|---:|---|---|---:|---:|---:|---:|---:|---|']
    for r in pairs:
        lines.append('|{limit}|{design}|{reference}|{advantage_pp:+.4f}|{lb_pp:+.4f}|{ub_pp:+.4f}|{pdi_gain:+.4f}|{wins}/{ties}/{losses}|[{min_leave_one_seed:+.3f}, {max_leave_one_seed:+.3f}]|'.format(**r))
    lines+=['','## 共享下界的作用','',
       '接近部署的风险下界不超过 1.01 LB。结构与定价两列均为任务被接收时直接引起的全局下界增量之和，除以终点 UB 后乘 100。局部不足量改善包含未立即改变全局界的更新。定价、树及投影的不足量按阶段内差值累计，重新设定阶段目标的跳升不计。后续搜索可能替代较早的界，这些量不等同于去掉任务后终点损失的百分点。','',
       '|秒|布局|配置|Gap (%)|接近部署|结构命中批数|结构 (百分点)|有效定价割数|定价 (百分点)|树不足量改善|投影改善|定价改善|回收派发|',
       '|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for r in summary:
        if r['design']!='all':
            lines.append('|{limit}|{design}|{mode}|{gap:.4f}|{near:.1f}|{supportHits:.1f}|{support_pp:.4f}|{cutUseful:.1f}|{cut_pp:.4f}|{treeMass:.5f}|{subsetMass:.5f}|{pricedMass:.5f}|{reclaimed:.1f}|'.format(**r))
    lines+=['','## 距离 10% 还有多远','',
       '对相同布局、预算和重复，将六次运行最高 LB 与最低 UB 放到一起，可检查已有运行间互补的空间。这一事后组合消耗六份计算预算，不能作为单次限时结果。固定完整策略的 UB 时，使各实例分别达到 10% 所需的 LB 相对变动为 100(0.9 UB/LB − 1)，负值表示已经达标。','',
       '|秒|布局|完整 Gap (%)|六组合并 Gap (%)|固定 UB 所需 LB 变动均值 (%)|',
       '|---:|---|---:|---:|---:|']
    for r in summary:
        if r['mode']!='deficit':continue
        d=[e for e in diagnostic if e['limit']==r['limit'] and r['design'] in ('all',e['design'])]
        lines.append('|{limit}|{design}|{gap:.4f}|{pooled:.4f}|{required_lb_pct:+.3f}|'.format(**r,pooled=avg(d,'pooled_gap')))
    lines+=['','[协议与复现](README.md) · [终点明细](endpoints.csv) · [配对分解](matched.csv) · [核验数据](records.jsonl.gz)']
    return '\n'.join(lines)+'\n'

def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',nargs='?',type=Path,default=here/'records.jsonl.gz')
    parser.add_argument('--preview',type=Path,help='write diagnostics outside the release directory')
    parser.add_argument('--limits',type=int,nargs='+',choices=(15,60,120),default=[15,60,120])
    a=parser.parse_args()
    limits=sorted(set(a.limits))
    if not a.preview and limits!=[15,60,120]:parser.error('partial design requires --preview')
    dest=a.preview or here
    dest.mkdir(exist_ok=True,parents=True)
    data=audit.inputs(False)
    runs=audit.read_logs(a.source,modes,limits,[1,2])
    records=[]
    for k,rr in sorted(runs.items()):
        result=audit.audit_run(data,k,rr)
        r=rr[-1].copy()
        assert r['budget']==r['limit']
        r.update({j:result[j] for j in ('expected','cvar','sorties')})
        records.append(r)
    for i in range(8):
        cell=[r for r in records if r['index']==i]
        assert max(r['lb'] for r in cell)<=min(r['ub'] for r in cell)+1e-7
    if a.source.is_dir():
        with (dest/'records.jsonl.gz').open('wb') as f, gzip.GzipFile(fileobj=f,filename='',mode='wb',mtime=0) as z:
            for key in sorted(runs):
                for r in runs[key]:z.write((json.dumps(r,allow_nan=False,separators=(',',':'))+'\n').encode())
    summary,pairs,matched,diagnostic=compute(records,limits)
    fields='mode limit seed design index rep sha cpu effectiveCpu cpuSec first finished callback lb ub expected cvar gap pdi dispatch cuts complete sorties'.split()
    endpoints=[{**{k:r[k] for k in fields},'startDigest':r['initial']['digest'],
             'deployment0':'-'.join(map(str,r['z'])),**r['bp']} for r in records]
    for key,items in zip(('summary','pairs','matched','envelope','endpoints'),(summary,pairs,matched,diagnostic,endpoints)):
        writecsv(dest/(key+'.csv'),items)
    (dest/'RESULTS.md').write_text(markdown(records,summary,pairs,diagnostic,limits))
    page=dest/'deficit-results.html' if a.preview else here.parents[1]/'docs/map/deficit-results.html'
    template=(here/'template.html').read_text()
    assert template.count('__DATA__')==1
    def compact(v):
        if type(v)==float:return round(v,8)
        if type(v)==list:return [compact(x) for x in v]
        if type(v)==dict:return {k:compact(x) for k,x in v.items()}
        return v
    small=compact([{k:v for k,v in r.items() if k not in ('plans','loss')} for r in records])
    serial=json.dumps(small,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
    page.write_text(template.replace('__DATA__',serial))
    keys='seed design sha limit mode rep z plans loss lb ub callback'.split()
    routes=[{k:r[k] for k in keys} for r in records]
    (page.parent/'deficit-routes.json').write_text(json.dumps(routes,separators=(',',':'),allow_nan=False))
    print('audited',len(records),'endpoints, callbacks beyond budget',sum(r['callback']>r['limit'] for r in records))
    for q in summary:
        if q['design']=='all' and q['mode'] in ('focus','deficit'):
            print('{limit:3d}s {mode:9s} gap={gap:.4f}%  lb={lb:.6f}  ub={ub:.6f}  PDI={pdi:.4f}s'.format(**q))
if __name__=='__main__':run()
