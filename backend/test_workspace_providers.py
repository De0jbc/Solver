"""Provider contracts with no live model calls or access to secrets."""
import json
from types import SimpleNamespace
import pytest
from fastapi import HTTPException
import ai_providers
import ollama_agent
from generate_data import generate

@pytest.fixture(autouse=True)
def active(monkeypatch):
    monkeypatch.setattr(ai_providers, '_active', lambda: 'offline')
    monkeypatch.delenv('RENDER', raising=False)
    monkeypatch.delenv('WORKSPACE_ADMIN_USERS', raising=False)
    monkeypatch.delenv('INITIAL_ADMIN_USERNAME', raising=False)


def test_all_periods_never_broadens_entity_scope():
    result = ai_providers.generate_proposals('Close plant in Spain for all weeks in the entire horizon', generate(), 'offline', {})
    assert result['proposals'][0]['entity_ids'] == ['PLANT_ES']
    assert result['proposals'][0]['weeks'] == [1,2,3,4]
    result = ai_providers.generate_proposals('Increase demand in Germany for all SKUs by 20% for two weeks', generate(), 'offline', {})
    assert result['proposals'][0]['entity_ids'] == ['Germany']

def test_next_two_weeks_matches_wizard_timeline():
    result = ai_providers.generate_proposals('Close plant in Spain for next two weeks', generate(), 'offline', {})
    assert result['proposals'][0]['weeks'] == [2,3]

def test_explicit_all_plants_remains_available():
    result = ai_providers.generate_proposals('Close all plants for two weeks', generate(), 'offline', {})
    assert result['proposals'][0]['entity_ids'] == ['*']

def test_offline_never_confuses_transport_with_manufacturing():
    result = ai_providers.generate_proposals('Reduce transportation capacity at the Spain plant by 30% in week 1', generate(), 'offline', {})
    assert not result['proposals']
    assert result['clarifications']

def test_offline_calendar_uses_labor_hours():
    result = ai_providers.generate_proposals('Reduce production calendar labor hours at PLANT_ES by 20% in week 1', generate(), 'offline', {})
    assert result['proposals'][0]['category'] == 'production_calendar'
    assert result['proposals'][0]['unit'] == 'percent'

def test_provider_choice_requires_server_admin(monkeypatch):
    with pytest.raises(HTTPException) as error:
        ai_providers.resolve_provider('openai', {'username':'Reader'})
    assert error.value.status_code == 403
    monkeypatch.setenv('WORKSPACE_ADMIN_USERS', 'Owner')
    assert ai_providers.resolve_provider('openai', {'username':'OWNER'}) == 'openai'
    assert ai_providers.resolve_provider('auto', {}) == 'offline'

def test_offline_request_has_real_entities_and_no_execution():
    base = generate()
    result = ai_providers.generate_proposals('Close manufacturing plant in Spain for two weeks', base, 'offline', {})
    assert result['status'] == 'success'
    assert result['proposals'][0]['entity_ids'] == ['PLANT_ES']
    assert result['proposals'][0]['weeks'] == [1,2]
    assert result['requires_confirmation']
    assert result['proposals'][0]['operation'] == 'close'
    assert base['plants']['PLANT_ES']['capacity'] == [1200]*4

def test_missing_periods_and_unsupported_require_clarification():
    result = ai_providers.generate_proposals('Close plant in Spain and reduce CO2 emissions', generate(), 'offline', {})
    assert not result['proposals']
    assert len(result['clarifications']) == 2

def test_multi_clause_and_numeric_week_range():
    result = ai_providers.generate_proposals(
        'Close plant in Spain weeks 1 and 2, increase demand in Germany by 20% for two weeks',
        generate(), 'offline', {})
    assert not result['clarifications']
    assert len(result['proposals']) == 2
    assert result['proposals'][1]['value'] == 20
    assert result['proposals'][1]['entity_ids'] == ['Germany']

