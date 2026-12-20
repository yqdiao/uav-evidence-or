"""Audit 64 paired development runs and recompute all 192 TTFS/PDI checkpoints."""
import json
import math
from pathlib import Path
import statistics as st
import sys

HERE = Path(__file__).resolve().parent
MODES = ('legacy', 'noCuts', 'oldElite', 'full')
TIMES = (15, 60, 120)
CASES = [r for r in json.loads((HERE/'../docs/map/elite.json').read_text())['cases'] if r['n']==100]
RAW = HERE/'memory.jsonl'


def audit_trace(r):
    stamp = area = 0.
    gap = 1.
    first = None
    lb = 0.
    ub = math.inf
    for ts, lower, upper in r['trace']:
        assert stamp <= ts <= r['elapsed'] <= r['budget']
        assert math.isfinite(lower) and lower >= lb-1e-8
        area += gap*(ts-stamp)
        stamp, lb = ts, lower
        if upper is not None:
            assert math.isfinite(upper) and 0 < upper <= ub+1e-8 and lb <= upper+1e-7
            if first is None:
                first = ts
            ub, gap = upper, max(0., 1-lb/upper)
        else:
            assert first is None
    assert first is not None and first == r['first'] and r['complete'] > 0
    assert lb == r['lb'] and ub == r['ub']
    assert math.isclose(area+(r['budget']-stamp)*gap, r['pdi'], abs_tol=1e-7)
    assert math.isclose(100*gap, r['gap'], abs_tol=1e-7)


def load_records(directory=None):
    assert len(CASES)==8
    if directory:
        lines = [line for m in MODES for j in (1,2) for i in range(8)
                 for line in (directory/f'{m}-{j}-{i}').read_text().splitlines()]
    else:
        lines = RAW.read_text().splitlines()
    data = {}
    for line in lines:
        r = json.loads(line)
        key = (r['mode'],r['rep'],r['index'],r['budget'])
        assert key not in data, key
        data[key] = r
    assert len(data)==192
    for m in MODES:
        for j in (1,2):
            for i,c in enumerate(CASES):
                prefix = []
                for t in TIMES:
                    r = data[m,j,i,t]
                    assert r['cpu']==str((i+4*(j-1))%8)
                    assert (r['seed'],r['design'])==(c['seed'],c['design'])
                    assert r['trace'][:len(prefix)]==prefix
                    audit_trace(r)
                    prefix = r['trace']
                    bp = r['bp']
                    assert 0 <= bp['cutUseful'] <= bp['cutUnique'] <= bp['cutValid']
                    assert bp['cutValid']==bp['cutUnique']+bp['cutDup']
                    assert bp['cutHits'] <= bp['cutValid'] and bp['cutLift'] >= -1e-8
                    if m in ('legacy','noCuts'):
                        assert bp['cutReplays']==bp['cutSize']==0
                    if m in ('legacy','oldElite'):
                        assert bp['eliteSize'] <= 6 and bp['eliteRisk']==bp['eliteDiverse']==bp['eliteHistory']==0
                    if t==120:
                        assert 0 < r['elapsed'] <= r['finished'] <= r['callback']+1e-5
                        assert r['verifiedUB'] <= r['ub']+1e-7
                        if r['finished'] <= 120:
                            assert r['verifiedUB']==r['ub']
    return data, lines


