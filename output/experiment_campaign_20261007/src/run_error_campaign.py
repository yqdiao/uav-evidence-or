"""E2 consequences of explicitly injected, undetected instance errors.

This is not an LLM or human-annotation experiment. Offline evaluation never
feeds losses, selected sites, or held-out winds back into deployment selection.
"""
import copy, itertools, json, math
from pathlib import Path
import numpy as np
from campaign_solver import solve_instance,evaluate_deployment,save_json
from p0_benders import canonical_hash

ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads((ROOT/p).read_text())
def subset_targets(c,keep):
    for k in ['targets','target_ids','service_min','deadlines_min','priority']:
        c[k]=[c[k][i] for i in keep]
def perturb(ref,factor,level,seed):
    c=copy.deepcopy(ref);rng=np.random.default_rng(seed);audit={}
    n=len(c['targets']);j=len(c['bases'])
    if factor=='P1_deleted_targets':
        removed=rng.choice(n,int(level),replace=False).tolist()
        subset_targets(c,[i for i in range(n) if i not in removed]);audit['removed']=removed
    elif factor=='P2_added_targets':
        a=np.asarray(c['targets']);coord=rng.uniform(a.min(0)-500,a.max(0)+500).tolist()
        c['targets'].append(coord);c['target_ids'].append('false_target_0')
        for k in ['service_min','deadlines_min','priority']:c[k].append(c[k][0])
        audit['added_coordinates']=[coord]
    elif factor=='P3_coordinate_shift_m':
        angles=rng.uniform(0,2*np.pi,n)
        c['targets']=(np.asarray(c['targets'])+level*np.column_stack([np.cos(angles),np.sin(angles)])).tolist()
        audit['angles_radians']=angles.tolist()
    elif factor=='P4_invalid_sites':
        center=np.mean(c['targets'],0)
        for k in range(int(level)):
            c['bases'].append((center+rng.normal(0,250,2)).tolist())
            c['base_ids'].append(f'ineligible_{k}')
        audit['false_admitted_site_ids']=c['base_ids'][j:]
    elif factor=='P5_omitted_sites':
        gone=set(rng.choice(j,int(level),replace=False).tolist())
        audit['removed_ids']=[c['base_ids'][i] for i in sorted(gone)]
        for k in ['bases','base_ids']:c[k]=[x for i,x in enumerate(c[k]) if i not in gone]
    elif factor=='P6_speed_scale':
        for w in c['winds']:
            w['east_ms']*=level;w['north_ms']*=level
        keep=[w for w in c['winds'] if math.hypot(w['east_ms'],w['north_ms'])<=c['operating_wind_max_ms']]
        mass=sum(w['prob'] for w in keep);audit['discarded_probability_mass']=1-mass
        if not mass:raise ValueError('empty conditional operating domain')
        for w in keep:w['prob']/=mass
        c['winds']=keep
    elif factor=='P7_probability_tilt':
        speed=np.array([math.hypot(w['east_ms'],w['north_ms']) for w in c['winds']])
        standardized=(speed-speed.mean())/max(speed.std(),1e-12)
        p=np.array([w['prob'] for w in c['winds']])*np.exp(level*standardized);p/=p.sum()
        for w,v in zip(c['winds'],p):w['prob']=float(v)
    elif factor=='P8_dirichlet_concentration':
        p=rng.dirichlet(level*np.array([w['prob'] for w in c['winds']]))
        for w,v in zip(c['winds'],p):w['prob']=float(v)
    elif factor!='clean':raise ValueError(factor)
    c['perturbation']=dict(factor=factor,level=level,seed=seed,**audit)
    return c

