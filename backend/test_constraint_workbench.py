"""Constraint schema, immutable compilation, real HiGHS behavior and API isolation."""
from copy import deepcopy
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from auth import get_current_user
from constraint_workbench import (Constraint,capabilities,preview_constraint,compile_constraints,
    validate_proposals,conflicts,create_router)
from solver import optimize,InfeasiblePlanError


def network(periods=1):
    return {'periods':periods,'skus':{'A':{'labor_hours':1,'bom':{'X':1}}},
        'plants':{'P':{'capacity':[50]*periods,'labor_hours':[50]*periods,'unit_cost':2,
            'components':{'X':[50]*periods}}},
        'dcs':{'D':{'opening_inventory':{'A':0},'safety_stock':{'A':0}}},
        'markets':{'M':{'priority':1}},'demand':{'M':{'A':[50]*periods}},
        'inbound_lanes':[{'from':'P','to':'D','capacity':50,'cost':0.5,'lead_periods':0}],
        'outbound_lanes':[{'from':'D','to':'M','capacity':50,'cost':1}],
        'shortage_penalty':200}


def constraint(**overrides):
    return {'category':'production_capacity','entity_type':'plant','entity_ids':['P'],
        'operation':'set_maximum','value':20,'unit':'units','weeks':[1],**overrides}


def record(raw,base):
    canonical=Constraint.model_validate(raw).model_dump()
    return {'constraint':canonical,'preview':preview_constraint(canonical,base)}


def test_canonical_example_and_manual_ai_equivalence():
    base=network(2)
    manual=constraint(operation='reduce_percent',value=100,unit='percent',weeks=[1,2])
    ai={'category':'PRODUCTION_CAPACITY','entity_type':'PLANT','entity_id':'P',
        'operation':'SET_MAXIMUM','value':0,'unit':'PERCENT_OF_BASELINE',
        'start_week':1,'end_week':2,'classification':'HARD','scope':'SCENARIO','origin':'AI'}
    one=compile_constraints(base,[record(manual,base)])
    two=compile_constraints(base,[record(ai,base)])
    assert one==two
    assert optimize(one)['shortage']==100


@pytest.mark.parametrize('bad',[
    {'entity_ids':['UNKNOWN']},{'weeks':[2]},{'weeks':[True]},{'weeks':['1']},{'weeks':[1.5]},
    {'value':True},{'value':'2'},{'value':float('nan')},{'penalty':float('inf')},
    {'operation':'reduce_percent','value':101,'unit':'percent'},
    {'unit':'hours'},{'category':'sustainability'},{'category':'inventory','entity_type':'plant'},
    {'entity_ids':['*','P']},{'active':'false'},{'operation':'exec_python'},{'code':'raise Exception()'},
])
def test_bad_proposals_are_rejected_without_solver(bad):
    checked=validate_proposals([constraint(**bad)],network())
    assert checked['valid'] is False
    assert checked['validation'][0]['errors']


def test_percentage_is_frozen_and_never_compounds():
    base=network();frozen=deepcopy(base)
    r=record(constraint(operation='reduce_percent',value=30,unit='percent'),base)
    assert r['preview'][0]['baseline']==50 and r['preview'][0]['proposed']==35
    for _ in range(3):
        candidate=compile_constraints(base,[r])
        assert optimize(candidate)['fulfilled']==35
    assert base==frozen


def test_hard_target_is_respected_and_slack_is_penalized():
    base=network()
    hard=optimize(compile_constraints(base,[record(constraint(value=0),base)]))
    flexible=optimize(compile_constraints(base,[record(constraint(value=0,classification='soft',penalty=1),base)]))
    assert hard['shortage']==50 and hard['constraint_evaluations'][0]['violation']==0
    assert flexible['shortage']==0
    assert flexible['constraint_evaluations'][0]['violation']==50
    assert flexible['constraint_penalty_cost']==50
    assert flexible['objective_with_penalties']==pytest.approx(flexible['physical_cost_eur']+50)
    assert flexible['production_utilization']['P']['produced']<=50


