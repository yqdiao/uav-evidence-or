"""Predeclared one-factor sensitivity; reuse exact baseline with explicit lineage."""
from pathlib import Path
import copy, hashlib, json, sys, time
BASE=Path(__file__).resolve().parents[1]
CORE=BASE.parents[1]/'output/development_integration_20261009/src/core'
sys.path.insert(0,str(CORE))
from campaign_solver import solve_instance,clean_json
from check_solution import check
from p0_benders import normalize_z,drone_kinds

def save(p,v):
    (BASE/p).parent.mkdir(parents=True,exist_ok=True)
    (BASE/p).write_text(json.dumps(clean_json(v),ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def digest(c):return hashlib.sha256(json.dumps(c,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def audit(c,r):
    if not r.get('incumbent'):return None
    z=normalize_z(c,r['incumbent']['z']);homes=[next(j for j in range(len(c['bases'])) if z[j,k]) for k in range(len(drone_kinds(c)))]
    ans=check(c,{'selected_bases':sorted(set(homes)),'home':homes,'scenarios':r['incumbent']['solutions'],'objective':r['UB']})
    return dict(ans,selected_bases=[c['base_ids'][j] for j in sorted(set(homes))],home_bases=[c['base_ids'][j] for j in homes])

def main():
    policy=json.loads((BASE/'configs/protocol.json').read_text());ref=json.loads((BASE/'data/reference_input.json').read_text())['numeric_instance']
    manifest=json.loads((BASE/'configs/protocol.json').read_text())['solver_files']
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest()==h for p,h in manifest.items())
    baseline_path=BASE.parents[1]/'output/development_integration_20261009/results/integration/DEV_SAOLA_2023_R.json'
    baseline=json.loads(baseline_path.read_text());seen={digest(ref):('baseline',baseline)}
    summary=[]
    for factor,values in policy['grid'].items():
        for value in values:
            c=copy.deepcopy(ref)
            if factor=='battery_scale':
                for t in c['types']:t['battery_wh']*=value
            elif factor=='service_min':c['service_min']=[float(value)]*len(c['targets'])
            else:c[factor]=value
            key=digest(c);name=f'{factor}_{value}';p=BASE/'results'/(name+'.json')
            started=time.perf_counter()
            if p.exists():r=json.loads(p.read_text());execution='existing_saved_run'
            elif key in seen:
                original,r=seen[key];r=copy.deepcopy(r);r['reused_from']=str(baseline_path) if original=='baseline' else original
                execution='reused_identical_instance'
            else:
                r=solve_instance(c,budget=policy['budget_seconds'],workers=policy['workers'],route_cap=policy['route_cap'])
                r['independent_audit']=audit(c,r);execution='executed';seen[key]=(name,r)
            if 'independent_audit' not in r:r['independent_audit']=audit(c,r)
            save('data/'+name+'.json',c)
            r.update(factor=factor,value=value,numeric_hash=key,execution=execution)
            save('results/'+name+'.json',r)
            item={k:r.get(k) for k in ['factor','value','execution','status','LB','UB','absolute_gap','tolerance_certified','certificate_valid','seconds','reused_from']}
            item.update(selected_bases=(r.get('independent_audit') or {}).get('selected_bases'),new_dispatch_wall_seconds=time.perf_counter()-started)
            summary.append(item);save('results/summary.json',summary)
            print(json.dumps(item,ensure_ascii=False),flush=True)
    save('results/completion.json',{'rows':len(summary),'distinct_instances':len(seen),'new_solver_calls':sum(r['execution']=='executed' for r in summary),
        'reference_scope':'conditional proxy numerical instance; no natural-report semantic evaluation'})

if __name__=='__main__':main()
