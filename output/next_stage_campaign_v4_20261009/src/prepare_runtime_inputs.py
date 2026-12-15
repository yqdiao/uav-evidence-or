"""Read-only original data -> independent chronological development derivatives."""
from pathlib import Path
import csv
import hashlib
import json
from datetime import datetime
import sys
import numpy as np

BASE=Path(__file__).resolve().parents[1]
ROOT=BASE.parents[1]
CAMPAIGN=ROOT/'output/experiment_campaign_20261007'
ORIGINAL=Path('typhoon_wind_pipeline/data')
OUT=BASE/'data/runtime'
OUT.mkdir(exist_ok=True)
sys.path.insert(0,str(CAMPAIGN/'src'))
from rebuild_wind import select, assign, scenario_row


def load_csv(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))


def write_json(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')


def main():
    policy=json.loads((BASE/'configs/development_protocol.json').read_text())
    events=json.loads((BASE/'data/development_events.json').read_text())['events']
    obs=load_csv(ORIGINAL/'wind_observations.csv')
    source_hash=hashlib.sha256((ORIGINAL/'wind_observations.csv').read_bytes()).hexdigest()
    grouped={}
    for r in obs:grouped.setdefault(r['storm_id'],[]).append(r)
    all_places=[]
    # Existing geographical proxies stay visibly unverified. They cannot be admitted as launch sites.
    for kind,name in [('meteorological_station','stations.csv'),('legacy_target_proxy','targets.csv')]:
        for r in load_csv(ORIGINAL/name):
            all_places.append({'entry_id':r['id'],'name':r['name_zh'],'latitude':float(r['lat']),'longitude':float(r['lon']),
                'kind':kind,'source_note':r['source'],'source_file':name,'verified_feature':False,'launch_eligibility':'unknown',
                'source_sha256':hashlib.sha256((ORIGINAL/name).read_bytes()).hexdigest()})
    names=['孫中山泳池','新花園泳池','嘉模泳池室外泳池','竹灣泳池','黑沙公園泳池','氹仔中央公園泳池','路環小型賽車場','內港低窪地區','蓮花大橋','西灣大橋下層行車道','三條澳氹跨海大橋','關閘','青茂','橫琴','工人球場體育館','內港區','新橋區','下環區','氹仔舊城區','路氹連貫公路','路環石排灣大馬路','青洲避風中心','氹仔及路環社會工作中心','港珠澳大橋口岸','關閘口岸','西灣大橋','友誼大橋','嘉樂庇總督大橋']
    for i,name in enumerate(names):
        all_places.append({'entry_id':f'MENTION_{i:02d}','name':name,'latitude':None,'longitude':None,'kind':'document_mention_lexicon',
            'source_note':'Shared development lexicon; mention is not a verified geographic feature or reference label.',
            'verified_feature':False,'launch_eligibility':'unknown'})
    write_json(OUT/'place_catalog.json',all_places)
    summaries=[]
    for event in events:
        t0=datetime.fromisoformat(event['T0_proposed']);sid=event['storm_id']
        train_ids=sorted(k for k,rows in grouped.items() if k!=sid and max(datetime.fromisoformat(r['timestamp']) for r in rows)<t0)
        train=[dict(r,original_csv_row=i+2) for i,r in enumerate(obs) if r['storm_id'] in train_ids]
        retained=[r for r in train if 0<=float(r['wind_speed_ms'])<=policy['wind']['max_speed_ms']]
        a=np.array([[float(r['wind_speed_ms']),float(r['wind_dir_deg'])%360] for r in retained])
        rng=np.random.default_rng(42)
        chosen=rng.integers(0,len(a),size=5000);draws=a[chosen]
        pool=np.random.default_rng(42).choice(5000,size=800,replace=False)
        kept=select(draws[pool],30);reps=draws[pool[kept]]
        labels,weights,distance=assign(draws,reps)
        rows=[scenario_row(f'D{i:03d}',*reps[i],weights[i],assigned_count_5000=int(np.sum(labels==i)),
            source_csv_row=retained[chosen[pool[kept[i]]]]['original_csv_row']) for i in range(30)]
        assert min(weights)>0 and abs(sum(weights)-1)<1e-12
        path=OUT/(event['event_id']+'_scenarios.csv')
        with path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        before=[r for r in obs if r['storm_id']==sid and datetime.fromisoformat(r['timestamp'])<=t0]
        after=[r for r in obs if r['storm_id']==sid and datetime.fromisoformat(r['timestamp'])>t0]
        manifest={'event_id':event['event_id'],'target_storm_id':sid,'T0':event['T0_proposed'],
            'interpretation':'chronological retrospective reanalysis derivative', 'historical_as_issued_verified':False,
            'wind_speed_unit':'m/s','wind_direction_convention':'meteorological_from_degrees',
            'training_storm_ids':train_ids,'training_storm_count':len(train_ids),'training_rows':len(train),'conditional_training_rows':len(retained),
            'training_max_timestamp':max(r['timestamp'] for r in train),'excluded_probability_mass':1-len(retained)/len(train),
            'evaluation_storm_ids':[sid],'target_rows_not_after_T0':len(before),'target_rows_after_T0':len(after),
            'mission_evaluation_ready':False,'mission_evaluation_note':'Window and mission horizon not frozen; zero future rows means new cache extraction/download is required.',
            'seed':42,'candidates':5000,'selection_pool':800,'representatives':30,'probability_denominator':5000,
            'sum_probability':float(sum(weights)),'min_probability':float(min(weights)),
            'scenario_file':str(path.relative_to(BASE)),'scenario_file_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
            'source_observations_sha256':source_hash,'generator_sha256':hashlib.sha256((CAMPAIGN/'src/rebuild_wind.py').read_bytes()).hexdigest(),
            'source_observations_path':str(ORIGINAL/'wind_observations.csv'),
            'fleet_note':'Do not import original drones.csv: its per-type airspeeds differ from the present manuscript common-speed assumption.'}
        write_json(OUT/(event['event_id']+'_wind_manifest.json'),manifest)
        summaries.append({k:manifest[k] for k in ['event_id','training_storm_count','training_rows','conditional_training_rows','target_rows_after_T0','representatives']})
    write_json(BASE/'results/chronological_wind_preparation.json',summaries)
    print(json.dumps(summaries,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
