"""Deterministic synthetic FMCG network for European-market what-if planning."""
import json,random
from pathlib import Path

EU27=['Austria','Belgium','Bulgaria','Croatia','Cyprus','Czechia','Denmark','Estonia','Finland','France','Germany','Greece','Hungary','Ireland','Italy','Latvia','Lithuania','Luxembourg','Malta','Netherlands','Poland','Portugal','Romania','Slovakia','Slovenia','Spain','Sweden']
OTHER=['United Kingdom','Norway','Switzerland','Iceland','Liechtenstein','Albania','Bosnia and Herzegovina','Montenegro','North Macedonia','Serbia','Moldova','Ukraine','Türkiye']

def generate(seed=20261130,periods=4):
    rng=random.Random(seed)
    skus={'COLA_330':{'labor_hours':.08,'bom':{'WATER':1,'CAN':1}},'SNACK_45':{'labor_hours':.11,'bom':{'OIL':.2,'BAG':1}}}
    plant_names=['ES','FR','DE','PL','IT','UK']
    plants={}
    for code in plant_names:
        plants['PLANT_'+code]={'capacity':[1200]*periods,'labor_hours':[250]*periods,'unit_cost':2.5 if code in ['ES','PL'] else 3,
          'components':{c:[5000]*periods for c in ['WATER','CAN','OIL','BAG']}}
    dcs={'DC_'+c:{'opening_inventory':{'COLA_330':300,'SNACK_45':200},'safety_stock':{'COLA_330':20,'SNACK_45':20}} for c in ['ES','FR','DE','PL','IT','UK']}
    markets={m:{'priority':3 if m in ['Spain','France','Germany','United Kingdom'] else 1} for m in EU27+OTHER}
    demand={m:{s:[rng.randint(45,75) for _ in range(periods)] for s in skus} for m in markets}
    inbound=[{'from':'PLANT_'+c,'to':'DC_'+c,'capacity':1500,'cost':.4,'lead_periods':0} for c in plant_names]
    # Every market has at least two independent DC options.
    outbound=[]
    for i,m in enumerate(markets):
        for c in [plant_names[i%len(plant_names)],plant_names[(i+2)%len(plant_names)]]:
            outbound.append({'from':'DC_'+c,'to':m,'capacity':350,'cost':round(rng.uniform(.5,2.5),2)})
    return {'metadata':{'name':'Synthetic Europe FMCG','seed':seed,'coverage':EU27+OTHER,'currency':'EUR',
      'note':'Synthetic only, not operational or country-specific demand data'},'periods':periods,'skus':skus,
      'plants':plants,'dcs':dcs,'markets':markets,'demand':demand,'inbound_lanes':inbound,
      'outbound_lanes':outbound,'shortage_penalty':200}

if __name__=='__main__':
    out=Path(__file__).resolve().parent.parent/'data'/'europe_synthetic.json'
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(generate(),indent=2,ensure_ascii=False),encoding='utf-8')
    print(out)
