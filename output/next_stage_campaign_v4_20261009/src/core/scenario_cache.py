"""SQLite-backed exact scenario-result cache for restartable LBBD runs."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path


class ScenarioCache:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path)
        self.db.execute("""create table if not exists results(
            instance_sha text not null, z_hash text not null, scenario_id text not null,
            solver text not null, integer_flag integer not null, model_version text not null,
            payload text not null, created real not null,
            primary key(instance_sha,z_hash,scenario_id,solver,integer_flag,model_version))""")
        self.db.commit();self.hits=0;self.misses=0;self.writes=0
    def get(self,p):
        row=self.db.execute("select payload from results where instance_sha=? and z_hash=? and scenario_id=? and solver=? and integer_flag=? and model_version=?",
            (p["instance_sha256"],p["z_hash"],p["scenario_id"],p["solver"],int(p["integer"]),p["model_version"])).fetchone()
        if row is None:self.misses+=1;return None
        self.hits+=1;out=json.loads(row[0]);out["cached_iteration_id"]=out.get("iteration_id")
        out["iteration_id"]=p["iteration_id"];out["cache_hit"]=True;return out
    def put(self,p,result):
        self.put_many([(p,result)])
    def put_many(self,items):
        now=time.time();rows=[]
        for p,result in items:
            rows.append((p["instance_sha256"],p["z_hash"],p["scenario_id"],p["solver"],int(p["integer"]),p["model_version"],
                         json.dumps(result,separators=(",",":"),allow_nan=False),now))
        self.db.executemany("insert or replace into results values(?,?,?,?,?,?,?,?)",rows)
        self.db.commit();self.writes+=len(rows)
    def stats(self):
        rows=self.db.execute("select count(*) from results").fetchone()[0]
        return dict(path=str(self.path.resolve()),rows=rows,hits=self.hits,misses=self.misses,writes=self.writes)
    def close(self):self.db.close()
