"""Generate reproducible, non-PepsiCo synthetic European FMCG CSV test inputs.

Scale test fixture, not the compact JSON scenario consumed by solver.py.
"""
import argparse
import csv
import json
import math
import random
from collections import Counter
from datetime import date,timedelta
from pathlib import Path

from generate_data import EU27,OTHER

SEED=20261130
COUNTRIES=EU27+OTHER
PLANT_COUNTRIES=['Spain','France','Germany','Poland','Italy','United Kingdom','Netherlands','Belgium','Sweden','Türkiye','Romania','Portugal','Czechia','Ireland','Greece','Hungary','Switzerland','Norway','Finland','Denmark','Austria','Croatia','Serbia','Ukraine','Bulgaria','Slovakia','Lithuania','Latvia','Estonia','Slovenia']
CATEGORIES=[('Beverages','SODA'),('Snacks','CHIPS'),('Juices','JUICE'),('Water','WATER'),('Energy','ENERGY')]
COMPONENTS=['WATER','SWEETENER','FLAVOR','CAN','PET','CARTON','POTATO','OIL','SEASONING','FILM','LABEL','PALLET']
FMCG_CATEGORIES=[('Personal Care','SHAMPOO'),('Personal Care','SOAP'),('Personal Care','DEODORANT'),
 ('Home Care','DETERGENT'),('Home Care','CLEANER'),('Home Care','DISHWASH'),
 ('Foods','SAUCE'),('Foods','SOUP'),('Foods','DRESSING'),('Ice Cream','ICECREAM'),
 ('Nutrition','NUTRITION'),('Beauty','SKINCARE'),('Beauty','HAIRCARE'),('Tea','TEA')]
FMCG_COMPONENTS=['WATER','SURFACTANT','FRAGRANCE','ACTIVE_AGENT','OIL','EMULSIFIER','PRESERVATIVE','BOTTLE','PUMP',
 'TUBE','CARTON','FILM','LABEL','PALLET','SUGAR','MILK_POWDER','COCOA','TEA_LEAF','VEGETABLE','SALT','SPICE','JAR','CAP','WRAPPER']
FMCG_BOMS={
 'Personal Care':{'WATER':.6,'SURFACTANT':.25,'FRAGRANCE':.02,'BOTTLE':1,'LABEL':1},
 'Home Care':{'WATER':.7,'SURFACTANT':.3,'FRAGRANCE':.02,'BOTTLE':1,'CAP':1},
 'Foods':{'VEGETABLE':.4,'SALT':.02,'SPICE':.03,'JAR':1,'LABEL':1},
 'Ice Cream':{'MILK_POWDER':.2,'SUGAR':.15,'COCOA':.08,'WRAPPER':1,'CARTON':.1},
 'Nutrition':{'MILK_POWDER':.4,'SUGAR':.1,'CARTON':1,'LABEL':1},
 'Beauty':{'WATER':.5,'EMULSIFIER':.12,'ACTIVE_AGENT':.03,'TUBE':1,'LABEL':1},
 'Tea':{'TEA_LEAF':.12,'CARTON':1,'FILM':1,'LABEL':1}}

def write(folder,name,headers,rows):
    target=folder/name
    with target.open('w',newline='',encoding='utf-8') as file:
        writer=csv.writer(file);writer.writerow(headers);writer.writerows(rows)
    return target

