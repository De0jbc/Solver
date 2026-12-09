"""Multi-period, multi-SKU LP planning engine. Continuous approximation to MILP.

The v2.2 document's lot, age, vehicle, and changeover binaries are not included.
"""
from __future__ import annotations
from collections import defaultdict
from time import perf_counter
from scipy.optimize import linprog, OptimizeWarning
from threading import RLock
import warnings

# HiGHS owns a native worker pool. Serialize entry across ASGI worker threads
# and use one native thread for deterministic behavior on Windows and Render.
_SOLVER_LOCK=RLock()
from scipy.sparse import lil_matrix


class InfeasiblePlanError(RuntimeError):
    """The optimizer found no feasible plan; hard rows remain unchanged."""
    def __init__(self, message, status=2, diagnostics=None):
        super().__init__(message)
        self.status=status
        self.diagnostics=diagnostics or {}


def optimize(data: dict, policy: str = 'balanced') -> dict:
    started=perf_counter(); stages=[]
    def stage(name,detail):
        now=perf_counter()
        stages.append({'step':len(stages)+1,'name':name,'detail':detail,'elapsed_ms':round((now-started)*1000,2)})
    if policy not in {'balanced', 'service_first', 'cost_first'}:
        raise ValueError('Unknown policy')
    periods = list(range(int(data['periods'])))
    if not periods or len(periods) > 52:
        raise ValueError('periods must be between 1 and 52')
    skus = data['skus']; plants = data['plants']; dcs = data['dcs']; markets = data['markets']
    demand = data['demand']; inbound = data['inbound_lanes']; outbound = data['outbound_lanes']
    for section in (skus, plants, dcs, markets):
        if not section: raise ValueError('Network entities must not be empty')
    stage('Validate inputs',f'{len(periods)} weeks, {len(skus)} SKUs, {len(plants)} plants, {len(dcs)} DCs, {len(markets)} markets')
    cost_mult, shortage_mult = {'balanced':(1,1),'service_first':(1,10),'cost_first':(1,0.25)}[policy]
    variables=[]; costs=[]; upper=[]; lookup={}
    def add(kind, key, cost, ub=None):
        index=len(variables); variables.append((kind,key));lookup[(kind,*key)]=index
        costs.append(float(cost));upper.append((0, None if ub is None else float(ub)))
        return index

    for p, pd in plants.items():
        for s, sd in skus.items():
            for t in periods:
                add('prod',(p,s,t),cost_mult*float(pd['unit_cost']),pd['capacity'][t])
    for lane in inbound:
        if lane['from'] not in plants or lane['to'] not in dcs:raise ValueError('Invalid inbound lane')
        for s in skus:
            for t in periods:
                add('in',(lane['from'],lane['to'],s,t),cost_mult*lane['cost'],lane['capacity'])
    for lane in outbound:
        if lane['from'] not in dcs or lane['to'] not in markets:raise ValueError('Invalid outbound lane')
        for s in skus:
            for t in periods:
                add('out',(lane['from'],lane['to'],s,t),cost_mult*lane['cost'],lane['capacity'])
    for dc in dcs:
        for s in skus:
            for t in periods:
                add('stock',(dc,s,t),cost_mult*0.05)
    for m in markets:
        for s in skus:
            for t in periods:
                priority=float(markets[m]['priority'])
                add('short',(m,s,t),shortage_mult*priority*float(data.get('shortage_penalty',500)))
    stage('Create decision variables',f'{len(variables):,} variables: production, shipments, inventory and shortage')

    eq=[]; beq=[]; ubrows=[]; bub=[]
    def row():return defaultdict(float)
    # Material production flow is consumed on plant-to-DC arcs in the departure period.
    for p in plants:
        for s in skus:
            for t in periods:
                r=row();r[lookup['prod',p,s,t]]=-1
                for l in inbound:
                    if l['from']==p:r[lookup['in',p,l['to'],s,t]]+=1
                ubrows.append(r);bub.append(0)
    # Production shared labor and components per week.
    for p,pd in plants.items():
        for t in periods:
            r=row()
            for s,sd in skus.items():r[lookup['prod',p,s,t]]+=float(sd['labor_hours'])
            ubrows.append(r);bub.append(float(pd['labor_hours'][t]))
            for component, available in pd['components'].items():
                r=row()
                for s,sd in skus.items():r[lookup['prod',p,s,t]]+=float(sd['bom'].get(component,0))
                ubrows.append(r);bub.append(float(available[t]))
    # DC inventory balance with transport lead time.
    for dc,dd in dcs.items():
        for s in skus:
            for t in periods:
                r=row();r[lookup['stock',dc,s,t]]+=1
                if t>0:r[lookup['stock',dc,s,t-1]]-=1
                for l in inbound:
                    if l['to']!=dc:continue
                    departures=l.get('lead_periods_by_week')
                    if departures is None:
                        source_t=t-int(l['lead_periods'])
                        if source_t>=0:r[lookup['in',l['from'],dc,s,source_t]]-=1
                    else:
                        for source_t in periods:
                            if source_t+int(departures[source_t])==t:
                                r[lookup['in',l['from'],dc,s,source_t]]-=1
                for l in outbound:
                    if l['from']==dc:r[lookup['out',dc,l['to'],s,t]]+=1
                eq.append(r);beq.append(float(dd['opening_inventory'].get(s,0)) if t==0 else 0)
                if t==len(periods)-1 and dd.get('safety_stock'):
                    r=row();r[lookup['stock',dc,s,t]]=-1
                    ubrows.append(r);bub.append(-float(dd['safety_stock'].get(s,0)))
    # Customer demand must be supplied or recorded as shortage.
    for m in markets:
        for s in skus:
            for t in periods:
                r=row();r[lookup['short',m,s,t]]=1
                for l in outbound:
                    if l['to']==m:r[lookup['out',l['from'],m,s,t]]+=1
                eq.append(r);beq.append(float(demand[m][s][t]))
    business_diagnostics=[]
    if data.get('workspace_constraints'):
        from constraint_workbench import append_solver_constraints
        business_diagnostics=append_solver_constraints(data,lookup,add,ubrows,bub)
    stage('Build business constraints',f'{len(eq):,} equality and {len(ubrows):,} inequality rows')
    n=len(variables)
    def matrix(rows):
        mat=lil_matrix((len(rows),n))
        for i,r in enumerate(rows):
            for j,val in r.items():mat[i,j]=val
        return mat.tocsr()
    sparse_ub=matrix(ubrows);sparse_eq=matrix(eq)
    stage('Assemble sparse matrices',f'{sparse_eq.nnz+sparse_ub.nnz:,} nonzero coefficients')
    with _SOLVER_LOCK, warnings.catch_warnings():
        warnings.filterwarnings('ignore',message='Unrecognized options detected.*threads.*',category=OptimizeWarning)
        result=linprog(costs,A_ub=sparse_ub,b_ub=bub,A_eq=sparse_eq,b_eq=beq,bounds=upper,method='highs',options={'threads':1})
    stage('Run HiGHS optimizer',f'Status {result.status}: {result.message}')
    if not result.success:
        if result.status==2:
            raise InfeasiblePlanError(result.message,result.status,{'business_targets':len(business_diagnostics),
                'equalities':len(eq),'inequalities':len(ubrows),'mandatory_constraints_retained':True})
        raise RuntimeError(result.message)
    flows=[];by_market=defaultdict(lambda:{'demand':0,'shortage':0})
    for (kind,key),value in zip(variables,result.x):
        if value>1e-6 and kind in {'prod','in','out','short'}:
            flows.append({'kind':kind,'route':list(key),'quantity':round(float(value),2)})
    for m in markets:
        for s in skus:
            for t in periods:
                by_market[m]['demand']+=float(demand[m][s][t]);by_market[m]['shortage']+=float(result.x[lookup['short',m,s,t]])
    total=sum(v['demand'] for v in by_market.values());short=sum(v['shortage'] for v in by_market.values())
    physical=sum(float(x)*c for (kind,key),x,c in zip(variables,result.x,costs) if kind in {'prod','in','out','stock'})
    freight=sum(float(x)*c for (kind,key),x,c in zip(variables,result.x,costs) if kind in {'in','out'})
    production_utilization={}
    for p,pd in plants.items():
        used=sum(float(result.x[lookup['prod',p,s,t]]) for s in skus for t in periods)
        available=sum(float(v) for v in pd['capacity'])
        production_utilization[p]={'produced':round(used,2),'capacity':round(available,2),
            'utilization_percent':round(100*used/available,2) if available>0 else None}
    closing_inventory={dc:{s:round(float(result.x[lookup['stock',dc,s,periods[-1]]]),2)
                            for s in skus} for dc in dcs}
    # Additive dashboard evidence. Read the original solution vector rather than
    # the rounded flow records; no objective, bound or constraint is modified.
    production_cost=sum(float(x)*c for (kind,key),x,c in zip(variables,result.x,costs) if kind=='prod')
    holding_cost=sum(float(x)*c for (kind,key),x,c in zip(variables,result.x,costs) if kind=='stock')
    weekly_summary=[]
    for t in periods:
        weekly_demand=sum(float(demand[m][s][t]) for m in markets for s in skus)
        weekly_shortage=sum(float(result.x[lookup['short',m,s,t]]) for m in markets for s in skus)
        weekly_production=sum(float(result.x[lookup['prod',p,s,t]]) for p in plants for s in skus)
        weekly_summary.append({'week':t+1,'demand':round(weekly_demand,2),
            'fulfilled':round(weekly_demand-weekly_shortage,2),'shortage':round(weekly_shortage,2),
            'production':round(weekly_production,2)})
    labor_utilization={}
    for p,pd in plants.items():
        used_hours=sum(float(result.x[lookup['prod',p,s,t]])*float(skus[s]['labor_hours'])
                       for s in skus for t in periods)
        available_hours=sum(float(pd['labor_hours'][t]) for t in periods)
        labor_utilization[p]={'used_hours':round(used_hours,2),'available_hours':round(available_hours,2),
            'utilization_percent':round(100*used_hours/available_hours,2) if available_hours>0 else None}
    inventory_by_dc={}
    for dc,dd in dcs.items():
        opening=sum(float(dd['opening_inventory'].get(s,0)) for s in skus)
        shipped=sum(float(result.x[lookup['out',dc,lane['to'],s,t]])
                    for lane in outbound if lane['from']==dc for s in skus for t in periods)
        closing=sum(float(result.x[lookup['stock',dc,s,periods[-1]]]) for s in skus)
        safety=sum(float((dd.get('safety_stock') or {}).get(s,0)) for s in skus)
        inventory_by_dc[dc]={'opening':round(opening,2),'shipped':round(shipped,2),
            'closing':round(closing,2),'safety_target':round(safety,2),'buffer':round(closing-safety,2)}
    lane_utilization=[]
    for lane_kind,collection,variable_kind in [('inbound',inbound,'in'),('outbound',outbound,'out')]:
        for lane in collection:
            quantities=[(float(result.x[lookup[variable_kind,lane['from'],lane['to'],s,t]]),s,t)
                        for s in skus for t in periods]
            peak_quantity,peak_sku,peak_period=max(quantities,key=lambda item:item[0])
            capacity=float(lane['capacity'])
            lane_utilization.append({'kind':lane_kind,'source':lane['from'],'target':lane['to'],
                'peak_week':peak_period+1 if peak_quantity>0 else None,
                'peak_sku':peak_sku if peak_quantity>0 else None,'peak_quantity':round(peak_quantity,6),
                'total_quantity':round(sum(quantity for quantity,_,_ in quantities),2),
                'capacity':capacity,'utilization_percent':round(100*peak_quantity/capacity,2) if capacity>0 else None,
                'capacity_basis':'per_sku_per_week','per_sku_capacity':True})
    constraint_evaluations=[]
    if business_diagnostics:
        from constraint_workbench import evaluate_solver_constraints
        constraint_evaluations=evaluate_solver_constraints(business_diagnostics,result.x)
    stage('Evaluate and publish results',f'{len(flows):,} active flow and shortage records')
    return {'status':'optimal','policy':policy,'constraint_evaluations':constraint_evaluations,
      'constraint_penalty_cost':round(sum(v['penalty_cost'] for v in constraint_evaluations),6),
      'demand':round(total,2),'fulfilled':round(total-short,2),
      'shortage':round(short,2),'fill_rate':round(100*(1-short/total),2) if total else 100,
      'physical_cost_eur':round(physical,2),'freight_cost_eur':round(freight,2),
      'production_cost_eur':round(production_cost,2),'inventory_holding_cost_eur':round(holding_cost,2),
      'weekly_summary':weekly_summary,'labor_utilization':labor_utilization,
      'inventory_by_dc':inventory_by_dc,'lane_utilization':lane_utilization,
      'production_utilization':production_utilization,'closing_inventory':closing_inventory,
      'objective_with_penalties':round(float(result.fun),2),
      'service_by_market':{m:{'fill_rate':round(100*(1-v['shortage']/v['demand']),2) if v['demand'] else 100,
       'shortage':round(v['shortage'],2)} for m,v in by_market.items()},'flows':flows,
      'execution_trace':stages,'runtime_ms':round((perf_counter()-started)*1000,2),
      'model_stats':{'variables':len(variables),'equalities':len(eq),'inequalities':len(ubrows),
                     'nonzero_coefficients':sparse_eq.nnz+sparse_ub.nnz}}