def test_hard_targets_cannot_relax_existing_physical_bounds():
    base=network();base['demand']['M']['A']=[100]
    increased=record(constraint(operation='increase_percent',value=100,unit='percent'),base)
    result=optimize(compile_constraints(base,[increased]))
    assert result['fulfilled']==50
    assert result['labor_utilization']['P']['used_hours']==50
    assert result['constraint_evaluations'][0]['satisfied']


def test_actual_infeasible_status_preserves_mandatory_limits():
    base=network()
    impossible=record(constraint(operation='set_minimum',value=60),base)
    with pytest.raises(InfeasiblePlanError) as error:optimize(compile_constraints(base,[impossible]))
    assert error.value.status==2
    assert error.value.diagnostics['mandatory_constraints_retained']


def test_conflicting_minimum_and_maximum_are_reported():
    base=network()
    records=[record(constraint(value=10),base),record(constraint(operation='set_minimum',value=20),base)]
    assert conflicts(records)
    with pytest.raises(ValueError):compile_constraints(base,records)


@pytest.mark.parametrize('raw,quantity',[
    (constraint(category='material_availability',component_ids=['X'],value=12),12),
    (constraint(category='production_calendar',value=8,unit='hours'),8),
    (constraint(category='transportation_capacity',entity_type='inbound_lane',entity_ids=['P::D'],value=3),3),
    (constraint(category='sourcing',entity_type='outbound_lane',entity_ids=['D::M'],operation='close',value=None),0),
])
def test_material_labor_lane_and_sourcing_use_real_lp_rows(raw,quantity):
    base=network()
    result=optimize(compile_constraints(base,[record(raw,base)]))
    assert result['fulfilled']==quantity


def test_service_level_adds_minimum_fill_rate_and_can_be_infeasible():
    base=network();base['plants']['P']['capacity']=[40]
    service=constraint(category='service_level',entity_type='market',entity_ids=['M'],
        operation='set_minimum',unit='percent',value=98)
    with pytest.raises(InfeasiblePlanError):optimize(compile_constraints(base,[record(service,base)]))
    service.update(classification='soft',penalty=10)
    result=optimize(compile_constraints(base,[record(service,base)]))
    assert result['fill_rate']==80
    assert result['constraint_evaluations'][0]['violation']==18
    assert result['constraint_evaluations'][0]['slack_quantity']==9
    assert result['constraint_penalty_cost']==90


def test_opening_inventory_and_demand_changes_are_isolated_assumptions():
    base=network();base['outbound_lanes'][0]['capacity']=100
    frozen=deepcopy(base)
    demand=constraint(category='demand',entity_type='market',entity_ids=['M'],
        operation='increase_percent',value=20,unit='percent')
    stock=constraint(category='inventory',entity_type='dc',entity_ids=['D'],operation='set_exact',value=20)
    candidate=compile_constraints(base,[record(demand,base),record(stock,base)])
    result=optimize(candidate)
    assert result['demand']==60 and result['shortage']==0
    assert candidate['demand']['M']['A']==[60]
    assert base==frozen
    with pytest.raises(ValueError):record({**stock,'classification':'soft'},base)


def test_period_specific_lead_time_is_applied_to_departures():
    base=network(2)
    raw=constraint(category='transportation_lead_time',entity_type='inbound_lane',entity_ids=['P::D'],
        operation='set_exact',value=1,unit='weeks')
    result=optimize(compile_constraints(base,[record(raw,base)]))
    assert result['weekly_summary'][0]['shortage']==50
    assert result['weekly_summary'][1]['shortage']==0
    assert result['fill_rate']==50


def test_capabilities_only_enable_represented_categories_and_active_horizon():
    c=capabilities(network(3))
    assert c['periods']==3
    assert c['entities']['plant']==[{'id':'P','label':'P'}]
    enabled={x['id'] for x in c['categories'] if x['supported']}
    assert 'service_level' in enabled and 'warehouse_capacity' not in enabled


@pytest.fixture
def api(tmp_path,monkeypatch):
    monkeypatch.setenv('WORKSPACE_DATA_DIR',str(tmp_path/'workspace'))
    monkeypatch.setenv('WORKSPACE_ADMIN_USERS','admin')
    app=FastAPI();app.include_router(create_router(network(),lambda data:None))
    current={'username':'alice','display_name':'Alice'}
    app.dependency_overrides[get_current_user]=lambda:current
    with TestClient(app) as client:yield client,current


