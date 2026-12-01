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
