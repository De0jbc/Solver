"""Streaming integrity checks for the illustrative 1,000-SKU FMCG CSV fixture."""
from pathlib import Path
import csv,json

DATA=Path(__file__).resolve().parent.parent/'data'/'enterprise_fmcg_1000'

def records(name):
    with (DATA/name).open(newline='',encoding='utf-8') as stream:
        yield from csv.DictReader(stream)

def test_fmcg_dimensions_and_foreign_keys():
    m=json.loads((DATA/'manifest.json').read_text())
    assert m['skus']==1000 and m['periods']==13 and m['markets']==40
    assert m['plants']==60 and m['distribution_centers']==70
    plants={x['plant_id'] for x in records('plants.csv')}
    dcs={x['dc_id'] for x in records('distribution_centers.csv')}
    skus={x['sku_id'] for x in records('skus.csv')}
    markets={x['market_id'] for x in records('markets.csv')}
    components={x['component_id'] for x in records('components.csv')}
    segments={x['segment_id'] for x in records('customer_segments.csv')}
    assert (len(plants),len(dcs),len(skus),len(markets),len(components))==(60,70,1000,40,24)
    assert all(x['sku_id'] in skus and x['component_id'] in components for x in records('bom.csv'))
    assert all(x['plant_id'] in plants and x['sku_id'] in skus for x in records('plant_sku_capability.csv'))
    assert all(x['plant_id'] in plants and x['component_id'] in components for x in records('component_supply.csv'))
    assert all(x['dc_id'] in dcs and x['sku_id'] in skus for x in records('opening_inventory.csv'))
    assert all(x['plant_id'] in plants and x['dc_id'] in dcs for x in records('inbound_lanes.csv'))
    assert all(x['dc_id'] in dcs and x['market_id'] in markets for x in records('outbound_lanes.csv'))
    rows=0;counts={}
    for x in records('weekly_demand.csv'):
        rows+=1
        assert x['market_id'] in markets and x['sku_id'] in skus and x['segment_id'] in segments
        assert 1<=int(x['week'])<=13 and int(x['forecast_cases'])>=0
        counts[x['week']]=counts.get(x['week'],0)+1
    assert rows==1_040_000
    assert len(counts)==13 and set(counts.values())=={80_000}

if __name__=='__main__':
    test_fmcg_dimensions_and_foreign_keys()
    print('FMCG 1000-SKU dataset integrity: PASS')
