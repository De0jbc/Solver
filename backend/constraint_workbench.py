"""Validated business constraints, isolated scenarios and immutable solver targets.

Original material balance, labor, component and lane bounds remain mandatory.
Business targets may tighten those limits or add penalized slack; changing a
target cannot manufacture capacity. Demand, opening stock and lead-time edits
are explicitly scenario input assumptions, never edits to the approved source.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Literal
import csv
import json
import math
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from auth import get_current_user

Category = Literal['production_capacity','material_availability','inventory','safety_stock',
    'transportation_capacity','transportation_lead_time','demand','sourcing','service_level','production_calendar']
Operation = Literal['increase_percent','reduce_percent','set_maximum','set_minimum','set_exact','close','restore_baseline']
Entity = Literal['plant','dc','market','inbound_lane','outbound_lane']
Classification = Literal['hard','soft','preference']
OPERATIONS = {
 'production_capacity':['increase_percent','reduce_percent','set_maximum','set_minimum','set_exact','close','restore_baseline'],
 'material_availability':['increase_percent','reduce_percent','set_maximum','set_exact','close','restore_baseline'],
 'inventory':['increase_percent','reduce_percent','set_exact','close','restore_baseline'],
 'safety_stock':['increase_percent','reduce_percent','set_minimum','set_maximum','set_exact','restore_baseline'],
 'transportation_capacity':['increase_percent','reduce_percent','set_maximum','set_minimum','set_exact','close','restore_baseline'],
 'transportation_lead_time':['set_exact','restore_baseline'],
 'demand':['increase_percent','reduce_percent','set_exact','close','restore_baseline'],
 'sourcing':['close','restore_baseline'],
 'service_level':['set_minimum','restore_baseline'],
 'production_calendar':['increase_percent','reduce_percent','set_maximum','set_exact','close','restore_baseline'],
}
ENTITIES = {'production_capacity':['plant'],'material_availability':['plant'],'inventory':['dc'],
 'safety_stock':['dc'],'transportation_capacity':['inbound_lane','outbound_lane'],
 'transportation_lead_time':['inbound_lane'],'demand':['market'],'sourcing':['inbound_lane','outbound_lane'],
 'service_level':['market'],'production_calendar':['plant']}
UNITS = {'production_capacity':'units','material_availability':'units','inventory':'units',
 'safety_stock':'units','transportation_capacity':'units','transportation_lead_time':'weeks',
 'demand':'units','sourcing':'units','service_level':'percent','production_calendar':'hours'}
UNSUPPORTED = {'warehouse_capacity':'The current LP has no aggregate warehouse capacity.',
 'production_lead_time':'Production time lags are not represented in this LP.',
 'frozen_horizon':'There is no approved time-phased production schedule to freeze.',
 'budget':'An explicit financial budget constraint is not implemented.',
 'sustainability':'Emissions coefficients and carbon constraints are unavailable.'}
INPUT_CATEGORIES = {'inventory','demand','transportation_lead_time'}


class Constraint(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    id: str | None = Field(default=None, max_length=100)
    name: str = Field(default='Business constraint', min_length=1, max_length=160)
    category: Category
    entity_type: Entity
    entity_ids: list[str] = Field(min_length=1, max_length=500)
    sku_ids: list[str] = Field(default_factory=lambda:['*'], min_length=1, max_length=1000)
    component_ids: list[str] = Field(default_factory=lambda:['*'], min_length=1, max_length=100)
    operation: Operation
    value: float | None = Field(default=None, ge=0, le=1e12)
    unit: Literal['units','hours','weeks','percent'] = 'units'
    weeks: list[int] = Field(min_length=1, max_length=52)
    classification: Classification = 'hard'
    penalty: float = Field(default=1000, gt=0, le=1e9)
    scope: Literal['scenario','global'] = 'scenario'
    origin: Literal['manual','ai'] = 'manual'
    active: bool = True
    description: str = Field(default='', max_length=2000)
    override_of: str | None = Field(default=None, max_length=100)

    @model_validator(mode='before')
    @classmethod
    def normalize(cls, raw):
        if not isinstance(raw,dict):return raw
        v=dict(raw)
        for key in ('value','penalty'):
            if key in v and v[key] is not None and (isinstance(v[key],bool) or not isinstance(v[key],(int,float))):
                raise ValueError(f'{key} must be a number')
        if 'weeks' in v and (not isinstance(v['weeks'],list) or any(isinstance(w,bool) or not isinstance(w,int) for w in v['weeks'])):
            raise ValueError('Weeks must be an integer list')
        if 'active' in v and not isinstance(v['active'],bool):raise ValueError('active must be boolean')
        for key in ('category','entity_type','operation','classification','scope','origin','unit'):
            if isinstance(v.get(key),str):v[key]=v[key].lower()
        if 'constraint_id' in v:v['id']=v.pop('constraint_id')
        if 'entity_id' in v:v['entity_ids']=[v.pop('entity_id')]
        if 'start_week' in v or 'end_week' in v:
            start=v.pop('start_week',1);end=v.pop('end_week',start)
            if isinstance(start,bool) or isinstance(end,bool) or not isinstance(start,int) or not isinstance(end,int) or not 1<=start<=end<=52:
                raise ValueError('Planning period must be an integer range within weeks 1–52')
            v['weeks']=list(range(start,end+1))
        v['entity_type']={'distribution_centre':'dc','distribution_center':'dc'}.get(v.get('entity_type'),v.get('entity_type'))
        v['operation']={'increase_by_percentage':'increase_percent','reduce_by_percentage':'reduce_percent',
            'restrict_sourcing':'close','set_max':'set_maximum','set_min':'set_minimum'}.get(v.get('operation'),v.get('operation'))
        if 'classification' in v:
            v['classification']={'mandatory':'hard','flexible':'soft','preferred':'preference'}.get(v['classification'],v['classification'])
        if v.get('unit')=='percent_of_baseline':
            # Percent-of-baseline is an absolute multiplier, not a percent delta.
            if v.get('operation') not in {'set_maximum','set_exact'}:raise ValueError('PERCENT_OF_BASELINE requires SET_MAXIMUM or SET_EXACT')
            value=v.get('value')
            if not isinstance(value,(int,float)) or isinstance(value,bool) or not 0<=value<=100:raise ValueError('Percent of baseline must be between 0 and 100')
            v.update(operation='reduce_percent',value=100-value,unit='percent')
        return v

    @model_validator(mode='after')
    def coherent(self):
        if self.entity_type not in ENTITIES[self.category]:raise ValueError('Entity type is not supported for this category')
        if self.operation not in OPERATIONS[self.category]:raise ValueError('Operation is not supported for this category')
        if any(isinstance(w,bool) or w<1 or w>52 for w in self.weeks):raise ValueError('Weeks must be between 1 and 52')
        self.weeks=sorted(set(self.weeks))
        for values in (self.entity_ids,self.sku_ids,self.component_ids):
            if '*' in values and len(values)!=1:raise ValueError('All cannot be combined with individual selections')
            if len(set(values))!=len(values):raise ValueError('Selections must be unique')
        expected='percent' if self.operation in {'increase_percent','reduce_percent'} else UNITS[self.category]
        if self.unit!=expected:raise ValueError(f'This operation requires {expected}')
        if self.operation not in {'close','restore_baseline'} and self.value is None:raise ValueError('A numeric value is required')
        if self.operation=='reduce_percent' and self.value>100:raise ValueError('Reduction cannot exceed 100%')
        if self.category=='service_level' and self.value is not None and self.value>100:raise ValueError('Fill rate cannot exceed 100%')
        if self.category=='transportation_lead_time' and self.value is not None and (self.value!=int(self.value) or self.value>52):
            raise ValueError('Lead time must be an integer from 0 to 52 weeks')
        if self.category in INPUT_CATEGORIES and self.classification!='hard':
            raise ValueError('Scenario input assumptions must be mandatory; a soft assumption has no mathematical meaning')
        if self.category=='inventory' and self.weeks!=[1]:raise ValueError('Opening inventory can only be changed at week 1')
        if self.category in {'material_availability','production_calendar'} and self.sku_ids!=['*']:
            raise ValueError('Shared material and labor apply to all SKUs')
        return self


def _json(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def _now():return datetime.now(timezone.utc).isoformat()
def _id(prefix):return prefix+'_'+uuid.uuid4().hex
def baseline_id(data):return sha256(_json(data).encode('utf-8')).hexdigest()[:20]
def lane_id(lane):return lane['from']+'::'+lane['to']
def _selected(values,known):
    if values==['*']:return list(known)
    missing=set(values)-set(known)
    if missing:raise ValueError('Unknown master data identifier: '+', '.join(sorted(missing)))
    return values


def master_data(base):
    entities={}
    for kind,key in [('plant','plants'),('dc','dcs'),('market','markets'),('sku','skus')]:
        entities[kind]=[{'id':k,'label':v.get('name',k)} for k,v in base[key].items()]
    for kind,key in [('inbound_lane','inbound_lanes'),('outbound_lane','outbound_lanes')]:
        entities[kind]=[{'id':lane_id(l),'label':l['from']+' → '+l['to']} for l in base[key]]
    components=sorted({c for p in base['plants'].values() for c in p['components']})
    entities['component']=[{'id':c,'label':c} for c in components]
    return entities


def csv_reference_master_data(entities):
    directory=Path(__file__).resolve().parent.parent/'data'/'enterprise_europe'
    references={}
    specs={'plant':('plants.csv','plant_id'),'dc':('distribution_centers.csv','dc_id'),
        'market':('markets.csv','market_id'),'sku':('skus.csv','sku_id'),'component':('components.csv','component_id'),
        'inbound_lane':('inbound_lanes.csv','lane_id'),'outbound_lane':('outbound_lanes.csv','lane_id')}
    for kind,(filename,column) in specs.items():
        path=directory/filename
        if not path.is_file():continue
        active={v['id'] for v in entities.get(kind,[])}
        with path.open(encoding='utf-8-sig',newline='') as stream:
            rows=list(csv.DictReader(stream))
        references[kind]={'source_file':filename,'count':len(rows),'items':[
            {'id':r[column],'label':r.get('name') or r.get('country') or r[column],
             'selectable':r[column] in active,'reason':'' if r[column] in active else 'Not loaded into the active mathematical scenario'}
            for r in rows]}
        exact={r[column]:r for r in rows}
        for item in entities.get(kind,[]):
            if item['id'] in exact:
                item['source_file']=filename
                item['label']=exact[item['id']].get('name') or exact[item['id']].get('country') or item['label']
    return references


def capabilities(base):
    labels={'inventory':'Opening Inventory','production_calendar':'Production Calendar'}
    categories=[{'id':c,'label':labels.get(c,c.replace('_',' ').title()),'supported':True,
        'entity_types':ENTITIES[c],'operations':ops,'units':['percent',UNITS[c]] if any('percent' in op for op in ops) else [UNITS[c]],
        'allow_soft':c not in INPUT_CATEGORIES,'reason':'Capacity targets retain the mandatory physical baseline limits.' if c in {'production_capacity','material_availability','transportation_capacity','production_calendar'} else ''}
        for c,ops in OPERATIONS.items()]
    categories.extend({'id':c,'label':c.replace('_',' ').title(),'supported':False,'reason':reason,
        'entity_types':[],'operations':[],'units':[]} for c,reason in UNSUPPORTED.items())
    entities=master_data(base);references=csv_reference_master_data(entities)
    return {'categories':categories,'entities':entities,'csv_reference_master_data':references,'periods':base['periods'],'baseline_id':baseline_id(base),
        'note':'Selectors use identifiers in the active solvable scenario. Enterprise CSV staging does not change this scenario. Production and lane capacities are per SKU per week; labor and materials are shared.'}


def preview_constraint(raw,base):
    c=raw if isinstance(raw,Constraint) else Constraint.model_validate(raw)
    if any(w>base['periods'] for w in c.weeks):raise ValueError('Selected week exceeds the active planning horizon')
    entities=master_data(base)
    selected=_selected(c.entity_ids,[r['id'] for r in entities[c.entity_type]])
    skus=_selected(c.sku_ids,base['skus'])
    components=_selected(c.component_ids,[r['id'] for r in entities['component']])
    output=[]
    for entity in selected:
        for week in c.weeks:
            t=week-1
            targets=components if c.category=='material_availability' else (['*'] if c.category=='production_calendar' else skus)
            for item in targets:
                category=c.category
                if category=='production_capacity':current=float(base['plants'][entity]['capacity'][t])
                elif category=='production_calendar':current=float(base['plants'][entity]['labor_hours'][t])
                elif category=='material_availability':
                    if item not in base['plants'][entity]['components']:raise ValueError('Component is unavailable at the selected plant')
                    current=float(base['plants'][entity]['components'][item][t])
                elif category=='inventory':current=float(base['dcs'][entity]['opening_inventory'].get(item,0))
                elif category=='safety_stock':current=float((base['dcs'][entity].get('safety_stock') or {}).get(item,0))
                elif category=='demand':current=float(base['demand'][entity][item][t])
                elif category=='service_level':current=0.0
                else:
                    lanes=base['inbound_lanes' if c.entity_type=='inbound_lane' else 'outbound_lanes']
                    lane=next(l for l in lanes if lane_id(l)==entity)
                    current=float(lane['lead_periods'] if category=='transportation_lead_time' else lane['capacity'])
                if c.operation=='increase_percent':proposed=current*(1+c.value/100)
                elif c.operation=='reduce_percent':proposed=current*(1-c.value/100)
                elif c.operation=='close':proposed=0.0
                elif c.operation=='restore_baseline':proposed=current
                else:proposed=c.value
                output.append({'entity_id':entity,'sku_id':item if category!='material_availability' else '*',
                    'component_id':item if category=='material_availability' else None,'week':week,
                    'baseline':current,'proposed':float(proposed),'unit':UNITS[category]})
    return output


def relation(c):
    if c['operation']=='set_minimum' or c['category'] in {'safety_stock','service_level'} and c['operation']!='set_maximum' and c['operation']!='set_exact':return 'minimum'
    if c['operation']=='set_exact':return 'exact'
    return 'maximum'


def conflicts(constraints):
    grouped={};issues=[]
    for record in constraints:
        c=record.get('constraint',record)
        if not c.get('active',True) or c.get('classification')!='hard' or c['operation']=='restore_baseline':continue
        for p in record.get('preview',[]):
            key=(c['category'],p['entity_id'],p.get('sku_id'),p.get('component_id'),p['week'])
            grouped.setdefault(key,[]).append((c,p))
    for key,items in grouped.items():
        minimum=-math.inf;maximum=math.inf;ids=[]
        is_input=key[0] in INPUT_CATEGORIES
        for c,p in items:
            ids.append(c.get('id'));rel=relation(c)
            if is_input:
                minimum=max(minimum,p['proposed']);maximum=min(maximum,p['proposed'])
            else:
                if rel in {'minimum','exact'}:minimum=max(minimum,p['proposed'])
                if rel in {'maximum','exact'}:maximum=min(maximum,p['proposed'])
        if minimum>maximum+1e-8:issues.append({'constraint_ids':ids,'target':list(key),'message':'Conflicting mandatory values or minimum exceeds maximum'})
    return issues


def validate_proposals(proposals,baseline,user=None):
    canonical=[];validation=[];records=[]
    for proposal in proposals:
        try:
            c=Constraint.model_validate(proposal)
            if c.scope=='global' and user is not None:
                from workspace_access import is_admin
                if not is_admin(user):raise ValueError('Only administrators can change global constraints')
            p=preview_constraint(c,baseline)
            canonical.append(c.model_dump());records.append({'constraint':c.model_dump(),'preview':p})
            validation.append({'valid':True,'errors':[],'preview':p,'conflicts':[]})
        except (ValueError,TypeError,KeyError) as exc:
            validation.append({'valid':False,'errors':[str(exc)],'preview':[],'conflicts':[]})
    issues=conflicts(records)
    return {'proposals':canonical,'validation':validation,'valid':all(v['valid'] for v in validation) and not issues,'conflicts':issues}
validated_proposals=validate_proposals


def compile_constraints(base,records):
    """Compile immutable baseline previews to scenario inputs and LP targets."""
    candidate=deepcopy(base);targets=[];normalized=[]
    for record in records:
        c=Constraint.model_validate(record.get('constraint',record)).model_dump()
        if not c['active'] or c['operation']=='restore_baseline':continue
        # Authoring previews are historical evidence. Global rules must use the
        # selected immutable scenario baseline, including for conflict checks.
        normalized.append({'constraint':c,'preview':preview_constraint(c,base)})
    issues=conflicts(normalized)
    if issues:raise ValueError(issues[0]['message'])
    for record in normalized:
        c=record['constraint'];p=record['preview']
        for point in p:
            entity=point['entity_id'];sku=point['sku_id'];t=point['week']-1;value=point['proposed']
            if c['category']=='demand':candidate['demand'][entity][sku][t]=value
            elif c['category']=='inventory':candidate['dcs'][entity]['opening_inventory'][sku]=value
            elif c['category']=='transportation_lead_time':
                lane=next(l for l in candidate['inbound_lanes'] if lane_id(l)==entity)
                lane.setdefault('lead_periods_by_week',[lane['lead_periods']]*candidate['periods'])[t]=int(value)
            else:targets.append({**point,'constraint_id':c.get('id'),'category':c['category'],
                'entity_type':c['entity_type'],'relation':relation(c),'classification':c['classification'],
                'penalty':c['penalty']*(0.1 if c['classification']=='preference' else 1)})
    candidate['workspace_constraints']=targets
    return candidate


def append_solver_constraints(data,lookup,add,ubrows,bub):
    """Add business rows and slack variables without editing original LP rows."""
    diagnostics=[]
    for target in data.get('workspace_constraints',[]):
        cat=target['category'];entity=target['entity_id'];sku=target['sku_id'];t=target['week']-1
        value=float(target['proposed']);coeff={}
        if cat=='production_capacity':coeff={lookup['prod',entity,sku,t]:1}
        elif cat=='production_calendar':
            coeff={lookup['prod',entity,s,t]:float(sd['labor_hours']) for s,sd in data['skus'].items()}
        elif cat=='material_availability':
            component=target['component_id']
            coeff={lookup['prod',entity,s,t]:float(sd['bom'].get(component,0)) for s,sd in data['skus'].items()}
        elif cat in {'transportation_capacity','sourcing'}:
            source,destination=entity.split('::',1)
            coeff={lookup['in' if target['entity_type']=='inbound_lane' else 'out',source,destination,sku,t]:1}
        elif cat=='safety_stock':coeff={lookup['stock',entity,sku,t]:1}
        elif cat=='service_level':
            # Shortage <= demand * (1 - minimum fill rate).
            coeff={lookup['short',entity,sku,t]:1}
            value=float(data['demand'][entity][sku][t])*(1-value/100)
        else:raise ValueError('Unsupported compiled business target')
        rel='maximum' if cat=='service_level' else target['relation']
        slack_indices=[]
        for sign in ([1,-1] if rel=='exact' else [-1] if rel=='minimum' else [1]):
            r={index:sign*coefficient for index,coefficient in coeff.items()}
            if target['classification']!='hard':
                idx=add('slack',(len(diagnostics),len(slack_indices)),target['penalty'])
                r[idx]=-1;slack_indices.append(idx)
            ubrows.append(r);bub.append(sign*value)
        diagnostics.append({'target':target,'coefficients':coeff,'value':value,'relation':rel,'slack_indices':slack_indices,
            'demand':float(data['demand'][entity][sku][t]) if cat=='service_level' else None})
    return diagnostics


def evaluate_solver_constraints(diagnostics,solution):
    results=[]
    for d in diagnostics:
        actual=sum(float(solution[i])*v for i,v in d['coefficients'].items())
        target=d['target'];value=d['value'];rel=d['relation']
        violation=abs(actual-value) if rel=='exact' else max(0,value-actual) if rel=='minimum' else max(0,actual-value)
        actual_display=actual;violation_display=violation
        if target['category']=='service_level':
            demand=value/(1-target['proposed']/100) if target['proposed']<100 else None
            # The demand is stored explicitly for 100% targets and zero demand.
            demand=d.get('demand',demand)
            actual_display=100*(1-actual/demand) if demand else 100
            violation_display=max(0,target['proposed']-actual_display)
        results.append({'constraint_id':target.get('constraint_id'),'category':target['category'],
            'entity_id':target['entity_id'],'sku_id':target['sku_id'],'week':target['week'],
            'classification':target['classification'],'unit':target['unit'],'target':target['proposed'],
            'actual':round(actual_display,6),'violation':round(violation_display,6),'slack_quantity':round(violation,6),
            'penalty_cost':round(violation*target['penalty'],6) if target['classification']!='hard' else 0,
            'satisfied':violation<=1e-6})
    return results


def create_router(default_base,validate_scenario):
    from workspace_store import CsvStore
    from workspace_access import is_admin,user_id
    router=APIRouter(prefix='/api/constraints',tags=['Constraint Workbench'])
    def store():return CsvStore()
    def owner(user):return user_id(user)
    def default_sid(user):return 'draft:'+owner(user)
    def decode(row):
        return {'constraint':json.loads(row['payload']),'preview':json.loads(row['preview']),
            'id':row['constraint_id'],'owner_user_id':row['owner_user_id'],'scenario_id':row['scenario_id'],
            'version':int(row['version']),'baseline_id':row['baseline_id'],'created_at':row['created_at'],'updated_at':row['updated_at']}
    def get_scenario(sid,user,tx=None):
        sid=sid or default_sid(user)
        rows=tx.rows('scenario_overrides') if tx else store().read('scenario_overrides')
        row=next((r for r in rows if r['scenario_id']==sid),None)
        if row:
            if row['owner_user_id']!=owner(user):raise HTTPException(404,'Scenario not found')
            return {'id':sid,'name':row['name'],'baseline':json.loads(row['baseline']),'snapshot':json.loads(row['snapshot']),
                'version':int(row['version']),'baseline_id':row['baseline_id'],'saved':True}
        if sid!=default_sid(user):raise HTTPException(404,'Scenario not found')
        return {'id':sid,'name':'My working scenario','baseline':deepcopy(default_base),'snapshot':None,
            'version':1,'baseline_id':baseline_id(default_base),'saved':False}
    def effective(scenario,user,tx=None):
        rows=tx.rows('constraints') if tx else store().read('constraints')
        records=[decode(r) for r in rows if r['scope']=='global' or
            r['owner_user_id']==owner(user) and r['scenario_id']==scenario['id']]
        globals_by_id={r['id']:r for r in records if r['constraint']['scope']=='global'}
        overridden=set()
        for record in records:
            source=globals_by_id.get(record['constraint'].get('override_of'))
            if not source or not record['constraint'].get('active'):continue
            # A previously flexible global rule may since have become hard.
            # Non-admin overrides must then become additive instead of hiding it.
            if source['constraint']['classification']=='hard' and not is_admin(user):continue
            overridden.add(source['id'])
        selected=[r for r in records if r['id'] not in overridden]
        for record in selected:
            record['applied_baseline_id']=scenario['baseline_id']
            try:
                record['preview']=preview_constraint(record['constraint'],scenario['baseline'])
            except (ValueError,TypeError,KeyError) as exc:
                if record['constraint'].get('active',True):
                    raise HTTPException(422,'Constraint '+record['id']+' is incompatible with the selected scenario: '+str(exc)) from exc
                record['preview']=[]
        return selected
    def public(record):
        return {**record['constraint'],'constraint_id':record['id'],'scenario_id':record['scenario_id'],
            'owner_user_id':record['owner_user_id'],'version':record['version'],'baseline_id':record['baseline_id'],
            'applied_baseline_id':record.get('applied_baseline_id',record['baseline_id']),
            'preview':record['preview'],'created_at':record['created_at'],'updated_at':record['updated_at']}
    def editable(row,user):
        if row['scope']=='global':
            if not is_admin(user):raise HTTPException(403,'Administrator access required for global constraints')
        elif row['owner_user_id']!=owner(user):raise HTTPException(404,'Constraint not found')
    def clean(body):
        if 'constraint' in body:return body['constraint']
        return {k:v for k,v in body.items() if k not in {'scenario_id','baseline','expected_version'}}
    def parse(body,scenario,user):
        try:
            c=Constraint.model_validate(clean(body))
            if c.scope=='global' and not is_admin(user):raise HTTPException(403,'Administrator access required for global constraints')
            preview=preview_constraint(c,scenario['baseline'])
            return c,preview
        except (ValueError,KeyError,TypeError) as exc:raise HTTPException(422,str(exc)) from exc
    def audit(tx,cid,user,action,version,payload):
        tx.rows('constraint_audit').append({'audit_id':_id('AUD'),'constraint_id':cid,'user_id':owner(user),
            'action':action,'version':str(version),'payload':_json(payload),'created_at':_now()})
    def validate_override(tx,c,user):
        if c.override_of:
            source=next((r for r in tx.rows('constraints') if r['constraint_id']==c.override_of and r['scope']=='global'),None)
            if not source or c.scope!='scenario':raise HTTPException(422,'An override must reference a visible global constraint')
            original=json.loads(source['payload'])
            if original['classification']=='hard' and not is_admin(user):
                raise HTTPException(403,'Only administrators may override mandatory global business constraints')
            if any(c.model_dump()[key]!=original[key] for key in ('category','entity_type','entity_ids','sku_ids','component_ids','weeks')):
                raise HTTPException(422,'An override must cover the same category, entities, SKUs, components and weeks as its global source')
    def add_record(tx,c,preview,scenario,user):
        cid=_id('CON');c=c.model_copy(update={'id':cid})
        validate_override(tx,c,user)
        now=_now();row={'constraint_id':cid,'owner_user_id':owner(user),'scenario_id':scenario['id'],
            'scope':c.scope,'version':'1','baseline_id':scenario['baseline_id'],'payload':_json(c.model_dump()),
            'preview':_json(preview),'created_at':now,'updated_at':now}
        tx.rows('constraints').append(row)
        tx.rows('constraint_penalties').append({'constraint_id':cid,'classification':c.classification,'penalty':str(c.penalty)})
        audit(tx,cid,user,'CREATE',1,c.model_dump())
        return decode(row)
    def check_conflicts(records):
        issues=conflicts(records)
        if issues:raise HTTPException(409,{'message':'Conflicting mandatory constraints','conflicts':issues})

    @router.get('/capabilities')
    def get_capabilities(scenario_id:str|None=None,user:dict=Depends(get_current_user)):
        return capabilities(get_scenario(scenario_id,user)['baseline'])

    @router.get('/master-data')
    def get_master(scenario_id:str|None=None,user:dict=Depends(get_current_user)):
        return master_data(get_scenario(scenario_id,user)['baseline'])

    @router.get('')
    def list_constraints(scenario_id:str|None=None,user:dict=Depends(get_current_user)):
        scenario=get_scenario(scenario_id,user);records=effective(scenario,user)
        return {'constraints':[public(r) for r in records],'scenario_id':scenario['id'],'conflicts':conflicts(records)}

    @router.post('/validate')
    def validate_constraint(body:dict,user:dict=Depends(get_current_user)):
        scenario=get_scenario(body.get('scenario_id'),user)
        try:
            c,p=parse(body,scenario,user)
            records=[r for r in effective(scenario,user) if r['id']!=c.id]
            issues=conflicts(records+[{'constraint':c.model_dump(),'preview':p}])
            return {'valid':not issues,'constraint':c.model_dump(),'preview':p,'conflicts':issues,
                'summary':f"{c.operation.replace('_',' ').title()} {c.category.replace('_',' ')} for {len(set(x['entity_id'] for x in p))} entities during weeks {', '.join(map(str,c.weeks))}.",
                'warnings':(['Business targets cannot raise the mandatory physical baseline limits.'] if c.operation=='increase_percent' and c.category not in INPUT_CATEGORIES else [])+
                    (['Restore baseline removes this rule adjustment. Other active rules on the same target still apply.'] if c.operation=='restore_baseline' else [])}
        except HTTPException as exc:
            if exc.status_code==403:raise
            return {'valid':False,'errors':[exc.detail],'preview':[],'conflicts':[]}

    @router.post('')
    def create_constraint(body:dict,user:dict=Depends(get_current_user)):
        with store().transaction() as tx:
            scenario=get_scenario(body.get('scenario_id'),user,tx);c,p=parse(body,scenario,user)
            record=add_record(tx,c,p,scenario,user);check_conflicts(effective(scenario,user,tx))
            return public(record)

    @router.put('/{cid}')
    def update_constraint(cid:str,body:dict,user:dict=Depends(get_current_user)):
        with store().transaction() as tx:
            row=next((r for r in tx.rows('constraints') if r['constraint_id']==cid),None)
            if not row:raise HTTPException(404,'Constraint not found')
            editable(row,user)
            if body.get('expected_version') is not None and int(row['version'])!=body['expected_version']:
                raise HTTPException(409,'Constraint was changed by another editor')
            scenario=get_scenario(None if row['scope']=='global' else row['scenario_id'],user,tx)
            raw={**json.loads(row['payload']),**clean(body),'id':cid}
            c,p=parse({'constraint':raw},scenario,user)
            if c.scope!=row['scope']:raise HTTPException(422,'Duplicate a constraint to change its scope')
            validate_override(tx,c,user)
            version=int(row['version'])+1
            row.update(payload=_json(c.model_dump()),preview=_json(p),version=str(version),updated_at=_now())
            tx.replace('constraint_penalties',[r for r in tx.rows('constraint_penalties') if r['constraint_id']!=cid]+[
                {'constraint_id':cid,'classification':c.classification,'penalty':str(c.penalty)}])
            audit(tx,cid,user,'UPDATE',version,c.model_dump());check_conflicts(effective(scenario,user,tx))
            return public(decode(row))

    @router.delete('/{cid}')
    def delete_constraint(cid:str,user:dict=Depends(get_current_user)):
        with store().transaction() as tx:
            row=next((r for r in tx.rows('constraints') if r['constraint_id']==cid),None)
            if not row:raise HTTPException(404,'Constraint not found')
            editable(row,user);audit(tx,cid,user,'DELETE',int(row['version']),json.loads(row['payload']))
            tx.replace('constraints',[r for r in tx.rows('constraints') if r['constraint_id']!=cid])
            tx.replace('constraint_penalties',[r for r in tx.rows('constraint_penalties') if r['constraint_id']!=cid])
        return {'deleted':cid}

    @router.get('/scenarios')
    def list_scenarios(user:dict=Depends(get_current_user)):
        return {'scenarios':[{'id':r['scenario_id'],'name':r['name'],'version':int(r['version']),'baseline_id':r['baseline_id'],
            'created_at':r['created_at']} for r in store().read('scenario_overrides') if r['owner_user_id']==owner(user)]}

    @router.post('/scenarios')
    def save_scenario(body:dict,user:dict=Depends(get_current_user)):
        name=str(body.get('name','Scenario')).strip()
        if not 1<=len(name)<=160:raise HTTPException(422,'Scenario name must contain 1–160 characters')
        source=get_scenario(body.get('scenario_id'),user)
        base=deepcopy(body.get('baseline') or source['baseline'])
        if 'workspace_constraints' in base:raise HTTPException(422,'Create business constraints through the validated workbench API')
        try:
            _json(base)
            validate_scenario(base)
        except (ValueError,TypeError,KeyError,IndexError) as exc:raise HTTPException(422,'Invalid or non-finite baseline data') from exc
        sid=_id('SCN');stamp=_now()
        with store().transaction() as tx:
            records=effective(source,user,tx)
            if body.get('constraint_ids') is not None:
                requested=set(body['constraint_ids'])
                if requested-{r['id'] for r in records}:raise HTTPException(422,'Unknown or unauthorized constraint')
                records=[r for r in records if r['id'] in requested]
            # Recalculate against the selected immutable baseline, never a previously adjusted candidate.
            snapshot=[{'constraint':r['constraint'],'preview':preview_constraint(r['constraint'],base),'version':r['version']} for r in records]
            check_conflicts(snapshot)
            tx.rows('scenario_overrides').append({'scenario_id':sid,'owner_user_id':owner(user),'name':name,
                'baseline':_json(base),'baseline_id':baseline_id(base),'snapshot':_json(snapshot),'version':'1','created_at':stamp})
            for record in snapshot:
                # Global rows apply dynamically and are retained in the saved
                # evidence snapshot; duplicating them would silently freeze or
                # override future mandatory global changes.
                if record['constraint']['scope']=='global':continue
                c=Constraint.model_validate({**record['constraint'],'id':None,'scope':'scenario',
                    'override_of':record['constraint']['id'] if record['constraint']['scope']=='global' else None})
                add_record(tx,c,record['preview'],{'id':sid,'baseline_id':baseline_id(base)},user)
            audit(tx,sid,user,'SAVE_SCENARIO',1,{'name':name,'baseline_id':baseline_id(base),'constraints':snapshot})
        return {'id':sid,'scenario_id':sid,'name':name,'baseline_id':baseline_id(base),'version':1}

    @router.get('/scenarios/{sid}')
    def load_scenario(sid:str,user:dict=Depends(get_current_user)):
        scenario=get_scenario(sid,user)
        return {**scenario,'constraints':[public(r) for r in effective(scenario,user)]}

    @router.get('/violations')
    def violations(scenario_id:str|None=None,user:dict=Depends(get_current_user)):
        sid=scenario_id or default_sid(user)
        get_scenario(sid,user)
        return {'violations':[json.loads(r['payload']) for r in store().read('constraint_violations')
            if r['owner_user_id']==owner(user) and r['scenario_id']==sid]}

    @router.post('/run')
    def run(body:dict,user:dict=Depends(get_current_user)):
        from solver import optimize, InfeasiblePlanError
        scenario=get_scenario(body.get('scenario_id'),user)
        records=effective(scenario,user);check_conflicts(records)
        execution=_id('RUN')
        try:
            candidate=compile_constraints(scenario['baseline'],records)
            policy=body.get('policy','balanced')
            result=optimize(candidate,policy);before=optimize(scenario['baseline'],policy)
        except InfeasiblePlanError as exc:
            with store().transaction() as tx:
                audit(tx,scenario['id'],user,'RUN_INFEASIBLE',scenario['version'],{'execution_id':execution,
                    'baseline_id':scenario['baseline_id'],'constraints':records,'solver_status':exc.status,
                    'message':str(exc),'diagnostics':exc.diagnostics,'prompt_id':body.get('prompt_id'),
                    'prompt_version':body.get('prompt_version')})
            return {'status':'infeasible','execution_id':execution,'scenario_id':scenario['id'],
                'result':{'status':'infeasible','solver_status':exc.status,'message':str(exc),
                'diagnostics':exc.diagnostics},'violations':[],'constraints':[public(r) for r in records],
                'message':'Mandatory constraints were retained. No feasible plan was produced.'}
        except (ValueError,KeyError,TypeError,IndexError,RuntimeError) as exc:raise HTTPException(422,str(exc)) from exc
        violations=result.get('constraint_evaluations',[])
        comparison={key:{'baseline':before[key],'scenario':result[key],'delta':round(result[key]-before[key],4)}
            for key in ('fill_rate','shortage','physical_cost_eur','fulfilled')}
        comparison['closing_inventory']={'baseline':sum(sum(s.values()) for s in before['closing_inventory'].values()),
            'scenario':sum(sum(s.values()) for s in result['closing_inventory'].values())}
        for key in ('production_utilization','lane_utilization'):
            comparison[key]={'baseline':before[key],'scenario':result[key]}
        comparison['constraint_violations']={'baseline':0,'scenario':sum(not v['satisfied'] for v in violations)}
        comparison['otif']={'available':False,'reason':'The model has no order-level requested delivery dates; fill rate must not be presented as OTIF.'}
        with store().transaction() as tx:
            for v in violations:tx.rows('constraint_violations').append({'violation_id':_id('VIO'),'execution_id':execution,
                'scenario_id':scenario['id'],'owner_user_id':owner(user),'payload':_json(v),'created_at':_now()})
            audit(tx,scenario['id'],user,'RUN',scenario['version'],{'execution_id':execution,
                'baseline_id':scenario['baseline_id'],'constraints':records,'result':result,
                'comparison':comparison,'baseline_metrics':{key:before[key] for key in ('fill_rate','shortage','physical_cost_eur','fulfilled')},
                'prompt_id':body.get('prompt_id'),
                'prompt_version':body.get('prompt_version')})
        return {'status':result['status'],'result':result,'scenario':candidate,'baseline':before,'comparison':comparison,
            'violations':violations,'constraints':[public(r) for r in records],'execution_id':execution,'scenario_id':scenario['id']}

    @router.post('/ai/propose')
    def ai_propose(body:dict,user:dict=Depends(get_current_user)):
        from ai_providers import generate_proposals
        scenario=get_scenario(body.get('scenario_id'),user)
        question=body.get('question','')
        if not isinstance(question,str) or not 3<=len(question)<=12000:raise HTTPException(422,'Question must contain 3–12000 characters')
        response=generate_proposals(question,scenario['baseline'],body.get('provider'),user)
        raw=response.get('proposals',[])
        checked=validate_proposals(raw,scenario['baseline'],user)
        return {**response,**checked,'valid':checked['valid'] and response.get('status')!='error',
            'requires_confirmation':True,'scenario_id':scenario['id']}

    @router.post('/ai/confirm')
    def ai_confirm(body:dict,user:dict=Depends(get_current_user)):
        if body.get('confirmed') is not True:raise HTTPException(422,'Explicit confirmation is required')
        proposals=body.get('proposals',[])
        if not isinstance(proposals,list) or not 1<=len(proposals)<=50:raise HTTPException(422,'Confirm 1–50 proposals')
        with store().transaction() as tx:
            scenario=get_scenario(body.get('scenario_id'),user,tx);created=[]
            for proposal in proposals:
                c,p=parse({'constraint':{**proposal,'origin':'ai'}},scenario,user)
                created.append(add_record(tx,c,p,scenario,user))
            check_conflicts(effective(scenario,user,tx))
        return {'constraints':[public(r) for r in created],'confirmed':True,'scenario_id':scenario['id']}
    return router
