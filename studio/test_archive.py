"""Reject inconsistent experiments. Changes only temporary copies of result JSON."""
from pathlib import Path
import json, tempfile, shutil
import campaign, verify_lab

def test():
    with tempfile.TemporaryDirectory() as scratch:
        folder=Path(scratch)
        for source in campaign.OUT.glob('*.json'):
            shutil.copy2(source,folder/source.name)
        verify_lab.verify_archive(folder)
        def reject(filename,change):
            path=folder/(filename+'.json')
            old=path.read_bytes()
            data=json.loads(old)
            change(data)
            path.write_text(json.dumps(data))
            try:
                verify_lab.verify_archive(folder)
            except AssertionError:
                print('Rejected',filename)
            else:
                raise RuntimeError('Undetected mismatch in '+filename)
            finally:
                path.write_bytes(old)
        reject('diagnoses',lambda d:d['rows'][0].update(hash='bad'))
        reject('history',lambda d:next(x for x in d['events'] if x['tasks'])['certificate'].update(evidence_sha256='bad'))
        reject('holdout',lambda d:d['cases'][0]['patterns'][0]['routes'][0][0][1].append(
            d['cases'][0]['patterns'][0]['routes'][0][0][1][0]))
        reject('holdout',lambda d:d['cases'][0]['policies'][0]['all'].update(cvar=-1))
        reject('benchmark',lambda d:d['cases'][0]['runs'][0].update(lb=1e6))
        reject('paired_scale',lambda d:d['rows'].pop())
        print('PASS archive negative controls')
if __name__=='__main__':test()
