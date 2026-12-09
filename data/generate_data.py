"""Reproducible synthetic McDonald's-style network data for MGMT 6460.

Run: python generate_data.py
Produces factories.csv, distribution_centers.csv, cities.csv,
factory_to_dc.csv, dc_to_city.csv, baseline_assignments.csv,
and summary.json.

Important: this is a teaching prototype, not McDonald's actual data.
City-center coordinates are approximate manual reference points; restaurant demand,
facility capacity, and financial values are entirely synthetic. No Census
population values are included in this build.
"""
from __future__ import annotations
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 42
RNG = np.random.default_rng(SEED)
OUT = Path(__file__).resolve().parent
CASES_PER_RESTAURANT_PER_YEAR = 18_000  # illustrative, NOT actual McDonald's volume
ROAD_DISTANCE_MULTIPLIER = 1.18         # illustrative straight-line-to-road factor

# city | state | approximate latitude | approximate longitude | synthetic demand tier (1-10)
CITY_DATA = """
New York|NY|40.713|-74.006|10
Newark|NJ|40.736|-74.173|6
Philadelphia|PA|39.953|-75.164|9
Boston|MA|42.360|-71.059|8
Washington|DC|38.907|-77.037|8
Baltimore|MD|39.290|-76.612|7
Pittsburgh|PA|40.441|-79.996|6
Buffalo|NY|42.886|-78.878|5
Rochester|NY|43.157|-77.609|4
Hartford|CT|41.764|-72.685|4
Providence|RI|41.824|-71.412|4
Albany|NY|42.653|-73.756|3
Richmond|VA|37.541|-77.436|5
Raleigh|NC|35.780|-78.638|6
Charlotte|NC|35.227|-80.843|8
Charleston|SC|32.777|-79.931|5
Columbia|SC|34.000|-81.035|4
Savannah|GA|32.080|-81.091|3
Atlanta|GA|33.749|-84.388|9
Jacksonville|FL|30.332|-81.655|7
Orlando|FL|28.538|-81.379|8
Tampa|FL|27.951|-82.458|8
Miami|FL|25.762|-80.192|9
Tallahassee|FL|30.438|-84.281|3
Birmingham|AL|33.518|-86.810|5
Nashville|TN|36.163|-86.782|7
Memphis|TN|35.150|-90.049|6
Knoxville|TN|35.961|-83.920|4
Louisville|KY|38.252|-85.759|5
New Orleans|LA|29.951|-90.072|6
Baton Rouge|LA|30.451|-91.187|4
Little Rock|AR|34.746|-92.290|3
Chicago|IL|41.878|-87.630|10
Detroit|MI|42.332|-83.046|8
Cleveland|OH|41.499|-81.694|6
Columbus|OH|39.962|-83.001|7
Cincinnati|OH|39.103|-84.512|6
Indianapolis|IN|39.768|-86.158|7
Milwaukee|WI|43.039|-87.907|6
Madison|WI|43.073|-89.401|4
Minneapolis|MN|44.978|-93.265|8
Des Moines|IA|41.586|-93.625|4
Omaha|NE|41.257|-95.934|5
Kansas City|MO|39.100|-94.579|7
St. Louis|MO|38.627|-90.199|7
Wichita|KS|37.688|-97.330|4
Oklahoma City|OK|35.468|-97.516|6
Tulsa|OK|36.154|-95.993|5
Sioux Falls|SD|43.547|-96.731|3
Grand Rapids|MI|42.963|-85.669|4
Toledo|OH|41.654|-83.536|4
Springfield|MO|37.209|-93.292|3
Dallas|TX|32.777|-96.797|9
Fort Worth|TX|32.755|-97.331|7
Houston|TX|29.760|-95.370|10
Austin|TX|30.267|-97.743|8
San Antonio|TX|29.425|-98.494|8
El Paso|TX|31.761|-106.486|5
Lubbock|TX|33.577|-101.855|3
Denver|CO|39.739|-104.990|8
Colorado Springs|CO|38.834|-104.821|5
Salt Lake City|UT|40.761|-111.891|7
Boise|ID|43.615|-116.202|5
Phoenix|AZ|33.449|-112.074|9
Tucson|AZ|32.222|-110.975|5
Albuquerque|NM|35.085|-106.651|5
Las Vegas|NV|36.170|-115.140|8
Los Angeles|CA|34.053|-118.244|10
San Diego|CA|32.716|-117.161|8
Sacramento|CA|38.582|-121.494|6
San Francisco|CA|37.775|-122.419|8
San Jose|CA|37.338|-121.886|7
Fresno|CA|36.737|-119.787|5
Bakersfield|CA|35.373|-119.018|4
Portland|OR|45.515|-122.679|7
Seattle|WA|47.606|-122.332|9
Spokane|WA|47.658|-117.426|4
Reno|NV|39.530|-119.814|4
Eugene|OR|44.052|-123.087|3
Oakland|CA|37.805|-122.271|6
"""
FACTORY_NAMES = ["Los Angeles, CA", "Dallas, TX", "Chicago, IL", "Atlanta, GA", "Philadelphia, PA"]
DC_NAMES = ["Seattle, WA", "Portland, OR", "Sacramento, CA", "Los Angeles, CA", "Phoenix, AZ", "Las Vegas, NV", "Denver, CO", "Salt Lake City, UT", "Dallas, TX", "Houston, TX", "Kansas City, MO", "Minneapolis, MN", "Chicago, IL", "St. Louis, MO", "Nashville, TN", "Atlanta, GA", "Charlotte, NC", "Miami, FL", "Washington, DC", "New York, NY"]
# Legacy-style illustrative network, NOT the paper's actual McDonald's configuration
BASELINE_DC_NAMES = ["Seattle, WA", "Sacramento, CA", "Los Angeles, CA", "Phoenix, AZ", "Denver, CO", "Dallas, TX", "Houston, TX", "Kansas City, MO", "Chicago, IL", "Atlanta, GA", "Miami, FL", "Washington, DC", "New York, NY"]

