"""Decompose changes in gap and identify where bound transfers survive competition."""
from pathlib import Path
import gzip,json,sys,csv
from statistics import mean,median
from collections import defaultdict
here=Path(__file__).resolve().parent
modes=['full','quota','lift','focus','broad']
fields='cutValid cutDup cutUnique cutUseful peerUseful frontierRows swapRows supportCalls supportRows supportPeer supportHits near rows offLeader cooldowns redirect'.split()
def contribution(a,b):
    # Exact symmetric decomposition of 100 (L2/U2 - L1/U1).
    return (50*(b['lb']-a['lb'])*(1/a['ub']+1/b['ub']),
            50*(a['lb']+b['lb'])*(1/b['ub']-1/a['ub']))
def process(source,out):
    ts=defaultdict(dict)
    for line in gzip.open(source,'rt'):
        r=json.loads(line)
        if r['limit']!=r['budget']:continue
        pair=r['index'],r['rep']
        assert pair not in ts[r['budget'],r['mode']]
        ts[r['budget'],r['mode']][pair]=r
    panels=['# 下界传递与预算选择的证据','','原始记录来自 [records.jsonl.gz](records.jsonl.gz)。下表中正的改善表示 Gap 下降，单位均为百分点。先对每个布局的两次运行取均值，再在布局间等权。若同种子下两种布局表现不同，合计值会掩盖差别。','',
    '## 竞争部署与割的覆盖','','定价批次依次经过精确去重、至少提高一行、提高其他竞争部署三项筛选。分母使用全部已完成定价批次，包含重复工作。全局命中可能来自起点自身，不能与其他竞争部署命中相互替代。行次允许对同一部署重复计数。候选数为终点时满足部署风险下界不超过全局下界 1.01 倍的部署数。','',
    '|模式（120 秒）|布局|竞争部署范围|定价批次|重复|有效改善|他部署命中|他部署命中率|他部署行次|抬高全局界|支撑界他部署行次|','|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    selectors=[('随机',range(4)),('聚集',range(4,8)),('全体',range(8))]
    pairs=lambda ids:[(i,j) for i in ids for j in (1,2)]
    def ready(t,m):
        return set(ts[t,m])==set(pairs(range(8)))
    impacts=[]
    for m in modes[2:]:
        if not ready(120,m):continue
        for name,ids in selectors:
            a=[ts[120,m][k] for k in pairs(ids)]
            b=[r['bp'] for r in a]
            total=lambda key:sum(x[key] for x in b)
            n=[x['near'] for x in b]
            panels.append(f"|{m}|{name}|{min(n)}–{max(n)}|{total('cutValid')}|{total('cutDup')}|{total('cutUseful')}|{total('peerUseful')}|{100*total('peerUseful')/max(1,total('cutValid')):.2f}%|{total('frontierRows')}|{total('cutHits')}|{total('supportPeer')}|")
            for r in a:
                x=r['bp']
                assert x['peerUseful']<=x['cutUseful']<=x['cutUnique']<=x['cutValid']
                assert x['supportPeer']<=x['supportNear']<=x['supportRows']<=x['supportCalls']
                assert x['withoutPrice']<=r['lb']+1e-8 and x['withoutLift']<=x['withoutSupport']+1e-8<=r['lb']+2e-8
            def value(key):return mean(100*(r['lb']-r['bp'][key])/r['ub'] for r in a)
            pos=lambda k:sum(r['lb']-r['bp'][k]>1e-8 for r in a)
            impacts.append(f"|{m}|{name}|{value('withoutPrice'):.5f}|{pos('withoutPrice')}/{len(a)}|{value('withoutLift'):.5f}|{value('withoutSupport'):.5f}|{value('withoutLift')-value('withoutSupport'):.5f}|")
    panels+=['','## 终点还保留多少贡献','','在同一条已实现的搜索轨迹中，固定 UB 和其他任务的返回值，去掉一族下界并对所有部署重算风险与最小值。报告恢复该族时减少的 Gap。去掉定价包括同型机置换，但保留分支定价任务返回的局部下界。联合增强指置换和结构支撑，最后一列先加置换再加支撑，取第一步的收益。定价列与联合增强列存在重叠。该比较度量已得到的证书对某组下界的依赖，无法预测取消该任务后腾出的时间能做什么。','',
    '|模式（120 秒）|布局|定价含置换|有贡献的运行|联合增强|支撑的增量|置换先加的增量|','|---|---|---:|---:|---:|---:|---:|',*impacts,'',
    '## 同预算重跑的净收益','','设原组和新组的上下界为 $(L_1,U_1)$ 与 $(L_2,U_2)$。将 Gap 改善精确拆成两项。下界项为 $50(L_2-L_1)(1/U_1+1/U_2)$，上界项为 $50(L_1+L_2)(1/U_2-1/U_1)$。二者之和等于原组 Gap 减新组 Gap。两项为算术分解，不识别随机运行差异背后的因果关系。末列列出两次重复各自的整体改善。','',
    '|启动秒|原组 → 新组|布局|下界项|上界项|净改善|胜/平/负布局|轮一 / 轮二|','|---:|---|---|---:|---:|---:|---:|---:|']
    for t in [5,15,60,120]:
        for m,m2 in [('full','quota'),('full','lift'),('lift','focus'),('full','focus'),('lift','broad'),('full','broad')]:
            if not (ready(t,m) and ready(t,m2)):continue
            for name,ids in selectors:
                D={}
                for k in pairs(ids):
                    x,y=ts[t,m][k],ts[t,m2][k]
                    assert x['sha']==y['sha'] and x['cpu']==y['cpu']
                    D[k]=contribution(x,y)
                    assert abs(sum(D[k])-(x['gap']-y['gap']))<1e-7
                l,u=[mean(v) for v in zip(*D.values())]
                by=[mean(sum(D[i,j]) for j in (1,2)) for i in ids]
                rep=[mean(sum(D[i,j]) for i in ids) for j in (1,2)]
                panels.append(f'|{t}|{m} → {m2}|{name}|{l:+.4f}|{u:+.4f}|{l+u:+.4f}|{sum(v>1e-8 for v in by)}/{sum(abs(v)<=1e-8 for v in by)}/{sum(v< -1e-8 for v in by)}|{rep[0]:+.4f} / {rep[1]:+.4f}|')
    panels+=['','## 距离 10% 还差多少','','固定每个终点的 UB，要把单次 Gap 降到 10% 需将 LB 至少提升到 $0.9U$。逐次计算后平均，列出正不足量与相对原 LB 需增加的比例。该指标针对每个实例达标，比只要求平均达标更严格。','',
    '|120 秒模式|布局|平均 Gap|布局均值 <10%|平均正不足量|相对现有 LB|','|---|---|---:|---:|---:|---:|']
    for m in modes:
        if not ready(120,m):continue
        for name,ids in selectors:
            a=[ts[120,m][k] for k in pairs(ids)]
            cnt=sum(mean(ts[120,m][i,j]['gap'] for j in (1,2))<10 for i in ids)
            deficits=[max(0,.9*r['ub']-r['lb']) for r in a]
            panels.append(f"|{m}|{name}|{mean(r['gap'] for r in a):.4f}%|{cnt}/{len(ids)}|{mean(deficits):.5f}|{100*mean(x/r['lb'] for x,r in zip(deficits,a)):.2f}%|")
    out.mkdir(exist_ok=True,parents=True)
    (out/'EFFECTS.md').write_text('\n'.join(panels)+'\n')
    with (out/'endpoints.csv').open('w',newline='') as f:
        keys='mode limit design seed rep cpu index gap lb ub pdi first callback'.split()
        w=csv.writer(f,lineterminator='\n')
        w.writerow(keys+fields+'cutHits withoutPrice withoutLift withoutSupport'.split())
        for k,rs in sorted(ts.items()):
            for _,r in sorted(rs.items()):
                w.writerow([r[h] for h in keys]+[r['bp'].get(h,'') for h in fields+'cutHits withoutPrice withoutLift withoutSupport'.split()])
if __name__=='__main__':
    assert __debug__
    dest=Path(sys.argv[1]) if len(sys.argv)>1 else here
    process(dest/'records.jsonl.gz',dest)
