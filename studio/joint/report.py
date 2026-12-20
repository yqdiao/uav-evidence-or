"""Matched endpoint, process and mechanism reports for separate locked cohorts."""
from pathlib import Path
import csv,gzip,json,argparse
from statistics import mean, median
import audit
here=Path(__file__).resolve().parent
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('root',type=Path,help='batch folder containing log/ and evidence/ or release folder')
ap.add_argument('--hold',action='store_true')
ap.add_argument('--limits',type=int,nargs='+')
ap.add_argument('--preview',type=Path)
args=ap.parse_args()
hold=args.hold
base=here/'hold' if hold else here
out=args.preview or base
out.mkdir(exist_ok=True,parents=True)
if hold:
 import importlib.util as tools
 spec=tools.spec_from_file_location('holdaudit',base/'audit.py')
 audit=tools.module_from_spec(spec)
 spec.loader.exec_module(audit)
# Keep the former exact sequential decomposition; bind it to this new input family.
modes=tuple(audit.MODES)
limits=sorted(args.limits or audit.LIMITS)
if not args.preview: assert limits==list(audit.LIMITS)
candidate='reserve' if hold else 'joint'
names={'deficit':'累计不足量基线','joint':'联合自适应','staticJ':'联合固定','reserve':'预留改进机会'}
from collections import defaultdict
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
                'cutUnique','cutUseful','cutHits','cutLift','pricedMass','treeMass','subsetMass','branchMass','winUpper','winLower','jointGain','jointHits','jointLift','jointCalls','proofEvents','lpCuts','lpLift','quintRows','crosses','complete','dispatch','nodes','shallow','medium','deep','cutValid','lps','ngRounds'):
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
                if m==candidate:continue
                layouts=defaultdict(list);seeds=defaultdict(list)
                for k,r in sorted(g[candidate].items()):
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
                  lb_pp=mean(100*(r['lb']-g[m][k]['lb'])/g[m][k]['ub'] for k,r in g[candidate].items()),
                  ub_pp=mean(100*r['lb']*(1/r['ub']-1/g[m][k]['ub']) for k,r in g[candidate].items()),
                  pdi_gain=avg(list(g[m].values()),'pdi')-avg(list(g[candidate].values()),'pdi'),
                  min_leave_one_seed=min(leave),max_leave_one_seed=max(leave)))
            # This post-hoc envelope is a diagnostic only. It spends three budgets per case.
            for k,r in g[candidate].items():
                lb=max(x[k]['lb'] for x in g.values())
                ub=min(x[k]['ub'] for x in g.values())
                assert lb<=ub+1e-7
                if design=='all':diagnostic.append(dict(limit=lim,index=k[0],rep=k[1],seed=r['seed'],design=r['design'],
                    best_lb=lb,best_ub=ub,pooled_gap=100*(1-lb/ub),lower_gain=100*(lb-r['lb'])/r['ub'],
                    upper_gain=100*lb*(1/ub-1/r['ub']),lb_needed_for_10pct=.9*ub-lb))
    return summary,pairs,matched,diagnostic
data=audit.inputs(False)
log=args.root/'log' if (args.root/'log').is_dir() else args.root/'records.jsonl.gz'
runs=audit.read_logs(log,modes,limits,[1,2,3])
assert len(runs)==72*len(limits)
records=[]
for key,rr in sorted(runs.items()):
 result=audit.audit_run(data,key,rr,args.root/'evidence')
 terminal=rr[-1].copy()
 assert terminal['budget']==terminal['limit']
 terminal.update({j:result[j] for j in ('expected','cvar','sorties')})
 records.append(terminal)
for i in range(8):
 cell=[r for r in records if r['index']==i]
 assert max(r['lb'] for r in cell)<=min(r['ub'] for r in cell)+1e-7
 for lim in limits:
  for m in modes:
   assert {r['position'] for r in cell if r['mode']==m and r['limit']==lim}=={1,2,3}
if log.is_dir():
 with (out/'records.jsonl.gz').open('wb') as f, gzip.GzipFile(fileobj=f,filename='',mode='wb',mtime=0) as z:
  for key in sorted(runs):
   for r in runs[key]:z.write((json.dumps(r,allow_nan=False,separators=(',',':'))+'\n').encode())
summary,pairs,matched,diagnostic=compute(records,limits)
fields='mode limit seed design index rep position sha cpu effectiveCpu cpuSec first finished callback lb ub expected cvar gap pdi dispatch cuts complete sorties proofEvents'.split()
endpoints=[{**{k:r[k] for k in fields},'startDigest':r['initial']['digest'],
            'deployment0':'-'.join(map(str,r['z'])),**r['bp']} for r in records]
for key,items in zip(('summary','pairs','matched','envelope','endpoints'),(summary,pairs,matched,diagnostic,endpoints)):
 writecsv(out/(key+'.csv'),items)