def test_ollama_schema_and_timeout(monkeypatch):
    monkeypatch.setattr(ai_providers, '_active', lambda: 'ollama')
    monkeypatch.setattr(ollama_agent, 'status', lambda: {'available':True,'model_installed':True})
    captured = {}
    def local(path, body, timeout):
        captured.update(path=path,body=body,timeout=timeout)
        return {'message':{'content':json.dumps({'proposals':[],'clarifications':['Which plant?'],'explanation':'Need an entity.'})}}
    monkeypatch.setattr(ollama_agent, '_request', local)
    result = ai_providers.generate_proposals('Close a plant for two weeks', generate(), 'auto', {})
    assert result['status'] == 'success'
    assert captured['path'] == '/api/chat'
    assert isinstance(captured['body']['format'], dict)
    assert captured['timeout'] == 60
    assert result['clarifications'] == ['Which plant?']

def test_openai_responses_structured_output(monkeypatch):
    monkeypatch.setattr(ai_providers, '_active', lambda: 'openai')
    monkeypatch.setenv('OPENAI_API_KEY', 'unit-test-never-transmitted')
    calls = {}
    def respond(**kwargs):
        calls.update(kwargs)
        return SimpleNamespace(output_text=json.dumps({'proposals':[],'clarifications':['Which market?'],'explanation':'Clarify.'}))
    monkeypatch.setattr('openai.OpenAI',lambda **kwargs:SimpleNamespace(responses=SimpleNamespace(create=respond)))
    result = ai_providers.generate_proposals('Increase demand for two weeks', generate(), 'auto', {})
    assert result['status'] == 'success'
    assert calls['store'] is False
    assert calls['text']['format']['strict']
    assert 'unit-test-never-transmitted' not in calls['input']
    assert calls['text']['format']['schema']['additionalProperties'] is False

def test_unavailable_ollama_never_calls_cloud(monkeypatch):
    monkeypatch.setattr(ai_providers, '_active', lambda: 'ollama')
    monkeypatch.setattr(ollama_agent, 'status', lambda: {'available':False,'model_installed':False})
    def forbidden(*args, **kwargs):
        raise AssertionError('Cloud fallback is forbidden')
    monkeypatch.setattr('openai.OpenAI', forbidden)
    result = ai_providers.generate_proposals('Close plant in Spain for two weeks', generate(), 'auto', {})
    assert result['status'] == 'error'
    assert result['provider'] == 'ollama'
    assert not result['proposals']
    assert result['errors']

def test_render_blocks_local_ollama_before_request(monkeypatch):
    monkeypatch.setenv('RENDER', 'true')
    monkeypatch.setenv('OLLAMA_BASE_URL', 'http://localhost:11434')
    def denied(*args, **kwargs):
        raise AssertionError('No loopback request on Render')
    monkeypatch.setattr(ollama_agent, 'urlopen', denied)
    with pytest.raises(ConnectionError):
        ollama_agent._request('/api/tags')

def test_ollama_backend_url_configurable(monkeypatch):
    monkeypatch.setenv('OLLAMA_BASE_URL', 'http://ollama.internal:11434')
    seen = []
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size): return b'{"models":[]}'
    monkeypatch.setattr(ollama_agent, 'urlopen', lambda request, timeout: (seen.append(request.full_url) or Response()))
    assert ollama_agent._request('/api/tags') == {'models':[]}
    assert seen == ['http://ollama.internal:11434/api/tags']

def test_invalid_structured_output_is_not_accepted(monkeypatch):
    monkeypatch.setattr(ai_providers, '_active', lambda: 'ollama')
    monkeypatch.setattr(ai_providers, '_request_model', lambda *args, **kwargs: '{"proposals":[{"category":"execute_python"}]}')
    result = ai_providers.generate_proposals('Do something', generate(), 'auto', {})
    assert result['status'] == 'error'
    assert not result['proposals']
