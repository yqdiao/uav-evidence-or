"""Small CDS supplement; no credentials or signed URLs are written to artifacts."""
from pathlib import Path
from datetime import datetime,timezone
import json,time,hashlib
import cdsapi

BASE=Path(__file__).resolve().parents[1]
REQUEST={'product_type':['reanalysis'],'variable':['10m_u_component_of_wind','10m_v_component_of_wind'],
 'year':['2019'],'month':['07','08'],'day':['01','31'],'time':[f'{h:02d}:00' for h in range(24)],
 'data_format':'netcdf','download_format':'unarchived','area':[22.41,113.315,21.91,113.815]}

def main():
 out=BASE/'data/raw/era5';out.mkdir(parents=True,exist_ok=True)
 target=out/'era5_2019210N16117_T0_supplement.nc';status=BASE/'results/cds_supplement_status.json'
 # Separate months avoid invalid 31 August/July combinations and unnecessary Cartesian dates.
 reqs=[dict(REQUEST,month=[month],day=[day]) for month,day in [('07','31'),('08','01')]]
 (out/'requests.json').write_text(json.dumps({'dataset':'reanalysis-era5-single-levels','requests':reqs,'purpose':'Complete (2019-07-31T18:54Z,2019-08-01T00:54Z]'},indent=2)+'\n')
 client=cdsapi.Client(quiet=True,debug=False,progress=False,timeout=30,retry_max=1,sleep_max=10,wait_until_complete=False)
 reports=[]
 for req in reqs:
  dest=out/f"era5_2019210N16117_T0_{req['month'][0]}{req['day'][0]}.nc"
  if dest.exists():reports.append({'status':'DOWNLOADED','file':str(dest.relative_to(BASE)),'sha256':hashlib.sha256(dest.read_bytes()).hexdigest()});continue
  try:
   remote=client.retrieve('reanalysis-era5-single-levels',req);start=time.monotonic()
   info={'request_id':remote.request_id,'status':remote.status,'month':req['month'],'day':req['day']}
   print(json.dumps(info),flush=True)
   while not remote.results_ready:
    info['status']=remote.status;status.write_text(json.dumps({'requests':reports+[info]},indent=2)+'\n')
    if time.monotonic()-start>600:raise TimeoutError('CDS request still pending after 600s; request ID preserved')
    time.sleep(10);remote.update()
   remote.download(str(dest))
   info.update(status='DOWNLOADED',file=str(dest.relative_to(BASE)),sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
  except Exception as e:
   key=str(client.key);message=str(e).replace(key,'[REDACTED]')
   info=locals().get('info',{});info.update(status='FAILED_OR_PENDING',error=type(e).__name__+': '+message[:250])
  reports.append(info);status.write_text(json.dumps({'requests':reports,'updated_at_utc':datetime.now(timezone.utc).isoformat()},indent=2)+'\n')
  print(json.dumps({'status':info['status'],'file':info.get('file'),'error':info.get('error')}),flush=True)

if __name__=='__main__':main()