md=['# '+('15 秒独立追加验证' if hold else '全域百目标联合共享与预算调度'),'',
    ('起因是主实验的短时调度没有触发跨部署路线重组。使用四个未参加主实验的种子，改动新部署的启动间隔。未参与主实验的汇总和调参。' if hold else '原有累计不足量策略在本轮布局上重跑。联合固定和联合自适应共用新增路径界与 LP 强化。固定组固定常规定价轮数、分支深度和局部接收宽度，仍保留原有动态角色分配。'),
    '','每个时限独立启动。每组八个布局，三次重复。先对每个布局取均值，再对布局等权。返回时限按回调计，PDI 为间隙积分（秒），首解只计共同初始方案的核验与首次发布。','',
    '|预算（秒）|配置|平均 LB|平均 UB|平均 Gap (%)|随机 (%)|聚集 (%)|PDI|首解|最长回调|迟交|低于 10%|',
    '|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
S={(r['limit'],r['mode'],r['design']):r for r in summary}
for r in summary:
 if r['design']!='all':continue
 t,m=r['limit'],r['mode']
 md.append('|{limit}|{name}|{lb:.5f}|{ub:.5f}|{gap:.4f}|{rnd:.4f}|{clu:.4f}|{pdi:.4f}|{first:.3f}|{maxcallback:.4f}|{misses}/{runs}|{below10}/{runs}|'.format(**r,name=names[m],rnd=S[t,m,'random']['gap'],clu=S[t,m,'cluster']['gap']))
md+=['','## 配对差异','',names[candidate]+'与同布局、同预算、同重复、同核的对照比较。Gap 与积分差取对照减候选，正数表示候选更好。先替换下界再替换上界的分解只用于描述。布局平局阈值为 10⁻⁷ 个百分点。逐一去掉同一种子的两个布局得到敏感性范围。','',
 '|秒|布局|对照|Gap 差 (百分点)|下界分量|上界分量|PDI 节省 (秒)|布局胜/平/负|去一种子范围|',
 '|---:|---|---|---:|---:|---:|---:|---:|---|']
for q in pairs:
 md.append('|{limit}|{design}|{ref}|{advantage_pp:+.4f}|{lb_pp:+.4f}|{ub_pp:+.4f}|{pdi_gain:+.4f}|{wins}/{ties}/{losses}|[{min_leave_one_seed:+.3f}, {max_leave_one_seed:+.3f}]|'.format(**q,ref=names[q['reference']]))
md+=['','## 收益与代价','',
 '下表为每次运行的平均值。改善行数累计同一部署在不同情景和不同批次的改善事件。联合增量仅指广播步骤立刻提高的全局 LB，可能被后续其他方法替代。LP 子集行计数含三点、五点两类。重组计数只含成功构造的跨部署候选。','',
 '|秒|策略|完成部署|重组|LP 求解|子集行|五点行|定价割|分支节点|广播次数|改善行数|联合增量|',
 '|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
for q in summary:
 if q['design']=='all':
  md.append('|{limit}|{mode}|{complete:.1f}|{crosses:.1f}|{lps:.1f}|{lpCuts:.2f}|{quintRows:.2f}|{cutValid:.1f}|{nodes:.1f}|{jointCalls:.1f}|{jointHits:.0f}|{jointLift:.5f}|'.format(**q))
md+=['','[全部终点](endpoints.csv) · [布局分组](summary.csv) · [逐次配对](matched.csv) · [配对汇总](pairs.csv) · [三种策略的事后合并](envelope.csv) · [原始记录](records.jsonl.gz) · [定价事件](evidence/)']
(out/'RESULTS.md').write_text('\n'.join(md)+'\n')
print('\n'.join(md[:16]))
if not hold:
 web=args.preview or here.parents[1]/'docs/map'
 template=(here/'template.html').read_text()
 assert template.count('__DATA__')==1
 def compact(v):
  if type(v)==float:return round(v,8)
  if type(v)==list:return [compact(x) for x in v]
  if type(v)==dict:return {k:compact(x) for k,x in v.items()}
  return v
 small=compact([{k:v for k,v in r.items() if k not in ('plans','loss')} for r in records])
 proof_file=args.root/'proof_index.jsonl'
 if proof_file.is_file():
  index={item['id']:item for item in map(json.loads,proof_file.read_text().splitlines())}
  for r in small:
   record_id='-'.join(str(r[k]) for k in ('mode','limit','rep','index'))
   item=index[record_id]
   assert abs(item['lb']-r['lb'])<2e-8
   r['deletion']={k:round(max(0,100*(item['lb']-v)/r['ub']),7) for k,v in item['without'].items()}
 serial=json.dumps(small,separators=(',',':'),allow_nan=False).replace('<','\\u003c')
 (web/'joint-results.html').write_text(template.replace('__DATA__',serial))
 keys='seed design sha limit mode rep z plans loss lb ub callback'.split()
 routes=[{k:r[k] for k in keys} for r in records]
 (web/'joint-routes.json').write_text(json.dumps(routes,separators=(',',':'),allow_nan=False))
