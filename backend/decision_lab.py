"""Validated intermediate planning decisions and sequential what-if evaluation."""
from __future__ import annotations
from copy import deepcopy
from typing import Any
from solver import optimize

OPTIONS = {
 'plant_capacity':('plant','factor','start_week','end_week'),
 'plant_labor':('plant','delta_hours','start_week','end_week'),
 'component_supply':('plant','component','delta_quantity','start_week','end_week'),
 'lane_capacity':('lane_type','source','target','factor'),
 'lane_cost':('lane_type','source','target','factor'),
 'demand_change':('market','sku','factor','start_week','end_week'),
 'market_priority':('market','priority'),
 'safety_stock':('dc','sku','quantity'),
 'opening_inventory':('dc','sku','quantity'),
}


def modify(scenario:dict,decision:dict)->tuple[dict,str]:
    """Apply one restricted, type-checked edit. Quantities never go negative."""
    kind=decision.get('type')
    if kind not in OPTIONS:raise ValueError('Unsupported decision type')
    for key in OPTIONS[kind]:
        if key not in decision:raise ValueError(f'Missing decision field: {key}')
    data=deepcopy(scenario)
    def existing(collection,key):
        if key not in collection:raise ValueError(f'Unknown identifier: {key}')
    def number(field,min_value=0,max_value=1e8):
        try:value=float(decision[field])
        except (TypeError,ValueError):raise ValueError(f'{field} must be numeric') from None
        if not min_value<=value<=max_value:raise ValueError(f'{field} outside valid range')
        return value
    def weeks():
        start=int(decision['start_week']);end=int(decision['end_week'])
        if not (1<=start<=end<=data['periods']):raise ValueError('Invalid week range')
        return range(start-1,end)
    if kind in ('plant_capacity','plant_labor','component_supply'):
        p=decision['plant'];existing(data['plants'],p)
        if kind=='plant_capacity':
            factor=number('factor',0,2)
            for t in weeks():data['plants'][p]['capacity'][t]*=factor
        if kind=='plant_labor':
            value=number('delta_hours',-1e5,1e5)
            for t in weeks():
                data['plants'][p]['labor_hours'][t]=max(0,data['plants'][p]['labor_hours'][t]+value)
        if kind=='component_supply':
            component=decision['component'];existing(data['plants'][p]['components'],component)
            value=number('delta_quantity',-1e7,1e7)
            for t in weeks():data['plants'][p]['components'][component][t]=max(0,data['plants'][p]['components'][component][t]+value)
    elif kind in ('lane_capacity','lane_cost'):
        lt=decision['lane_type']
        if lt not in ('inbound','outbound'):raise ValueError('Invalid lane type')
        collection=data['inbound_lanes' if lt=='inbound' else 'outbound_lanes']
        lanes=[lane for lane in collection if lane['from']==decision['source'] and lane['to']==decision['target']]
        if not lanes:raise ValueError('Unknown route')
        for lane in lanes:lane['capacity' if kind=='lane_capacity' else 'cost']*=number('factor',0,5)
    elif kind=='demand_change':
        m,s=decision['market'],decision['sku'];existing(data['markets'],m);existing(data['skus'],s)
        factor=number('factor',0,5)
        for t in weeks():data['demand'][m][s][t]=round(data['demand'][m][s][t]*factor,2)
    elif kind=='market_priority':
        m=decision['market'];existing(data['markets'],m)
        data['markets'][m]['priority']=number('priority',.1,20)
    elif kind in ('safety_stock','opening_inventory'):
        dc,s=decision['dc'],decision['sku'];existing(data['dcs'],dc);existing(data['skus'],s)
        data['dcs'][dc]['safety_stock' if kind=='safety_stock' else 'opening_inventory'][s]=number('quantity')
    return data,kind.replace('_',' ').title()


def evaluate(base:dict,decisions:list[dict],policy:str='balanced')->dict:
    if len(decisions)>8:raise ValueError('Maximum eight consecutive decisions per evaluation')
    current=deepcopy(base)
    baseline=optimize(current,policy)
    steps=[{'index':0,'label':'Baseline','decision':None,'result':baseline}]
    for i,decision in enumerate(decisions,1):
        current,label=modify(current,decision)
        result=optimize(current,policy)
        steps.append({'index':i,'label':label,'decision':decision,'result':result,
                      'delta_from_previous':{k:round(result[k]-steps[-1]['result'][k],2)
                                             for k in ('fill_rate','shortage','physical_cost_eur','freight_cost_eur')}})
    final=steps[-1]['result']
    return {'steps':steps,'scenario':current,
      'total_delta':{k:round(final[k]-baseline[k],2) for k in ('fill_rate','shortage','physical_cost_eur','freight_cost_eur')},
      'warning':'Intermediate decisions are hypothetical inputs, not executable ERP commands. Inventory increases exclude procurement cost.',
      'policy':policy}
