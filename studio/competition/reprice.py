"""Replay every scenario certificate on all eligible deployments. Stdlib, no web access."""
from pathlib import Path
from statistics import mean
import gzip,json,math,sys
import audit
from audit import close,require
here=Path(__file__).resolve().parent
def risk(p,x):
    rest=.1
    tail=0.
    for loss,mass in sorted(zip(x,p),reverse=True):
        take=min(rest,mass);tail+=loss*take;rest-=take
        if rest<=0:break
    return math.fsum(w*v for w,v in zip(p,x))+5*tail
def rerun(data,run):
    r=run[-1]
    p=[w['p'] for w in data['winds']]
    b=r['bp']
    v=b['witness']
    zs=[tuple(row[0]) for row in v]
    where={z:i for i,z in enumerate(zs)}
    require(len(zs)==len(where)==b['rows'],'deployment count')
    for i,z in enumerate(zs):
        require(len(set(z))==len(z)==4 and min(z)>=0 and max(z)<12 and z[0]<z[1] and z[2]<z[3],'deployment ID')
        require(all(len(a)==30 and all(math.isfinite(x) for x in a) for a in v[i][1:]),'bounds')
    base=[row[1] for row in v]
    local=[a[:] for a in base]
    whole=[a[:] for a in base]
    log=b['priceLog']
    require(len(log)==r['cuts'],'price total')
    # Optionally discard repeated functions only for full replay; keep all origins.
    seen=set()
    def at(z):
        a,b,c,d=z
        return const+max(co[a]+co[12+b],co[b]+co[12+a])+max(co[24+c]+co[36+d],co[24+d]+co[36+c])
    for o,z,const,co,dual in log:
        z=tuple(z)
        require(0<=o<30 and len(co)==48 and len(dual)==104 and min(dual[100:])>=0,'valid dimensions')
        require(all(map(math.isfinite,co+dual)),'finite price')
        close(sum(dual[100:]),.07,'makespan weight',1e-9)
        close(const,math.fsum(dual[:100])-1e-7,'coverage multiplier sum')
        k=where[z];local[k][o]=max(local[k][o],at(z))
        sig=(o,const,tuple(co))
        if sig in seen:continue
        seen.add(sig)
        for y,u in zip(zs,whole):
            u[o]=max(u[o],at(y))
    require(len(seen)==b['cutUnique'],'unique certificates')
    for (_,_,m,n),a,c in zip(v,local,whole):
        require(all(abs(i-j)<1e-8 for i,j in zip(m,a)),'only-origin replay')
        require(all(abs(i-j)<1e-8 for i,j in zip(n,c)),'cross-deployment replay')
    bounds=[[risk(p,x) for x in xs] for xs in (base,local,whole)]
    l0,l1,l2=[min(u) for u in bounds]
    close(l0,b['withoutPrice'],'L0')
    close(l1,b['onlyOrigin'],'L1')
    close(l2,r['lb'],'L2')
    require(l0<=l1+1e-8 and l1<=l2+1e-8,'nested certificate')
    donors=sum(any(a>b+1e-9 for a,b in zip(u,v)) for u,v in zip(whole,local))
    margins=[.001,.005,.01]
    def deficient(x,eps):
        h=l1*(1+eps)
        return sum(max(0,h-a) for a in x)
    cover=[]
    for eps in margins:
        before=deficient(bounds[1],eps)
        after=deficient(bounds[2],eps)
        cover.append(100*(1-after/before))
    source=100*(l1-l0)/r['ub']
    share=100*(l2-l1)/r['ub']
    return (r['design'],r['seed'],r['rep'],len(v),donors,len(log),l0,l1,l2,source,share,*cover,r['callback'])
def main():
    src=Path(sys.argv[1]) if len(sys.argv)>1 else here/'transfer.jsonl.gz'
    out=Path(sys.argv[2]) if len(sys.argv)>2 else here
    data=audit.inputs()
    runs=audit.read_logs(src,['transfer'],[120],[1,2])
    rows=[]
    for key,run in sorted(runs.items()):
        audit.audit_run(data,key,run)
        rows.append(rerun(data,run))
    if src.is_dir():
        with open(out/'transfer.jsonl.gz','wb') as dst:
            with gzip.GzipFile(filename='',fileobj=dst,mode='wb',mtime=0,compresslevel=5) as f:
                for path in sorted(src.glob('transfer-120-*-*')):f.write(path.read_bytes())
    notes=['# 只去掉跨部署传递，最终证书会损失多少','',
    '这里保留每个部署自己发起的全部普通定价任务，包括其他部署已先行发现的相同割。用新增的 16 次竞争调度轨迹诊断共享本身。每次申请 120 秒，预留 0.85 秒用于记录和传输。该组多保存了每行下界和割的系数，开销有别于主实验，未加入策略排名。','',
    '取同一条已实现轨迹的终点。$L_0$ 保留筛选、树、支撑、投影和分支任务返回的下界，拿掉普通定价。$L_1$ 在此基础上允许每项部署使用自己产生的定价割及同型机置换。$L_2$ 再把每份定价证书向其他部署传递。对三份表逐行重排 CVaR 尾部，再在全部部署中取最小值。先自用再共享的顺序固定，两个贡献分别为 $100(L_1-L_0)/U$ 和 $100(L_2-L_1)/U$，单位为百分点。','',
    '给定目标高度 $H=(1+\\epsilon)L_1$，记 $D=\\sum_x[H-B_x]_+$。表中“缺口消除”报告 $100(1-D_2/D_1)$，衡量传递消除了多少累计不足量。只有全部不足消除才保证全局界达到该高度。受益部署为至少一个情景的共享值严格超过自用值的不同部署数。','',
    '|布局|运行|自用贡献|纯共享贡献|共享严格抬高全局界|受益部署均数|缺口消除 0.1%|缺口消除 0.5%|缺口消除 1%|',
    '|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for name,d in [('随机','random'),('聚集','cluster'),('全体',None)]:
        a=[x for x in rows if d is None or x[0]==d]
        avg=lambda i:mean(x[i] for x in a)
        notes.append(f'|{name}|{len(a)}|{avg(9):.6f}|{avg(10):.6f}|{sum(x[8]>x[7]+1e-8 for x in a)}/{len(a)}|{avg(4):.1f}|{avg(11):.2f}%|{avg(12):.2f}%|{avg(13):.2f}%|')
    notes+=['','## 逐次复核','','|布局|种子|轮次|部署|受益部署|定价|L0|L1|L2|自用贡献|纯共享贡献|终点回调秒|','|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for d,seed,rep,n,donors,price,l0,l1,l2,own,share,_,_,_,time in rows:
        notes.append(f'|{d}|{seed}|{rep}|{n}|{donors}|{price}|{l0:.6f}|{l1:.6f}|{l2:.6f}|{own:.6f}|{share:.6f}|{time:.5f}|')
    notes+=['',f"从 [诊断存档](transfer.jsonl.gz) 按来源及情景重算 {sum(x[5] for x in rows):,} 次普通定价返回值对 {sum(x[3] for x in rows):,} 行部署的作用。重算使用已保存的覆盖乘子和基地系数，并对所有部署的自用及共享情景界逐一比对。终点回调超时 {sum(x[-1]>120 for x in rows)} 次。该检查不重新求解每次定价的路径松弛，也不复原关闭共享时不同的任务次序。它隔离了普通定价证书的直接跨部署贡献，未隔离热启动、路线传输和结构界共享的间接作用。"]
    (out/'TRANSFER.md').write_text('\n'.join(notes)+'\n')
    print('\n'.join(notes[8:13]))
if __name__=='__main__':main()
