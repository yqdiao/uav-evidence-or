"""Validate that a rule revision preserves ordered points before rebinding archival results."""
import json
import campaign, geo_policy, engine
from paper_solver import canonical_hash, instance

def refresh():
    path=campaign.OUT/'history.json'
    d=json.loads(path.read_bytes())
    for row in d['events']:
        e=engine.events[row['event']]
        audit=geo_policy.compile_event(e)
        if [t['xy'] for t in audit['tasks']]!=[t['xy'] for t in row['tasks']]:raise ValueError('task coordinates changed')
        if row['tasks']:
            _,w=engine.scenarios(e,6,42)
            c=instance([t['xy'] for t in audit['tasks']],w,.9,.5,90,2)
            if canonical_hash(c)!=row['certificate']['instance_sha256']:raise ValueError('changed instance')
            row['certificate']['evidence_sha256']=canonical_hash(audit)
        row.update(tasks=audit['tasks'],audit_sha256=canonical_hash(audit),
            review=sum(t['status']=='review' for t in audit['findings']))
    campaign.write(path,d)
if __name__=='__main__':refresh()
