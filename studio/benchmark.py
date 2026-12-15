"""Paired extensive MILP / sequential and parallel LBBD with enumeration oracle."""
import argparse, itertools, json, math, os, platform, sys, time, warnings
from pathlib import Path
import numpy, scipy
import engine, paper_solver, compile_tasks
import model, check_solution
from structural_cuts import eval_affine_cut
from p0_benders import normalize_z, canonical_hash

OUT=Path(__file__).parent/'results'/'benchmark.json'
METHODS=('milp','lbbd1','lbbd2')
def cases():
    real=[t['xy'] for t in compile_tasks.compile_event(engine.events['2017-08'])['tasks']]
    for n,m,p,lam in [(2,6,1,0),(2,6,2,.5),(2,30,2,.5),(3,3,2,0),(3,6,2,.5),(4,3,2,.5),(4,6,2,.5)]:
        _,winds=engine.scenarios(engine.events['2017-08' if n==2 else '2025-13'],m,42)
        yield paper_solver.instance(real if n==2 else engine.DEMO[:n],winds,.9,lam,90,p)

def oracle(c):
    vals={}
    for z in itertools.product(range(3),repeat=2):
        if len(set(z))!=c['p']:continue
        plans=[engine.recourse(z,c['targets'],dict(u=w['east_ms'],v=w['north_ms']),90) for w in c['winds']]
        if any(q is None for q in plans):continue
        vals[z]=[q['loss'] for q in plans]
    def obj(v):
        p=[w['prob'] for w in c['winds']]
        return sum(a*b for a,b in zip(p,v))+c['risk_weight']*check_solution.tail_cvar(v,p,c['alpha'])
    return vals,min(map(obj,vals.values()))

def measure(c,method,limit,table,expected):
    start=time.perf_counter()
    with warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='Unrecognized options.*threads.*')
        if method=='milp':
            m,meta=model.build(c)
            build=time.perf_counter()-start
            if not meta['complete']:raise ValueError('Incomplete MILP')
            s=model.solve_highs(m,max(.01,limit-build))
            elapsed=time.perf_counter()-start
            if s['x'] is not None:check_solution.check(c,model.decode(c,meta,s))
            row=dict(status='OPTIMAL_TOL' if s['optimal'] else 'LIMIT' if s['status']==1 else 'STATUS_'+str(s['status']),
                variables=len(m.cost),build_s=build,lb=s['bound'],ub=s['objective'],checked=s['x'] is not None)
        else:
            ans=paper_solver.solve(c,limit,int(method[-1]))
            elapsed=time.perf_counter()-start
            cert=ans['certificate']
            if ans['best']:
                if cert['verified_scenarios']!=len(c['winds']):raise AssertionError('incomplete')
            count=0
            for z,losses in table.items():
                zz=normalize_z(c,[int(j==a) for j in range(3) for a in z])
                for cut in ans['cuts']:
                    if cut['kind']=='COVERAGE':continue
                    if eval_affine_cut(cut,zz)>losses[int(cut['scenario_id'][1:])]+1e-6:
                        raise ArithmeticError('invalid cut')
                    count+=1
            row=dict(status=cert['status'],lb=cert['lb'],ub=cert['ub'],checked=bool(ans['best']),
                iterations=len(ans['trace']),cuts=cert['cuts'],cut_checks=count)
    for key in ('lb','ub'):
        if row[key] is not None and not math.isfinite(row[key]):row[key]=None
    if row['lb'] is not None and row['lb']>expected+2e-6:raise AssertionError('invalid LB')
    if row['ub'] is not None and row['ub']<expected-2e-6:raise AssertionError('invalid UB')
    if row['status']=='OPTIMAL_TOL' and abs(row['ub']-expected)>2e-6:raise AssertionError('incorrect optimum')
    return dict(row,method=method,seconds=elapsed)

def run(limit,repetitions,dest):
    if not __debug__:raise RuntimeError('Do not disable Python assertions')
    data=dict(python=sys.version.split()[0],scipy=scipy.__version__,numpy=numpy.__version__,
        cpu=os.cpu_count(),platform=platform.system()+' '+platform.machine(),limit_s=limit,repetitions=repetitions,cases=[])
    for i,c in enumerate(cases()):
        table,opt=oracle(c)
        case=dict(n=len(c['targets']),m=len(c['winds']),p=c['p'],lam=c['risk_weight'],instance=c,
            id=canonical_hash(c),oracle=opt,runs=[])
        data['cases'].append(case)
        for j in range(repetitions):
            for k in range(3):
                method=METHODS[(k+j+i)%3]
                row=measure(c,method,limit,table,opt)
                print(i,j,method,row['status'],round(row['seconds'],3),row['ub'],flush=True)
                case['runs'].append(dict(row,rep=j))
                tmp=dest.with_suffix('.tmp')
                tmp.write_text(json.dumps(data,allow_nan=False,indent=2)+'\n')
                tmp.replace(dest)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--seconds',type=int,default=25)
    p.add_argument('--repeat',type=int,default=3)
    p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    run(a.seconds,a.repeat,a.out)
