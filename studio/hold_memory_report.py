"""Audit the five-arm spatial holdout. Write results only after all 80 runs pass."""
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
from statistics import mean
import sys

from memory_report import audit_trace

HERE = Path(__file__).resolve().parent
LAYOUTS = HERE / '../docs/map/audit.json'
RAW = HERE / 'hold_memory.jsonl'
RESULT = HERE / 'HOLD_MEMORY_RESULTS.md'
MODES = ('legacy', 'static', 'blind', 'quota', 'full')
TIMES = (15, 60, 120)
REPS = (1, 2)
IDS = range(8)
RUNS = tuple(product(MODES, REPS, IDS))
CASES = json.loads(LAYOUTS.read_text())['cases']
GROUPS = [('全体', IDS), ('随机', [i for i,c in enumerate(CASES) if c['design']=='random']),
          ('聚集', [i for i,c in enumerate(CASES) if c['design']=='cluster'])]


def audit_run(rows):
    """Check one complete run, including the common prefix of its event logs."""
    rows = sorted(rows, key=lambda r: r['budget'])
    assert tuple(r['budget'] for r in rows) == TIMES
    mode, rep, i = (rows[0][k] for k in ('mode','rep','index'))
    assert (mode, rep, i) in RUNS
    previous = []
    for r in rows:
        assert (r['mode'],r['rep'],r['index']) == (mode,rep,i)
        assert (r['seed'],r['design']) == (CASES[i]['seed'],CASES[i]['design'])
        assert r['cpu'] == str((i+4*(rep-1))%8)
        assert r['trace'][:len(previous)] == previous
        audit_trace(r)
        assert r['lb'] > 0
        previous = r['trace']
        bp = r['bp']
        assert 0 <= bp['cutUseful'] <= bp['cutUnique'] <= bp['cutValid']
        assert bp['cutValid'] == bp['cutUnique'] + bp['cutDup']
        assert 0 <= bp['cutHits'] <= bp['cutValid'] and 0 <= bp['cutLift'] <= r['lb']+1e-7
        if mode == 'legacy':
            assert bp['cutSize'] == bp['cutReplays'] == 0
            assert bp['eliteSize'] <= 6 and bp['eliteHistory'] == bp['eliteDiverse'] == bp['eliteRisk'] == 0
    r = rows[-1]
    assert 0 < r['elapsed'] <= r['finished'] <= r['callback'] + 1e-5
    assert math.isfinite(r['callback']) and r['lb']-1e-7 <= r['verifiedUB'] <= r['ub']+1e-7
    if r['finished'] <= 120:
        assert r['verifiedUB'] == r['ub']
    return mode, rep, i


def load_records(directory=None):
    if not __debug__:
        raise RuntimeError('Re-run without -O to enable the audit.')
    expected = (HERE/'hold_memory.sha256').read_text().splitlines()
    assert sha256(LAYOUTS.read_bytes()).hexdigest() in [line.split()[0] for line in expected
                                                       if line.split()[1]=='../docs/map/audit.json']
    assert len(CASES) == 8 and all(c['audit'] and c['n']==100 for c in CASES)
    if directory is not None:
        lines = []
        for mode,rep,i in RUNS:
            name = directory / f'{mode}-{rep}-{i}'
            batch = name.read_text().splitlines()
            assert len(batch)==3 and all((r['mode'],r['rep'],r['index'])==(mode,rep,i)
                                         for r in map(json.loads,batch)), name
            lines.extend(batch)
    else:
        lines = RAW.read_text().splitlines()
    data = {}
    for r in map(json.loads, lines):
        key = r['mode'],r['rep'],r['index'],r['budget']
        assert key not in data, key
        data[key] = r
    assert len(data) == 240
    for run in RUNS:
        audit_run([data[run+(t,)] for t in TIMES])
    return data, lines


