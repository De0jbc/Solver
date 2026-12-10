"""Reproducible Academy inputs, real mathematical evidence and safe scenario isolation."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path

import pytest

from generate_data import generate
from solver import optimize

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "backend" / "static" / "help" / "samples"
CHAPTERS = ROOT / "backend" / "static" / "help" / "content" / "chapters"
OWN_CHAPTERS = ("01-introduction", "02-quick-start", "03-master-data", "04-data-validation",
                "05-demand-planning", "06-supply-planning", "07-production-capacity",
                "08-inventory", "09-objectives-constraints", "10-running-solver", "15-case-study")
spec = importlib.util.spec_from_file_location("academy_training_case", SAMPLES / "training_case.py")
training = importlib.util.module_from_spec(spec)
spec.loader.exec_module(training)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def executed():
    before, after = training.build_baseline(), training.build_alternative()
    training.validate(before)
    training.validate(after)
    return optimize(before, "balanced"), optimize(after, "balanced")


def test_downloaded_training_inputs_are_deterministic_and_complete():
    before = read_json(SAMPLES / "training-baseline.json")
    after = read_json(SAMPLES / "training-alternative.json")
    assert before == training.build_baseline()
    assert after == training.build_alternative()
    assert before["periods"] == after["periods"] == 8
    assert len(before["plants"]) == 3 and len(before["dcs"]) == 5 and len(before["skus"]) == 20
    lines = {row["line_id"] for plant in before["line_capabilities"].values()
             for options in plant.values() for row in options}
    suppliers = {row["supplier_id"] for row in before["supplier_sources"]}
    assert len(lines) == 6 and len(suppliers) == 3
    assert before["metadata"]["synthetic_only"] is True
    assert all(len(values) == 8 for market in before["demand"].values() for values in market.values())
    assert all(0 <= value <= 1 for value in before["market_service_targets"].values())


def test_alternative_changes_only_the_documented_hypotheses_without_mutating_reference():
    baseline = training.build_baseline()
    unchanged = deepcopy(baseline)
    alternative = training.build_alternative(baseline)
    assert baseline == unchanged
    for market in training.MARKETS:
        for index in range(8):
            expected = round(baseline["demand"][market][training.SKUS[0]][index] *
                             (1.3 if 2 <= index < 6 else 1), 2)
            assert alternative["demand"][market][training.SKUS[0]][index] == expected
        for sku in training.SKUS[1:]:
            assert alternative["demand"][market][sku] == baseline["demand"][market][sku]
    assert alternative["plants"][training.PLANTS[2]]["labor_hours"] == [650, 650, 850, 850, 850, 850, 650, 650]
    for key in ("dcs", "inbound_lanes", "outbound_lanes", "supplier_sources", "storage_capacity",
                "market_service_targets", "line_capabilities"):
        assert alternative[key] == baseline[key]


def test_real_solver_results_match_published_training_evidence(executed):
    recorded = read_json(SAMPLES / "training-results.json")
    before, after = executed
    for name, result in (("baseline", before), ("alternative", after)):
        assert result["status"] == "optimal"
        assert result["solver_engine"] == "scipy_highs_milp"
        assert result["model_stats"]["integer_variables"] > 0
        for key in ("fill_rate", "shortage", "demand", "fulfilled", "physical_cost_eur",
                    "procurement_cost_eur", "production_cost_eur", "freight_cost_eur"):
            assert result[key] == pytest.approx(recorded[name][key], abs=0.05)
    assert after["fulfilled"] - before["fulfilled"] == pytest.approx(800, abs=0.01)
    assert after["shortage"] < before["shortage"]
    assert after["physical_cost_eur"] > before["physical_cost_eur"]
    assert after["fill_rate"] - before["fill_rate"] == pytest.approx(recorded["delta"]["fill_rate"], abs=0.01)
    assert "REFERENCE_ONLY" in (SAMPLES / "supplier-lead-times.csv").read_text(encoding="utf-8")


def test_training_result_reconciles_flow_labor_stock_and_market_targets(executed):
    for source, result in zip((training.build_baseline(), training.build_alternative()), executed):
        assert result["demand"] == pytest.approx(result["fulfilled"] + result["shortage"])
        assert min(row["fill_rate"] for row in result["service_by_market"].values()) >= 89.99
        assert max(row["utilization_percent"] for row in result["labor_utilization"].values()) <= 100.01
        for dc, stock in result["closing_inventory"].items():
            for sku, quantity in stock.items():
                assert quantity + 0.01 >= source["dcs"][dc]["safety_stock"][sku]
            assert sum(stock[sku] * source["storage_volume_by_sku"][sku] for sku in stock) <= source["storage_capacity"][dc] + 0.01
        line_total = sum(row["quantity"] for row in result["production_by_line"])
        produced = sum(row["production"] for row in result["weekly_summary"])
        assert line_total == pytest.approx(produced, abs=0.1)
        assert result["sourcing_decisions"]
        assert sum(sum(row.values()) for row in result["closing_inventory"].values()) == pytest.approx(500, abs=0.01)


def test_training_scenario_creation_is_owned_separate_and_does_not_execute(tmp_path, monkeypatch, authenticated_client):
    monkeypatch.setenv("WORKSPACE_DATA_DIR", str(tmp_path / "training-workspace"))
    from workspace_store import CsvStore
    original = generate()
    saved = authenticated_client.post("/api/constraints/scenarios",
        json={"name": "Existing planner reference", "baseline": original, "constraint_ids": []})
    assert saved.status_code == 200, saved.text
    original_id = saved.json()["id"]
    created = authenticated_client.post("/api/constraints/scenarios",
        json={"name": "Academy isolated baseline", "baseline": training.build_baseline(), "constraint_ids": []})
    assert created.status_code == 200, created.text
    assert created.json()["id"] != original_id
    original_after = authenticated_client.get("/api/constraints/scenarios/" + original_id)
    assert original_after.json()["baseline"] == original
    loaded = authenticated_client.get("/api/constraints/scenarios/" + created.json()["id"]).json()
    assert loaded["baseline"]["periods"] == 8 and len(loaded["baseline"]["skus"]) == 20
    assert not CsvStore().read("ui_executions")
    assert not any(row["action"].startswith("RUN") for row in CsvStore().read("constraint_audit"))


def test_chapters_have_substantial_sections_valid_quizzes_and_internal_owned_links():
    chapters = [read_json(CHAPTERS / (name + ".json")) for name in OWN_CHAPTERS]
    sections = {chapter["id"]: {section["id"] for section in chapter["sections"]} for chapter in chapters}
    assert len(chapters) == 11 and len(set(chapter["id"] for chapter in chapters)) == 11
    for chapter in chapters:
        assert len(chapter["sections"]) >= 3
        assert chapter["summary"] and chapter["minutes"] > 0
        assert len(sections[chapter["id"]]) == len(chapter["sections"])
        for section in chapter["sections"]:
            for key in ("id", "title", "what", "why", "when", "example", "interpretation", "decision"):
                assert isinstance(section[key], str) and section[key].strip()
            assert len(section["steps"]) >= 3 and len(section["mistakes"]) >= 2
            assert len(section["what"]) >= 70 and len(section["interpretation"]) >= 70
            for related in section["related"]:
                assert related["chapter"] in sections
                assert related["section"] in sections[related["chapter"]]
            for table in section.get("tables", []):
                assert table["headers"] and table["rows"]
                assert all(len(row) == len(table["headers"]) for row in table["rows"])
            if "quiz" in section:
                quiz = section["quiz"]
                assert len(quiz["options"]) >= 2 and 0 <= quiz["answer"] < len(quiz["options"])
                assert quiz["explanation"]
    case = next(chapter for chapter in chapters if chapter["id"] == "case-study")
    text = json.dumps(case)
    assert "92.91" in text and "95.94" in text and "72,493.14" in text
    assert "Active Scenarios" in text
    assert "Supplier order lead times" in text


def test_support_limits_are_explicit_in_master_data_and_training_material():
    master = read_json(CHAPTERS / "03-master-data.json")
    text = json.dumps(master).casefold()
    for concept in ("otif", "shelf", "allergen", "customer orders", "minimum_order_quantity",
                    "plant_sku_capacity", "storage_capacity", "supplier_material_capacity"):
        assert concept in text
    evidence = read_json(SAMPLES / "training-results.json")
    limitations = " ".join(evidence["limitations"]).casefold()
    assert "supplier lead" in limitations and "not modeled" in limitations
    assert "line-wide shared capacity" in limitations
    assert not any("api_key" in value.casefold() or "password" in value.casefold()
                   for value in (SAMPLES / "README.txt").read_text(encoding="utf-8").splitlines())
