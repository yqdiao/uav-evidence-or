"""Post-hoc, grouped choice of a single mode from independently launched trials."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean

import report as trial

LIMITS = (5, 15, 60, 120)
ORDER = ('full', 'quota', 'lift', 'focus')
THRESHOLD = .25  # percentage points, not a fraction of the baseline
DESIGNS = ('random', 'cluster')
NAMES = {None:'全部', 'random':'随机', 'cluster':'聚集'}
POLICIES = ('始终 full', '按预算', '预算及布局', '预算及布局＋门槛')
SEEDS = trial.SEEDS
LAYOUTS = [(s,d) for s in SEEDS for d in DESIGNS]


def terminals(src, modes):
    """No checkpoint from a longer run may substitute for a terminal record."""
    data = {}
    with gzip.open(src,'rb') as file:
        for line in file:
            r = json.loads(line)
            t,m = r['limit'],r['mode']
            if m not in modes or t not in LIMITS:
                continue
            key = t,m,r['rep'],r['index']
            data.setdefault(key,[]).append(r)
    pts = {}
    for key,rows in data.items():
        trial.audit(key,rows)
        r = rows[-1]
        if r['budget'] != r['limit'] or r['ub'] is None:
            continue
        k = (r['limit'],r['seed'],r['design'],r['mode'],r['rep'])
        assert k not in pts
        pts[k] = (r['gap'],r['pdi'])
    assert len(SEEDS)==4 and set(LAYOUTS)=={(c['seed'],c['design']) for c in trial.CASES}
    valid = [t for t in LIMITS if all((t,s,d,m,j) in pts for s,d in LAYOUTS
                                     for m in modes for j in trial.REPS)]
    return pts, valid


def rank(scores, modes):
    """Use only predeclared priority for exact ties. Never rank on test PDI."""
    best,second = sorted(modes,key=scores.__getitem__)[:2]
    gain = scores['full']-scores[best]
    return dict(best=best, second=second, gap=scores[best],
                margin=scores[second]-scores[best], gain=gain,
                guarded=best if gain>=THRESHOLD else 'full')


def fit(train, held, modes):
    assert set(train)=={(s,d,m,j) for s,d in LAYOUTS if s!=held
                        for m in modes for j in trial.REPS}
    folds = {}
    for design in NAMES:
        xs = [(s,d) for s,d in LAYOUTS if s!=held and design in (None,d)]
        assert len(xs)==(6 if design is None else 3)
        def pick(reps):
            return rank({m:mean(mean(train[s,d,m,j] for j in reps) for s,d in xs)
                         for m in modes},modes)
        folds[design] = (pick(trial.REPS),pick([1]),pick([2]))
    return folds


def choose(data, times, modes):
    decisions, detail = {}, {}
    for t in times:
        for held in SEEDS:
            train = {(s,d,m,j):x[0] for (b,s,d,m,j),x in data.items()
                     if b==t and s!=held and m in modes}
            fit_data = fit(train,held,modes)
            for d in NAMES:
                detail[t,held,d] = fit_data[d]
            for d in DESIGNS:
                a = fit_data[d][0]
                decisions[t,held,d] = ('full',fit_data[None][0]['best'],a['best'],a['guarded'])
                assert a['guarded']=='full' or a['gain']>=THRESHOLD
    return decisions, detail


def summary(src, modes):
    data,times = terminals(src,modes)
    decisions,detail = choose(data,times,modes)
    # Repeat each fit with all other budgets, test rows and PDI removed.
    for t in times:
        for held in SEEDS:
            stripped = {(s,d,m,j):data[t,s,d,m,j][0] for s,d in LAYOUTS if s!=held
                        for m in modes for j in trial.REPS}
            assert fit(stripped,held,modes)=={d:detail[t,held,d] for d in NAMES}
    text = ['# 独立启动预算下的搜索模式选择','',
            '本次探索只使用按给定预算单独启动的终点。候选模式按完全同分时的优先顺序为 '
            + '、'.join(modes)+'。事后增加的 broad 排除在所有选择与评价之外。'
            '每个预算要求每个候选模式均有四个种子、两类布局和两轮重复的终点。只有整组齐备且均有可行上界时才纳入。'
            '不使用较长运行的中间检查点，也不合并不同运行的上下界。','',
            '纳入预算（秒）为 '+('、'.join(map(str,times)) or '无')+'。未纳入预算（秒）为 '
             +('、'.join(str(t) for t in LIMITS if t not in times) or '无')+'。','',
            '每折留出一个布点种子，其两类布局、所有预算、全部候选模式和两轮重复均退出训练。'
            '训练得分为同一预算下各布局的平均 Gap，先平均两轮，再等权平均布局。'
            '按预算选择使用三个训练种子的六个布局，加入空间信息时只用三个同类布局。空间类型取自事先给定的布点标签。'
            '门槛规则仅当同类训练集第一名比 full 的平均 Gap 至少低 0.25 个百分点时换用该模式，否则使用 full。'
            'PDI 仅用于评价，所有选择和胜负均使用未舍入值。','',
            '这是事后交叉验证。四折训练集相互重叠，四个布点种子共用风情景，重复只反映运行波动。'
            '本分析不能代替在未观察的新种子及风样本上独立验证，也不能据此认定某种策略普遍最优。','']
    if times:
        text += ['## 留出结果','',
                 'Gap、PDI 均越低越好。改善取 full 减所选模式，正数表示所选规则更好。'
                 '每个布局比较两轮均值，选中 full 计为平。两个布局合并时，同一种子的两个布局先取均值再统计种子胜负。','',
                 '|秒|布局|规则|平均 Gap|相比 full 改善（百分点）|平均 PDI（秒）|PDI 改善（秒）|换模式布局数|Gap 布局胜/平/负|Gap 种子胜/平/负|',
                 '|---:|---|---|---:|---:|---:|---:|---:|---:|---:|']
    def tally(values):
        return f'{sum(x>0 for x in values)}/{values.count(0)}/{sum(x<0 for x in values)}'
    for t in times:
        for kind,name in NAMES.items():
            xs = [(s,d) for s,d in LAYOUTS if kind in (None,d)]
            for p,policy in enumerate(POLICIES):
                def pair(s,d,m,k):
                    return mean(data[t,s,d,m,j][k] for j in trial.REPS)
                scores,delta = [],[]
                for k in (0,1):
                    y = [pair(s,d,decisions[t,s,d][p],k) for s,d in xs]
                    scores.append(mean(y))
                    delta.append([pair(s,d,'full',k)-v for (s,d),v in zip(xs,y)])
                seeds = [mean(v for (s,d),v in zip(xs,delta[0]) if s==seed) for seed in SEEDS]
                changed = sum(decisions[t,s,d][p]!='full' for s,d in xs)
                text.append(f'|{t}|{name}|{policy}|{scores[0]:.5f}%|{mean(delta[0]):+.5f}|'
                            f'{scores[1]:.5f}|{mean(delta[1]):+.5f}|{changed}/{len(xs)}|'
                            f'{tally(delta[0])}|{tally(seeds)}|')
    if times:
        text+=['','## 训练胜差与稳定性','',
               '训练胜差为次优模式的平均 Gap 减第一名的平均 Gap。各格给出四折的胜差均值和最小值。'
               '跨折一致性用最常被选中的模式及其折数表示，列出所有并列模式。'
               '重复一致性用同一训练集分别只取第一轮和第二轮时，两次首选模式相同的折数表示。'
               '这些稳定性统计针对未加门槛的首选模式，不能视为独立成功概率。','',
               '|秒|训练布局|最常选模式|最多折数|两轮一致折数|平均胜差（百分点）|最小胜差（百分点）|',
               '|---:|---|---|---:|---:|---:|---:|']
    for t in times:
        for d,name in NAMES.items():
            rows = [detail[t,s,d] for s in SEEDS]
            best = [a['best'] for a,_,_ in rows]
            count = max(best.count(m) for m in modes)
            frequent = '、'.join(m for m in modes if best.count(m)==count)
            matches = sum(b['best']==c['best'] for _,b,c in rows)
            margins = [a['margin'] for a,_,_ in rows]
            text.append(f'|{t}|{name}|{frequent}|{count}/4|{matches}/4|{mean(margins):.5f}|{min(margins):.5f}|')
    if times:
        text+=['','## 各折选择','',
               '“全部”行对应按预算选择，适用于该折的两种留出布局。“随机”和“聚集”行分别对应同类训练集。'
               '门槛后选择只适用于后两行。末列列出只用第一轮和只用第二轮训练得到的首选。','',
               '|秒|留出种子|训练布局|第一名|次优|第一名 Gap|胜差（百分点）|相对 full 改善（百分点）|门槛后选择|第一轮 / 第二轮|',
               '|---:|---:|---|---|---|---:|---:|---:|---|---|']
    for (t,s,d),(a,b,c) in detail.items():
        text.append(f"|{t}|{s}|{NAMES[d]}|{a['best']}|{a['second']}|{a['gap']:.5f}%|{a['margin']:.5f}|"
                    f"{a['gain']:.5f}|{a['guarded'] if d else '—'}|{b['best']} / {c['best']}|")
    cmd = 'python3 -B policy.py'+(' --modes '+' '.join(modes) if modes!=ORDER else '')
    text += ['','## 复算','',
             f'在 `studio/competition` 执行 `{cmd}`。输入归档 `{src.name}` 的 SHA-256 为 '
             f'`{hashlib.sha256(src.read_bytes()).hexdigest()}`。']
    return '\n'.join(text)+'\n'


if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Run without -O for validation.')
    for g,m in ((0.,'full'),(.249,'full'),(.25,'quota')):
        r=rank({'full':1.,'quota':1.-g},('full','quota'))
        assert r['guarded']==m and (g or r['best']=='full')
    cli=argparse.ArgumentParser()
    cli.add_argument('archive',type=Path,nargs='?',default=trial.HERE/'records.jsonl.gz')
    cli.add_argument('--modes',nargs='+',choices=ORDER,default=ORDER)
    cli.add_argument('--out',type=Path,help='Optional Markdown output. Default: stdout only.')
    args=cli.parse_args()
    if 'full' not in args.modes or len(set(args.modes))<2:
        cli.error('include full and at least one other mode')
    modes=tuple(m for m in ORDER if m in args.modes)
    output=summary(args.archive,modes)
    if args.out:
        args.out.write_text(output)
    print(output,end='')
