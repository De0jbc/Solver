from fastapi.testclient import TestClient
from app import app,BASE
from decision_lab import modify,evaluate
from planning_report import create_report

client=TestClient(app)

def test_nine_planning_options_available():
    options=client.get('/decision-options').json()['options']
    assert len(options)==9

def test_sequential_decisions_and_metrics():
    decisions=[
        {'type':'plant_capacity','plant':'PLANT_ES','factor':0,'start_week':1,'end_week':4},
        {'type':'market_priority','market':'Spain','priority':10},
        {'type':'plant_labor','plant':'PLANT_FR','delta_hours':120,'start_week':1,'end_week':4},
    ]
    result=evaluate(BASE,decisions)
    assert len(result['steps'])==4
    assert result['scenario']['plants']['PLANT_ES']['capacity']==[0]*BASE['periods']
    assert BASE['plants']['PLANT_ES']['capacity']!=[0]*BASE['periods']
    assert 'freight_cost_eur' in result['total_delta']

def test_reject_invalid_decision():
    response=client.post('/decision-lab',json={'decisions':[{'type':'lane_cost','lane_type':'outbound',
        'source':'DC_UNKNOWN','target':'Spain','factor':2}]})
    assert response.status_code==422

def test_report_offline_consistent_with_solver():
    result=evaluate(BASE,[{'type':'demand_change','market':'Spain','sku':'COLA_330',
        'factor':1.4,'start_week':1,'end_week':2}])
    report=create_report(result,use_llm=False)
    assert report['mode']=='offline'
    assert 'Scenario progression' in report['report']
    assert str(result['steps'][-1]['result']['fill_rate']) in report['report']

def test_report_api_without_llm():
    response=client.post('/reports/scenario',json={'decisions':[], 'use_llm':False})
    assert response.status_code==200,response.text
    assert response.json()['format']=='markdown'
