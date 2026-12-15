"""Deterministic data-tool contract; does not assess semantic source support."""
from datetime import datetime
import hashlib
from pathlib import Path
from campaign_solver import validate_certifiable

def validate_data_tool_contract(c,manifest,data_root,known_storm_ids):
    validate_certifiable(c)
    if manifest['wind_unit']!='m/s':raise ValueError('normalize wind unit before admission')
    if manifest['coordinate_system']!='local_metric':raise ValueError('project geographic coordinates before optimization')
    origin=datetime.fromisoformat(manifest['reference_origin'])
    if origin.tzinfo is None:raise ValueError('reference time must specify timezone')
    root=Path(data_root).resolve()
    for item in manifest['source_files']:
        f=(root/item['path']).resolve()
        if not f.is_relative_to(root):raise ValueError('source outside the declared data root')
        if not f.is_file():raise ValueError('required source file missing')
        if hashlib.sha256(f.read_bytes()).hexdigest()!=item['sha256']:
            raise ValueError('source checksum mismatch')
    train=set(manifest['training_sids']);holdout=set(manifest['holdout_sids'])
    if train & holdout:raise ValueError('whole-storm train/evaluation overlap')
    if not (train|holdout).issubset(set(known_storm_ids)):
        raise ValueError('unresolved storm identifier')
    return {'status':'VALID','source_files_checked':len(manifest['source_files']),
            'training_storms':len(train),'holdout_storms':len(holdout)}
