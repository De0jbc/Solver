"""Authenticated UI orchestration over existing planning services.

This module owns navigation context and user drafts, never mathematical rows.
Executed evidence comes only from injected backend services, not client KPIs.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from math import isfinite
from time import perf_counter
from typing import Any, Literal
from uuid import uuid4
import json

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from auth import get_current_user
from constraint_workbench import baseline_id, validate_proposals
from generate_data import generate
from master_data_scenario import build_test_scenario
from planner_workbench import _source, _action
from workspace_access import user_id, is_admin, require_admin
from workspace_store import CsvStore, ROOT

POLICIES = ("balanced", "service_first", "cost_first")
LANGUAGES = ("en", "es", "ca")
ACTIVITIES = {"navigation", "scenario_changed", "data_imported", "data_validation_failed",
              "report_generated", "report_downloaded", "planning_saved", "approval_requested",
              "preferences_changed"}
TABLE_CONTEXT = "ui_contexts"
TABLE_EVENTS = "ui_events"
TABLE_EXECUTIONS = "ui_executions"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _id(prefix):
    return prefix + "-" + uuid4().hex


def _dump(value, limit=2_000_000):
    try:
        result = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, "Planning data must contain finite JSON values") from exc
    if len(result.encode("utf-8")) > limit:
        raise HTTPException(413, "Planning payload exceeds its supported size")
    return result


def _parse(value, default=None):
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _policy(value):
    if value not in POLICIES:
        raise HTTPException(422, "Unknown optimization policy")
    return value


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ContextInput(StrictModel):
    company: str | None = Field(default=None, min_length=1, max_length=120)
    industry: str | None = Field(default=None, min_length=1, max_length=100)
    dataset_id: str | None = Field(default=None, max_length=60)
    scenario_id: str | None = Field(default=None, max_length=100)
    horizon: int | None = Field(default=None, ge=1, le=52)
    granularity: Literal["weekly"] | None = None
    selected_plants: list[str] | None = Field(default=None, max_length=500)
    policy: str | None = None
    language: Literal["en", "es", "ca"] | None = None
    scenario: dict | None = None
    expected_version: int | None = Field(default=None, ge=1)


class DatasetInput(StrictModel):
    horizon: int | None = Field(default=None, ge=1, le=52)
    periods: int | None = Field(default=None, ge=1, le=52)
    sku_count: int = Field(default=2, ge=1, le=8)
    plant_count: int = Field(default=3, ge=1, le=8)
    dc_count: int = Field(default=3, ge=1, le=8)
    market_count: int = Field(default=4, ge=1, le=8)
    expected_version: int | None = Field(default=None, ge=1)


class ExecuteInput(StrictModel):
    scenario: dict | None = None
    policy: str | None = None
    context: dict | None = None
    expected_version: int | None = Field(default=None, ge=1)
    prompt_id: str | None = Field(default=None, max_length=100)
    prompt_version: int | None = Field(default=None, ge=1)
    channel: Literal["one_click", "text", "voice", "template"] = "one_click"
    instruction: str = Field(default="", max_length=1200)


class EventInput(StrictModel):
    type: str = Field(max_length=60)
    workspace: str = Field(default="", max_length=100)
    message: str = Field(default="", max_length=500)
    reference_id: str = Field(default="", max_length=100)


class SessionInput(StrictModel):
    id: str | None = Field(default=None, max_length=100)
    name: str = Field(default="Planning session", min_length=1, max_length=160)
    workspace: str = Field(default="planning", max_length=80)
    step: int = Field(default=0, ge=0, le=7)
    mode: Literal["standard", "ai"] = "standard"
    policy: str | None = None
    scenario_id: str | None = Field(default=None, max_length=100)
    configuration: dict = Field(default_factory=dict)
    scenario: dict | None = None
    expected_version: int | None = Field(default=None, ge=1)


class SequenceInput(StrictModel):
    id: str | None = Field(default=None, max_length=100)
    name: str = Field(min_length=1, max_length=160)
    decisions: list[dict] = Field(default_factory=list, max_length=8)
    enabled: list[bool] | None = Field(default=None, max_length=8)
    policy: str = "balanced"
    baseline_id: str | None = Field(default=None, max_length=100)
    baseline: dict | None = None
    expected_version: int | None = Field(default=None, ge=1)


class CopilotInput(StrictModel):
    question: str = Field(min_length=3, max_length=12000)
    workspace: str = Field(default="overview", max_length=100)
    scenario: dict | None = None
    plan_id: str | None = Field(default=None, max_length=100)
    provider: str = Field(default="auto", max_length=20)
    history: list[dict] = Field(default_factory=list, max_length=12)
    intent: Literal["auto", "text", "constraints"] = "auto"


class SettingsInput(StrictModel):
    company: str | None = Field(default=None, min_length=1, max_length=120)
    industry: str | None = Field(default=None, min_length=1, max_length=100)
    default_policy: str | None = None
    expected_version: int | None = Field(default=None, ge=1)


def _event(tx, uid, kind, message="", workspace="", reference="", source="server"):
    row = {"id": _id("EVT"), "owner_user_id": uid, "type": kind, "message": message,
           "workspace": workspace, "reference_id": reference, "source": source, "created_at": _now()}
    tx.rows(TABLE_EVENTS).append(row)
    return row


def _datasets(default_base):
    compact = {"id": "compact", "name": default_base.get("metadata", {}).get("name", "Compact planning demo"),
        "industry": "Consumer goods", "synthetic": True, "solver_ready": True, "status": "optimization_ready",
        "periods": default_base["periods"], "max_horizon": 52,
        "counts": {"products": len(default_base["skus"]), "plants": len(default_base["plants"]),
                   "warehouses": len(default_base["dcs"]), "markets": len(default_base["markets"])},
        "description": "Small synthetic network supported by the existing optimizer."}
    items = [compact, {"id": "master-data-test", "name": "Bounded enterprise master-data scenario",
        "industry": "Consumer goods", "synthetic": True, "solver_ready": True, "status": "optimization_ready",
        "periods": 4, "max_horizon": 8, "counts": {"products": 2, "plants": 3, "warehouses": 3, "markets": 4},
        "description": "Validated bounded adapter for existing production lines, purchasing and warehouse inputs."}]
    for key, folder, name in (("enterprise", "enterprise_europe", "Enterprise Europe reference"),
                              ("fmcg1000", "enterprise_fmcg_1000", "1,000 SKU stress-test reference")):
        path = ROOT / "data" / folder / "manifest.json"
        manifest = _parse(path.read_text(encoding="utf-8"), {}) if path.exists() else {}
        items.append({"id": key, "name": name, "industry": "Consumer goods", "synthetic": True,
            "solver_ready": False, "status": "reference_only", "periods": manifest.get("periods"),
            "max_horizon": None, "counts": {"products": manifest.get("skus"), "plants": manifest.get("plants"),
                "warehouses": manifest.get("distribution_centers"), "markets": manifest.get("markets")},
            "description": "Reference CSV fixture; generic staged uploads are not loaded into the optimizer.",
            "download_endpoint": "/datasets/" + key})
    return items


def _public_execution(row):
    return {key: value for key, value in row.items()
            if key not in {"scenario", "result", "baseline_scenario", "context_snapshot", "owner_user_id"}}


def create_router(default_base, validate_scenario, solve_callback,
                  constraint_run_callback=None, scenario_create_callback=None):
    router = APIRouter(prefix="/api/ui", tags=["Enterprise UI orchestration"])

    def store():
        return CsvStore()

    def validated(source):
        if not isinstance(source, dict):
            raise HTTPException(422, "Select a valid mathematical scenario")
        if "metadata" in source and (not isinstance(source["metadata"], dict) or
                "name" in source["metadata"] and not isinstance(source["metadata"]["name"], str)):
            raise HTTPException(422, "Scenario metadata must be an object with a text name")
        if "workspace_constraints" in source:
            raise HTTPException(422, "Configure business restrictions through the Constraint Workbench")
        _dump(source)
        return _source(source, default_base, validate_scenario)

    def settings():
        row = next((item for item in store().read("ui_settings") if item.get("id") == "workspace"), None)
        return {"company": row["company"] if row else "SupplySolver workspace",
                "industry": row["industry"] if row else "Consumer goods",
                "default_policy": row["default_policy"] if row else "balanced",
                "version": int(row["version"]) if row else 1,
                "supported_policies": list(POLICIES)}

    def default_context(user):
        configured = settings()
        return {"company": configured["company"], "industry": configured["industry"],
            "dataset_id": "compact", "scenario_id": "draft:" + user_id(user),
            "horizon": default_base["periods"], "granularity": "weekly",
            "selected_plants": list(default_base["plants"]), "policy": configured["default_policy"],
            "last_execution": None, "last_execution_id": None, "status": "not_executed", "version": 1, "language": "en"}

    def current(user):
        uid = user_id(user)
        row = next((item for item in store().read(TABLE_CONTEXT) if item.get("owner_user_id") == uid), None)
        if not row:
            return default_context(user), deepcopy(default_base)
        context, source = _parse(row.get("context"), default_context(user)), _parse(row.get("scenario"), None)
        if context.get("last_execution_id") and context.get("scenario_id") and source:
            from prompt_workspace import _scenario_context
            _, evidence = _scenario_context(store(), default_base, context["scenario_id"], user)
            if evidence.get("stale"):
                context["status"] = "outdated"
        return context, source

    def resolve_configuration(user, body=None, active_context=None, active_source=None):
        body = body or ExecuteInput()
        context, stored = (active_context, active_source) if active_context is not None else current(user)
        supplied = body.context or {}
        if supplied.get("scenario_id") not in (None, context.get("scenario_id")):
            raise HTTPException(409, "The requested scenario is no longer active")
        if supplied.get("dataset_id") not in (None, context.get("dataset_id")):
            raise HTTPException(409, "The planning dataset changed; reload before running")
        source = validated(body.scenario if body.scenario is not None else stored or default_base)
        policy_value = body.policy or supplied.get("policy") or context.get("policy") or settings().get("default_policy") or "balanced"
        policy = _policy(policy_value)
        dataset_id = context.get("dataset_id") or "compact"
        dataset = next((item for item in _datasets(default_base) if item["id"] == dataset_id), None)
        if not dataset or not dataset["solver_ready"]:
            raise HTTPException(409, "The active dataset is not optimization-ready; select a supported dataset")
        if source["periods"] > dataset["max_horizon"]:
            raise HTTPException(422, "The active dataset does not support this planning horizon")
        requested_horizon = supplied.get("horizon")
        if requested_horizon is not None:
            if isinstance(requested_horizon, bool) or not isinstance(requested_horizon, int):
                raise HTTPException(422, "Planning horizon must be an integer")
            if requested_horizon != source["periods"] and body.scenario is None:
                raise HTTPException(409, "The planning horizon changed; reload the active context before running")
        selected_plants = supplied.get("selected_plants", context.get("selected_plants", []))
        if (not isinstance(selected_plants, list)
                or any(not isinstance(plant, str) for plant in selected_plants)
                or len(set(selected_plants)) != len(selected_plants)):
            raise HTTPException(422, "Selected plants must be a unique list")
        if set(selected_plants) - set(source["plants"]):
            raise HTTPException(422, "Selected plants must belong to the active mathematical scenario")
        persisted = any(row.get("owner_user_id") == user_id(user) for row in store().read(TABLE_CONTEXT))
        scenario_source = "explicit_request" if body.scenario is not None else (
            "saved_workspace_context" if persisted and stored is not None else "application_default")
        policy_source = "explicit_request" if body.policy is not None else (
            "saved_workspace_context" if persisted else "workspace_preference")
        configuration = {
            "company": context["company"],
            "industry": context["industry"],
            "dataset_id": dataset_id,
            "dataset_name": dataset["name"],
            "dataset_version": None,
            "scenario_fingerprint": baseline_id(source),
            "planning_context_version": context["version"],
            "scenario_id": context.get("scenario_id"),
            "horizon": source["periods"],
            "granularity": context.get("granularity", "weekly"),
            "selected_plants": selected_plants,
            "policy": policy,
            "resolution_sources": {"scenario": scenario_source, "policy": policy_source},
            "mandatory_constraint_service": bool(constraint_run_callback),
        }
        return context, source, policy, configuration

    def active_execution(user):
        return next((row for row in reversed(store().read(TABLE_EXECUTIONS))
                     if row.get("owner_user_id") == user_id(user)
                     and row.get("status") in {"queued", "running"}), None)

    def readiness_snapshot(user, active_context=None, active_source=None):
        context, source = (active_context, active_source) if active_context is not None else current(user)
        running = active_execution(user)
        try:
            _, _, _, configuration = resolve_configuration(user, active_context=context, active_source=source)
            blocker = ""
        except HTTPException as exc:
            detail_value = exc.detail
            detail = detail_value if isinstance(detail_value, str) else (
                detail_value.get("message", str(detail_value)) if isinstance(detail_value, dict) else str(detail_value))
            code = "MISSING_PERMISSIONS" if exc.status_code == 403 else (
                "MISSING_DATA" if exc.status_code == 404 or "dataset" in detail.lower()
                or "scenario" in detail.lower() else "INVALID_CONFIGURATION")
            return {"status": code, "can_execute": False, "blocker": detail,
                    "active_execution_id": None, "configuration": None}
        if running:
            status, blocker = "EXECUTING", ""
        elif context.get("status") == "outdated":
            status = "STALE_CONFIGURATION"
        elif context.get("status") == "completed":
            status = "COMPLETED"
        elif context.get("status") == "infeasible":
            status = "INFEASIBLE"
        elif context.get("status") == "failed":
            status = "FAILED"
        elif context.get("status") == "running":
            status, blocker = "FAILED", "The previous execution was interrupted; it can be safely retried."
        else:
            status = "READY"
        return {"status": status, "can_execute": status != "EXECUTING",
                "blocker": blocker, "active_execution_id": running.get("execution_id") if running else None,
                "configuration": configuration}

    def own_scenario(sid, user, fallback=None):
        uid = user_id(user)
        row = next((item for item in store().read("scenario_overrides") if item.get("scenario_id") == sid), None)
        if row:
            if row.get("owner_user_id") != uid:
                raise HTTPException(404, "Scenario not found")
            return validated(_parse(row.get("baseline"), None))
        if sid == "draft:" + uid:
            return deepcopy(default_base)
        raise HTTPException(404, "Scenario not found")

    def commit_context(user, context, source, expected=None, event_type=None):
        uid = user_id(user)
        with store().transaction() as tx:
            rows = tx.rows(TABLE_CONTEXT)
            prior = next((item for item in rows if item.get("owner_user_id") == uid), None)
            version = int(_parse(prior["context"], {}).get("version", 1)) if prior else 1
            if expected is not None and version != expected:
                raise HTTPException(409, "Planning context changed; reload before applying this update")
            context = {**context, "version": version + 1}
            row = {"owner_user_id": uid, "context": _dump(context), "scenario": _dump(source),
                   "updated_at": _now()}
            if prior:
                rows[rows.index(prior)] = row
            else:
                rows.append(row)
            if event_type:
                _event(tx, uid, event_type, context.get("dataset_id", ""), "planning", context.get("scenario_id", ""))
        return context

    def link_scenario(user, source, context, fresh=False):
        sid = context.get("scenario_id")
        if sid and not fresh:
            try:
                baseline = own_scenario(sid, user)
                if baseline_id(baseline) == baseline_id(source):
                    return sid
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
        if scenario_create_callback:
            body = {"name": (source.get("metadata", {}).get("name") or "Planning scenario").strip()[:160] or "Planning scenario", "baseline": source}
            if sid and not fresh:
                body["scenario_id"] = sid
            if fresh:
                body["constraint_ids"] = []
            created = scenario_create_callback(body, user)
            return created.get("scenario_id") or created["id"]
        return None

    def load_source(dataset_id, body):
        item = next((item for item in _datasets(default_base) if item["id"] == dataset_id), None)
        if not item:
            raise HTTPException(404, "Dataset not found")
        if not item["solver_ready"]:
            raise HTTPException(409, "This dataset is a reference fixture; staged CSVs are not optimization-ready")
        if body.horizon is not None and body.periods is not None and body.horizon != body.periods:
            raise HTTPException(422, "Planning horizon values disagree")
        horizon = body.horizon or body.periods or item["periods"]
        if horizon > item["max_horizon"]:
            raise HTTPException(422, "The selected dataset does not support this planning horizon")
        try:
            if dataset_id == "compact":
                source = deepcopy(default_base) if horizon == default_base["periods"] else generate(
                    seed=default_base.get("metadata", {}).get("seed", 20261130), periods=horizon)
            else:
                source = build_test_scenario(horizon, body.sku_count, body.plant_count, body.dc_count, body.market_count)
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(422, "Dataset validation failed: " + str(exc)) from exc
        source = validated(source)
        item = {**item, "periods": source["periods"], "counts": {"products": len(source["skus"]),
            "plants": len(source["plants"]), "warehouses": len(source["dcs"]), "markets": len(source["markets"]),
            "suppliers": len({row["supplier_id"] for row in source.get("supplier_sources", [])})}}
        return source, item

    @router.get("/bootstrap")
    def bootstrap(request: Request):
        user = get_current_user(request)
        context, source = current(user)
        events = [row for row in store().read(TABLE_EVENTS) if row.get("owner_user_id") == user_id(user)]
        execution = next((row for row in store().read(TABLE_EXECUTIONS) if
                          row.get("owner_user_id") == user_id(user) and row.get("execution_id") == (context.get("last_execution_id") or context.get("last_execution"))), None)
        execution = {**_public_execution(execution), "result": _parse(execution.get("result")),
                     "scenario": _parse(execution.get("scenario")),
                     "baseline": _parse(execution.get("baseline_scenario")),
                     "effective_configuration": _parse(execution.get("effective_configuration"))} if execution else None
        return {"context": context, "scenario": source, "execution": execution, "datasets": _datasets(default_base),
            "user": {**user, "is_admin": is_admin(user)}, "settings": settings(),
            "readiness": readiness_snapshot(user, context, source),
            "events": sorted(events, key=lambda row: row["created_at"], reverse=True)[:30],
            "capabilities": {"granularities": ["weekly"], "policies": list(POLICIES),
                "decision_domains": ["Production", "Location", "Calendar", "Purchasing", "Inventory"],
                "decision_modes": ["OPTIMIZE", "BASELINE"], "compiler_missing": True,
                "unsupported_decision_modes": ["FIXED", "BOUNDED", "DISABLED"],
                "decision_catalogue_endpoint": "/planning/catalogues",
                "readiness_endpoint": "/implementation/readiness",
                "selected_plants_filter_only": True, "cancellation": False, "live_progress": False}}

    @router.get("/readiness")
    def planning_readiness(request: Request):
        return readiness_snapshot(get_current_user(request))

    @router.get("/context")
    def get_context(request: Request):
        context, source = current(get_current_user(request))
        return {"context": context, "scenario": source}

    @router.put("/context")
    def update_context(body: ContextInput, request: Request):
        user = get_current_user(request)
        prior, source = current(user)
        context = deepcopy(prior)
        data = body.model_dump(exclude_none=True, exclude={"scenario", "expected_version"})
        if body.policy is not None:
            _policy(body.policy)
        if body.expected_version is not None and body.expected_version != prior["version"]:
            raise HTTPException(409, "Planning context changed; reload before applying this update")
        dataset_changed = body.dataset_id is not None and body.dataset_id != prior["dataset_id"]
        horizon_changed = body.horizon is not None and body.horizon != prior["horizon"]
        if dataset_changed or horizon_changed:
            source, _ = load_source(body.dataset_id or prior["dataset_id"], DatasetInput(horizon=body.horizon or prior["horizon"]))
            context["scenario_id"] = link_scenario(user, source, prior, fresh=dataset_changed)
        if body.scenario_id is not None:
            source = own_scenario(body.scenario_id, user)
        if body.scenario is not None:
            source = validated(body.scenario)
            context["scenario_id"] = link_scenario(user, source, context)
        context.update(data)
        if body.scenario_id is not None and source is not None:
            context["dataset_id"] = "master-data-test" if source.get("metadata", {}).get("source_master_data") == "master_data_test" else "compact"
        if source is not None:
            context["horizon"] = source["periods"]
            if body.selected_plants is None and (dataset_changed or body.scenario_id):
                context["selected_plants"] = list(source["plants"])
            selected = context.get("selected_plants", [])
            if len(set(selected)) != len(selected) or set(selected) - set(source["plants"]):
                raise HTTPException(422, "Selected plants must belong to the active mathematical scenario")
        if not str(context["company"]).strip() or not str(context["industry"]).strip():
            raise HTTPException(422, "Company and industry cannot be blank")
        if source is not None and (baseline_id(source) != baseline_id(current(user)[1] or {}) or
                                   context["policy"] != prior["policy"] or context["scenario_id"] != prior["scenario_id"]):
            context["status"] = "outdated" if prior.get("last_execution") else "not_executed"
        context = commit_context(user, context, source, body.expected_version, "context_changed")
        return {"context": context, "scenario": source}

    @router.get("/datasets")
    def datasets(request: Request):
        get_current_user(request)
        return {"datasets": _datasets(default_base)}

    @router.post("/datasets/{dataset_id}/load")
    def load_dataset(dataset_id: str, request: Request, body: DatasetInput | None = None):
        user = get_current_user(request)
        body = body or DatasetInput()
        prior, _ = current(user)
        if body.expected_version is not None and prior["version"] != body.expected_version:
            raise HTTPException(409, "Planning context changed; reload before selecting data")
        source, item = load_source(dataset_id, body)
        sid = link_scenario(user, source, prior, fresh=True)
        context = {**prior, "dataset_id": dataset_id, "scenario_id": sid, "horizon": source["periods"],
            "selected_plants": list(source["plants"]), "status": "outdated" if prior.get("last_execution") else "not_executed"}
        context = commit_context(user, context, source, body.expected_version, "dataset_loaded")
        return {"scenario": source, "dataset": item, "context": context, "status": "optimization_ready",
                "validation": {"valid": True, "source": "existing_scenario_validator"}}

    def prepare_execution(body, user):
        context, stored = current(user)
        if body.expected_version is not None and context["version"] != body.expected_version:
            raise HTTPException(409, "Planning context changed; review it before running")
        context, source, policy, configuration = resolve_configuration(user, body, context, stored)
        sid = link_scenario(user, source, context)
        if sid != context.get("scenario_id") or baseline_id(source) != baseline_id(stored or {}):
            context = {**context, "scenario_id": sid, "horizon": source["periods"],
                       "selected_plants": list(source["plants"]), "status": "not_executed"}
        execution_id, stamp = _id("UIRUN"), _now()
        row = {"execution_id": execution_id, "owner_user_id": user_id(user), "scenario_id": sid or "",
            "dataset_id": configuration["dataset_id"], "policy": policy, "baseline_id": baseline_id(source),
            "status": "queued", "started_at": stamp, "completed_at": "", "duration_ms": "",
            "plan_id": "", "channel": body.channel, "instruction": body.instruction.strip(),
            "effective_configuration": _dump(configuration), "context_snapshot": _dump(context),
            "baseline_scenario": _dump(source), "scenario": _dump(source), "result": "",
            "comparison": "", "violations": "", "error": "", "error_status_code": ""}
        with store().transaction() as tx:
            contexts = tx.rows(TABLE_CONTEXT)
            prior = next((item for item in contexts if item.get("owner_user_id") == user_id(user)), None)
            saved_context = _parse(prior.get("context"), default_context(user)) if prior else default_context(user)
            if saved_context.get("version") != context.get("version"):
                raise HTTPException(409, "Planning context changed; reload before running")
            active = next((item for item in reversed(tx.rows(TABLE_EXECUTIONS))
                           if item.get("owner_user_id") == user_id(user)
                           and item.get("status") in {"queued", "running"}), None)
            if active:
                raise HTTPException(409, {"message": "An optimization is already running",
                                          "execution_id": active["execution_id"], "status": active["status"]})
            context = {**context, "policy": policy, "status": "running",
                       "last_execution_id": execution_id, "version": int(saved_context["version"]) + 1}
            context_row = {"owner_user_id": user_id(user), "context": _dump(context),
                           "scenario": _dump(source), "updated_at": stamp}
            if prior:
                contexts[contexts.index(prior)] = context_row
            else:
                contexts.append(context_row)
            tx.rows(TABLE_EXECUTIONS).append(row)
            _event(tx, user_id(user), "optimization_started", body.instruction.strip(),
                   "planning", execution_id, body.channel)
        return {"body": body, "user": user, "context": context, "source": source, "policy": policy,
                "scenario_id": sid, "execution_id": execution_id, "configuration": configuration}

    def run_execution(prepared, raise_errors=True):
        execution_id, user = prepared["execution_id"], prepared["user"]
        source, policy, sid = prepared["source"], prepared["policy"], prepared["scenario_id"]
        started = perf_counter()
        with store().transaction() as tx:
            row = next(item for item in tx.rows(TABLE_EXECUTIONS) if item["execution_id"] == execution_id)
            row["status"] = "running"
        try:
            if constraint_run_callback and sid:
                raw = constraint_run_callback({"scenario_id": sid, "policy": policy,
                    "prompt_id": prepared["body"].prompt_id,
                    "prompt_version": prepared["body"].prompt_version}, user)
                if not isinstance(raw, dict):
                    raise RuntimeError("The planning service returned an invalid response")
                result = raw.get("result", raw)
                actual_scenario = raw.get("scenario", source)
            else:
                raw = solve_callback(source, policy)
                result, actual_scenario = raw, source
            if not isinstance(raw, dict) or not isinstance(result, dict):
                raise RuntimeError("The planning service returned an invalid response")
            solver_status = result.get("status", raw.get("status"))
            if solver_status == "infeasible":
                status = "infeasible"
            elif solver_status in {"optimal", "feasible"}:
                status = "completed"
            else:
                raise RuntimeError("The planning service returned no recognized solver status")
            plan_id, error, failure = raw.get("plan_id") or result.get("plan_id"), "", None
        except Exception as exc:
            status = "infeasible" if "infeasible" in str(getattr(exc, "detail", exc)).lower() else "failed"
            error = str(getattr(exc, "detail", exc))[:1000]
            result, raw, actual_scenario, plan_id, failure = None, {}, source, None, exc
        duration, completed_at = round((perf_counter() - started) * 1000, 2), _now()
        with store().transaction() as tx:
            target = next(item for item in tx.rows(TABLE_EXECUTIONS) if item["execution_id"] == execution_id)
            target.update(status=status, completed_at=completed_at, duration_ms=str(duration), plan_id=plan_id or "",
                result=_dump({key: value for key, value in result.items() if key != "flows"} if result else None),
                scenario=_dump(actual_scenario), comparison=_dump(raw.get("comparison")) if raw else "",
                violations=_dump(raw.get("violations", [])) if raw else "", error=error,
                error_status_code=str(getattr(failure, "status_code", 422) if failure else ""))
            _event(tx, user_id(user), "optimization_" + status, error, "planning", execution_id,
                   prepared["body"].channel)
            contexts = tx.rows(TABLE_CONTEXT)
            saved = next((item for item in contexts if item.get("owner_user_id") == user_id(user)), None)
            latest = _parse(saved.get("context"), prepared["context"]) if saved else prepared["context"]
            latest_source = _parse(saved.get("scenario"), source) if saved else source
            same = (latest.get("last_execution_id") == execution_id and latest.get("status") == "running"
                    and latest.get("scenario_id") == sid and baseline_id(latest_source or {}) == baseline_id(source)
                    and latest.get("policy") == policy)
            if latest.get("last_execution_id") == execution_id:
                latest = {**latest, "last_execution": completed_at,
                          "status": status if same else "outdated",
                          "version": int(latest.get("version", 1)) + 1}
                if saved:
                    saved["context"] = _dump(latest)
                    saved["updated_at"] = completed_at
        response_context = _parse(saved.get("context"), latest) if saved else latest
        if error and raise_errors:
            detail = {"message": error, "status": status, "execution_id": execution_id}
            raise HTTPException(getattr(failure, "status_code", 422), detail) from failure
        return {"result": result, "scenario": actual_scenario, "baseline": source,
                "context": response_context, "execution_id": execution_id, "plan_id": plan_id,
                "status": status, "comparison": raw.get("comparison") if raw else None,
                "violations": raw.get("violations", []) if raw else [],
                "effective_configuration": prepared["configuration"]}

    @router.post("/execute")
    def execute(body: ExecuteInput, request: Request):
        return run_execution(prepare_execution(body, get_current_user(request)))

    @router.post("/executions/start", status_code=202)
    def start_execution(body: ExecuteInput, request: Request, background_tasks: BackgroundTasks):
        prepared = prepare_execution(body, get_current_user(request))
        background_tasks.add_task(run_execution, prepared, False)
        return {"execution_id": prepared["execution_id"], "status": "queued",
                "context": prepared["context"], "effective_configuration": prepared["configuration"],
                "progress": None, "cancellable": False}

    @router.get("/executions")
    def executions(request: Request):
        uid = user_id(get_current_user(request))
        return {"executions": [_public_execution(row) for row in reversed(store().read(TABLE_EXECUTIONS))
                               if row.get("owner_user_id") == uid][:50]}

    @router.get("/executions/{execution_id}")
    def execution_detail(execution_id: str, request: Request):
        uid = user_id(get_current_user(request))
        row = next((row for row in store().read(TABLE_EXECUTIONS) if row.get("execution_id") == execution_id
                    and row.get("owner_user_id") == uid), None)
        if not row:
            raise HTTPException(404, "Execution not found")
        context, _ = current(get_current_user(request))
        return {**_public_execution(row), "result": _parse(row.get("result")),
                "scenario": _parse(row.get("scenario")),
                "baseline": _parse(row.get("baseline_scenario")),
                "effective_configuration": _parse(row.get("effective_configuration")),
                "comparison": _parse(row.get("comparison")),
                "violations": _parse(row.get("violations"), []),
                "context": context if context.get("last_execution_id") == execution_id else None,
                "progress": None, "cancellable": False}

    @router.get("/events")
    def events(request: Request, limit: int = 50):
        uid = user_id(get_current_user(request))
        if not 1 <= limit <= 200:
            raise HTTPException(422, "Event limit must be between one and two hundred")
        rows = [row for row in store().read(TABLE_EVENTS) if row.get("owner_user_id") == uid]
        return {"events": sorted(rows, key=lambda row: row["created_at"], reverse=True)[:limit]}

    @router.post("/events")
    def activity(body: EventInput, request: Request):
        user = get_current_user(request)
        if body.type not in ACTIVITIES:
            raise HTTPException(422, "This activity type cannot be submitted by a client")
        with store().transaction() as tx:
            event = _event(tx, user_id(user), body.type, body.message, body.workspace, body.reference_id, "user_activity")
            if body.type == "scenario_changed":
                row = next((row for row in tx.rows(TABLE_CONTEXT) if row.get("owner_user_id") == user_id(user)), None)
                if row:
                    value = _parse(row.get("context"), {})
                    if value.get("last_execution_id"):
                        # Freshness is derived state, not an edit to planning inputs.
                        value["status"] = "outdated"
                        row["context"] = _dump(value)
                        row["updated_at"] = _now()
        return {**event, "context": current(user)[0]}

    def draft_record(table, identifier, user):
        row = next((row for row in store().read(table) if row.get("id") == identifier and
                    row.get("owner_user_id") == user_id(user)), None)
        if not row:
            raise HTTPException(404, "Saved planning item not found")
        result = _parse(row["payload"], {})
        return {**result, "id": row["id"], "version": int(row["version"]),
                "created_at": row["created_at"], "updated_at": row["updated_at"]}

    def save_draft(table, body, payload, user):
        uid, stamp = user_id(user), _now()
        if not body.name.strip():
            raise HTTPException(422, "Saved planning items require a name")
        with store().transaction() as tx:
            rows = tx.rows(table)
            previous = next((row for row in rows if row["id"] == body.id), None) if body.id else None
            if body.id and (not previous or previous["owner_user_id"] != uid):
                raise HTTPException(404, "Saved planning item not found")
            version = int(previous["version"]) if previous else 0
            if body.expected_version is not None and body.expected_version != version:
                raise HTTPException(409, "Saved planning item changed; reload it")
            identifier = body.id or _id("SESSION" if table == "ui_sessions" else "SEQUENCE")
            row = {"id": identifier, "owner_user_id": uid, "name": body.name, "version": str(version + 1),
                   "payload": _dump(payload, 300_000), "created_at": previous["created_at"] if previous else stamp,
                   "updated_at": stamp}
            if previous:
                rows[rows.index(previous)] = row
            else:
                rows.append(row)
            _event(tx, uid, "planning_saved", body.name, "planning", identifier)
        return draft_record(table, identifier, user)

    def delete_draft(table, identifier, user):
        draft_record(table, identifier, user)
        with store().transaction() as tx:
            tx.replace(table, [row for row in tx.rows(table) if not
                       (row["id"] == identifier and row["owner_user_id"] == user_id(user))])
        return {"deleted": identifier}

    @router.get("/sessions")
    def sessions(request: Request):
        user = get_current_user(request)
        return {"sessions": [draft_record("ui_sessions", row["id"], user) for row in store().read("ui_sessions")
                             if row.get("owner_user_id") == user_id(user)]}

    @router.post("/sessions")
    def save_session(body: SessionInput, request: Request):
        user = get_current_user(request)
        context, source = current(user)
        if body.scenario_id:
            source = own_scenario(body.scenario_id, user)
        if body.scenario is not None:
            source = validated(body.scenario)
        _dump(body.configuration, 100_000)
        payload = body.model_dump(exclude={"id", "expected_version"})
        payload.update(scenario=source, scenario_id=body.scenario_id or context["scenario_id"],
                       policy=_policy(body.policy or context["policy"]))
        return save_draft("ui_sessions", body, payload, user)

    @router.get("/sessions/{identifier}")
    def session(identifier: str, request: Request):
        return draft_record("ui_sessions", identifier, get_current_user(request))

    @router.delete("/sessions/{identifier}")
    def delete_session(identifier: str, request: Request):
        return delete_draft("ui_sessions", identifier, get_current_user(request))

    @router.get("/sequences")
    def sequences(request: Request):
        user = get_current_user(request)
        return {"sequences": [draft_record("ui_sequences", row["id"], user) for row in store().read("ui_sequences")
                              if row.get("owner_user_id") == user_id(user)]}

    @router.post("/sequences")
    def save_sequence(body: SequenceInput, request: Request):
        user = get_current_user(request)
        _, active = current(user)
        source = validated(body.baseline if body.baseline is not None else active)
        try:
            decisions = [_action(item, source) for item in body.decisions]
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(422, str(exc)) from exc
        if body.enabled is not None and len(body.enabled) != len(decisions):
            raise HTTPException(422, "Enabled flags must match the decision sequence")
        if body.baseline_id is not None and body.baseline_id != baseline_id(source):
            raise HTTPException(409, "The decision sequence references a different baseline")
        payload = {"name": body.name, "decisions": decisions,
                   "enabled": body.enabled if body.enabled is not None else [True] * len(decisions),
                   "policy": _policy(body.policy), "baseline_id": baseline_id(source), "scenario": source}
        return save_draft("ui_sequences", body, payload, user)

    @router.get("/sequences/{identifier}")
    def sequence(identifier: str, request: Request):
        return draft_record("ui_sequences", identifier, get_current_user(request))

    @router.delete("/sequences/{identifier}")
    def delete_sequence(identifier: str, request: Request):
        return delete_draft("ui_sequences", identifier, get_current_user(request))

    @router.get("/search")
    def search(request: Request, q: str = ""):
        user = get_current_user(request)
        term = q.strip().casefold()
        if len(term) > 120:
            raise HTTPException(422, "Search is limited to one hundred and twenty characters")
        _, source = current(user)
        items = []
        workspaces = [("overview", "Supply Chain Overview"), ("planning", "Guided Planning"),
            ("planning-studio", "Planning Studio"),
            ("decision-lab", "Decision Lab"), ("scenarios", "Scenarios"), ("ai", "AI Supply Planner"),
            ("prompt-catalogue", "Prompt Catalogue"), ("constraints", "Active Constraints"),
            ("reports", "Report Center"), ("readiness", "Implementation Readiness")]
        items.extend({"type": "workspace", "id": route, "title": title, "route": route} for route, title in workspaces)
        if source:
            for kind, field, route in (("product", "skus", "planning"), ("plant", "plants", "planning"),
                                       ("warehouse", "dcs", "planning"), ("market", "markets", "planning")):
                items.extend({"type": kind, "id": key, "title": value.get("name", key), "route": route}
                             for key, value in source[field].items())
            components = {component for plant in source["plants"].values() for component in plant["components"]}
            suppliers = {row["supplier_id"] for row in source.get("supplier_sources", [])}
            items.extend({"type": kind, "id": key, "title": key, "route": "planning"}
                         for kind, identifiers in (("material", components), ("supplier", suppliers)) for key in identifiers)
        snapshot = store().read_many(("ai_prompts", "ai_prompt_shares", "constraints", "scenario_overrides"))
        from prompt_workspace import _permission
        items.extend({"type": "prompt", "id": row["prompt_id"], "title": row["title"], "route": "prompt-catalogue"}
                     for row in snapshot["ai_prompts"] if _permission(row, user, snapshot["ai_prompt_shares"]))
        items.extend({"type": "scenario", "id": row["scenario_id"], "title": row["name"], "route": "scenarios"}
                     for row in snapshot["scenario_overrides"] if row["owner_user_id"] == user_id(user))
        for row in snapshot["constraints"]:
            if row.get("scope") == "global" or row.get("owner_user_id") == user_id(user):
                value = _parse(row.get("payload"), {})
                items.append({"type": "constraint", "id": row["constraint_id"],
                              "title": value.get("name", "Business constraint"), "route": "constraints"})
        filtered = [item for item in items if not term or term in (item["title"] + " " + item["id"]).casefold()]
        selected = [{**item, "label": item["title"]} for item in filtered[:60]]
        return {"items": selected, "results": selected, "query": q}

    @router.post("/copilot")
    def copilot(body: CopilotInput, request: Request):
        user = get_current_user(request)
        context, stored = current(user)
        source = validated(body.scenario if body.scenario is not None else stored)
        executions = [row for row in store().read(TABLE_EXECUTIONS) if row.get("owner_user_id") == user_id(user)]
        if body.plan_id:
            execution = next((row for row in executions if row.get("plan_id") == body.plan_id), None)
            if not execution:
                raise HTTPException(404, "Executed plan not found in your workspace")
        else:
            execution = next((row for row in reversed(executions)
                              if row.get("scenario_id") == (context.get("scenario_id") or "")), None)
        evidence = {"available": False, "reason": "No owner-visible execution is available for this context."}
        if execution and execution.get("status") in {"completed", "infeasible"}:
            measured = _parse(execution.get("result"), {}) or {}
            evidence = {"available": True, "execution_id": execution["execution_id"], "status": execution["status"],
                "executed_at": execution["completed_at"], "stale": execution["baseline_id"] != baseline_id(source),
                "metrics": {key: measured[key] for key in ("fill_rate", "shortage", "fulfilled", "physical_cost_eur",
                    "production_cost_eur", "freight_cost_eur", "procurement_cost_eur", "inventory_holding_cost_eur")
                    if key in measured}, "otif": {"available": False}}
            if execution.get("error"):
                evidence["message"] = execution["error"]
        elif execution:
            evidence.update(status=execution["status"], execution_id=execution["execution_id"],
                            reason="The latest execution has not produced a valid result.",
                            message=execution.get("error", ""))
        if context.get("scenario_id") and (not execution or execution.get("status") in {"completed", "infeasible"}):
            from prompt_workspace import _scenario_context
            _, rules_evidence = _scenario_context(store(), default_base, context["scenario_id"], user)
            if not execution:
                evidence = rules_evidence
            elif rules_evidence.get("available") and execution.get("scenario_id") == context["scenario_id"]:
                if not body.plan_id and rules_evidence.get("executed_at", "") > execution.get("completed_at", ""):
                    evidence = rules_evidence
                else:
                    evidence["stale"] = evidence.get("stale", False) or rules_evidence.get("stale", False)
                    evidence["evidence_note"] = rules_evidence.get("evidence_note", "")
        question = body.question.strip()
        if len(question) < 3:
            raise HTTPException(422, "Enter a planning question")
        history = []
        for message in body.history:
            if message.get("role") not in {"user", "assistant"} or not isinstance(message.get("content"), str):
                raise HTTPException(422, "Conversation history must contain user or assistant text")
            history.append({"role": message["role"], "content": message["content"][:4000]})
        intent = body.intent
        if intent == "auto":
            lowered = question.lower().strip()
            intent = "text" if lowered.startswith(("explain", "why", "identify", "summarize", "describe")) else (
                "constraints" if any(word in lowered for word in ("close ", "reduce ", "increase ", "maintain ", "constraint", "cerrar ", "reducir ", "aumentar ", "mantener ", "tancar ", "reduir ", "augmentar ", "mantenir ")) else "text")
        from ai_providers import generate_text, generate_proposals
        if intent == "constraints":
            result = generate_proposals(question, source, body.provider, user)
            checked = validate_proposals(result.get("proposals", []), source, user)
            result.update(proposals=checked["proposals"], validation=checked)
        else:
            result = generate_text(question, body.provider, user, context={"workspace": body.workspace,
                "dataset": context["dataset_id"], "scenario_id": context["scenario_id"], "horizon": source["periods"],
                "selected_plants": context["selected_plants"], "executed_evidence": evidence, "history": history,
                "instruction": "Explain supplied measured evidence only. If unavailable, request an explicit optimization run."})
        return {**result, "executed_evidence": evidence, "applied": False, "requires_confirmation": True,
                "scenario_id": context["scenario_id"]}

    @router.get("/settings")
    def get_settings(request: Request):
        user = get_current_user(request)
        return {**settings(), "can_edit": is_admin(user)}

    @router.put("/settings")
    def save_settings(body: SettingsInput, request: Request):
        user = get_current_user(request)
        require_admin(user)
        old = settings()
        value = {**old, **body.model_dump(exclude_none=True, exclude={"expected_version"})}
        _policy(value["default_policy"])
        if not value["company"].strip() or not value["industry"].strip():
            raise HTTPException(422, "Workspace labels cannot be blank")
        with store().transaction() as tx:
            rows = tx.rows("ui_settings")
            previous = next((row for row in rows if row["id"] == "workspace"), None)
            version = int(previous["version"]) if previous else 1
            if body.expected_version is not None and version != body.expected_version:
                raise HTTPException(409, "Workspace settings changed; reload before saving")
            row = {"id": "workspace", "company": value["company"], "industry": value["industry"],
                   "default_policy": value["default_policy"], "version": str(version + 1),
                   "modified_by": user_id(user), "updated_at": _now()}
            tx.replace("ui_settings", [row])
            _event(tx, user_id(user), "preferences_changed", "Workspace settings updated", "administration")
        return {**settings(), "can_edit": True}

    return router
