"""Ollama API contract tests without requiring a running Ollama instance."""
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import app,BASE
from ollama_agent import reply,status
from planning_report import create_report
from decision_lab import evaluate

client=TestClient(app)

def test_ollama_provider_status_mock():
    with patch('ollama_agent._request',return_value={'models':[{'name':'llama3.2'}]}):
        assert status()['available']
        assert status()['model_installed']

def test_ollama_agent_calls_only_bounded_tool():
    outputs=[{'role':'assistant','content':'','tool_calls':[{'function':{
        'name':'get_network_overview','arguments':{}}}]},
        {'role':'assistant','content':'The synthetic network has 40 markets.'}]
    with patch('ollama_agent.chat',side_effect=outputs):
        result=reply('Describe the network',BASE)
    assert result['mode']=='ollama'
    assert len(result['tools'])==1
    assert result['tools'][0]['result']['synthetic']

def test_ollama_report_mock():
    evaluation=evaluate(BASE,[])
    with patch('ollama_agent.chat',return_value={'content':'# Evidence-based synthetic report'}):
        report=create_report(evaluation,provider='ollama')
    assert report['mode']=='ollama'
    assert 'synthetic report' in report['report']

def test_ollama_provider_api_fallback_when_not_running():
    with patch('ollama_agent.chat',side_effect=ConnectionError('not running')):
        response=client.post('/agent/chat',json={'question':'Help with the supply network','provider':'ollama'})
    assert response.status_code==200
    assert response.json()['mode']=='error'

def test_report_offline_provider_without_llm():
    response=client.post('/reports/scenario',json={'decisions':[],'provider':'offline','use_llm':True})
    assert response.status_code==200
    assert response.json()['mode']=='offline'
