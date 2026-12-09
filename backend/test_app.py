import os,tempfile
from fastapi.testclient import TestClient
import app as module
from generate_data import generate
from solver import optimize

client=TestClient(module.app)

def test_scenario_reproducible():
    assert generate()==generate()
    assert len(generate()['markets'])==40

def test_optimizer_baseline_and_outage():
    original=generate(periods=2)
    base=optimize(original)
    assert base['fulfilled']+base['shortage']==base['demand']
    for p in original['plants'].values():p['capacity']=[0,0]
    shocked=optimize(original)
    assert shocked['shortage']>base['shortage']

def test_master_data_scenario_uses_existing_solver_endpoint():
    response=client.get('/scenario/master-data-test')
    assert response.status_code==200,response.text
    scenario=response.json()
    assert scenario['metadata']['synthetic_only'] is True
    solved=client.post('/solve',json={'scenario':scenario,'save':False})
    assert solved.status_code==200,solved.text
    result=solved.json()
    assert result['status']=='optimal'
    assert result['solver_engine']=='scipy_highs_milp'
    assert result['model_stats']['integer_variables']>0

def test_api_planner_and_approval_gate(tmp_path):
    module.DB=tmp_path/'plans.db'
    proposal=client.post('/planner/propose',json={'question':'What if Spain plant is closed?'})
    assert proposal.status_code==200 and proposal.json()['supported']
    solved=client.post('/solve',json={'scenario':generate(periods=1),'policy':'balanced'})
    assert solved.status_code==200,solved.text
    pid=solved.json()['plan_id']
    assert client.post(f'/plans/{pid}/publish',headers={'x-demo-role':'publisher'}).status_code==409
    assert client.post(f'/plans/{pid}/approve',headers={'x-demo-role':'planner'}).status_code==403
    assert client.post(f'/plans/{pid}/approve',headers={'x-demo-role':'approver'}).status_code==200
    assert client.post(f'/plans/{pid}/publish',headers={'x-demo-role':'publisher'}).json()['status']=='PUBLISHED_MOCK'
