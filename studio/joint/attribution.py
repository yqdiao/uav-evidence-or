"""Deletion diagnostic at fixed histories. This is not an equal-time ablation."""
from pathlib import Path
import csv,json,argparse
from statistics import mean

def inspect(base):
    ends=list(csv.DictReader((base/'endpoints.csv').open()))
    proofs={r['id']:r for r in map(json.loads,(base/'proof_index.jsonl').read_text().splitlines())}
    assert len(proofs)==len(ends)
    for r in ends:
        key='-'.join(r[k] for k in ('mode','limit','rep','index'))
        item=proofs[key]
        assert abs(float(r['lb'])-item['lb'])<1e-8
        r.update({key:100*(item['lb']-value)/float(r['ub']) for key,value in item['without'].items()})
        r['error']=abs(item['signedError'])
    out=[]
    cols=('base','broadcast','local','projection','price','branch')
    for t in sorted({int(r['limit']) for r in ends}):
        for mode in sorted({r['mode'] for r in ends}):
            for d in ['all','random','cluster']:
                data=[r for r in ends if int(r['limit'])==t and r['mode']==mode and (d=='all' or d==r['design'])]
                assert len(data)==(24 if d=='all' else 12)
                line=dict(limit=t,mode=mode,design=d,n=len(data))
                for k in cols:
                    line[k]=mean(r[k] for r in data)
                    line[k+'_positive']=sum(r[k]>1e-7 for r in data)
                out.append(line)
    with (base/'deletion.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=out[0],lineterminator='\n')
        w.writeheader()
        w.writerows(out)
    text=['# 终点下界为何改变','',
    '对同一次求解保留相同的上界、初筛下界和其他已生成下界，删除一种信息，再按每个部署的情景向量重算期望、CVaR 和全局下界。每格为 100 × (原下界 − 删除后下界) / 原上界的平均值，单位为百分点。括号内是超过 10⁻⁷ 个百分点的运行次数。','',
    '不同信息可以互相替代，各列不可相加。记录中保留了原来的乘子、任务顺序和其他派生信息。这里衡量某一类界值在终点单独不可替代的部分，无法说明撤销该算法并重新分配时间的净效果。零增量也不能排除该任务提供过高质量的中间信息或改善过上界。','',
    '|秒|策略|布局|基础森林|联合广播|局部重算|子集投影|共享定价|分支界|','|---:|---|---|---:|---:|---:|---:|---:|---:|']
    for r in out:
        text.append('|{limit}|{mode}|{design}|'.format(**r)+'|'.join(f"{r[k]:.5f} ({r[k+'_positive']}/{r['n']})" for k in cols)+'|')
    text+=['','[精确数值](deletion.csv) · [逐项复算索引](proof_index.jsonl) · [原始定价凭证](evidence/)']
    (base/'DELETION.md').write_text('\n'.join(text)+'\n')
    print('PASS',len(ends),'endpoint deletions, worst LB error',max(r['error'] for r in ends))
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',nargs='?',type=Path,default=Path(__file__).resolve().parent)
    inspect(p.parse_args().root)
