"""PPTX report contract tests using stored, executed solver evidence."""
from base64 import b64decode
from copy import deepcopy
from io import BytesIO
import re
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
import app as app_module
import decision_lab
import planner_workbench
import solver

client = TestClient(app_module.app)
MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

@pytest.fixture(scope="module")
def executed_run():
    base = deepcopy(app_module.BASE)
    base["periods"] = 1
    for data in base["plants"].values():
        data["capacity"] = data["capacity"][:1]
        data["labor_hours"] = data["labor_hours"][:1]
        for component in data["components"]:
            data["components"][component] = data["components"][component][:1]
    for by_sku in base["demand"].values():
        for sku in by_sku:
            by_sku[sku] = by_sku[sku][:1]
    actions = [{"type":"plant_capacity","plant":plant,"factor":0,"start_week":1,"end_week":1}
               for plant in base["plants"]]
    actions += [
        {"type":"opening_inventory","dc":"DC_ES","sku":"COLA_330","quantity":350},
        {"type":"market_priority","market":"Spain","priority":8},
    ]
    assert len(actions) == 8
    response = client.post("/planner/simulate",json={
        "baseline":base,"mode":"combined","policy":"balanced","confirmed":True,
        "options":[{"id":"stress","title":"Shutdown resilience "+("extended review "*8)[:130],"actions":actions}]})
    assert response.status_code == 200,response.text
    run = response.json()
    assert run["cases"][0]["status"] == "optimal"
    assert len(run["cases"][0]["assessment"]["steps"]) == 9
    return run

def request_report(run,**extra):
    return client.post("/planner/runs/"+run["run_id"]+"/report",json={
        "case_id":run["cases"][0]["id"],"provider":"offline","use_llm":False,**extra})

def read_presentation(result):
    assert result["format"] == "pptx"
    artifact = result["presentation"]
    assert artifact["filename"].lower().endswith(".pptx")
    assert artifact["mime_type"] == MIME
    raw = b64decode(artifact["content_base64"],validate=True)
    with ZipFile(BytesIO(raw)) as archive:
        assert archive.testzip() is None
        assert "[Content_Types].xml" in archive.namelist()
        assert "ppt/presentation.xml" in archive.namelist()
        slides = [p for p in archive.namelist() if re.fullmatch(r"ppt/slides/slide[0-9]+\.xml",p)]
        assert len(slides) == artifact["slide_count"]
    deck = Presentation(BytesIO(raw))
    assert 1 <= len(deck.slides) <= 9
    assert len(deck.slides) == artifact["slide_count"]
    return deck

def visible_text(deck):
    parts = []
    for slide in deck.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
            if shape.has_table:
                parts.extend(cell.text for row in shape.table.rows for cell in row.cells)
    return "\n".join(parts)

def note_text(deck):
    return "\n".join(slide.notes_slide.notes_text_frame.text for slide in deck.slides)

def numbers(text):
    return [float(token.replace(",","")) for token in re.findall(r"[-+]?\d[\d,]*(?:\.\d+)?",text)]

def contains_number(values,expected):
    return any(value == pytest.approx(expected,abs=.011) for value in values)

def forbid_solver(monkeypatch):
    def denied(*args,**kwargs):
        raise AssertionError("A saved-run report must not run or evaluate the solver")
    monkeypatch.setattr(solver,"optimize",denied)
    monkeypatch.setattr(decision_lab,"optimize",denied)
    monkeypatch.setattr(planner_workbench,"optimize",denied)
    monkeypatch.setattr(planner_workbench,"evaluate",denied)

def test_saved_run_pptx_is_editable_and_contains_measured_evidence(monkeypatch,executed_run):
    forbid_solver(monkeypatch)
    response = request_report(executed_run,format="pptx")
    assert response.status_code == 200,response.text
    result = response.json()
    deck = read_presentation(result)
    text = visible_text(deck)
    provenance = text+"\n"+note_text(deck)
    assert result["run_id"] == executed_run["run_id"]
    assert result["case_id"] == executed_run["cases"][0]["id"]
    assert executed_run["run_id"] in provenance
    assert executed_run["cases"][0]["id"] in provenance
    assert executed_run["created_at"] in provenance
    assert "synthetic" in provenance.lower()
    assert "physical" in text.lower()
    assert "freight" in text.lower()
    assert "OTIF" in provenance
    assert sum(shape.has_text_frame for slide in deck.slides for shape in slide.shapes) > len(deck.slides)
    assert any(shape.has_table for slide in deck.slides for shape in slide.shapes)
    measured = numbers(text)
    steps = result["evidence"]["steps"]
    for step in (steps[0],steps[-1]):
        for key in ("fill_rate_pct","shortage_cases","physical_cost_eur","freight_cost_eur"):
            assert contains_number(measured,step[key]),(key,step[key],text)
    assessment = executed_run["cases"][0]["assessment"]
    assert result["evidence"]["steps"][-1]["fill_rate_pct"] == assessment["steps"][-1]["result"]["fill_rate"]
    # Native chart series must use the exact executed step progression.
    charts = [shape.chart for slide in deck.slides for shape in slide.shapes if shape.has_chart]
    assert len(charts) >= 2
    series = [list(item.values) for chart in charts for item in chart.series]
    for key in ("fill_rate_pct","physical_cost_eur"):
        expected = [step[key] for step in steps]
        assert any(values == pytest.approx(expected) for values in series),(key,series)
    assert "PLANT_ES" in provenance
    assert "DC_ES" in provenance
    assert "COLA_330" in provenance
    assert "Spain" in text
    assert "350" in provenance
    assert "start_week" in provenance and "end_week" in provenance

