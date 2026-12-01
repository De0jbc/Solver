"""Planner regressions: mocked Ollama, strict validation and real HiGHS execution."""
from copy import deepcopy
import json
from types import SimpleNamespace
import pytest
from fastapi.testclient import TestClient
import app as app_module
import decision_lab
import planner_workbench
import solver
from generate_data import generate

client = TestClient(app_module.app)

@pytest.fixture
def baseline():
    return generate(periods=1)

def option(actions, ident="one"):
    return {"id": ident, "title": "Test "+ident, "actions": actions}

def capacity(plant="PLANT_ES", factor=1.2, **extra):
    return {"type":"plant_capacity","plant":plant,"factor":factor,"start_week":1,"end_week":1,**extra}

def payload(base, options, **extra):
    return {"baseline":base,"options":options,"mode":"combined","policy":"balanced",**extra}

def no_solve(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("This operation must not optimize")
    monkeypatch.setattr(solver,"optimize",denied)
    monkeypatch.setattr(decision_lab,"optimize",denied)
    monkeypatch.setattr(planner_workbench,"optimize",denied,raising=False)

def test_generation_structured_and_unexecuted(monkeypatch, baseline):
    no_solve(monkeypatch)
    frozen = deepcopy(baseline)
    response = client.post("/planner/recommendations",json={
        "question":"Suggest production, transportation and inventory options",
        "baseline":baseline,"provider":"offline"})
    assert response.status_code == 200, response.text
    answer = response.json()
    assert len(answer["recommendations"]) >= 3
    assert len(answer["capabilities"]["options"]) == 9
    assert answer["capabilities"]["max_steps"] == 8
    assert answer["capabilities"]["not_implemented"]
    for card in answer["recommendations"]:
        assert card["estimated_impact"] is None
        assert card["selected"] is False
        assert card["solver_status"] == "not_executed"
        assert card["requires_confirmation"] is True
        if card["supported"]:
            checked = client.post("/planner/validate",json=payload(baseline,[option(card["actions"],card["id"])]))
            assert checked.status_code == 200, checked.text
            assert checked.json()["valid"], checked.text
    assert baseline == frozen

ALL_ACTIONS = [
    capacity(),
    {"type":"plant_labor","plant":"PLANT_ES","delta_hours":15,"start_week":1,"end_week":1},
    {"type":"component_supply","plant":"PLANT_ES","component":"CAN","delta_quantity":200,"start_week":1,"end_week":1},
    {"type":"lane_capacity","lane_type":"inbound","source":"PLANT_ES","target":"DC_ES","factor":1.2},
    {"type":"lane_cost","lane_type":"inbound","source":"PLANT_ES","target":"DC_ES","factor":.9},
    {"type":"demand_change","market":"Spain","sku":"COLA_330","factor":1.1,"start_week":1,"end_week":1},
    {"type":"market_priority","market":"Spain","priority":5},
    {"type":"safety_stock","dc":"DC_ES","sku":"COLA_330","quantity":30},
    {"type":"opening_inventory","dc":"DC_ES","sku":"COLA_330","quantity":350},
]

@pytest.mark.parametrize("action",ALL_ACTIONS,ids=lambda action:action["type"])
def test_all_nine_actions_validate_without_solver(monkeypatch,baseline,action):
    no_solve(monkeypatch)
    frozen = deepcopy(baseline)
    checked = client.post("/planner/validate",json=payload(baseline,[option([action])]))
    assert checked.status_code == 200, checked.text
    assert checked.json()["valid"], checked.text
    assert baseline == frozen

BAD_ACTIONS = [
    capacity(plant="PLANT_UNKNOWN"),capacity(factor=True),capacity(factor="1.2"),
    capacity(factor=-1),capacity(factor=3),capacity(start_week=True),
    capacity(start_week=1.5),capacity(start_week=2,end_week=1),capacity(end_week=2),
    capacity(extra_field="not_allowed"),
    {"type":"plant_labor","plant":"PLANT_ES","delta_hours":1e8,"start_week":1,"end_week":1},
    {"type":"component_supply","plant":"PLANT_ES","component":"UNKNOWN","delta_quantity":2,"start_week":1,"end_week":1},
    {"type":"lane_capacity","lane_type":"inbound","source":"PLANT_ES","target":"DC_FR","factor":1.2},
    {"type":"lane_capacity","lane_type":"future","source":"PLANT_ES","target":"DC_ES","factor":1.2},
    {"type":"safety_stock","dc":"DC_UNKNOWN","sku":"COLA_330","quantity":30},
    {"type":"opening_inventory","dc":"DC_ES","sku":"UNKNOWN","quantity":30},
    {"type":"market_priority","market":"UNKNOWN","priority":5},
    {"type":"demand_change","market":"Spain","sku":"UNKNOWN","factor":1.2,"start_week":1,"end_week":1},
    {"type":"plant_consolidation","plant":"PLANT_ES"},
]

@pytest.mark.parametrize("action",BAD_ACTIONS)
def test_invalid_action_never_executes(monkeypatch,baseline,action):
    no_solve(monkeypatch)
    body = payload(baseline,[option([action])])
    checked = client.post("/planner/validate",json=body)
    assert checked.status_code in (200,422), checked.text
    if checked.status_code == 200:
        assert not checked.json()["valid"], checked.text
    response = client.post("/planner/simulate",json={**body,"confirmed":True})
    assert response.status_code == 422, response.text

@pytest.mark.parametrize("value",["NaN","Infinity","-Infinity"])
def test_nonfinite_parameters_rejected(monkeypatch,baseline,value):
    no_solve(monkeypatch)
    content = json.dumps(payload(baseline,[option([capacity()])])).replace('"factor": 1.2','"factor": '+value)
    checked = client.post("/planner/validate",content=content,headers={"Content-Type":"application/json"})
    assert checked.status_code in (200,422), checked.text
    if checked.status_code == 200:
        assert not checked.json()["valid"], checked.text

def test_eight_underlying_actions_limit_and_confirmation(monkeypatch,baseline):
    no_solve(monkeypatch)
    body = payload(baseline,[option([capacity()]*9)])
    checked = client.post("/planner/validate",json=body)
    assert checked.status_code == 422 or not checked.json()["valid"]
    assert client.post("/planner/simulate",json={**body,"confirmed":True}).status_code == 422
    valid = payload(baseline,[option([capacity()])])
    assert client.post("/planner/simulate",json=valid).status_code in (409,422)
    assert client.post("/planner/simulate",json={**valid,"confirmed":False}).status_code in (409,422)
    checked = client.post("/planner/validate",json=payload(baseline,[option([capacity()]),option([capacity()])]))
    assert checked.status_code == 422 or not checked.json()["valid"]

@pytest.mark.parametrize("order",[["a:0"],["a:0","a:0"],["a:0","b:9"]])
def test_order_requires_exact_permutation(monkeypatch,baseline,order):
    no_solve(monkeypatch)
    body = payload(baseline,[option([capacity()],"a"),option([capacity()],"b")],action_order=order)
    checked = client.post("/planner/validate",json=body)
    assert checked.status_code == 422 or not checked.json()["valid"]
    assert client.post("/planner/simulate",json={**body,"confirmed":True}).status_code == 422

def test_combined_order_and_independent_baseline_isolation(baseline):
    frozen,global_frozen = deepcopy(baseline),deepcopy(app_module.BASE)
    first = option([{"type":"opening_inventory","dc":"DC_ES","sku":"COLA_330","quantity":100}],"first")
    second = option([{"type":"opening_inventory","dc":"DC_ES","sku":"COLA_330","quantity":500}],"second")
    response = client.post("/planner/simulate",json=payload(baseline,[first,second],
        action_order=["second:0","first:0"],confirmed=True))
    assert response.status_code == 200, response.text
    case = response.json()["cases"][0]
    assert case["status"] == "optimal"
    assert len(case["assessment"]["steps"]) == 3
    assert case["assessment"]["steps"][1]["decision"]["quantity"] == 500
    assert case["assessment"]["scenario"]["dcs"]["DC_ES"]["opening_inventory"]["COLA_330"] == 100
    response = client.post("/planner/simulate",json=payload(baseline,[first,second],mode="independent",confirmed=True))
    assert response.status_code == 200, response.text
    run = response.json()
    assert len(run["cases"]) == 2
    for item,quantity in zip(run["cases"],[100,500]):
        assert item["status"] == "optimal"
        a = item["assessment"]
        assert len(a["steps"]) == 2
        assert a["scenario"]["dcs"]["DC_ES"]["opening_inventory"]["COLA_330"] == quantity
        for key in ("fill_rate","demand","shortage","physical_cost_eur","freight_cost_eur"):
            assert a["steps"][0]["result"][key] == run["baseline"][key]
    assert baseline == frozen
    assert app_module.BASE == global_frozen

def test_report_uses_saved_evidence_without_rerun(monkeypatch,baseline):
    response = client.post("/planner/simulate",json=payload(baseline,[option([capacity(factor=0)])],confirmed=True))
    assert response.status_code == 200, response.text
    run = response.json()
    case = run["cases"][0]
    no_solve(monkeypatch)
    def denied(*args,**kwargs):
        raise AssertionError("Reports cannot evaluate a new scenario")
    monkeypatch.setattr(planner_workbench,"evaluate",denied)
    body = {"case_id":case["id"],"provider":"offline","use_llm":False}
    response = client.post("/planner/runs/"+run["run_id"]+"/report",json=body)
    assert response.status_code == 200, response.text
    assert response.json()["evidence"]["steps"][-1]["fill_rate_pct"] == case["assessment"]["steps"][-1]["result"]["fill_rate"]
    assert response.json()["run_id"] == run["run_id"]
    assert client.post("/planner/runs/missing/report",json=body).status_code == 404
    assert client.post("/planner/runs/"+run["run_id"]+"/report",json={**body,"case_id":"missing"}).status_code == 404

def mock_card(action):
    return {"id":"llm-one","title":"A model hypothesis","category":"production","description":"Test a change.",
            "rationale":"Test the modeled effect.","actions":[action]}

def test_ollama_structured_format_and_invalid_entity(monkeypatch,baseline):
    calls = []
    def request(path,body=None,**kwargs):
        calls.append((path,body))
        content = {"planning_objective":"Improve service","recommendations":[mock_card(capacity(plant="PLANT_INVENTED"))]}
        return {"message":{"content":json.dumps(content)}}
    monkeypatch.setattr("ollama_agent._request",request)
    no_solve(monkeypatch)
    response = client.post("/planner/recommendations",json={
        "question":"Evaluate Spanish capacity","baseline":baseline,"provider":"ollama"})
    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer["mode"] == "ollama"
    assert calls[0][0] == "/api/chat"
    assert isinstance(calls[0][1]["format"],dict)
    assert calls[0][1]["stream"] is False
    card = answer["recommendations"][0]
    assert card["supported"] is False
    assert card["validation_status"] == "invalid"
    assert card["validation_errors"]
    assert card["estimated_impact"] is None


def test_auto_provider_uses_openai_structured_output_when_configured(monkeypatch,baseline):
    calls = []

    class FakeResponses:
        def create(self, **kwargs):
            calls.append(kwargs)
            bundle = planner_workbench._offline_bundle('Improve service', baseline)
            return SimpleNamespace(output_text=bundle.model_dump_json())

    monkeypatch.setenv('AI_PROVIDER', 'openai')
    monkeypatch.setenv('OPENAI_API_KEY', 'test-key-not-used')
    monkeypatch.setattr('openai.OpenAI', lambda **kwargs: SimpleNamespace(responses=FakeResponses()))
    no_solve(monkeypatch)
    response = client.post('/planner/recommendations', json={
        'question': 'Suggest options to improve service', 'baseline': baseline})

    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer['mode'] == 'openai'
    assert calls[0]['model'] == 'gpt-5-mini'
    assert calls[0]['text']['format']['type'] == 'json_schema'
    assert calls[0]['text']['format']['strict'] is True
    schema = calls[0]['text']['format']['schema']
    assert 'Action' not in schema['$defs']
    assert 'const' not in json.dumps(schema)
    assert 'oneOf' not in json.dumps(schema)
    assert calls[0]['store'] is False
    assert answer['recommendations']
    assert all(item['estimated_impact'] is None for item in answer['recommendations'])


@pytest.mark.parametrize("content",["plain text",'{"recommendations":[]}','{"planning_objective":"x","recommendations":[{"id":"x"}]}'])
def test_malformed_ollama_output_has_labeled_fallback(monkeypatch,baseline,content):
    monkeypatch.setattr("ollama_agent._request",lambda *args,**kwargs:{"message":{"content":content}})
    no_solve(monkeypatch)
    response = client.post("/planner/recommendations",json={
        "question":"Suggest feasible options","baseline":baseline,"provider":"ollama"})
    assert response.status_code == 200, response.text
    answer = response.json()
    assert answer["mode"] == "offline_fallback"
    assert answer["notice"]
    assert answer["recommendations"]
    assert all(o["estimated_impact"] is None for o in answer["recommendations"])

def test_unsupported_capability_visible_as_not_implemented(monkeypatch,baseline):
    no_solve(monkeypatch)
    response = client.post("/planner/recommendations",json={
        "question":"Create arbitrary routes, consolidate plants and schedule vehicles",
        "baseline":baseline,"provider":"offline"})
    assert response.status_code == 200, response.text
    text = json.dumps(response.json()["capabilities"]["not_implemented"]).lower()
    assert "route" in text and "vehicle" in text

def test_failed_step_retains_measured_progress_without_claiming_final_result(baseline):
    actions = [capacity(),{"type":"safety_stock","dc":"DC_ES","sku":"COLA_330","quantity":1e8}]
    response = client.post("/planner/simulate",json=payload(baseline,[option(actions)],confirmed=True))
    assert response.status_code == 200, response.text
    run = response.json()
    case = run["cases"][0]
    assert case["status"] == "failed"
    assert case["assessment"] is not None
    assert len(case["assessment"]["steps"]) == 2
    assert case["assessment"]["failed_step"]["index"] == 2
    assert client.post("/planner/runs/"+run["run_id"]+"/report",json={
        "case_id":case["id"],"provider":"offline","use_llm":False}).status_code == 409
