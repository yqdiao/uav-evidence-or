"""Post-hoc leave-one-spatial-seed-out replay of fixed, single-mode choices."""
import csv
from hashlib import sha256
import math
from statistics import mean

import hold_memory_report as hold

CHECKPOINTS = (5, 10, 15, 30, 45, 60, 90, 120)
# The order only breaks exact ties. The score uses the training gap alone.
ORDER = ('full', 'legacy', 'static', 'blind', 'quota')
POLICIES = ('always', 'budget', 'layout')
FIELDS = ('gap', 'pdi', 'lb', 'ub')
LAYOUTS = tuple((c['seed'],c['design']) for c in hold.CASES)
SEEDS = sorted({seed for seed,_ in LAYOUTS})
GROUPS = [('全体',LAYOUTS),('随机',tuple(x for x in LAYOUTS if x[1]=='random')),
          ('聚集',tuple(x for x in LAYOUTS if x[1]=='cluster'))]


def prefix(trace, t):
    """Last published state at or before t, with a left-step integral up to t."""
    stamp = area = 0.
    gap = 1.
    lb = ub = None
    for time, lower, upper in trace:
        if time > t:
            break
        assert stamp <= time
        area += gap * (time-stamp)
        stamp, lb, ub = time, lower, upper
        gap = 1. if ub is None else max(0.,1.-lb/ub)
    assert ub is not None, 'Do not silently omit runs without a feasible solution.'
    return dict(gap=100*gap,pdi=area+(t-stamp)*gap,lb=lb,ub=ub)


def reconstruct():
    source,_ = hold.load_records()
    assert set(hold.MODES)==set(ORDER) and len(hold.RUNS)==80
    assert len(SEEDS)==4 and len(LAYOUTS)==8
    assert set(LAYOUTS)=={(s,d) for s in SEEDS for d in ('random','cluster')}
    replays = {}
    for run in hold.RUNS:
        trace = source[run+(120,)]['trace']
        last = None
        for t in CHECKPOINTS:
            point = prefix(trace,t)
            if last:
                assert last['gap']+1e-7>=point['gap'] and last['pdi']<=point['pdi']+1e-8
            if t in hold.TIMES:
                ref = source[run+(t,)]
                for k in FIELDS:
                    assert math.isclose(point[k],ref[k],abs_tol=1e-8), (run,t,k)
            replays[run+(t,)]=point
            last=point
    assert len(replays)==640
    return {(t,x,m):{k:mean(replays[m,j,i,t][k] for j in hold.REPS) for k in FIELDS}
            for t in CHECKPOINTS for i,x in enumerate(LAYOUTS) for m in ORDER}


def fit(training, test_seed):
    """Training contains only same-checkpoint gaps for three entire seeds."""
    assert set(training)=={x for x in LAYOUTS if x[0]!=test_seed} and len(training)==6
    assert all(set(v)==set(ORDER) for v in training.values())
    def scores(design=None):
        ids=[x for x in training if design is None or x[1]==design]
        assert len(ids)==(6 if design is None else 3)
        return {m:mean(training[x][m] for x in ids) for m in ORDER}
    return {d:scores(d) for d in (None,'random','cluster')}


def select(points, t, test_seed):
    training = {x:{m:points[t,x,m]['gap'] for m in ORDER}
                for x in LAYOUTS if x[0]!=test_seed}
    scores=fit(training,test_seed)
    return {d:min(ORDER,key=v.get) for d,v in scores.items()},scores


def evaluate(points):
    choices,rows={},[]
    for t in CHECKPOINTS:
        for seed in SEEDS:
            picked,scores=select(points,t,seed)
            # Removing every other budget and the entire held-out seed cannot change a choice.
            stripped={k:v for k,v in points.items() if k[0]==t and k[1][0]!=seed}
            assert select(stripped,t,seed)==(picked,scores)
            for x in (x for x in LAYOUTS if x[0]==seed):
                chosen=dict(always='full',budget=picked[None],layout=picked[x[1]])
                for policy,m in chosen.items():
                    choices[t,x,policy]=m
                for m in ORDER:
                    rows.append(dict(seconds=t,held_seed=seed,design=x[1],mode=m,
                        train_gap_pct=scores[None][m],train_design_gap_pct=scores[x[1]][m],
                        budget_choice=chosen['budget'],layout_choice=chosen['layout'],
                        **{k+'_pct' if k=='gap' else 'pdi_s' if k=='pdi' else k:v
                           for k,v in points[t,x,m].items()}))
    assert len(rows)==320 and len(choices)==192
    return choices,rows