def test_api_crud_version_audit_and_ownership(api):
    client,user=api
    created=client.post('/api/constraints',json={'constraint':constraint()})
    assert created.status_code==200,created.text
    row=created.json();cid=row['id']
    assert row['version']==1 and row['preview'][0]['proposed']==20
    updated=client.put('/api/constraints/'+cid,json={'constraint':{'value':10},'expected_version':1})
    assert updated.status_code==200,updated.text
    assert updated.json()['version']==2
    assert client.put('/api/constraints/'+cid,json={'constraint':{'value':5},'expected_version':1}).status_code==409
    user['username']='bob'
    assert client.get('/api/constraints').json()['constraints']==[]
    assert client.delete('/api/constraints/'+cid).status_code==404
    user['username']='alice'
    assert client.delete('/api/constraints/'+cid).status_code==200
    from workspace_store import CsvStore
    assert [r['action'] for r in CsvStore().read('constraint_audit')]==['CREATE','UPDATE','DELETE']


def test_api_scenarios_conflicts_and_real_solver(api):
    client,user=api
    assert client.post('/api/constraints',json={'constraint':constraint(value=10)}).status_code==200
    conflict=client.post('/api/constraints',json={'constraint':constraint(operation='set_minimum',value=20)})
    assert conflict.status_code==409
    assert len(client.get('/api/constraints').json()['constraints'])==1
    saved=client.post('/api/constraints/scenarios',json={'name':'Capacity shock'}).json()
    sid=saved['id']
    response=client.post('/api/constraints/run',json={'scenario_id':sid})
    assert response.status_code==200,response.text
    assert response.json()['result']['fulfilled']==10
    assert response.json()['baseline']['fulfilled']==50
    assert client.get('/api/constraints/violations',params={'scenario_id':sid}).json()['violations']
    user['username']='bob'
    assert client.get('/api/constraints/scenarios/'+sid).status_code==404
    assert client.post('/api/constraints/run',json={'scenario_id':sid}).status_code==404


def test_api_ai_proposal_never_applies_without_confirm(api,monkeypatch):
    import ai_providers
    client,_=api
    monkeypatch.setattr(ai_providers,'generate_proposals',lambda *args,**kwargs:{
        'status':'success','proposals':[constraint()],'provider':'mock','duration_ms':1})
    proposed=client.post('/api/constraints/ai/propose',json={'question':'Reduce capacity'}).json()
    assert proposed['requires_confirmation'] and proposed['valid']
    assert client.get('/api/constraints').json()['constraints']==[]
    assert client.post('/api/constraints/ai/confirm',json={'proposals':proposed['proposals']}).status_code==422
    confirmed=client.post('/api/constraints/ai/confirm',json={'proposals':proposed['proposals'],'confirmed':True})
    assert confirmed.status_code==200,confirmed.text
    assert confirmed.json()['constraints'][0]['origin']=='ai'


def test_api_global_constraints_require_admin_and_are_visible(api):
    client,user=api
    raw=constraint(scope='global')
    assert client.post('/api/constraints',json={'constraint':raw}).status_code==403
    user['username']='admin'
    response=client.post('/api/constraints',json={'constraint':raw})
    assert response.status_code==200,response.text
    cid=response.json()['id']
    user['username']='alice'
    assert client.get('/api/constraints').json()['constraints'][0]['id']==cid
    assert client.put('/api/constraints/'+cid,json={'constraint':{'active':False}}).status_code==403
    assert client.delete('/api/constraints/'+cid).status_code==403


def test_api_infeasible_never_reports_success(api):
    client,_=api
    created=client.post('/api/constraints',json={'constraint':constraint(operation='set_minimum',value=60)})
    assert created.status_code==200,created.text
    response=client.post('/api/constraints/run',json={})
    assert response.status_code==200,response.text
    assert response.json()['result']['status']=='infeasible'
    assert response.json()['result']['solver_status']==2
    from workspace_store import CsvStore
    assert CsvStore().read('constraint_audit')[-1]['action']=='RUN_INFEASIBLE'