def test_pptx_report_preserves_source_markdown_and_default_format(monkeypatch,executed_run):
    forbid_solver(monkeypatch)
    markdown = request_report(executed_run)
    assert markdown.status_code == 200,markdown.text
    assert markdown.json()["format"] == "markdown"
    assert "presentation" not in markdown.json()
    assert markdown.json()["report"]
    pptx = request_report(executed_run,format="pptx")
    assert pptx.status_code == 200,pptx.text
    assert pptx.json()["evidence"] == markdown.json()["evidence"]
    assert "# European Supply Planning Scenario Report" in pptx.json()["report"]

def test_max_actions_and_long_text_stay_inside_slide_bounds(executed_run):
    from powerpoint_report import create_powerpoint_report
    response = request_report(executed_run)
    assert response.status_code == 200,response.text
    source = response.json()
    marker = "A deliberately long intervention label requiring a bounded presentation layout. "*5
    source["evidence"]["steps"][1]["label"] = marker
    source["report"] += "\n\n## AI qualitative interpretation\n\n"+("Review the measured trade-off with the planning team. "*150)
    result = create_powerpoint_report(source)
    assert result["report"] == source["report"]
    assert result["evidence"] == source["evidence"]
    deck = read_presentation(result)
    assert marker in note_text(deck)
    assert len(source["evidence"]["steps"]) == 9
    for slide in deck.slides:
        for shape in slide.shapes:
            assert shape.left >= -2
            assert shape.top >= -2
            assert shape.left+shape.width <= deck.slide_width+2
            assert shape.top+shape.height <= deck.slide_height+2

def test_zero_change_scenario_report_supports_pptx():
    response = client.post("/reports/scenario",json={
        "decisions":[],"provider":"offline","use_llm":False,"format":"pptx"})
    assert response.status_code == 200,response.text
    result = response.json()
    deck = read_presentation(result)
    assert len(result["evidence"]["steps"]) == 1
    assert all(value == 0 for value in result["evidence"]["total_delta"].values())
    assert contains_number(numbers(visible_text(deck)),result["evidence"]["steps"][0]["fill_rate_pct"])

@pytest.mark.parametrize("bad_format",["pdf","docx","PPTX",None])
def test_report_format_rejects_unsupported_values(executed_run,bad_format):
    assert request_report(executed_run,format=bad_format).status_code == 422
    response = client.post("/reports/scenario",json={
        "decisions":[],"provider":"offline","use_llm":False,"format":bad_format})
    assert response.status_code == 422,response.text

def test_saved_run_pptx_refuses_unknown_case_and_expired_run(monkeypatch,executed_run):
    forbid_solver(monkeypatch)
    body = {"case_id":"combined","provider":"offline","use_llm":False,"format":"pptx"}
    assert client.post("/planner/runs/not-a-run/report",json=body).status_code == 404
    assert request_report(executed_run,case_id="not-a-case",format="pptx").status_code == 404
    with planner_workbench._RUN_LOCK:
        stored = planner_workbench._RUNS[executed_run["run_id"]]
        monkeypatch.setitem(planner_workbench._RUNS,executed_run["run_id"],
                            (planner_workbench.monotonic()-planner_workbench.RUN_TTL_SECONDS-1,stored[1]))
    assert request_report(executed_run,format="pptx").status_code == 404

def test_failed_solver_case_cannot_export_pptx():
    response = client.post("/planner/simulate",json={
        "confirmed":True,"mode":"combined","options":[{
            "id":"infeasible","title":"Infeasible stock target",
            "actions":[{"type":"safety_stock","dc":"DC_ES","sku":"COLA_330","quantity":100000000}]}]})
    assert response.status_code == 200,response.text
    run = response.json()
    assert run["cases"][0]["status"] == "failed"
    assert request_report(run,format="pptx").status_code == 409