def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2-p1
    dl = math.radians(lon2-lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2*r*math.asin(math.sqrt(a))

def generate():
    raw = []
    for line in CITY_DATA.strip().splitlines():
        city, state, lat, lon, tier = line.split('|')
        raw.append(dict(city=city, state=state, name=f"{city}, {state}", latitude=float(lat), longitude=float(lon), demand_tier=int(tier)))
    cities = pd.DataFrame(raw)
    assert len(cities) == 80 and cities.name.is_unique
    name_to = cities.set_index('name').to_dict('index')
    for names in (FACTORY_NAMES, DC_NAMES, BASELINE_DC_NAMES):
        assert all(name in name_to for name in names)

    # More populous *synthetic market tiers* => more synthetic restaurants. There
    # is NO claim these restaurant counts or population tiers come from Census.
    cities['city_id'] = [f'C{i+1:03d}' for i in range(len(cities))]
    cities['restaurant_count'] = np.maximum(5, np.rint(4 + 6.6*cities['demand_tier'].to_numpy() + RNG.normal(0, 4.0, len(cities))).astype(int))
    cities['cases_per_restaurant_year'] = CASES_PER_RESTAURANT_PER_YEAR
    cities['annual_demand_cases'] = (cities['restaurant_count']*CASES_PER_RESTAURANT_PER_YEAR).astype(int)
    total = int(cities.annual_demand_cases.sum())

    fac_shares = [0.25,0.25,0.28,0.26,0.24]
    factories = []
    for i, name in enumerate(FACTORY_NAMES):
        c = name_to[name]
        factories.append(dict(factory_id=f'F{i+1:02d}', name=name, latitude=c['latitude'], longitude=c['longitude'], annual_capacity_cases=int(math.ceil(total*fac_shares[i]))))
    factories = pd.DataFrame(factories)

    # Calculate a feasible baseline before sizing DC capacities, and deliberately
    # keep baseline capacities relatively tight so decisions are nontrivial.
    baseline_closest = {}
    for city in cities.itertuples():
        closest = min(BASELINE_DC_NAMES, key=lambda n: haversine_km(city.latitude, city.longitude, name_to[n]['latitude'],name_to[n]['longitude']))
        baseline_closest[city.city_id] = closest
    baseline_loads = {n:0 for n in DC_NAMES}
    for city in cities.itertuples():
        baseline_loads[baseline_closest[city.city_id]] += city.annual_demand_cases

    dcs = []
    for i,name in enumerate(DC_NAMES):
        c = name_to[name]
        # Dynamic capacity around demand in each DC's illustrative baseline region;
        # alternate sites receive enough capacity to compete with established sites.
        cap = max(int(math.ceil(1.13*baseline_loads[name])), int(math.ceil(0.085*total)))
        # +/-6% capped adjustments, but baseline must remain feasible.
        cap = max(int(math.ceil(cap * float(RNG.uniform(0.96,1.06)))), int(math.ceil(1.03*baseline_loads[name])))
        fixed_cost = int(round(RNG.uniform(1_600_000,3_400_000)/1000)*1000)
        handling_cost = round(float(RNG.uniform(0.11,0.23)),4)
        dcs.append(dict(dc_id=f'DC{i+1:02d}',name=name,latitude=c['latitude'],longitude=c['longitude'],annual_capacity_cases=cap,fixed_operating_cost_usd=fixed_cost,handling_cost_usd_per_case=handling_cost,baseline_open=int(name in BASELINE_DC_NAMES)))
    dcs = pd.DataFrame(dcs)
    assert len(dcs)==20 and len(factories)==5
    dc_lookup = dcs.set_index('name').to_dict('index')

    inbound=[]
    for fac in factories.itertuples():
        for dc in dcs.itertuples():
            straight=haversine_km(fac.latitude,fac.longitude,dc.latitude,dc.longitude)
            road=straight*ROAD_DISTANCE_MULTIPLIER
            inbound.append(dict(factory_id=fac.factory_id,dc_id=dc.dc_id,distance_km=round(road,2),usd_per_case=round(0.04+0.00115*road,5)))
    inbound=pd.DataFrame(inbound)

    outbound=[]
    for dc in dcs.itertuples():
        for city in cities.itertuples():
            road=haversine_km(dc.latitude,dc.longitude,city.latitude,city.longitude)*ROAD_DISTANCE_MULTIPLIER
            outbound.append(dict(dc_id=dc.dc_id,city_id=city.city_id,distance_km=round(road,2),usd_per_case=round(0.08+0.00265*road,5),over_300_km=int(road>300)))
    outbound=pd.DataFrame(outbound)

    baseline=[]
    for city in cities.itertuples():
        dc=dc_lookup[baseline_closest[city.city_id]]
        arc = outbound[(outbound.dc_id==dc['dc_id'])&(outbound.city_id==city.city_id)].iloc[0]
        baseline.append(dict(city_id=city.city_id,dc_id=dc['dc_id'],demand_cases=city.annual_demand_cases,distance_km=arc.distance_km,over_300_km=int(arc.over_300_km)))
    baseline=pd.DataFrame(baseline)

    # Sanity checks: counts, arc completeness, baseline ability to serve demand,
    # and factory capacity; all assertions intentionally fail loudly if broken.
    assert len(inbound)==100 and len(outbound)==1600 and len(baseline)==80
    assert sum(factories.annual_capacity_cases)>total
    assert all(dcs.annual_capacity_cases>0)
    baseline_usage = baseline.groupby('dc_id',as_index=True).demand_cases.sum()
    assert all(baseline_usage.get(dc.dc_id,0)<=dc.annual_capacity_cases for dc in dcs.itertuples())
    assert baseline.demand_cases.sum()==total
    assert outbound.distance_km.ge(0).all() and inbound.distance_km.ge(0).all()
    assert all(int(n) for n in cities.annual_demand_cases)

    fields = [('factories',factories),('distribution_centers',dcs),('cities',cities),('factory_to_dc',inbound),('dc_to_city',outbound),('baseline_assignments',baseline)]
    for filename,df in fields:
        df.to_csv(OUT/f'{filename}.csv',index=False)
    summary = dict(random_seed=SEED, factories=len(factories), candidate_distribution_centers=len(dcs), baseline_open_distribution_centers=int(dcs.baseline_open.sum()), cities=len(cities), factory_to_dc_arcs=len(inbound), dc_to_city_arcs=len(outbound), synthetic_restaurants=int(cities.restaurant_count.sum()), annual_demand_cases=total, total_factory_capacity_cases=int(factories.annual_capacity_cases.sum()), total_candidate_dc_capacity_cases=int(dcs.annual_capacity_cases.sum()), baseline_over_300km_cities=int(baseline.over_300_km.sum()), baseline_over_300km_synthetic_restaurants=int(cities.loc[cities.city_id.isin(baseline.loc[baseline.over_300_km==1,'city_id']),'restaurant_count'].sum()), source_note='All costs, capacities, demand weights and restaurant counts are synthetic. Coordinates are approximate manually specified US city centers, not verified Census extracts. Distances are Haversine x1.18, not measured road routes.')
    (OUT/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    return summary

if __name__=='__main__':
    stats=generate()
    print(json.dumps(stats,indent=2))