def test_compiler_recalculates_stale_global_previews_before_conflict_checks():
    original=network()
    global_record=record(constraint(scope='global',operation='reduce_percent',value=30,unit='percent'),original)
    selected=network();selected['plants']['P']['capacity']=[5000]
    minimum=record(constraint(operation='set_minimum',value=100),selected)
    # The authoring maximum of 35 conflicts with 100, but the selected-baseline
    # maximum of 3500 does not. Historical previews must not drive validation.
    assert conflicts([global_record,minimum])
    candidate=compile_constraints(selected,[global_record,minimum])
    assert candidate['workspace_constraints'][0]['proposed']==3500
    assert global_record['preview'][0]['proposed']==35


def test_new_global_percentage_uses_existing_scenario_baseline_without_compounding(api):
    client,user=api
    selected=network()
    selected['plants']['P'].update(capacity=[5000],labor_hours=[5000],components={'X':[5000]})
    selected['demand']['M']['A']=[5000]
    for lane in selected['inbound_lanes']+selected['outbound_lanes']:lane['capacity']=5000
    saved=client.post('/api/constraints/scenarios',json={'name':'Custom approved baseline','baseline':selected})
    assert saved.status_code==200,saved.text
    sid=saved.json()['id'];selected_baseline_id=saved.json()['baseline_id']
    user['username']='admin'
    created=client.post('/api/constraints',json={'constraint':constraint(scope='global',
        operation='reduce_percent',value=30,unit='percent')})
    assert created.status_code==200,created.text
    authored=created.json()
    assert authored['preview'][0]['baseline']==50 and authored['preview'][0]['proposed']==35
    user['username']='alice'
    listed=client.get('/api/constraints',params={'scenario_id':sid})
    assert listed.status_code==200,listed.text
    applied=listed.json()['constraints'][0]
    assert applied['preview'][0]['baseline']==5000 and applied['preview'][0]['proposed']==3500
    assert applied['baseline_id']==authored['baseline_id']
    assert applied['applied_baseline_id']==selected_baseline_id
    for _ in range(2):
        executed=client.post('/api/constraints/run',json={'scenario_id':sid})
        assert executed.status_code==200,executed.text
        assert executed.json()['baseline']['fulfilled']==5000
        assert executed.json()['result']['fulfilled']==3500
    loaded=client.get('/api/constraints/scenarios/'+sid).json()
    assert loaded['baseline']==selected
    from workspace_store import CsvStore
    import json
    persisted=next(r for r in CsvStore().read('constraints') if r['constraint_id']==authored['id'])
    assert json.loads(persisted['preview'])[0]['proposed']==35


def test_only_administrators_can_override_hard_global_rules(api):
    client,user=api
    user['username']='admin'
    created=client.post('/api/constraints',json={'constraint':constraint(scope='global',value=20)})
    assert created.status_code==200,created.text
    cid=created.json()['id']
    weaker=constraint(override_of=cid,value=40)
    user['username']='alice'
    refused=client.post('/api/constraints',json={'constraint':weaker})
    assert refused.status_code==403,refused.text
    # Ordinary users can still add a stricter local row and save a scenario.
    tightened=client.post('/api/constraints',json={'constraint':constraint(value=10)})
    assert tightened.status_code==200,tightened.text
    bypass=client.put('/api/constraints/'+tightened.json()['id'],json={'constraint':weaker})
    assert bypass.status_code==403,bypass.text
    saved=client.post('/api/constraints/scenarios',json={'name':'Tightened global policy'})
    assert saved.status_code==200,saved.text
    rows=client.get('/api/constraints',params={'scenario_id':saved.json()['id']}).json()['constraints']
    assert len(rows)==2 and sum(r['scope']=='global' for r in rows)==1
    assert client.post('/api/constraints/run',json={'scenario_id':saved.json()['id']}).json()['result']['fulfilled']==10
    user['username']='admin'
    allowed=client.post('/api/constraints',json={'constraint':weaker})
    assert allowed.status_code==200,allowed.text
    assert client.post('/api/constraints/run',json={}).json()['result']['fulfilled']==40
