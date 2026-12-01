"""Integration tests for bounded AI planner and Before/After comparison."""
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
import sys
from fastapi.testclient import TestClient

from app import app, BASE
from ai_agent import reply, invoke_tool

client=TestClient(app)


def test_agent_offline_executes_actual_solver():
    answer=reply('What if the Spanish plant is closed?',use_llm=False)
    assert answer['mode']=='offline'
    assert answer['tools'][0]['name']=='simulate_plant_outage'
    evidence=answer['tools'][0]['result']
    assert evidence['candidate']['shortage']>=evidence['baseline']['shortage']
    assert evidence['published'] is False


def test_agent_rejects_unknown_tool_and_plant():
    assert invoke_tool('plan.publish',{},BASE)=={'error':'Tool not allowed'}
    assert invoke_tool('simulate_plant_outage',{'plant':'PLANT_UNKNOWN','policy':'balanced'},BASE)['error']=='Unknown plant'


def test_compare_before_after_market():
    scenario=deepcopy(BASE)
    scenario['plants']['PLANT_ES']['capacity']=[0]*scenario['periods']
    scenario['plants']['PLANT_ES']['labor_hours']=[0]*scenario['periods']
    response=client.post('/compare',json={'baseline':BASE,'scenario':scenario,'policy':'balanced'})
    assert response.status_code==200,response.text
    result=response.json()
    assert result['comparable']
    assert len(result['markets'])==len(BASE['markets'])
    assert result['delta']['shortage']>=0


def test_compare_rejects_incomparable_horizon():
    scenario=deepcopy(BASE);scenario['periods']-=1
    for pd in scenario['plants'].values():
        pd['capacity'].pop();pd['labor_hours'].pop()
    for m in scenario['demand'].values():
        for values in m.values():values.pop()
    response=client.post('/compare',json={'baseline':BASE,'scenario':scenario})
    assert response.status_code==422


def test_agent_endpoint_offline():
    response=client.post('/agent/chat',json={'question':'Close the Spanish plant','use_llm':False})
    assert response.status_code==200,response.text
    assert response.json()['mode']=='offline'


def test_openai_tool_loop_with_fake_sdk():
    call=SimpleNamespace(type='function_call',name='get_network_overview',arguments='{}',call_id='demo-1',
                         model_dump=lambda **kwargs:{'type':'function_call','name':'get_network_overview','arguments':'{}','call_id':'demo-1'})
    first=SimpleNamespace(output=[call],output_text='')
    second=SimpleNamespace(output=[],output_text='This is a synthetic network of 40 markets.')
    class FakeResponses:
        def __init__(self):self.responses=[first,second]
        def create(self,**kwargs):return self.responses.pop(0)
    class FakeOpenAI:
        def __init__(self,**kwargs):self.responses=FakeResponses()
    fake_module=SimpleNamespace(OpenAI=FakeOpenAI)
    with patch.dict(sys.modules,{'openai':fake_module}),patch.dict('os.environ',{'OPENAI_API_KEY':'fake-test-only'}):
        answer=reply('How many markets?',use_llm=True)
    assert answer['mode']=='openai'
    assert answer['tools'][0]['name']=='get_network_overview'
