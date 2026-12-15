"""Rebuild all historical diagnosis-linked experiments, without network access."""
from pathlib import Path
import json
import engine, research, geo_policy, campaign, large_lbbd
from p0_benders import canonical_hash

def run(folder):
    events=[]
    for e in engine.events.values():
        a=geo_policy.compile_event(e)
        data=dict(event=e['event_id'],name=e['simplified'],tasks=a['tasks'],cutoff=e['T0'],count=a['scanned'],
            review=sum(t['status']=='review' for t in a['findings']),observed=len(a['records']),
            audit_sha256=canonical_hash(a),status='NO_ADMITTED_TARGET')
        if a['tasks']:
            d=research.experiment(e,6,42,.9,.5,90,2,'diagnosed')
            r=d['result']
            data['status']=d['status']
            if r:
                if len(a['tasks'])<=4:
                    other=research.crosscheck(r)
                    data['comparison']='full_milp'
                else:
                    ref=large_lbbd.solve(r['points'],d['winds'],options=dict(nodes=65,iterations=80))
                    other=ref['ub']
                    data['comparison']='duty_pricing'
                    data['pricing_lb']=ref['lb']
                    if ref['status']=='OPTIMAL_TOL' and r['certificate']['lb']-1e-6<=other<=r['certificate']['ub']+1e-6:
                        data['duty_status']=ref['status']
                    else:raise ArithmeticError('bounds')
                data.update(certificate=r['certificate'],comparison_value=other,winds=d['winds'],best=r['best'])
            print(data['event'],data['status'],data.get('comparison_value'),flush=True)
        events.append(data)
    campaign.write(folder/'history.json',dict(events=events,diagnoses=engine.digest(geo_policy.diagnose.OUT.read_bytes())))
if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,default=campaign.OUT)
    args=ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    run(args.out)
