"""Lossless derived event slices. Preserve original point responses separately."""
from pathlib import Path
import argparse
from grid_cds import CELLS,verify,OUT,nw
def build(folder,create=False):
    import numpy as np,netCDF4 as nc
    summary=verify(folder)
    variables=('u10','v10')
    fields={}
    for k,lat,lon in CELLS:
        with nc.Dataset(folder/(k+'.nc')) as source:
            clock=source['valid_time']
            axis=nc.num2date(clock[:],clock.units,only_use_cftime_datetimes=False)
            stamps=[t.strftime('%Y-%m-%dT%H:%MZ') for t in axis]
            if not fields:times=stamps;epoch=clock[:];units=clock.units
            assert stamps==times
            fields[k]={u:np.asarray(source[u][:]).reshape(-1) for u in variables}
    for event in summary['events']:
        first=times.index(event['start']);sel=slice(first,first+48)
        assert times[first+47]==event['end']
        filename='derived_'+event['sid']+'.nc'
        p=folder/filename
        shape=('valid_time','latitude','longitude')
        values={v:np.column_stack([fields[k][v][sel] for k,_,_ in CELLS]).reshape(48,2,2) for v in variables}
        if create and not p.exists():
            with nc.Dataset(p,'w',format='NETCDF3_64BIT_OFFSET') as ds:
                ds.title='Derived 2 x 2 event subset of CDS ERA5 point time series'
                ds.source='Copernicus Climate Change Service ERA5, DOI 10.24381/1cf1ad76'
                ds.storm_id=event['sid']
                ds.history='Assembled from era5.nc, ne.nc, sw.nc, se.nc without interpolation. See grid.json.'
                for key,unit,x in zip(shape,(units,'degrees_north','degrees_east'),(epoch[sel],[22.25,22.0],[113.5,113.75])):
                    ds.createDimension(key,len(x))
                    var=ds.createVariable(key,'f8',(key,));var.units=unit;var[:]=x
                for key in variables:
                    var=ds.createVariable(key,'f8',shape);var.units='m s**-1';var[:]=values[key]
        with nc.Dataset(p) as ds:
            assert ds.storm_id==event['sid'] and list(ds['longitude'][:])==[113.5,113.75] and list(ds['latitude'][:])==[22.25,22.]
            assert np.array_equal(ds['valid_time'][:],epoch[sel]) and ds['valid_time'].units==units
            for key in variables:assert np.array_equal(ds[key][:],values[key])
        event.update(derived=filename,sha256=nw.sha(p))
    return summary
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=OUT)
    folder=parser.parse_args().out
    nw.save(folder/'grid.json',build(folder,True))