def report(data):
    def series(mode,t,ids,field='gap'):
        return [st.mean(data[mode,j,i,t][field] for j in (1,2)) for i in ids]
    def terminal(mode):
        return [data[mode,j,i,120] for j in (1,2) for i in range(8)]

    out = ['# 双记忆 120 秒开发集对照','',
           '[实验协议](MEMORY.md) · [192 条检查点与轨迹](memory.jsonl)','',
           '沿用精英池实验的四个种子和两类布局，仅评估开发集。四组共用同版求解器。legacy 用原六解池，noCuts 仅更新上界池，oldElite 仅更新下界池，full 同时更新两池。四组均保留基础定价和有效下界。','',
           '每例两次重复，先逐例平均再等权汇总。Gap 越低越好，逐例比较使用未舍入值。','',
           '|布局|秒|原六解池|仅更新上界池|仅更新下界池|双池|双池胜原六解池|双池低于 10%|',
           '|---|---:|---:|---:|---:|---:|---:|---:|']
    groups = [('全体',range(8)),('随机',[i for i,c in enumerate(CASES) if c['design']=='random']),
              ('聚集',[i for i,c in enumerate(CASES) if c['design']=='cluster'])]
    for label,ids in groups:
        for t in TIMES:
            v = [series(m,t,ids) for m in MODES]
            wins = sum(a<b for a,b in zip(v[-1],v[0]))
            out.append(f'|{label}|{t}|'+''.join(f'{st.mean(a):.3f}%|' for a in v)
                       + f'{wins}/{len(ids)}|{sum(a<10 for a in v[-1])}/{len(ids)}|')
    out += ['','## 首次可行与原始–对偶积分','',
            '首次可行取首次发布有限上界的时刻。PDI 为发布轨迹的左端阶梯积分，首个可行解前的间隙为 1。两者均以秒计，越低越好。','',
            '|模式|首次可行均值|中位数|PDI 15|PDI 60|PDI 120|','|---|---:|---:|---:|---:|---:|']
    for m in MODES:
        first = [r['first'] for r in terminal(m)]
        out.append(f'|{m}|{st.mean(first):.4f}|{st.median(first):.4f}|'
                   + ''.join(f"{st.mean(series(m,t,range(8),'pdi')):.4f}|" for t in TIMES))
    out += ['','## 120 秒成对比较','',
            '按相同布局和重复次序，分别计算对照 Gap 减双池 Gap、双池 LB / 对照 LB − 1、1 − 双池 UB / 对照 UB，再取平均。正值表示双池更好。','',
            '|布局|对照|Gap 改善（百分点）|下界提升|上界改善|','|---|---|---:|---:|---:|']
    for label,ids in groups:
        for m in MODES[:-1]:
            pairs = [(data['full',j,i,120],data[m,j,i,120]) for j in (1,2) for i in ids]
            out.append('|{}|{}|{:+.3f}|{:+.3%}|{:+.3%}|'.format(label,m,
                st.mean(b['gap']-a['gap'] for a,b in pairs),
                st.mean(a['lb']/b['lb']-1 for a,b in pairs),
                st.mean(1-a['ub']/b['ub'] for a,b in pairs)))
    out += ['','## 双池逐例结果','',
            '|布局|种子|Gap 一|Gap 二|平均 LB|平均 UB|末次精英数均值|末次割数均值|重组派发合计|',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for i,c in enumerate(CASES):
        rs = [data['full',j,i,120] for j in (1,2)]
        out.append('|{}|{}|{:.3f}%|{:.3f}%|{:.6f}|{:.6f}|{:.1f}|{:.1f}|{}|'.format(
            c['design'],c['seed'],*(r['gap'] for r in rs),
            *(st.mean(r[k] for r in rs) for k in ('lb','ub')),
            *(st.mean(r['bp'][k] for r in rs) for k in ('eliteSize','cutSize')),
            sum(r['bp']['crosses'] for r in rs)))
    out += ['','## 割池统计','',
            '下表逐次读取 120 秒计数器，再按组求和。不同运行之间不去重。cutValid 为有限系数的定价批次，cutUnique 和 cutDup 为同情景精确去重的新割与重复割，cutUseful 为至少改善一个部署下界的不同割数量，cutLift 为定价批次推动的全局下界增量合计，cutHits 为推动全局界的批次数，cutReplays 为派发时引用割池热启动的次数。两类改善计数阈值均为 10⁻⁹。','',
            '|模式|cutValid|cutUnique|cutDup|cutUseful|cutLift|cutHits|cutReplays|',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
    for m in MODES:
        out.append(f'|{m}|'+''.join(f"{sum(r['bp'][k] for r in terminal(m)):.8g}|"
            for k in ('cutValid','cutUnique','cutDup','cutUseful','cutLift','cutHits','cutReplays')))
    runs = [r for m in MODES for r in terminal(m)]
    out += ['','## 计时核对','',
            '每次连续运行最多申请 120 秒，15 和 60 秒为同一次运行的检查点。各预算采用截止前最后发布的有效状态，终点提前返回时以末状态延续至 120 秒。','',
            '64 次运行中，协调器最长计时 {:.6f} 秒，超过 120 秒 {} 次。独立测量的启动至终点回调最长 {:.6f} 秒，超过 120 秒 {} 次。终点回调不含路线复核或容器启动。'.format(
                max(r['finished'] for r in runs),sum(r['finished']>120 for r in runs),
                max(r['callback'] for r in runs),sum(r['callback']>120 for r in runs)),
            '每个容器绑定独立 Linux vCPU，第二轮轮换四个 vCPU。宿主机物理核心和内存未独占。']
    return '\n'.join(out)+'\n'


if __name__=='__main__':
    data,lines=load_records(Path(sys.argv[1]) if len(sys.argv)>1 else None)
    result=report(data)
    if len(sys.argv)>1:
        RAW.write_text('\n'.join(lines)+'\n')
    (HERE/'MEMORY_RESULTS.md').write_text(result)
    print(result,end='')