def report(points,choices):
    def values(ids,t,p,k):
        return [points[t,x,choices[t,x,p]][k] for x in ids]
    def wins(ids,t,p):
        delta=[a-b for a,b in zip(values(ids,t,'always','gap'),values(ids,t,p,'gap'))]
        return f"{mean(delta):+.4f} ({sum(v>0 for v in delta)}/{delta.count(0)}/{sum(v<0 for v in delta)})"

    def gap(ids,t,p='always'):
        return mean(values(ids,t,p,'gap'))
    # The findings below describe this specific input. Guard data-dependent text
    # against reuse with a different set of runs.
    digest=sha256(hold.RAW.read_bytes()).hexdigest()
    assert digest=='94d50b88e584c3fa3ce0af005bcb6b2c01184d9e7b8d433ddebef535d3f78a1b', 'Review the narrative before changing the frozen sample.'
    assert all(choices[5,x,p]=='quota' for x in LAYOUTS for p in POLICIES[1:])
    assert all(gap(LAYOUTS,t)<gap(LAYOUTS,t,p) for t in CHECKPOINTS[1:] for p in POLICIES[1:])
    text=['# 不同计算预算下的单一策略选择','',
        '本分析用已有的 80 条求解轨迹回看一个问题。给定可用时间后，能否根据其他布点种子的表现，在启动时选出比始终使用 full 更好的搜索模式？'
        '每次运行只使用一种模式，不在途中切换，也不合并不同模式的上下界。','',
        '[原始轨迹](hold_memory.jsonl) · [五种模式与实验条件](HOLD_MEMORY_RESULTS.md) · [逐折训练分数和测试结果](competition_policy.csv)','',
        '## 主要发现','',
        f'5 秒时，两个选择规则在四折中都选中 quota。平均 Gap 从始终使用 full 的 {gap(LAYOUTS,5):.4f}% 降至 {gap(LAYOUTS,5,"budget"):.4f}%，8 个布局中 7 个改善。'
        '10 至 120 秒的其余七个检查点，两种选择规则的平均 Gap 均高于 full。'
        f'120 秒时，full、按预算、按预算及布局三者的平均 Gap 分别为 {gap(LAYOUTS,120):.4f}%、{gap(LAYOUTS,120,"budget"):.4f}% 和 {gap(LAYOUTS,120,"layout"):.4f}%。'
        '现有结果不足以支持在常规预算下用这两种历史均值规则替换 full。','',
        '120 秒时，两种规则都在四个随机布局上落后于 full。'
        '例如，留出种子 91304827 时，其余种子的表现让两种规则都选中了 static。'
        f'在这个随机布局上，static 的 Gap 为 {gap([(91304827,"random")],120,"budget"):.4f}%，full 为 {gap([(91304827,"random")],120):.4f}%。'
        '仅区分随机与聚集，仍不足以稳定预测同类布局中哪个模式表现更好。','',
        '## 设计与限制','',
        '这是事后探索。四个布点种子各含随机、聚集两种 100 目标布局，每种布局、每种模式各重复两次。'
        '所有实验使用同一组 30 个风情景。每次将一个种子的两种布局、两个重复、五种模式及所有时点一起留出。'
        '只用其他三个种子在相同预算下的平均 Gap 选模式。每个布局内先对两次重复取平均，各布局再等权平均。','',
        '- 始终 full 不读取历史成绩。',
        '- 按预算从六个训练布局中选平均 Gap 最低的模式。',
        '- 按预算及布局只用三个同类训练布局。此处使用生成器事先给定的随机或聚集标签，在没有该标签的实际任务中不能直接照搬。','',
        '五个候选模式依次为 full、legacy、static、blind、quota，原始均值完全相同才按此顺序打破平局。PDI、上下界和测试成绩均不参与选择。'
        '选择规则在本次回算中固定。原始汇总结果此前已可见，这里只作探索性复盘。四个种子不足以确定普适最优策略或作独立显著性推断。','',
        '每次运行原本申请 120 秒。预算 t 的状态取最后一条时间戳不晚于 t 的发布值。首个可行解出现前相对间隙记为 1，此后取 max(0, 1 − LB / UB)。'
        'Gap 按百分比报告，PDI 为从零到 t 的阶梯积分，单位为秒。提前结束时沿用末状态。'
        '80 次运行均在 5 秒内发布可行解。由于求解器会依据剩余时间决定是否再派发任务，短时前缀与单独按短预算启动的结果可能不同。','',
        '## 逐折留出表现','',
        'Gap 和 PDI 均越低越好。改善为始终 full 的 Gap 减所选模式的 Gap，单位为百分点。括号内按未舍入值统计所选模式相对 full 的胜 / 平 / 负布局数，选中 full 计为平。','',
        '|布局|秒|full Gap|按预算 Gap|按预算及布局 Gap|按预算改善|按预算及布局改善|full PDI|按预算 PDI|按预算及布局 PDI|',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for label,ids in GROUPS:
        for t in CHECKPOINTS:
            text.append(f'|{label}|{t}|'
                + ''.join(f"{mean(values(ids,t,p,'gap')):.4f}%|" for p in POLICIES)
                + ''.join(f"{wins(ids,t,p)}|" for p in POLICIES[1:])
                + ''.join(f"{mean(values(ids,t,p,'pdi')):.4f}|" for p in POLICIES))
    text+=['','## 延长运行时间的边际改善','',
           '固定使用 full，比较同一批轨迹在相邻两个时点的平均 Gap。表中为前一时点减后一时点，单位为百分点。'
           '60 至 120 秒的追加收益主要来自随机布局。聚集布局在此区间几乎没有进展，仍有约 16% 的平均间隙。'
           '是否值得延长求解还取决于延迟巡检的代价，本回算没有估计这项代价。','',
           '|时间段（秒）|全体|随机|聚集|','|---|---:|---:|---:|']
    for t,u in list(zip(CHECKPOINTS,CHECKPOINTS[1:]))+[(60,120)]:
        text.append(f'|{t}–{u}|'+''.join(f'{gap(ids,t)-gap(ids,u):.4f}|' for _,ids in GROUPS))
    text+=['','## 各种子的选择记录','',
           '每个单元依次给出按预算、按预算及随机布局、按预算及聚集布局选出的模式。列标题是未参与本折训练的种子。','',
           '|秒|'+''.join(f'{s}|' for s in SEEDS),'|---:|---|---|---|---|']
    for t in CHECKPOINTS:
        line=f'|{t}|'
        for s in SEEDS:
            r,c=(s,'random'),(s,'cluster')
            assert choices[t,r,'budget']==choices[t,c,'budget']
            line+=' / '.join([choices[t,r,'budget'],choices[t,r,'layout'],choices[t,c,'layout']])+'|'
        text.append(line)
    text+=['','## 固定模式与预算的关系','',
        '每个模式都在全部对应布局上回放。这些汇总只用于描述各模式的表现。选模时不能用整表最低值代替留出结果。','',
        '|布局|秒|'+''.join(f'{m} Gap|' for m in ORDER),'|---|---:|---:|---:|---:|---:|---:|']
    for label,ids in GROUPS:
        for t in CHECKPOINTS:
            text.append(f'|{label}|{t}|'+''.join(
                f"{mean(points[t,x,m]['gap'] for x in ids):.4f}%|" for m in ORDER))
    text+=['','## 复算','',
        '在 `studio` 目录运行 `python3 -B competition_policy.py`。程序读取 80 条运行的终点轨迹，'
        '重建 640 个检查点，并将 15、60、120 秒的 Gap、PDI、LB 和 UB 与全部 240 条原始记录逐项核对。'
        '每折再删除全部留出记录及其他预算的数据，检查训练分数和所选模式是否逐项相同。','',
        'CSV 每行对应一个预算、一个留出布局和一个模式。两个 train 字段记录训练集的平均 Gap，'
        '两个 choice 字段记录该折选中的模式。末四列为该模式在留出布局上的两次重复均值。Gap 是逐次计算后再平均，不能由平均 LB 和 UB 直接还原。','',
        f'本次输入 `hold_memory.jsonl` 的 SHA-256 为 `{digest}`。']
    return '\n'.join(text)+'\n'


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run without -O to enable assertions.')
    assert prefix([[1,1,None],[2,2,4],[3,3,4]],2)==dict(gap=50.,pdi=2.,lb=2,ub=4)
    assert prefix([[1,1,None],[2,2,4],[3,3,4]],4)['pdi']==2.75
    points=reconstruct()
    choices,rows=evaluate(points)
    content=report(points,choices)
    with (hold.HERE/'competition_policy.csv').open('w',newline='') as file:
        writer=csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    (hold.HERE/'COMPETITION_POLICY.md').write_text(content)
    print(content,end='')
