"""Audit competition runs. Use a source directory to collect or --archive to replay."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import mean

HERE=Path(__file__).resolve().parent
SOURCES=HERE/'../../../tmp/competition_v1/log'
DATA=json.loads((HERE/'cases.json').read_bytes())
CASES=DATA['cases']
WIND=DATA['winds']
W=[w['p'] for w in WIND]
SEEDS=sorted({c['seed'] for c in CASES})
IDS=list(range(8))
GROUPS=[('全体',IDS),('随机',[i for i,c in enumerate(CASES) if c['design']=='random']),
        ('聚集',[i for i,c in enumerate(CASES) if c['design']=='cluster'])]
MODES=('full','quota','lift','focus','broad')
PLAN={(s,m) for s in (5,15,60,120) for m in (MODES if s==120 else MODES[:4])}
REPS=(1,2)
MARKS=(5,15,30,60,90,120)
def times(limit):
    return tuple(t for t in MARKS if t<=limit)


def plans(r):
    """Independently replay the terminal routes and check the weighted loss."""
    c=CASES[r['index']]
    points=[(math.floor((n['lon']-113.53)*103083000+.5)/1000,
             math.floor((n['lat']-22.18)*111320000+.5)/1000) for n in c['nodes']]
    assert len(r['plans'])==len(r['loss'])==len(W)==30
    losses=[]
    for w,plan,loss in zip(WIND,r['plans'],r['loss']):
        assert len(plan)==4
        seen=set()
        ends=[]
        late=0.
        for k,path in enumerate(plan):
            h=DATA['bases'][r['z'][k]]
            pos=h
            clock=used=0.
            air,capacity=(15.,14.4) if k<2 else (18.,9.6)
            def leg(a,b):
                dx,dy=b[0]-a[0],b[1]-a[1]
                d=math.hypot(dx,dy)
                if not d:
                    return 0.
                wind=(dx*w['u']+dy*w['v'])/d
                side=(dx*w['v']-dy*w['u'])/d
                return d/(60*(wind+math.sqrt(air*air-side*side)))
            assert not path or path[0]<0
            for tag in path:
                i=abs(tag)-1
                assert type(tag) is int and 0<=i<100 and i not in seen
                seen.add(i)
                if tag<0:
                    clock+=leg(pos,h)
                    pos=h
                    used=0.
                dt=leg(pos,points[i])
                used+=dt
                clock+=dt
                pos=points[i]
                assert used+leg(pos,h)<=capacity+1.1e-9
                late+=max(0.,clock-2.)
            ends.append(clock+leg(pos,h))
        assert len(seen)==100
        value=.015*sum(ends)+.07*(max(ends)+late/100)
        assert abs(value-loss)<1e-7
        losses.append(value)
    mu=sum(x*p for x,p in zip(losses,W))
    tail=min(v+10*sum(max(0.,x-v)*p for x,p in zip(losses,W)) for v in losses)
    assert abs(mu+.5*tail-r['verifiedUB'])<1e-7


def audit(key,rows):
    limit,mode,rep,i=key
    c=CASES[i]
    assert limit in (5,15,60,120) and mode in MODES and rep in REPS and i in IDS
    assert tuple(r['budget'] for r in rows)==times(limit)[:len(rows)],key
    prev=[]
    for r in rows:
        assert (r['limit'],r['mode'],r['rep'],r['index'])==key
        assert (r['seed'],r['design'],r['sha'])==(c['seed'],c['design'],c['sha'])
        assert r['cpu']==str((i+4*(rep-1))%8)
        assert r['trace'][:len(prev)]==prev
        prev=r['trace']
        stamp=lb=area=0.
        first=ub=None
        gap=1.
        for ts,lo,hi in prev:
            assert stamp<=ts<=r['elapsed']<=r['budget']
            assert math.isfinite(lo) and lo>=lb-1e-8
            area+=gap*(ts-stamp)
            stamp,lb=ts,lo
            if hi is None:
                assert first is None
            else:
                assert math.isfinite(hi) and hi>0 and lo<=hi+1e-7
                assert ub is None or hi<=ub+1e-8
                if first is None:
                    first=ts
                ub=hi
                gap=max(0.,1-lb/ub)
        assert r['first']==first and r['lb']==lb and r['ub']==ub
        assert abs(r['pdi']-(area+(r['budget']-stamp)*gap))<1e-7
        if ub is None:
            assert r['gap'] is None
        else:
            assert abs(r['gap']-100*gap)<1e-7 and r['complete']>0
            z=r['z']
            assert len(z)==len(set(z))==4 and all(type(x) is int and 0<=x<12 for x in z)
            assert z[0]<z[1] and z[2]<z[3]
        b=r['bp']
        assert 0<=b['cutUseful']<=b['cutUnique']<=b['cutValid']
        assert b['cutValid']==b['cutUnique']+b['cutDup']
        if r['budget']==limit:
            assert 0<r['elapsed']<=r['finished']<=r['callback']+1e-5 and math.isfinite(r['callback'])
            assert 0<r['verifiedUB'] and (ub is None or r['verifiedUB']<=ub+1e-7)
            if r['finished']<=limit:
                assert r['verifiedUB']==ub
            for k in ('withoutPrice','withoutLift','withoutSupport'):
                if k in b and b[k] is not None:
                    assert 0<=b[k]<=lb+1e-7,(key,k,b[k],lb)
            # On a late return the terminal plans need not correspond to
            # the last in-budget deployment. Never credit those plans here.
            if r['verifiedUB']==ub and r['finished']<=limit:
                plans(r)


def load(src):
    assert len(SEEDS)==4 and len(CASES)==8 and abs(sum(W)-1)<1e-10 and min(W)>0
    assert {(c['design'],c['seed']) for c in CASES}=={(d,s) for d in ('random','cluster') for s in SEEDS}
    for c in CASES:
        assert len(c['nodes'])==c['n']==100
        assert c['sha']==hashlib.sha256(json.dumps(c['nodes'],sort_keys=True).encode()).hexdigest()
    raw=[]
    if src.is_dir():
        for f in sorted(src.iterdir()):
            if not f.is_file() or f.name.startswith('.'):
                continue
            matched=re.fullmatch(r'(full|quota|lift|focus|broad)-(5|15|60|120)-([12])-([0-7])',f.name)
            if not matched:
                continue
            mode,s,j,i=matched.groups()
            for line in f.read_bytes().splitlines():
                r=json.loads(line)
                assert (mode,int(s),int(j),int(i))==(r['mode'],r['limit'],r['rep'],r['index']),f.name
                raw.append(line)
    else:
        raw=gzip.decompress(src.read_bytes()).splitlines()
    data={}
    for line in raw:
        r=json.loads(line)
        key=(r['limit'],r['mode'],r['rep'],r['index'])
        data.setdefault(key,[]).append(r)
    assert data,'未发现有效日志'
    for key,rows in data.items():
        try:
            audit(key,rows)
        except Exception as exc:
            raise ValueError(f'校验失败 {key}: {exc}') from exc
    return data,b'\n'.join(raw)+b'\n'


def report(data):
    planned=sorted(PLAN|{key[:2] for key in data},key=lambda x:(x[0],MODES.index(x[1])))
    tests=[]
    full_runs=verified=0
    out=['# 100 目标协同搜索复核','',
         '[全部原始记录](records.jsonl.gz) · [布点与风情景](cases.json) · [运行脚本](run.sh)','',
         '四个新布点种子各生成随机和聚集两种布局，每个模式、启动预算与布局各运行两轮。五种模式中只报告实际运行的组合。'
         '固定 12 个候选基地及 30 个风情景，目标为期望损失 + 0.5 × CVaR（90%）。'
         '两次重复先在布局内平均，再按布局等权汇总。第二轮轮换四个虚拟 CPU。容器各绑定一个 Linux vCPU，宿主机物理资源未独占。','',
         '## 完整性和时限','',
         '启动预算是单独启动时申请的秒数。检查点取对应运行在该时刻前最后发布的状态，包含恰好在时刻上发布的结果。'
         '只汇总两轮八个布局均有可行上界和完整终点的组合。原始记录保留已读取的中间值，缺项不插补也不借用长预算运行的检查点。'
         '回调计时从调用协调器到终点回调入口，未计容器启动及终点复核。超时结果不回填预算内指标。','',
         '|启动秒|模式|终点数 / 16|缺少终点（轮次/布局序号）|协调器最长秒|超时次数|回调最长秒|超时次数|纳入汇总|',
         '|---:|---|---:|---|---:|---:|---:|---:|---|']
    for s,m in planned:
        rows=[]
        missing=[]
        for j in REPS:
            for i in IDS:
                run=data.get((s,m,j,i),[])
                if not run or run[-1]['budget']!=s:
                    missing.append(f'{j}/{i}')
                else:
                    rows.append(run[-1])
        full_runs+=len(rows)
        verified+=sum(r['finished']<=s for r in rows)
        ok=len(rows)==16 and all(r['ub'] is not None for j in REPS for i in IDS for r in data[s,m,j,i])
        if ok:
            tests.append((s,m))
        missing_text='全部' if not rows else ' '.join(missing) or '无'
        clock=''.join(f'{max(r[k] for r in rows):.6f}|{sum(r[k]>s for r in rows)}|' for k in ('finished','callback')) if rows else '—|—|—|—|'
        out.append(f'|{s}|{m}|{len(rows)}/16|{missing_text}|{clock}{"是" if ok else "否"}|')
    out+=['',f'共保留 {sum(map(len,data.values()))} 条记录，含 {full_runs} 个终点。'
          f'逐条核对种子、输入摘要、CPU、上下界单调性、首解、Gap 及 PDI。对 {verified} 个按时结束的终点独立复算全部航线的覆盖、电量、到达延迟和风险上界。'
          '若回调包含超时后才返回的方案，预算内最后一条记录未保存对应航线，只复核其已发布的界与积分。下界核对限于记录一致性。']
    table={(s,m,j,i,r['budget']):r for (s,m,j,i),run in data.items() for r in run}
    def metric(s,m,i,t,k):
        return mean(table[s,m,j,i,t][k] for j in REPS)
    def compare(s,m,ids,t,k):
        sign=-1 if k=='lb' else 1
        return [sign*(metric(s,'full',i,t,k)-metric(s,m,i,t,k)) for i in ids]
    def wtl(d):
        return f'{sum(x>0 for x in d)}/{d.count(0)}/{sum(x<0 for x in d)}'
    def by_seed(ids,delta):
        return [mean(v for i,v in zip(ids,delta) if CASES[i]['seed']==seed) for seed in SEEDS]
    for end in (True,False):
        out+=['','## '+('独立启动的终点' if end else '同次运行的中间检查点'),'',
              '首解为首次发布有限可行上界的秒数。Gap 为每次运行的 100 × max(0, 1 − LB / UB)，PDI 为相对间隙的阶梯积分（秒），首解前记为 1，末状态维持至检查时刻。'
              '改善为同启动预算下 full 的 Gap 减本模式的 Gap，单位为百分点。胜 / 平 / 负按未舍入的布局均值统计。','',
              '|启动秒|时点秒|布局|模式|Gap|PDI|首解|LB|UB|Gap 改善|胜/平/负|',
              '|---:|---:|---|---|---:|---:|---:|---:|---:|---:|---:|']
        for s,m in tests:
            for t in ([s] if end else times(s)[:-1]):
                for name,ids in GROUPS:
                    avg=[mean(metric(s,m,i,t,k) for i in ids) for k in ('gap','pdi','first','lb','ub')]
                    d=compare(s,m,ids,t,'gap') if m!='full' and (s,'full') in tests else []
                    out.append(f'|{s}|{t}|{name}|{m}|'+'{:.4f}%|{:.5f}|{:.5f}|{:.6f}|{:.6f}|'.format(*avg)+
                               (f'{mean(d):+.4f}|{wtl(d)}|' if d else '—|—|'))
    out+=['','## 终点配对与种子一致性','',
          '与同预算 full 按布局和轮次配对，正值表示该模式更好。前四列胜负以同布局两次重复的均值为单位。'
          '重复一致列统计两轮均胜、两轮均负、其余布局数。每个种子列列出该种子内的 Gap 改善（百分点），全体行先在两类布局间平均。'
          '四个种子仅支持描述性比较，重复与嵌套检查点均不增加独立样本量。','',
          '|启动秒|模式|布局|Gap 胜/平/负|PDI 胜/平/负|LB 胜/平/负|UB 胜/平/负|重复一致（胜/负/其余）|种子胜/平/负|'+''.join(f'{seed}|' for seed in SEEDS),
          '|---:|---|---|'+'---:|'*(6+len(SEEDS))]
    for s,m in tests:
        if m=='full' or (s,'full') not in tests:
            continue
        for name,ids in GROUPS:
            d=by_seed(ids,compare(s,m,ids,s,'gap'))
            both=[[table[s,'full',j,i,s]['gap']-table[s,m,j,i,s]['gap'] for j in REPS] for i in ids]
            w=sum(min(pair)>0 for pair in both)
            l=sum(max(pair)<0 for pair in both)
            out.append(f'|{s}|{m}|{name}|'+''.join(wtl(compare(s,m,ids,s,k))+'|' for k in ('gap','pdi','lb','ub'))
                       +f'{w}/{l}/{len(ids)-w-l}|{wtl(d)}|'+''.join(f'{x:+.4f}|' for x in d))
    out+=['','## 终点下界来源','',
          '固定每次运行的轨迹，分别去掉普通定价任务的共享割、增强族（同型机置换与联合支撑界）、仅联合支撑界，再读取剩余的全局下界。'
          '去定价仍保留分支任务的下界。差值为原 LB 减去移除后的 LB。'
          '两个族的作用可能重叠，差值不能相加，也不能推断关闭该族并重新分配时间后的结果。其余列为终点计数的组内合计。'
          '字段缺失记为“—”，不按零处理。','',
          '|启动秒|模式|布局|LB|去定价 LB|差值|去增强 LB|差值|去支撑 LB|差值|',
          '|---:|---|---|'+'---:|'*7]
    for s,m in tests:
        for name,ids in GROUPS:
            rs=[table[s,m,j,i,s] for j in REPS for i in ids]
            lb=mean(r['lb'] for r in rs)
            line=f'|{s}|{m}|{name}|{lb:.7f}|'
            for k in ('withoutPrice','withoutLift','withoutSupport'):
                vs=[r['bp'].get(k) for r in rs]
                line+=('—|—|' if None in vs else f'{mean(vs):.7f}|{lb-mean(vs):+.7f}|')
            out.append(line)
    counters=('cutValid','cutDup','cutUseful','cutHits','peerUseful','frontierRows','swapRows','supportCalls','supportRows','supportPeer','supportHits',
              'offLeader','cooldowns','redirect')
    out+=['','cutValid 为定价返回次数，cutDup 为精确重复次数。supportCalls、supportPeer 分别统计支撑界重算行次及其中改善其他前沿部署的行次。cutUseful 与 cutHits 分别统计改善至少一行的不同割和提高全局下界的定价批次。'
          'peerUseful 统计改善其他前沿部署的不同割，frontierRows 统计这些部署行的改善次数。前沿指更新前界不高于全局 LB 的 1.01 倍。'
          'swapRows 统计同型机置换进一步增强的行次。supportRows 和 supportHits 分别统计联合支撑界改善的行次与提高全局界的批次。'
          'offLeader、cooldowns 和 redirect 分别记录对非首位部署的定价选择、冷却触发与任务转派次数。','',
          '|启动秒|模式|布局|'+'|'.join(counters)+'|','|---:|---|---|'+'---:|'*len(counters)]
    for s,m in tests:
        for name,ids in GROUPS:
            rs=[table[s,m,j,i,s] for j in REPS for i in ids]
            line=f'|{s}|{m}|{name}|'
            for k in counters:
                vs=[r['bp'].get(k) for r in rs]
                line+=('—|' if None in vs else f'{sum(vs)}|')
            out.append(line)
    out+=['','## 复算','',
          '在 `studio/competition` 目录执行 `python3 -B report.py --archive`，从归档记录重新核验并生成本报告。'
          '执行 `python3 -B report.py ../../../tmp/competition_v1/log` 可重新收集实验日志。']
    return '\n'.join(out)+'\n'


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run without -O for validation.')
    parser=argparse.ArgumentParser()
    parser.add_argument('logs',type=Path,nargs='?',default=SOURCES)
    parser.add_argument('--archive',action='store_true')
    parser.add_argument('--out',type=Path,default=HERE)
    args=parser.parse_args()
    records,raw=load(HERE/'records.jsonl.gz' if args.archive else args.logs)
    text=report(records)
    args.out.mkdir(parents=True,exist_ok=True)
    if not args.archive:
        with (args.out/'records.jsonl.gz').open('wb') as dst:
            with gzip.GzipFile(filename='',mode='wb',fileobj=dst,mtime=0) as gz:
                gz.write(raw)
    (args.out/'RESULTS.md').write_text(text)
    print(text,end='')