def build(folder:Path,seed=SEED,periods=52,sku_count=80,plant_count=30,dc_count=45,portfolio='beverages'):
    rng=random.Random(seed);folder.mkdir(parents=True,exist_ok=True)
    if portfolio not in ('beverages','diversified'):raise ValueError('Unknown portfolio')
    if min(periods,sku_count,plant_count,dc_count)<1:raise ValueError('All dataset dimensions must be positive')
    if periods>52:raise ValueError('Maximum 52 weeks')
    categories=FMCG_CATEGORIES if portfolio=='diversified' else CATEGORIES
    components=FMCG_COMPONENTS if portfolio=='diversified' else COMPONENTS
    country_ids={name:f'MKT{i+1:02d}' for i,name in enumerate(COUNTRIES)}
    plants=[f'PLT{i+1:03d}' for i in range(plant_count)]
    plant_countries=[PLANT_COUNTRIES[i%len(PLANT_COUNTRIES)] for i in range(plant_count)]
    dc_countries=[(COUNTRIES+['Spain','France','Germany','Poland','United Kingdom'])[i%45] for i in range(dc_count)]
    dcs=[f'DC{i+1:03d}' for i in range(len(dc_countries))]
    skus=[f'SKU{i+1:04d}' for i in range(sku_count)]
    horizon=[(date(2027,1,4)+timedelta(weeks=i)).isoformat() for i in range(periods)]

    write(folder,'markets.csv',['market_id','country','region','currency','priority_tier'],[
        (country_ids[c],c,'EU27' if c in EU27 else ('EFTA' if c in ['Norway','Switzerland','Iceland','Liechtenstein'] else 'Other Europe'),
         'EUR' if c in EU27 and c not in ['Czechia','Denmark','Hungary','Poland','Romania','Sweden','Bulgaria'] else 'LOCAL',
         'TIER_1' if c in ['Spain','France','Germany','United Kingdom','Italy','Poland'] else 'TIER_2') for c in COUNTRIES])
    write(folder,'plants.csv',['plant_id','country','weekly_nominal_capacity_units','cost_eur_per_unit'],[
        (p,c,95000+rng.randrange(0,35000),round(rng.uniform(.8,1.8),3)) for p,c in zip(plants,plant_countries)])
    write(folder,'distribution_centers.csv',['dc_id','country','storage_capacity_units','weekly_handling_capacity_units'],[
        (dc,c,rng.randrange(100000,300000),rng.randrange(30000,90000)) for dc,c in zip(dcs,dc_countries)])
    sku_rows=[];bom_rows=[]
    for i,sku in enumerate(skus):
        cat,sub=categories[i%len(categories)]
        shelf=(8 if cat=='Ice Cream' else 26 if cat in ('Snacks','Foods') else 40 if cat in ('Juices','Nutrition') else 52)
        sku_rows.append((sku,cat,f'{sub}_{i+1:03d}',shelf,'case',rng.choice([6,12,18,24]),round(rng.uniform(.06,.35),3)))
        comps=FMCG_BOMS[cat] if portfolio=='diversified' else {'Beverages':{'WATER':1.0,'SWEETENER':.08,'FLAVOR':.02,'CAN':1,'LABEL':1},
               'Snacks':{'POTATO':.3,'OIL':.09,'SEASONING':.04,'FILM':1},
               'Juices':{'WATER':.7,'FLAVOR':.3,'CARTON':1},
               'Water':{'WATER':1,'PET':1,'LABEL':1},
               'Energy':{'WATER':.9,'FLAVOR':.1,'CAN':1,'LABEL':1}}[cat]
        bom_rows.extend((sku,c,qty,'per_case') for c,qty in comps.items())
    write(folder,'skus.csv',['sku_id','category','product_family','shelf_life_weeks','unit','units_per_case','production_labor_hours_per_case'],sku_rows)
    write(folder,'bom.csv',['sku_id','component_id','quantity_per_case','uom'],bom_rows)
    write(folder,'components.csv',['component_id','unit_cost_eur','uom'],[(x,round(rng.uniform(.01,.6),3),'component_units') for x in components])
    write(folder,'calendar.csv',['week','start_date','season_factor','season_name'],[
        (i+1,d,round(1+.15*math.sin(2*math.pi*i/52)+(.23 if i>=47 else 0),3),'HOLIDAY_PEAK' if i>=47 else 'REGULAR') for i,d in enumerate(horizon)])
    write(folder,'customer_segments.csv',['segment_id','priority_weight','target_fill_rate'],[
        ('KEY_ACCOUNT',4,0.98),('GENERAL_TRADE',1,0.93)])
    write(folder,'plant_calendar.csv',['plant_id','week','available_labor_hours','capacity_multiplier'],(
        (p,i+1,round(rng.uniform(4300,6200),1),round(rng.uniform(.82,1),3)) for p in plants for i in range(periods)))
    write(folder,'plant_sku_capability.csv',['plant_id','sku_id','max_units_per_week','min_batch_units'],(
        (p,sku,round(rng.uniform(1100,3300)),rng.choice([0,100,250,500])) for j,p in enumerate(plants)
        for k,sku in enumerate(skus) if (k+j)%4!=0))
    write(folder,'component_supply.csv',['plant_id','component_id','week','available_quantity'],(
        (p,c,w+1,rng.randrange(12000,32000)) for p in plants for c in components for w in range(periods)))
    write(folder,'opening_inventory.csv',['dc_id','sku_id','age_weeks','quantity_units','reserved_units','safety_stock_units'],(
        (dc,sku,rng.randint(0,8),quantity:=rng.randrange(250,1500),round(quantity*rng.uniform(.02,.12)),rng.randrange(50,180))
        for dc in dcs for sku in skus))
    # Lanes connect every plant to its home-country DC plus a compact set of cross-border DCs.
    inbound=[]
    for j,p in enumerate(plants):
        indices=sorted({j%len(dcs),(j+5)%len(dcs),(j+12)%len(dcs),(j+23)%len(dcs)})
        for idx in indices:
            inbound.append((f'IN_{len(inbound)+1:05d}',p,dcs[idx],rng.randint(1,3),rng.randrange(3000,14000),
              round(rng.uniform(.15,1.6),3),rng.choice([18,20,24])))
    write(folder,'inbound_lanes.csv',['lane_id','plant_id','dc_id','lead_time_weeks','weekly_capacity_units','variable_cost_eur_per_unit','truck_capacity_units'],inbound)
    outbound=[]
    for j,dc in enumerate(dcs):
        for idx in sorted({j%len(COUNTRIES),(j+7)%len(COUNTRIES),(j+19)%len(COUNTRIES),(j+31)%len(COUNTRIES)}):
            outbound.append((f'OUT_{len(outbound)+1:05d}',dc,country_ids[COUNTRIES[idx]],rng.choice([0,1,2]),
              rng.randrange(2500,10000),round(rng.uniform(.2,2.4),3),rng.choice([18,20,24]),round(rng.uniform(75,300),2)))
    write(folder,'outbound_lanes.csv',['lane_id','dc_id','market_id','lead_time_weeks','weekly_capacity_units','variable_cost_eur_per_unit','truck_capacity_units','fixed_dispatch_cost_eur'],outbound)
    # ~333k rows at 80 SKU x 40 markets x 52 weeks x two customer segments.
    segments=['KEY_ACCOUNT','GENERAL_TRADE']
    def orders():
        for m,mid in country_ids.items():
            scale=2.3 if m in ['Germany','France','United Kingdom','Spain','Italy'] else (1.45 if m in ['Poland','Netherlands','Türkiye'] else .65)
            for sku in skus:
                baseline=rng.randint(40,180)*scale
                for w in range(periods):
                    season=1+.17*math.sin(2*math.pi*w/52)+(.23 if w>=47 else 0)
                    for seg in segments:
                        share=.55 if seg=='KEY_ACCOUNT' else .45
                        promo=int(rng.random()<.08)
                        demand=max(0,round(baseline*share*season*(1.35 if promo else 1)*rng.uniform(.88,1.12)))
                        yield(f'{mid}_{sku}_{w+1:02d}_{seg}',mid,sku,w+1,seg,demand,promo,round(rng.uniform(3,7.5),2))
    write(folder,'weekly_demand.csv',['demand_id','market_id','sku_id','week','segment_id','forecast_cases','promotion_flag','selling_price_eur_per_case'],orders())
    write(folder,'disruptions.csv',['scenario_id','event_type','target_id','start_week','end_week','value','description'],[
        ('PLANT_ES_OUTAGE','plant_capacity_multiplier',plants[0],12,14,0,'Spanish factory outage three weeks'),
        ('SUMMER_DEMAND_SPIKE','market_demand_multiplier',country_ids['Spain'],27,31,1.40,'Summer demand +40 percent'),
        ('PORT_DISRUPTION','lane_capacity_multiplier',inbound[4][0],19,21,.15,'Inbound lane reduction'),
        ('HOLIDAY_TRANSPORT','lane_cost_multiplier',outbound[8][0],48,52,1.80,'Holiday freight cost shock')])
    manifest={'seed':seed,'periods':periods,'markets':len(COUNTRIES),'plants':len(plants),'distribution_centers':len(dcs),
      'skus':len(skus),'segments':2,'weekly_demand_rows':len(COUNTRIES)*len(skus)*periods*2,
      'portfolio':portfolio,'categories':len(set(cat for cat,_ in categories)),'components':len(components),
      'source':'fully synthetic assumptions; no real company data','currency':'EUR synthetic normalized modeling currency',
      'dataset_type':'enterprise stress-test fixture; not directly ingestible by compact demo solver'}
    (folder/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return manifest

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,default=Path(__file__).resolve().parent.parent/'data'/'enterprise_europe')
    parser.add_argument('--seed',type=int,default=SEED)
    parser.add_argument('--weeks',type=int,default=52)
    parser.add_argument('--skus',type=int,default=80)
    parser.add_argument('--plants',type=int,default=30)
    parser.add_argument('--dcs',type=int,default=45)
    parser.add_argument('--portfolio',choices=['beverages','diversified'],default='beverages')
    args=parser.parse_args()
    print(json.dumps(build(args.out,args.seed,args.weeks,args.skus,args.plants,args.dcs,args.portfolio),indent=2))