def report(data):
    # Each layout contributes once. Compute differences and comparisons before formatting.
    avg = {(m,i,t): {k:mean(data[m,j,i,t][k] for j in REPS)
                     for k in ('gap','pdi','first','lb','ub')}
           for m,i,t in product(MODES,IDS,TIMES)}

    def summary(m, ids, t, k):
        return mean(avg[m,i,t][k] for i in ids)

    def effects(m, ids, t, k):
        values = []
        for i in ids:
            a,b = avg['full',i,t][k],avg[m,i,t][k]
            values.append((a-b)/b if k=='lb' else (b-a)/b if k=='ub' else b-a)
        w = sum(v>0 for v in values)
        l = sum(v<0 for v in values)
        fmt = '+.4%' if k in ('lb','ub') else '+.5f'
        return f'{mean(values):{fmt}} ({w}/{len(ids)-w-l}/{l})'

    def terminal(m, ids):
        return [data[m,j,i,120] for i,j in product(ids,REPS)]

    gap = summary('full',IDS,120,'gap')
    count = sum(avg['full',i,120]['gap']<10 for i in IDS)
    out = ['# 双池协同搜索的独立布点对照','',
           '[布点与情景](../docs/map/audit.json) · [240 条记录和轨迹](hold_memory.jsonl) · [冻结清单](hold_memory.sha256)','',
           f'100 目标、120 秒下，full 平均 Gap 为 {gap:.4f}%，'
           f'{"达到" if gap<10 else "未达到"}平均 Gap 低于 10% 的目标。8 个布局中有 {count} 个低于 10%。','',
           '四个新增种子各生成随机和聚集布局。完整点集与既有实验不同，单个点可以重合。五组共用 12 个候选基地、30 个风情景和“期望损失 + 0.5 × CVaR（90%）”目标。'
           '本实验检验新空间布局上的表现，未更换气象样本。每个布局每组重复两次，合计 80 次运行。重复用于观察运行波动，不增加独立种子数。','',
           '- full 使用多类精英解、历史割池和动态调度。',
           '- legacy 保留六解池及基础定价和共享下界，关闭新增精英筛选与历史割池。',
           '- static 保留双池，交替分派常规角色，采用固定的辅助任务间隔，仍有部分尾部加权。',
           '- blind 仅去掉调度中的尾部权重、尾部供体偏好及深度加成，风险目标、精英筛选与界认证不变。',
           '- quota 仅将常规角色选择改为按派发序号奇偶交替，保留防饥饿、停滞回收和动态辅助任务。两类任务的实际 CPU 用时未限定为各半。','',
           '## 各检查点表现','',
           '每次连续求解至多申请 120 秒，15、60 秒为同一运行的中间检查点。先在各布局内对两次重复取均值，再对布局等权平均。'
           'Gap 为 100 × (1 − LB / UB)%，按每次运行的界计算。首次可行取首次发布有限 UB 的时刻。'
           'PDI 对未乘 100 的相对间隙按发布时刻作左端阶梯积分，首次可行前记为 1，末状态延续至预算终点。三项均越低越好。','',
           '|布局|模式|首次可行（秒）|Gap 15|Gap 60|Gap 120|PDI 15（秒）|PDI 60（秒）|PDI 120（秒）|LB 120|UB 120|',
           '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for label,ids in GROUPS:
        for m in MODES:
            out.append(f"|{label}|{m}|{summary(m,ids,120,'first'):.5f}|"
                       + ''.join(f"{summary(m,ids,t,'gap'):.4f}%|" for t in TIMES)
                       + ''.join(f"{summary(m,ids,t,'pdi'):.5f}|" for t in TIMES)
                       + ''.join(f'{summary(m,ids,120,k):.6f}|' for k in ('lb','ub')))
    out += ['','## full 相对各组的配对改善','',
            '每个布局按两次重复的均值配对。Gap（百分点）、PDI 和首次可行（秒）取对照减 full。LB 提升为 (full − 对照) / 对照，UB 改善为 (对照 − full) / 对照。'
            '表内为逐布局改善的均值，正数表示 full 更好。括号为按未舍入值判定的 full 胜 / 平 / 负布局数。小样本仅作描述性比较。','',
            '|布局|对照|秒|Gap|PDI|','|---|---|---:|---:|---:|']
    for label,ids in GROUPS:
        for m in MODES[:-1]:
            for t in TIMES:
                out.append(f'|{label}|{m}|{t}|'+''.join(f'{effects(m,ids,t,k)}|' for k in ('gap','pdi')))
    out += ['','|布局|对照|首次可行|LB 提升 120|UB 改善 120|','|---|---|---:|---:|---:|']
    for label,ids in GROUPS:
        for m in MODES[:-1]:
            out.append(f'|{label}|{m}|'+''.join(f'{effects(m,ids,120,k)}|' for k in ('first','lb','ub')))
    out += ['','## 割的作用','',
            '各组累计 120 秒末计数。每次运行在同一情景内按系数与常数项精确去重。有效批次为通过系数检查的定价批次。'
            '局部改善指不同割中至少提高一个部署情景下界的数量。全局改善为提高全局 LB 的定价批次数，增量为这些批次的提升之和。两者阈值均为 10⁻⁹。'
            '热启动统计派发时使用池内起点的次数。legacy 仍统计当次定价的贡献。累计增量包含基础定价，不能单独归因于历史割池。','',
            '|布局|模式|有效批次|不同割|重复割|局部改善|全局改善|全局增量|热启动|',
            '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for label,ids in GROUPS:
        for m in MODES:
            rows = terminal(m,ids)
            out.append(f'|{label}|{m}|'+''.join(f"{sum(r['bp'][k] for r in rows):.9g}|"
                for k in ('cutValid','cutUnique','cutDup','cutUseful','cutHits','cutLift','cutReplays')))
    out += ['','## 计时核对','',
            '所有指标仅使用预算内最后发布的状态。回调计时从调用协调器开始，截止于终点回调入口，未计容器启动和终点路线复核。'
            '各容器绑定不同的 Linux vCPU，第二轮轮换四个 vCPU。宿主物理核心与内存未独占。','',
            '|模式|运行次数|协调器最长（秒）|超过 120 秒|回调最长（秒）|超过 120 秒|',
            '|---|---:|---:|---:|---:|---:|']
    runs = [r for m in MODES for r in terminal(m,IDS)]
    for m in (*MODES,'全部'):
        rows = runs if m=='全部' else terminal(m,IDS)
        out.append(f'|{m}|{len(rows)}|'+''.join(
            f'{max(r[k] for r in rows):.6f}|{sum(r[k]>120 for r in rows)}|' for k in ('finished','callback')))
    out += ['','## 逐布局结果','',
            'Gap 15、Gap 60 及终点均值均按两次重复等权平均。另列两次的终点 Gap 以显示波动。','',
            '|布局|种子|模式|Gap 15|Gap 60|Gap 120 一|Gap 120 二|Gap 120 均值|LB 120|UB 120|PDI 120（秒）|首次可行（秒）|',
            '|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for i,c in enumerate(CASES):
        for m in MODES:
            out.append(f"|{c['design']}|{c['seed']}|{m}|"
                + ''.join(f"{avg[m,i,t]['gap']:.4f}%|" for t in TIMES[:-1])
                + ''.join(f"{data[m,j,i,120]['gap']:.4f}%|" for j in REPS)
                + f"{avg[m,i,120]['gap']:.4f}%|"
                + ''.join(f'{avg[m,i,120][k]:.6f}|' for k in ('lb','ub','pdi','first')))
    return '\n'.join(out)+'\n'


if __name__ == '__main__':
    if len(sys.argv)>2:
        raise SystemExit('usage: python3 -B hold_memory_report.py [log_directory]')
    data, lines = load_records(Path(sys.argv[1]) if len(sys.argv)>1 else None)
    result = report(data)
    if len(sys.argv)>1:
        RAW.write_text('\n'.join(lines)+'\n')
    RESULT.write_text(result)
    print(result, end='')
