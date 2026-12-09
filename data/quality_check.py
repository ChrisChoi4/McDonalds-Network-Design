"""Perform independent data-only quality checks, no optimization solver required.

Run from anywhere: python quality_check.py
Raises if any checks fail; writes data_quality_report.json upon success.
"""
from __future__ import annotations
import hashlib, itertools, json, math
from pathlib import Path
import numpy as np
import pandas as pd

DIR = Path(__file__).resolve().parent
FILES = {
    'factories':'factories.csv',
    'dcs':'distribution_centers.csv',
    'cities':'cities.csv',
    'inbound':'factory_to_dc.csv',
    'outbound':'dc_to_city.csv',
    'baseline':'baseline_assignments.csv',
}

def haversine(lat1, lon1, lat2, lon2):
    R=6371.0088
    p1,p2=math.radians(lat1),math.radians(lat2)
    dp=math.radians(lat2-lat1);dl=math.radians(lon2-lon1)
    a=math.sin(dp/2)**2+math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*R*math.asin(math.sqrt(a))

def main():
    d={k:pd.read_csv(DIR/v) for k,v in FILES.items()}
    f,dc,c,inn,out,b=d.values()
    checks=[]
    def check(label,condition):
        checks.append({'check':label,'passed':bool(condition)})
        if not condition: raise AssertionError(label)
    check('Correct file row counts',tuple(map(len,(f,dc,c,inn,out,b)))==(5,20,80,100,1600,80))
    for tab,k in [(f,'factory_id'),(dc,'dc_id'),(c,'city_id')]:
        check(f'{k} unique and nonempty',tab[k].notna().all() and tab[k].is_unique)
    for tab,keys in [(inn,['factory_id','dc_id']),(out,['dc_id','city_id']),(b,['city_id'])]:
        check(f'{"-".join(keys)} unique and nonempty',tab[keys].notna().all().all() and not tab.duplicated(keys).any())
    check('Complete inbound arcs',set(map(tuple,inn[['factory_id','dc_id']].itertuples(index=False,name=None)))==set(itertools.product(f.factory_id,dc.dc_id)))
    check('Complete outbound arcs',set(map(tuple,out[['dc_id','city_id']].itertuples(index=False,name=None)))==set(itertools.product(dc.dc_id,c.city_id)))
    check('Every city has one baseline assignment',set(b.city_id)==set(c.city_id))
    check('All baseline DCs are candidate DCs',set(b.dc_id).issubset(set(dc.dc_id)))
    check('Baseline DCs open',set(b.dc_id).issubset(set(dc.loc[dc.baseline_open==1,'dc_id'])))
    check('Positive demands and case assumptions',(c.annual_demand_cases>0).all() and (c.cases_per_restaurant_year>0).all() and (c.restaurant_count>0).all())
    check('Demand arithmetic exact',(c.annual_demand_cases==c.restaurant_count*c.cases_per_restaurant_year).all())
    check('Positive factory and DC capacities',(f.annual_capacity_cases>0).all() and (dc.annual_capacity_cases>0).all())
    check('Positive costs and nonnegative distances',(inn.usd_per_case>0).all() and (out.usd_per_case>0).all() and (dc.fixed_operating_cost_usd>0).all() and (dc.handling_cost_usd_per_case>=0).all() and (inn.distance_km>=0).all() and (out.distance_km>=0).all())
    check('Correct 300-km flags',(out.over_300_km==(out.distance_km>300).astype(int)).all() and (b.over_300_km==(b.distance_km>300).astype(int)).all())
    check('Factory system capacity covers demand',int(f.annual_capacity_cases.sum())>=int(c.annual_demand_cases.sum()))
    check('All coordinates in approximate lower-48 range', all(tab.latitude.between(24,50).all() and tab.longitude.between(-125,-66).all() for tab in (f,dc,c)))
    check('Baseline demand values match cities',b.set_index('city_id').demand_cases.sort_index().equals(c.set_index('city_id').annual_demand_cases.sort_index()))
    loads=b.groupby('dc_id').demand_cases.sum().reindex(dc.dc_id,fill_value=0)
    caps=dc.set_index('dc_id').annual_capacity_cases.reindex(loads.index)
    check('Baseline DC capacity feasible',(loads<=caps).all())
    check('Baseline distance matches outbound arc',np.allclose(b.merge(out,on=['dc_id','city_id'],suffixes=('_base','_arc')).distance_km_base,b.merge(out,on=['dc_id','city_id'],suffixes=('_base','_arc')).distance_km_arc,atol=1e-9))
    # Verify that the baseline assignment is nearest among the declared 13 baseline-open DCs.
    open_arcs=out.loc[out.dc_id.isin(dc.loc[dc.baseline_open==1,'dc_id'])]
    closest=open_arcs.loc[open_arcs.groupby('city_id').distance_km.idxmin(),['city_id','dc_id']].set_index('city_id')
    check('Baseline cities assigned to nearest baseline-open center',closest.loc[b.city_id].dc_id.to_numpy().tolist()==b.dc_id.tolist())
    # Check spatial and rate formulas; distances are rounded to 2 decimal places, costs to 5.
    for table,origin,destination,origin_key,dest_key,formula in [
        (inn,f,dc,'factory_id','dc_id',lambda km:0.04+0.00115*km),
        (out,dc,c,'dc_id','city_id',lambda km:0.08+0.00265*km),
    ]:
        mo=origin.set_index(origin_key)
        md=destination.set_index(dest_key)
        errs=[];rateerrs=[]
        for r in table.itertuples(index=False):
            a=mo.loc[getattr(r,origin_key)]; z=md.loc[getattr(r,dest_key)]
            dist=haversine(a.latitude,a.longitude,z.latitude,z.longitude)*1.18
            errs.append(abs(r.distance_km-dist))
            rateerrs.append(abs(r.usd_per_case-formula(dist)))
        check(f'{origin_key} to {dest_key} route distances match formula',max(errs)<0.00501)
        check(f'{origin_key} to {dest_key} freight rates match formula',max(rateerrs)<0.00000501)
    all_arcs_near=out.loc[out.distance_km.between(280,320)]
    near_b=b.loc[b.distance_km.between(280,320)]
    sha={name:hashlib.sha256((DIR/fname).read_bytes()).hexdigest() for name,fname in FILES.items()}
    report={
      'status':'PASS','checks_passed':len(checks),'checks':checks,
      'dataset':{'factories':len(f),'candidate_dcs':len(dc),'cities':len(c),'inbound_arcs':len(inn),'outbound_arcs':len(out),'baseline_open_dcs':int(dc.baseline_open.sum()),'synthetic_restaurants':int(c.restaurant_count.sum()),'annual_demand_cases':int(c.annual_demand_cases.sum()),'factory_capacity_cases':int(f.annual_capacity_cases.sum()),'all_candidate_dc_capacity_cases':int(dc.annual_capacity_cases.sum()),'baseline_used_capacity_pct_peak':round(100*float((loads/caps).max()),2),'baseline_cities_over_300km':int(b.over_300_km.sum())},
      'cautions':{'synthetic_restaurants_and_demand':'Illustrative; NOT McDonalds actual volume or population data','coordinates':'Approximate manually entered city centers; not externally geocoded','transport_distance':'Haversine km times assumed 1.18, NOT road distances','300km_service_metric':'Approximates restaurant distances by city-center distance','near_300km_threshold':{'baseline_city_assignments_within_280_to_320km':len(near_b),'all_candidate_dc_city_routes_within_280_to_320km':len(all_arcs_near)}},
      'input_sha256':sha,
    }
    (DIR/'data_quality_report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(f'PASS: {len(checks)} checks; {len(f)} factories, {len(dc)} DCs, {len(c)} cities, {len(inn)+len(out)} shipping arcs')
    print(f'Demand {int(c.annual_demand_cases.sum()):,} synthetic cases/year; factory capacity {int(f.annual_capacity_cases.sum()):,} cases/year')
    print(f'Baseline peak DC utilization: {report["dataset"]["baseline_used_capacity_pct_peak"]:.2f}%')
    print(f'Baseline routes near 300 km (+/-20): {len(near_b)}')

if __name__=='__main__':main()
