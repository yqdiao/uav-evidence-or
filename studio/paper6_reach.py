"""Audit single-target reach, jointly impossible layouts and complete infeasibility."""
from paper6_exact import *
def main(folder):
    folder.mkdir(exist_ok=True,parents=True)
    records=[]
    with tempfile.TemporaryDirectory() as d:
        exe=compile_dp(d,False)
        for seed in SEEDS:
            c=case(8,seed)
            legs=[]
            for w in c['winds']:
                kp=[]
                for k in (0,1):
                    t,L=mix.matrix(c['pts'],c['bases'],w,k)
                    kp.append((t[8:,:8]+t[:8,8:].T)/L)
                legs.append(kp)
            a=np.array(legs)
            cells=np.array([np.minimum.reduce([a[:,h,j,:] for j,h in zip(z,(0,0,1))]) for z in Z])
            for f in (1.,.6,.4,.25,.2,.15,.1):
                cover=(cells<=f+1e-10).all(axis=2)
                if f>=.25:
                    with np.load(folder/'dp.npz') as dp:x=dp[f's{seed}_{f}']
                else:x=compute(exe,c['pts'],c['bases'],c['winds'],f)
                assert np.array_equal(x<1.e25,cover)
                none=int((a.min(axis=(1,2))>f+1e-10).sum())
                legal=int(cover.all(axis=1).sum())
                records.append(dict(seed=seed,fraction=f,robust_layouts=legal,unreachable_target_wind=none,
                              no_joint_cover=int(none==0 and legal==0),uncovered_pairs=int((~cover).sum()),
                              min_fraction=float(cells.max(axis=(1,2)).min()),min_independent=float(a.min(axis=(1,2)).max())))
    save(folder,'reach.csv',records)
    for f in (1.,.6,.4,.25,.2,.15,.1):
        x=[r for r in records if r['fraction']==f]
        print(f,[sum(r[k] for r in x) for k in ('robust_layouts','unreachable_target_wind','no_joint_cover','uncovered_pairs')],
              sum(r['unreachable_target_wind']>0 for r in x))
if __name__=='__main__':main(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