def evaluate_reference(ref):
    ref=copy.deepcopy(ref);ref['winds']=read('data/scenarios_eval.json')
    name=ref['reference_id'];outputs={};k=sum(t['count'] for t in ref['types'])
    for j,bid in enumerate(ref['base_ids']):
        path=ROOT/f'results/evaluation/{name}_{bid}.json'
        if path.exists():r=json.loads(path.read_text())
        else:
            z=[int(i==j) for i in range(len(ref['bases'])) for _ in range(k)]
            r=evaluate_deployment(ref,z,budget=20)
            r.update(reference_hash=canonical_hash(ref),base_id=bid)
            save_json(path,r)
        outputs[bid]=r
    feasible=[r for r in outputs.values() if r.get('feasible')]
    unknown=any(r.get('feasible') is None for r in outputs.values())
    optimum=dict(lower=0 if unknown else min((r['lower']['objective'] for r in feasible),default=None),
                 upper=min((r['upper']['objective'] for r in feasible),default=None),
                 unknown_deployments=unknown)
    return outputs,optimum

def selected_id(c,r):
    if not r.get('incumbent'):return None
    z=r['incumbent']['z'];k=sum(t['count'] for t in c['types'])
    ids=[c['base_ids'][j] for j in range(len(c['bases'])) if any(z[j*k:(j+1)*k])]
    assert len(ids)==1
    return ids[0]

def evaluation_row(bid,ev,opt,clean):
    if bid is None:return dict(evaluation_status='NO_DEPLOYMENT')
    if bid not in ev:return dict(evaluation_status='SITE_INELIGIBLE')
    r=ev[bid]
    if not r.get('feasible'):return dict(evaluation_status=r['status'])
    lo=r['lower']['objective'];hi=r['upper']['objective']
    out=dict(evaluation_status=r['status'],eval_lower=lo,eval_upper=hi,
             eval_expectation=r['upper']['expectation'],eval_cvar=r['upper']['cvar'])
    if opt['upper'] is not None:
        out.update(regret_lower=max(0,lo-opt['upper']),regret_upper=max(0,hi-opt['lower']))
    if clean in ev and ev[clean].get('feasible'):
        a=ev[clean]
        out.update(delta_lower=lo-a['upper']['objective'],delta_upper=hi-a['lower']['objective'])
        if bid==clean:out.update(delta_lower=0.,delta_upper=0.)
    return out

def main():
    protocol=read('configs/numerical_protocol.json');rows=[];references=[]
    for name in protocol['geometry_references']:
        ref=read(f'data/references/{name}.json')
        ev,opt=evaluate_reference(ref)
        jobs=[('clean',0,0)]
        for factor,levels in protocol['factors'].items():
            seeds=[0] if factor in protocol['deterministic_factors'] else protocol['seeds']
            jobs.extend(itertools.product([factor],levels,seeds))
        cleanid=None
        for factor,level,seed in jobs:
            key=f'{name}__{factor}__{level}__{seed}';path=ROOT/f'results/E2/{key}.json'
            c=perturb(ref,factor,level,seed)
            if path.exists():r=json.loads(path.read_text())
            else:
                save_json(ROOT/f'data/E2/{key}.json',c)
                r=solve_instance(c,budget=protocol['solve_budget_seconds'],workers=1,output=path)
            bid=selected_id(c,r)
            if factor=='clean':cleanid=bid
            row=dict(reference=name,scope=ref['data_scope'],factor=factor,level=level,seed=seed,
                     selected_base=bid,status=r['status'],seconds=r['seconds'],gap=r['absolute_gap'],
                     input_hash=r['instance_content_hash'],**evaluation_row(bid,ev,opt,cleanid))
            if factor=='clean' and 'delta_lower' in row:assert row['delta_lower']==row['delta_upper']==0
            rows.append(row);save_json(ROOT/'results/E2_summary.json',rows)
            print(len(rows),key,r['status'],row['evaluation_status'],flush=True)
        references.append(dict(reference=name,evaluation_optimum=opt,clean_base=cleanid))
        save_json(ROOT/'results/E2_references.json',references)
    assert len(rows)==762,len(rows)

if __name__=='__main__':main()
