"""Prompt authorization/lifecycle, safe execution and CSV transaction regression tests."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import csv
import io
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import auth
import prompt_workspace as workspace
from generate_data import generate
from workspace_store import CsvStore


@pytest.fixture
def prompt_clients(tmp_path, monkeypatch, business_access_token):
    monkeypatch.setenv("WORKSPACE_DATA_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("WORKSPACE_ADMIN_USERS", "")
    monkeypatch.setattr(auth, "_LOGIN_ATTEMPTS", {})
    app = FastAPI()
    auth.install_auth(app)
    app.include_router(workspace.create_router(generate(), lambda source: {"valid": True}))
    from constraint_workbench import create_router as constraint_router
    app.include_router(constraint_router(generate(), lambda source: {"valid": True}))
    with TestClient(app, headers={"Authorization": "Bearer " + business_access_token}) as owner:
        login = owner.post("/auth/login", json={"username": "Fernando", "password": "FernandoDemo2026!"})
        assert login.status_code == 200
        with TestClient(app, headers={"Authorization": "Bearer " + login.json()["access_token"]}) as other:
            yield owner, other


def payload(**changes):
    data = {"title": "Temporary capacity reduction", "description": "Review a plant change",
            "category": "production_capacity", "prompt_text": "Reduce {{plant}} by {{percentage}}% in week {{week}}.",
            "parameters": [{"parameter_name": "plant", "data_type": "plant", "default_value": "PLANT_ES"},
                           {"parameter_name": "percentage", "data_type": "percentage", "min_value": 0, "max_value": 100},
                           {"parameter_name": "week", "data_type": "planning_period", "default_value": 1}]}
    data.update(changes)
    return data


def create(client, **changes):
    response = client.post("/api/prompts", json=payload(**changes))
    assert response.status_code == 200, response.text
    return response.json()


def test_seed_catalogue_has_25_system_prompts_and_parameter_definitions(prompt_clients):
    owner, other = prompt_clients
    rows = owner.get("/api/prompts").json()["prompts"]
    assert len(rows) >= 25
    assert {row["owner_user_id"] for row in rows} == {"system"}
    assert all(row["visibility"] == "PUBLIC" for row in rows)
    assert all(row["parameters"] for row in rows)
    assert any(not row["supported"] for row in rows)
    assert len(other.get("/api/prompts").json()["prompts"]) == len(rows)
    assert owner.put("/api/prompts/SYS-PRM-001", json=payload()).status_code == 403
    assert owner.delete("/api/prompts/SYS-PRM-001").status_code == 403


def test_private_prompt_versions_restore_archive_and_isolation(prompt_clients):
    owner, other = prompt_clients
    prompt = create(owner)
    pid = prompt["prompt_id"]
    assert prompt["owner_user_id"] == "javier.berlinches"
    assert prompt["version"] == 1
    assert other.get("/api/prompts/" + pid).status_code == 404
    response = owner.put("/api/prompts/" + pid, json=payload(title="Changed", expected_version=1))
    assert response.status_code == 200
    assert response.json()["version"] == 2
    assert owner.put("/api/prompts/" + pid, json=payload(expected_version=1)).status_code == 409
    versions = owner.get("/api/prompts/" + pid + "/versions").json()["versions"]
    assert [int(item["version"]) for item in versions] == [2, 1]
    restored = owner.post("/api/prompts/" + pid + "/restore", json={"version": 1})
    assert restored.status_code == 200, restored.text
    assert restored.json()["title"] == prompt["title"]
    assert restored.json()["version"] == 3
    assert owner.post("/api/prompts/" + pid + "/publish").json()["status"] == "ACTIVE"
    assert owner.post("/api/prompts/" + pid + "/archive").json()["status"] == "ARCHIVED"
    assert owner.post("/api/prompts/" + pid + "/restore", json={}).json()["status"] == "DRAFT"
    assert other.get("/api/prompts/" + pid + "/versions").status_code == 404


def test_parameter_detection_and_deterministic_range_entity_validation(prompt_clients):
    owner, _ = prompt_clients
    prompt = create(owner)
    pid = prompt["prompt_id"]
    assert [item["parameter_name"] for item in prompt["parameters"]] == ["plant", "percentage", "week"]
    good = owner.post("/api/prompts/" + pid + "/render", json={"parameters": {"percentage": 30}}).json()
    assert good["validation"]["valid"]
    assert good["resolved_prompt"] == "Reduce PLANT_ES by 30% in week 1."
    invalid = owner.post("/api/prompts/" + pid + "/render",
                         json={"parameters": {"plant": "NONEXISTENT", "percentage": 101, "week": 20}}).json()
    assert not invalid["validation"]["valid"]
    assert len(invalid["validation"]["errors"]) == 3
    assert owner.post("/api/prompts", json=payload(prompt_text="{{bad-name}}")).status_code == 422
    assert owner.post("/api/prompts", json=payload(parameters=[
        {"parameter_name": "plant"}, {"parameter_name": "plant"}])).status_code == 422
    assert owner.post("/api/prompts", json=payload(parameters=[
        {"parameter_name": "absent"}])).status_code == 422


def test_sharing_permission_levels_update_revoke_and_duplicate(prompt_clients, monkeypatch):
    owner, other = prompt_clients
    prompt = create(owner, visibility="SHARED")
    pid = prompt["prompt_id"]
    first = owner.post("/api/prompts/" + pid + "/shares", json={"user_id": "fernando", "permission": "VIEW"})
    assert first.status_code == 200, first.text
    share_id = first.json()["share_id"]
    assert other.get("/api/prompts/" + pid).json()["permission"] == "VIEW"
    assert other.post("/api/prompts/" + pid + "/test", json={"parameters": {"percentage": 20}}).status_code == 403
    assert other.put("/api/prompts/" + pid, json=payload(visibility="SHARED")).status_code == 403
    assert other.post("/api/prompts/" + pid + "/shares", json={"user_id": "javier.berlinches"}).status_code == 403
    copied = other.post("/api/prompts/" + pid + "/duplicate")
    assert copied.status_code == 200, copied.text
    assert copied.json()["owner_user_id"] == "fernando"
    assert copied.json()["visibility"] == "PRIVATE"
    assert owner.get("/api/prompts/" + copied.json()["prompt_id"]).status_code == 404
    edited = owner.post("/api/prompts/" + pid + "/shares", json={"user_id": "fernando", "permission": "EDIT"})
    assert edited.json()["share_id"] == share_id
    assert other.put("/api/prompts/" + pid, json=payload(visibility="SHARED", title="Shared edit")).status_code == 200
    assert other.put("/api/prompts/" + pid, json=payload(visibility="PUBLIC")).status_code == 403
    assert other.post("/api/prompts/" + pid + "/archive").status_code == 403
    assert owner.delete("/api/prompts/" + pid + "/shares/" + share_id).status_code == 200
    assert other.get("/api/prompts/" + pid).status_code == 404


@pytest.mark.parametrize("provider", ["openai", "ollama", "offline"])
def test_prompt_execution_uses_provider_and_cannot_apply_constraints(prompt_clients, monkeypatch, provider):
    owner, _ = prompt_clients
    import ai_providers
    import constraint_workbench
    calls = []

    def proposal(question, baseline, selected, user):
        calls.append((question, selected, user["username"]))
        return {"proposals": [{"category": "production_capacity"}], "provider": selected,
                "model": "mock-model", "duration_ms": 14, "errors": []}

    monkeypatch.setattr(ai_providers, "generate_proposals", proposal)
    monkeypatch.setattr(constraint_workbench, "validate_proposals", lambda proposals, base, user:
        {"proposals": proposals, "validation": [{"valid": True, "errors": []}], "valid": True})
    prompt = create(owner, status="ACTIVE")
    result = owner.post("/api/prompts/" + prompt["prompt_id"] + "/execute",
                        json={"parameters": {"percentage": 20}, "provider": provider})
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["provider"] == provider
    assert body["validation"]["valid"] and not body["applied"] and body["requires_confirmation"]
    assert len(calls) == 1
    assert calls[0][0] == "Reduce PLANT_ES by 20% in week 1."
    usage = CsvStore().read("ai_prompt_usage")
    assert usage[-1]["prompt_version"] == "1"
    assert usage[-1]["provider"] == provider
    assert CsvStore().read("constraints") == []


def test_unsupported_seed_blocked_and_provider_errors_are_visible(prompt_clients, monkeypatch):
    owner, _ = prompt_clients
    import ai_providers
    called = []
    monkeypatch.setattr(ai_providers, "generate_proposals", lambda *args:
        called.append(True) or {"errors": ["Provider unavailable"], "provider": "ollama", "duration_ms": 3})
    unsupported = owner.post("/api/prompts/SYS-PRM-010/test", json={"parameters": {"percentage": 10}})
    assert unsupported.status_code == 422
    assert not called
    prompt = create(owner)
    errored = owner.post("/api/prompts/" + prompt["prompt_id"] + "/test",
                         json={"parameters": {"percentage": 10}, "provider": "ollama"})
    assert errored.status_code == 200, errored.text
    assert errored.json()["errors"] == ["Provider unavailable"]
    assert not errored.json()["validation"]["valid"]
    assert CsvStore().read("ai_prompt_usage")[-1]["status"] == "ERROR"


def test_favorite_rating_search_use_and_dashboard(prompt_clients):
    owner, other = prompt_clients
    prompt = create(owner, visibility="PUBLIC", status="ACTIVE")
    pid = prompt["prompt_id"]
    assert other.post("/api/prompts/" + pid + "/favorite", json={"favorite": True}).status_code == 200
    assert other.post("/api/prompts/" + pid + "/rating", json={"rating": 5}).status_code == 200
    assert owner.post("/api/prompts/" + pid + "/rating", json={"rating": 3}).status_code == 200
    favorites = other.get("/api/prompts?view=favorites").json()["prompts"]
    assert [row["prompt_id"] for row in favorites] == [pid]
    assert favorites[0]["rating"] == 4
    used = other.post("/api/prompts/" + pid + "/use", json={"parameters": {"percentage": 25}})
    assert used.json()["destination"] == "assistant"
    recent = other.get("/api/prompts?view=recent").json()
    assert [row["prompt_id"] for row in recent["prompts"]] == [pid]
    assert recent["dashboard"]["total_executions"] == 0
    assert owner.get("/api/prompts?view=mine&search=temporary").json()["prompts"][0]["prompt_id"] == pid


def test_csv_import_preview_confirmation_duplicates_and_safe_authorized_export(prompt_clients):
    owner, other = prompt_clients
    private = create(owner, title="=SUM(1,2)")
    template = owner.get("/api/prompts/template", headers={"Accept": "application/json"}).json()["content"]
    before = len(CsvStore().read("ai_prompts"))
    preview = owner.post("/api/prompts/import", json={"content": template}).json()
    assert preview["valid"] and preview["count"] == 1 and not preview["confirmed"]
    assert len(CsvStore().read("ai_prompts")) == before
    imported = owner.post("/api/prompts/import", json={"content": template, "confirmed": True}).json()
    assert len(imported["imported"]) == 1
    owned = owner.get("/api/prompts/" + imported["imported"][0]).json()
    assert owned["visibility"] == "PRIVATE" and owned["status"] == "DRAFT"
    exported = owner.get("/api/prompts/export?ids=" + private["prompt_id"])
    assert exported.status_code == 200
    row = list(csv.DictReader(io.StringIO(exported.text)))[0]
    assert row["title"] == "'=SUM(1,2)"
    assert json.loads(row["parameters"])[0]["parameter_name"] == "plant"
    assert other.get("/api/prompts/export?ids=" + private["prompt_id"]).status_code == 404
    public_export = other.get("/api/prompts/export").text
    assert private["prompt_id"] not in public_export
    assert "password_hash" not in public_export and "OPENAI_API_KEY" not in public_export
    duplicate = owner.post("/api/prompts/import", json={"content": exported.text}).json()
    assert not duplicate["valid"] and "Duplicate" in duplicate["errors"][0]["message"]


def test_playground_is_unsaved_and_invalid_parameters_never_call_provider(prompt_clients, monkeypatch):
    owner, _ = prompt_clients
    import ai_providers
    calls = []
    monkeypatch.setattr(ai_providers, "generate_text", lambda *args, **kwargs:
        calls.append(args[0]) or {"response": "Review measured evidence.", "provider": "offline", "errors": []})
    response = owner.post("/api/prompts/playground", json={"prompt_text": "Explain {{topic}}",
        "parameters": {"topic": "service"}, "output_type": "text", "provider": "offline"})
    assert response.status_code == 200, response.text
    assert response.json()["response"] == "Review measured evidence."
    assert response.json()["applied"] is False
    assert not CsvStore().read("ai_prompt_usage")
    assert len(calls) == 1
    invalid = owner.post("/api/prompts/playground", json={"prompt_text": "Explain {{topic}}",
        "parameters": {}, "output_type": "text", "provider": "offline"})
    assert invalid.status_code == 422 and len(calls) == 1


def test_csv_store_atomic_related_tables_rollback_and_concurrency(tmp_path):
    store = CsvStore(tmp_path / "store")
    with store.transaction() as tx:
        tx.rows("a").append({"id": "initial", "quoted": 'A,\n"B"'})
        tx.rows("b").append({"foreign_id": "initial"})
    assert store.read("a")[0]["quoted"] == 'A,\n"B"'
    with pytest.raises(RuntimeError):
        with store.transaction() as tx:
            tx.rows("a").append({"id": "aborted"})
            raise RuntimeError("Simulated failure")
    assert len(store.read("a")) == 1

    def append(index):
        other = CsvStore(store.directory)
        with other.transaction() as tx:
            tx.rows("a").append({"id": str(index), "new_field": "UTF-8 España"})
            tx.rows("b").append({"foreign_id": str(index)})

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(append, range(16)))
    assert len(store.read("a")) == len(store.read("b")) == 17
    assert {row["id"] for row in store.read("a")} == {row["foreign_id"] for row in store.read("b")}
    assert store.read("a")[-1]["new_field"] == "UTF-8 España"
    assert (store.directory / "manifest.json").is_file()
    assert len(list((store.directory / ".generations").glob("*/a.csv"))) == 17
    assert not (store.directory / "a.csv").exists()
    with pytest.raises(ValueError):
        store.read("../users")


def test_csv_manifest_failure_keeps_previous_generation(tmp_path, monkeypatch):
    import workspace_store
    store = CsvStore(tmp_path / "store")
    with store.transaction() as tx:
        tx.rows("one").append({"id": "old"})
        tx.rows("two").append({"id": "old"})
    actual_replace = workspace_store.os.replace

    def fail_manifest(source, destination):
        if Path(destination).name == "manifest.json":
            raise OSError("Simulated crash before commit")
        return actual_replace(source, destination)

    monkeypatch.setattr(workspace_store.os, "replace", fail_manifest)
    with pytest.raises(OSError):
        with store.transaction() as tx:
            tx.replace("one", [{"id": "new"}])
            tx.replace("two", [{"id": "new"}])
    assert store.read("one") == store.read("two") == [{"id": "old"}]


def test_csv_cross_process_updates_do_not_lose_related_rows(tmp_path):
    import subprocess
    import sys
    directory = tmp_path / "process-store"
    code = (
        "import sys; sys.path.insert(0,sys.argv[1]); from workspace_store import CsvStore\n"
        "store=CsvStore(sys.argv[2])\n"
        "for index in range(4):\n"
        " with store.transaction() as tx:\n"
        "  key=sys.argv[3]+'-'+str(index)\n"
        "  tx.rows('left').append({'id':key})\n"
        "  tx.rows('right').append({'foreign_id':key})\n"
    )
    processes = [subprocess.Popen([sys.executable, "-c", code, str(Path(__file__).parent),
                                   str(directory), str(worker)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                 for worker in range(3)]
    for process in processes:
        output, error = process.communicate(timeout=90)
        assert process.returncode == 0, (output, error)
    rows = CsvStore(directory).read_many(["left", "right"])
    assert len(rows["left"]) == len(rows["right"]) == 12
    assert {row["id"] for row in rows["left"]} == {row["foreign_id"] for row in rows["right"]}


def test_public_drafts_archived_tests_and_view_reuse_are_protected(prompt_clients):
    owner, other = prompt_clients
    public = create(owner, visibility="PUBLIC")
    pid = public["prompt_id"]
    assert other.get("/api/prompts/" + pid).status_code == 404
    assert pid not in {row["prompt_id"] for row in other.get("/api/prompts").json()["prompts"]}
    assert owner.post("/api/prompts/" + pid + "/archive").status_code == 200
    assert owner.post("/api/prompts/" + pid + "/test", json={"parameters": {"percentage": 10}}).status_code == 409
    assert owner.post("/api/prompts/" + pid + "/execute", json={"parameters": {"percentage": 10}}).status_code == 409
    shared = create(owner, visibility="SHARED", status="ACTIVE")
    sid = shared["prompt_id"]
    assert owner.post("/api/prompts/" + sid + "/shares", json={"user_id": "fernando", "permission": "VIEW"}).status_code == 200
    assert other.post("/api/prompts/" + sid + "/use", json={"parameters": {"percentage": 10}}).status_code == 403
    assert owner.post("/api/prompts", json=payload(parameters=[
        {"parameter_name": "plant", "default_value": {"unexpected": "object"}}])).status_code == 422


@pytest.mark.parametrize("malformed", ['["bad"]', '{}', 'null', '[1]'])
def test_malformed_csv_parameter_shapes_are_preview_errors(prompt_clients, malformed):
    owner, _ = prompt_clients
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["title", "prompt_text", "parameters"])
    writer.writeheader()
    writer.writerow({"title": "Bad import", "prompt_text": "Explain {{topic}}", "parameters": malformed})
    assert owner.get("/api/prompts").status_code == 200
    before = len(CsvStore().read("ai_prompts"))
    result = owner.post("/api/prompts/import", json={"content": stream.getvalue(), "confirmed": True})
    assert result.status_code == 200, result.text
    assert not result.json()["valid"] and result.json()["errors"]
    assert len(CsvStore().read("ai_prompts")) == before


def test_selected_scenario_horizon_master_ids_and_authorization(prompt_clients, monkeypatch):
    owner, other = prompt_clients
    import ai_providers
    source = generate(periods=8)
    saved = owner.post("/api/constraints/scenarios", json={"name": "Eight-week baseline", "baseline": source})
    assert saved.status_code == 200, saved.text
    scenario_id = saved.json()["scenario_id"]
    prompt = create(owner, visibility="PUBLIC", status="ACTIVE")
    pid = prompt["prompt_id"]
    body = {"parameters": {"percentage": 20, "week": 7}, "scenario_id": scenario_id, "provider": "offline"}
    seen = []
    monkeypatch.setattr(ai_providers, "generate_proposals", lambda question, baseline, provider, user:
        seen.append(baseline) or {"proposals": [], "provider": provider, "errors": []})
    rendered = owner.post("/api/prompts/" + pid + "/render", json=body)
    assert rendered.json()["validation"]["valid"]
    assert not owner.post("/api/prompts/" + pid + "/render",
                          json={"parameters": body["parameters"]}).json()["validation"]["valid"]
    assert owner.post("/api/prompts/" + pid + "/test", json=body).status_code == 200
    assert owner.post("/api/prompts/" + pid + "/execute", json=body).status_code == 200
    assert owner.post("/api/prompts/" + pid + "/use", json=body).status_code == 200
    standalone = {"prompt_text": "Explain week {{week}}", "parameter_definitions": [
        {"parameter_name": "week", "data_type": "planning_period"}],
        "parameters": {"week": 8}, "scenario_id": scenario_id, "provider": "offline"}
    assert owner.post("/api/prompts/playground", json=standalone).status_code == 200
    assert all(base["periods"] == 8 for base in seen)
    masters = owner.get("/api/prompts/options?scenario_id=" + scenario_id).json()["master_data"]
    assert len(masters["planning_period"]) == 8
    assert masters["lane"][0]["id"] == "PLANT_ES::DC_ES"
    for action in ("render", "test", "execute", "use"):
        denied = other.post("/api/prompts/" + pid + "/" + action, json=body)
        assert denied.status_code == 404, (action, denied.text)
    assert other.post("/api/prompts/playground", json=standalone).status_code == 404
    assert other.get("/api/prompts/options?scenario_id=" + scenario_id).status_code == 404
    assert owner.post("/api/prompts/" + pid + "/test", json={**body, "scenario_id": "missing"}).status_code == 404


def test_text_prompts_receive_only_owner_visible_executed_metrics(prompt_clients, monkeypatch):
    owner, other = prompt_clients
    import ai_providers
    saved = owner.post("/api/constraints/scenarios", json={"name": "Measured scenario"})
    assert saved.status_code == 200, saved.text
    scenario_id = saved.json()["scenario_id"]
    prompt = create(owner, prompt_text="Summarize the measured scenario.", parameters=[],
                    output_type="text", category="executive_summary", visibility="PUBLIC", status="ACTIVE")
    contexts = []
    monkeypatch.setattr(ai_providers, "generate_text", lambda *args, **kwargs:
        contexts.append(kwargs["context"]) or {"response": "Measured review.", "provider": "offline", "errors": []})
    body = {"parameters": {}, "provider": "offline", "scenario_id": scenario_id}
    assert owner.post("/api/prompts/" + prompt["prompt_id"] + "/test", json=body).status_code == 200
    assert contexts[-1]["executed_evidence"]["available"] is False
    executed = owner.post("/api/constraints/run", json={"scenario_id": scenario_id})
    assert executed.status_code == 200, executed.text
    assert owner.post("/api/prompts/" + prompt["prompt_id"] + "/test", json=body).status_code == 200
    evidence = contexts[-1]["executed_evidence"]
    assert evidence["available"] is True
    assert evidence["execution_id"] == executed.json()["execution_id"]
    assert evidence["metrics"]["fill_rate"] == executed.json()["result"]["fill_rate"]
    assert evidence["otif"]["available"] is False
    assert "flows" not in json.dumps(contexts[-1]) and "plants" not in json.dumps(contexts[-1])
    assert other.post("/api/prompts/" + prompt["prompt_id"] + "/test", json=body).status_code == 404
    assert evidence["stale"] is False
    changed = owner.post("/api/constraints", json={"scenario_id": scenario_id,
        "category": "production_capacity", "entity_type": "plant", "entity_ids": ["PLANT_ES"],
        "sku_ids": ["COLA_330"], "operation": "reduce_percent", "value": 20, "unit": "percent",
        "weeks": [1], "classification": "hard"})
    assert changed.status_code == 200, changed.text
    assert owner.post("/api/prompts/" + prompt["prompt_id"] + "/test", json=body).status_code == 200
    assert contexts[-1]["executed_evidence"]["stale"] is True


def test_relative_storage_environment_is_resolved_against_repository_root(tmp_path, monkeypatch):
    from workspace_store import ROOT
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("WORKSPACE_DATA_DIR", "data/workspace-relative-test")
    assert CsvStore().directory == (ROOT / "data" / "workspace-relative-test").resolve()
    assert CsvStore("explicit-relative").directory == (tmp_path / "explicit-relative").resolve()


def test_administrator_cannot_read_other_private_prompts_but_can_maintain_system_seeds(prompt_clients, monkeypatch):
    owner, other = prompt_clients
    private = create(other, title="Fernando private prompt")
    monkeypatch.setenv("WORKSPACE_ADMIN_USERS", "Javier.Berlinches")
    pid = private["prompt_id"]
    assert owner.get("/api/prompts/" + pid).status_code == 404
    assert owner.get("/api/prompts/export?ids=" + pid).status_code == 404
    assert pid not in {row["prompt_id"] for row in owner.get("/api/prompts").json()["prompts"]}
    assert owner.delete("/api/prompts/" + pid).status_code == 404
    maintained = owner.put("/api/prompts/SYS-PRM-001",
                           json=payload(title="Maintained system prompt", visibility="PUBLIC", status="ACTIVE"))
    assert maintained.status_code == 200, maintained.text
    assert maintained.json()["owner_user_id"] == "system"
    assert maintained.json()["version"] == 2
