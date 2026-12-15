"""Independent physical/timeline checker. Does NOT import model or its coefficients.

Recomputes ground velocity by solving the airspeed quadratic, integrates each
actual route, and computes CVaR by tail-mass integration (not MILP eta/xi).
"""
import argparse
import json
import math
from pathlib import Path


def tail_cvar(loss, probs, alpha):
    mass, total = 1-alpha,0.0
    for val,prob in sorted(zip(loss,probs),reverse=True):
        take=min(mass,prob);total+=take*val;mass-=take
        if mass<1e-12: break
    assert mass<1e-9
    return total/(1-alpha)


def check(c, sol, tol=2e-5):
    def close(a,b):
        assert abs(a-b)<=tol*(1+abs(b)), (a,b)
    types=[h for h,t in enumerate(c['types']) for _ in range(t['count'])]
    selected=sol['selected_bases'];homes=sol['home']
    assert len(selected)==len(set(selected))==c['p']
    assert all(0<=j<len(c['bases']) for j in selected)
    assert len(homes)==len(types) and all(j in selected for j in homes)
    for j in selected:
        for h in range(len(c['types'])):
            assert any(home==j and types[k]==h for k,home in enumerate(homes))
    assert len(sol['scenarios'])==len(c['winds'])
    losses, outcomes = [],[]
    for sc,w in zip(sol['scenarios'],c['winds']):
        assert math.hypot(w['east_ms'],w['north_ms'])<=c['operating_wind_max_ms']+tol
        seen={};ends=[0.0]*len(types);fee=0.0;route_count=0
        for k,h in enumerate(types):
            routes=sorted([q for q in sc['routes'] if q['drone']==k],key=lambda q:q['slot'])
            assert [q['slot'] for q in routes]==list(range(len(routes)))
            for r,q in enumerate(routes):
                assert q['home']==homes[k]
                seq=q['targets'];assert seq and len(set(seq))==len(seq)
                assert all(isinstance(i,int) and 0<=i<len(c['targets']) for i in seq)
                begin=ends[k]+(c['turn_min'] if r else 0)
                close(q['start_min'],begin)
                elapsed=c['takeoff_min'];energy=c['takeoff_wh']
                points=[c['bases'][homes[k]]]+[c['targets'][i] for i in seq]+[c['bases'][homes[k]]]
                for pos,(a,b) in enumerate(zip(points,points[1:])):
                    dx,dy=b[0]-a[0],b[1]-a[1];dist=math.hypot(dx,dy)
                    if dist==0: minutes=0.0
                    else:
                        dot=(dx*w['east_ms']+dy*w['north_ms'])/dist
                        # g^2 - 2 dot g + ||wind||^2 - v_air^2 = 0.
                        disc=4*dot*dot-4*(w['east_ms']**2+w['north_ms']**2-c['speed_ms']**2)
                        assert disc>=-1e-10
                        ground=(2*dot+math.sqrt(max(0,disc)))/2
                        assert ground>0
                        minutes=dist/ground/60
                    elapsed+=minutes;energy+=minutes/60*c['cruise_w']
                    if pos<len(seq):
                        i=seq[pos];assert i not in seen
                        elapsed+=c['service_min'][i]
                        energy+=c['service_min'][i]/60*c['service_w']
                        seen[i]=begin+elapsed
                elapsed+=c['landing_min'];energy+=c['landing_wh']
                assert energy<=(1-c['reserve'])*c['types'][h]['battery_wh']+tol
                ends[k]=begin+elapsed;close(q['finish_min'],ends[k])
                fee+=energy*c['energy_cost_per_wh']+elapsed*c['types'][h]['air_cost_per_min']+c['launch_cost']
                if r: fee+=c['turn_cost']
                route_count+=1
        assert route_count==len(sc['routes'])
        assert set(seen)==set(range(len(c['targets'])))
        late=[max(0,seen[i]-c['deadlines_min'][i]) for i in range(len(seen))]
        for i in seen:
            close(sc['completion_min'][i],seen[i]);close(sc['tardiness_min'][i],late[i])
        meanlate=sum(a*b for a,b in zip(late,c['priority']))/sum(c['priority'])
        finish=max(ends);close(sc['finish_min'],finish)
        loss=c['theta']*(finish+c['beta_l']*meanlate)/c['t_ref']+(1-c['theta'])*fee/c['c_ref']
        close(sc['loss'],loss);losses.append(loss)
        outcomes.append(dict(finish_min=finish,cost=fee,mean_tardiness_min=meanlate,loss=loss,routes=route_count))
    expected=sum(w['prob']*l for w,l in zip(c['winds'],losses))
    risk=tail_cvar(losses,[w['prob'] for w in c['winds']],c['alpha'])
    objective=expected+c['risk_weight']*risk
    close(sol['objective'],objective)
    return dict(passed=True,expectation=expected,cvar=risk,objective=objective,scenarios=outcomes,
                checks=['exact_p','every_type_each_base','fixed_individual_home','full_coverage_once',
                        'elementary_closed_routes','independent_wind_physics','battery_with_service',
                        'no_overlap','turn_between_only','completion','soft_lateness','actual_return',
                        'cost','weighted_tail_CVaR','objective'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('instance');p.add_argument('solution');a=p.parse_args()
    print(json.dumps(check(json.loads(Path(a.instance).read_text()),json.loads(Path(a.solution).read_text())),indent=2))
