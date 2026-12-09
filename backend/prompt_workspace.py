"""Authenticated prompt catalogue, lifecycle, collaboration and safe playground.

Prompts are data. Only fixed backend provider functions are invoked; playground
executions never change constraints, master data, scenarios or approved plans.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from copy import deepcopy
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4
import csv
import io
import json
import math
import re
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from auth import get_current_user
from workspace_store import CsvStore, ROOT

PROMPTS = "ai_prompts"
PARAMETERS = "ai_prompt_parameters"
SHARES = "ai_prompt_shares"
VERSIONS = "ai_prompt_versions"
USAGE = "ai_prompt_usage"
FAVORITES = "ai_prompt_favorites"
RATINGS = "ai_prompt_ratings"
PARAMETER_TYPES = ["text", "number", "percentage", "boolean", "date", "planning_period",
                   "plant", "market", "sku", "dc", "lane", "customer"]
TEMPLATE = re.compile(r"{{\s*([A-Za-z][A-Za-z0-9_]{0,63})\s*}}")
MAX_TEXT = 24000
LEVEL = {"VIEW": 1, "EXECUTE": 2, "EDIT": 3}
EXPORT_FIELDS = ["prompt_id", "title", "description", "category", "prompt_text", "owner_user_id",
                 "visibility", "tags", "version", "status", "created_at", "updated_at",
                 "expected_output", "use_case", "output_type", "parameters"]
UNSUPPORTED = {
    "warehouse_capacity": "Warehouse capacity is not implemented by the current mathematical solver.",
    "frozen_horizon": "Freezing a previously approved production plan is not implemented.",
    "sustainability": "CO2 emissions and sustainability constraints are not implemented.",
    "production_lead_time": "Production lead-time constraints are not implemented.",
    "customer_priority": "Customer-level prioritization is not represented by the compact solver.",
    "production_cost": "Production cost editing is not supported by the constraint workbench.",
    "transportation_cost": "Transportation cost editing is not supported by the constraint workbench.",
}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _id(prefix):
    return prefix + "-" + uuid4().hex


def _uid(user):
    from workspace_access import user_id
    return user_id(user)


def _admin(user):
    from workspace_access import is_admin
    return is_admin(user)


def _json(value, fallback):
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        return fallback


def _boolean(value):
    return str(value).lower() in {"true", "1", "yes"}


def detect_parameters(text):
    names = list(dict.fromkeys(TEMPLATE.findall(text)))
    remaining = TEMPLATE.sub("", text)
    if "{{" in remaining or "}}" in remaining:
        raise ValueError("Use parameter names such as {{plant}} with letters, digits and underscores.")
    return names


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Parameter(StrictModel):
    parameter_id: str | None = None
    prompt_id: str | None = None
    parameter_name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
    display_label: str = Field(default="", max_length=100)
    data_type: str = "text"
    required: bool = True
    default_value: Any = None
    min_value: float | None = None
    max_value: float | None = None
    master_data_source: str = Field(default="", max_length=80)
    display_order: int = Field(default=0, ge=0, le=500)


class PromptInput(StrictModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    category: str = Field(default="General", min_length=1, max_length=80)
    prompt_text: str = Field(min_length=1, max_length=MAX_TEXT)
    tags: list[str] = Field(default_factory=list, max_length=30)
    visibility: str = "PRIVATE"
    status: str = "DRAFT"
    parameters: list[Parameter] = Field(default_factory=list, max_length=80)
    expected_output: str = Field(default="", max_length=3000)
    use_case: str = Field(default="", max_length=3000)
    output_type: Literal["constraints", "text"] = "constraints"
    expected_version: int | None = Field(default=None, ge=1)


class ExecutionInput(StrictModel):
    parameters: dict = Field(default_factory=dict)
    provider: str = Field(default="auto", max_length=20)
    scenario_id: str | None = Field(default=None, max_length=100)


class PlaygroundInput(ExecutionInput):
    prompt_text: str = Field(min_length=1, max_length=MAX_TEXT)
    parameter_definitions: list[Parameter] = Field(default_factory=list, max_length=80)
    output_type: Literal["constraints", "text"] = "constraints"


class ShareInput(StrictModel):
    user_id: str | None = Field(default=None, max_length=64)
    shared_with_user_id: str | None = Field(default=None, max_length=64)
    permission: Literal["VIEW", "EXECUTE", "EDIT"] = "VIEW"


class FavoriteInput(StrictModel):
    favorite: bool = True


class RatingInput(StrictModel):
    rating: int = Field(ge=1, le=5)


class RestoreInput(StrictModel):
    version: int | None = Field(default=None, ge=1)


class ImportInput(StrictModel):
    content: str = Field(min_length=1, max_length=2_000_000)
    confirmed: bool = False


def _parameters(text, definitions):
    names = detect_parameters(text)
    supplied = {item.parameter_name: item for item in definitions}
    if len(supplied) != len(definitions):
        raise ValueError("Duplicate parameter names")
    if set(supplied) - set(names):
        raise ValueError("Parameter definitions must appear in the prompt template")
    result = []
    for order, name in enumerate(names):
        item = supplied.get(name) or Parameter(parameter_name=name, display_label=name.replace("_", " ").title())
        data = item.model_dump(exclude={"parameter_id", "prompt_id"})
        data["data_type"] = data["data_type"].lower()
        default = data["default_value"]
        if default is not None and (not isinstance(default, (str, int, float, bool)) or
                isinstance(default, str) and len(default) > 4000 or
                isinstance(default, float) and not math.isfinite(default)):
            raise ValueError("Parameter defaults must be finite scalar values or short text")
        if data["data_type"] not in PARAMETER_TYPES:
            raise ValueError("Unsupported parameter type: " + data["data_type"])
        if data["min_value"] is not None and data["max_value"] is not None and data["min_value"] > data["max_value"]:
            raise ValueError("Parameter minimum cannot exceed maximum")
        if data["data_type"] == "customer":
            data["master_data_source"] = "customers"
        data["display_label"] = data["display_label"] or name.replace("_", " ").title()
        data["display_order"] = order
        result.append(data)
    return result


def _validate_prompt(body):
    if body.visibility.upper() not in {"PRIVATE", "SHARED", "PUBLIC"}:
        raise ValueError("Visibility must be PRIVATE, SHARED or PUBLIC")
    if body.status.upper() not in {"DRAFT", "ACTIVE", "ARCHIVED"}:
        raise ValueError("Status must be DRAFT, ACTIVE or ARCHIVED")
    if not body.title.strip() or not body.prompt_text.strip():
        raise ValueError("Title and prompt content cannot be blank")
    if any(not isinstance(tag, str) or not tag.strip() or len(tag) > 80 for tag in body.tags):
        raise ValueError("Tags must contain between one and eighty characters")
    return _parameters(body.prompt_text, body.parameters)


def _parameter_rows(prompt_id, params):
    return [{"parameter_id": _id("PAR"), "prompt_id": prompt_id,
             **{key: json.dumps(value, ensure_ascii=False) if key == "default_value" else
                ("" if value is None else str(value).lower() if isinstance(value, bool) else str(value))
                for key, value in parameter.items()}}
            for parameter in params]


def _decoded_parameters(rows, prompt_id):
    values = []
    for row in rows:
        if row.get("prompt_id") != prompt_id:
            continue
        item = dict(row)
        item["required"] = _boolean(item.get("required", "true"))
        item["default_value"] = _json(item.get("default_value"), None)
        for key in ("min_value", "max_value"):
            item[key] = float(item[key]) if item.get(key) else None
        item["display_order"] = int(item.get("display_order") or 0)
        values.append(item)
    return sorted(values, key=lambda item: item["display_order"])


def _support(prompt):
    category = prompt.get("category", "").lower().replace(" ", "_").replace("-", "_")
    if category in UNSUPPORTED:
        return False, UNSUPPORTED[category]
    if prompt.get("unsupported_reason"):
        return False, prompt["unsupported_reason"]
    if prompt.get("output_type", "constraints") == "constraints":
        text = prompt.get("prompt_text", "").lower()
        patterns = [(r"\bwarehouse\s+capacity\b", "warehouse_capacity"),
                    (r"\bfrozen\b|\bfreeze\b", "frozen_horizon"),
                    (r"\bco2\b|\bemissions?\b|\bsustainability\b", "sustainability"),
                    (r"\bproduction\s+lead[\s-]*time\b", "production_lead_time")]
        for pattern, kind in patterns:
            if re.search(pattern, text):
                return False, UNSUPPORTED[kind]
    return True, ""


def _can_manage(prompt, user):
    return prompt["owner_user_id"] == _uid(user) or prompt["owner_user_id"] == "system" and _admin(user)


def _permission(prompt, user, shares):
    uid = _uid(user)
    if _can_manage(prompt, user):
        return "EDIT"
    if prompt.get("status") == "ARCHIVED":
        return None
    if prompt.get("visibility") == "PUBLIC" and prompt.get("status") == "ACTIVE":
        return "EXECUTE"
    if prompt.get("visibility") == "SHARED":
        candidates = [row.get("permission", "VIEW") for row in shares
                      if row.get("prompt_id") == prompt["prompt_id"] and
                      row.get("shared_with_user_id") == uid]
        return max(candidates, key=lambda value: LEVEL.get(value, 0), default=None)
    return None


def _find(store, prompt_id, user, required="VIEW", tables=None):
    tables = tables or store.read_many((PROMPTS, SHARES))
    prompt = next((row for row in tables[PROMPTS] if row.get("prompt_id") == prompt_id), None)
    if not prompt:
        raise HTTPException(404, "Prompt not found")
    permission = _permission(prompt, user, tables[SHARES])
    if not permission:
        raise HTTPException(404, "Prompt not found")
    if LEVEL.get(permission, 0) < LEVEL[required]:
        raise HTTPException(403, required + " permission is required")
    return prompt


def _owner(prompt, user):
    if not _can_manage(prompt, user):
        raise HTTPException(403, "Only the owner may manage lifecycle and sharing; administrators may maintain system prompts")


def _card(prompt, store, user, tables=None):
    tables = tables or store.read_many((PARAMETERS, SHARES, USAGE, FAVORITES, RATINGS))
    result = dict(prompt)
    result["version"] = int(result.get("version") or 1)
    result["tags"] = _json(result.get("tags", "[]"), [])
    result["parameters"] = _decoded_parameters(tables[PARAMETERS], prompt["prompt_id"])
    result["permission"] = _permission(prompt, user, tables[SHARES])
    result["can_manage"] = _can_manage(prompt, user)
    result["usage_count"] = sum(row.get("prompt_id") == prompt["prompt_id"] for row in tables[USAGE])
    ratings = [int(row["rating"]) for row in tables[RATINGS] if row.get("prompt_id") == prompt["prompt_id"]]
    result["rating"] = round(sum(ratings) / len(ratings), 2) if ratings else None
    result["rating_count"] = len(ratings)
    result["my_rating"] = next((int(row["rating"]) for row in tables[RATINGS]
                                if row.get("prompt_id") == prompt["prompt_id"] and row.get("user_id") == _uid(user)), None)
    result["favorite"] = any(row.get("prompt_id") == prompt["prompt_id"] and row.get("user_id") == _uid(user)
                             for row in tables[FAVORITES])
    recent = [row.get("executed_at", "") for row in tables[USAGE]
              if row.get("prompt_id") == prompt["prompt_id"] and row.get("user_id") == _uid(user)]
    result["last_used_at"] = max(recent, default=None)
    result["supported"], result["unsupported_reason"] = _support(prompt)
    return result


def _record_version(tx, prompt, params, user, change):
    tx.rows(VERSIONS).append({"version_id": _id("VER"), "prompt_id": prompt["prompt_id"],
        "version": prompt["version"], "prompt_text": prompt["prompt_text"], "modified_by": _uid(user),
        "change_description": change, "created_at": _now(),
        "snapshot": json.dumps({"prompt": prompt, "parameters": params}, ensure_ascii=False)})


def _make_prompt(body, user, prompt_id=None, previous=None):
    params = _validate_prompt(body)
    now = _now()
    row = {"prompt_id": prompt_id or _id("PRM"), "title": body.title.strip(),
           "description": body.description, "category": body.category.strip(), "prompt_text": body.prompt_text,
           "owner_user_id": previous["owner_user_id"] if previous else _uid(user),
           "visibility": body.visibility.upper(), "tags": json.dumps(body.tags, ensure_ascii=False),
           "version": str(int(previous["version"]) + 1 if previous else 1), "status": body.status.upper(),
           "created_at": previous["created_at"] if previous else now, "updated_at": now,
           "expected_output": body.expected_output, "use_case": body.use_case, "output_type": body.output_type}
    return row, params


def _save(store, body, user, prompt_id=None, change="Saved prompt"):
    with store.transaction() as tx:
        rows = tx.rows(PROMPTS)
        previous = next((row for row in rows if row.get("prompt_id") == prompt_id), None) if prompt_id else None
        if prompt_id and not previous:
            raise HTTPException(404, "Prompt not found")
        if previous:
            permission = _permission(previous, user, tx.rows(SHARES))
            if permission != "EDIT":
                raise HTTPException(403, "EDIT permission is required")
            if body.expected_version is not None and body.expected_version != int(previous["version"]):
                raise HTTPException(409, "Prompt changed; reload before saving")
            if not _can_manage(previous, user):
                if body.visibility.upper() != previous["visibility"] or body.status.upper() != previous["status"]:
                    raise HTTPException(403, "Shared editors cannot change visibility or lifecycle")
        try:
            row, params = _make_prompt(body, user, prompt_id, previous)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        if previous:
            rows[rows.index(previous)] = row
        else:
            rows.append(row)
        tx.replace(PARAMETERS, [item for item in tx.rows(PARAMETERS) if item.get("prompt_id") != row["prompt_id"]]
                   + _parameter_rows(row["prompt_id"], params))
        _record_version(tx, row, params, user, change)
    return _card(row, store, user)


def _master_data(base):
    result = {kind: [{"id": key, "label": data.get("name", key) if isinstance(data, dict) else key}
                     for key, data in base[source].items()]
              for kind, source in (("plant", "plants"), ("market", "markets"), ("sku", "skus"), ("dc", "dcs"))}
    result["lane"] = [{"id": lane["from"] + "::" + lane["to"],
                        "label": lane["from"] + " → " + lane["to"], "lane_type": kind}
                       for kind in ("inbound", "outbound") for lane in base[kind + "_lanes"]]
    result["planning_period"] = [{"id": week, "label": "Week " + str(week)}
                               for week in range(1, base["periods"] + 1)]
    result["customer"] = []
    return result


def resolve_prompt(text, parameters, values, base):
    errors = []
    data = {}
    definitions = {item["parameter_name"]: item for item in parameters}
    names = detect_parameters(text)
    if set(values) - set(names):
        errors.append("Unknown parameters: " + ", ".join(sorted(set(values) - set(names))))
    entities = _master_data(base)
    for name in names:
        item = definitions.get(name, {"data_type": "text", "required": True})
        value = values.get(name, item.get("default_value"))
        if value is None or value == "":
            if item.get("required", True):
                errors.append(name + " is required")
            data[name] = ""
            continue
        kind = item.get("data_type", "text").lower()
        try:
            if kind in {"number", "percentage", "planning_period"}:
                if isinstance(value, bool):
                    raise ValueError("must be a number")
                number = float(value)
                if not math.isfinite(number):
                    raise ValueError("must be a finite number")
                if kind == "planning_period" and (number != int(number) or not 1 <= number <= base["periods"]):
                    raise ValueError("must be a planning week within the horizon")
                if item.get("min_value") is not None and number < float(item["min_value"]):
                    raise ValueError("is below the minimum")
                if item.get("max_value") is not None and number > float(item["max_value"]):
                    raise ValueError("exceeds the maximum")
                data[name] = str(int(number)) if number.is_integer() else str(number)
            elif kind == "boolean":
                if not isinstance(value, (bool, str)) or value not in (True, False, "true", "false", "True", "False"):
                    raise ValueError("must be true or false")
                data[name] = "true" if str(value).lower() == "true" else "false"
            elif kind == "date":
                data[name] = date.fromisoformat(str(value)).isoformat()
            elif kind in {"plant", "market", "sku", "dc", "lane", "customer"}:
                if str(value) not in {str(row["id"]) for row in entities[kind]}:
                    raise ValueError("must identify an available " + kind)
                data[name] = str(value)
            else:
                if not isinstance(value, (str, int, float, bool)) or len(str(value)) > 4000:
                    raise ValueError("must contain a short text value")
                data[name] = str(value)
        except (ValueError, TypeError, OverflowError) as exc:
            errors.append(name + ": " + str(exc))
            data[name] = ""
    if "start_week" in data and "end_week" in data and data["start_week"] and data["end_week"]:
        try:
            if float(data["start_week"]) > float(data["end_week"]):
                errors.append("start_week cannot exceed end_week")
        except ValueError:
            pass
    resolved = TEMPLATE.sub(lambda match: data.get(match.group(1), ""), text)
    return resolved, {"valid": not errors, "errors": errors}


def _scenario_context(store, default_base, scenario_id, user):
    """Authorize a scenario before passing its immutable baseline or evidence to AI."""
    sid = scenario_id or "draft:" + _uid(user)
    snapshot = store.read_many(("scenario_overrides", "constraint_audit", "constraints"))
    row = next((item for item in snapshot["scenario_overrides"] if item.get("scenario_id") == sid), None)
    if row:
        if row.get("owner_user_id") != _uid(user):
            raise HTTPException(404, "Scenario not found")
        base = _json(row.get("baseline"), None)
        if not isinstance(base, dict):
            raise HTTPException(503, "Scenario baseline is unavailable")
        baseline_key = row.get("baseline_id")
    elif sid == "draft:" + _uid(user):
        base = deepcopy(default_base)
        from constraint_workbench import baseline_id
        baseline_key = baseline_id(base)
    else:
        raise HTTPException(404, "Scenario not found")
    candidates = [item for item in snapshot["constraint_audit"]
                  if item.get("constraint_id") == sid and item.get("user_id") == _uid(user)
                  and item.get("action") in {"RUN", "RUN_INFEASIBLE"}]
    candidates.sort(key=lambda item: item.get("created_at", ""), reverse=True)
    evidence = {"available": False, "scenario_id": sid,
                "reason": "No executed solver evidence exists for this selected scenario and baseline."}
    for record in candidates:
        payload = _json(record.get("payload"), {})
        if payload.get("baseline_id") != baseline_key:
            continue
        evidence = {"available": True, "scenario_id": sid, "baseline_id": baseline_key,
                    "execution_id": payload.get("execution_id"), "executed_at": record.get("created_at"),
                    "status": "infeasible" if record["action"] == "RUN_INFEASIBLE" else "optimal",
                    "otif": {"available": False, "reason": "Order-level OTIF is not represented by this solver."}}
        current = [item for item in snapshot["constraints"] if item.get("scope") == "global" or
                   item.get("owner_user_id") == _uid(user) and item.get("scenario_id") == sid]
        overridden = {_json(item.get("payload"), {}).get("override_of") for item in current
                      if _json(item.get("payload"), {}).get("active", True)}
        current = [item for item in current if item.get("constraint_id") not in overridden]
        current_versions = {(item.get("constraint_id"), str(item.get("version"))) for item in current}
        executed_versions = {(item.get("id"), str(item.get("version")))
                             for item in payload.get("constraints", []) if isinstance(item, dict)}
        evidence["stale"] = current_versions != executed_versions
        evidence["evidence_note"] = ("Constraints changed after this execution; rerun before treating metrics as current."
                                     if evidence["stale"] else "Executed against the current saved constraint versions.")
        if record["action"] == "RUN_INFEASIBLE":
            evidence["solver_status"] = payload.get("solver_status")
            evidence["message"] = payload.get("message", "The mandatory constraints were infeasible.")
            break
        result = payload.get("result") or {}
        metric_names = ("fill_rate", "shortage", "fulfilled", "demand", "physical_cost_eur",
                        "freight_cost_eur", "production_cost_eur", "inventory_holding_cost_eur",
                        "objective_with_penalties", "constraint_penalty_cost")
        evidence["metrics"] = {key: result[key] for key in metric_names if key in result}
        closing = result.get("closing_inventory", {})
        evidence["closing_inventory_units"] = sum(float(value) for values in closing.values()
            if isinstance(values, dict) for value in values.values() if isinstance(value, (int, float)))
        evaluations = result.get("constraint_evaluations", [])
        evidence["constraint_violation_count"] = sum(not value.get("satisfied", True)
            for value in evaluations if isinstance(value, dict))
        for key in ("production_utilization", "lane_utilization"):
            records = result.get(key, {})
            values = list(records.values()) if isinstance(records, dict) else records
            percentages = [value["utilization_percent"] for value in values
                           if isinstance(value, dict) and isinstance(value.get("utilization_percent"), (int, float))]
            evidence[key] = {"minimum_percent": min(percentages) if percentages else None,
                             "maximum_percent": max(percentages) if percentages else None,
                             "mean_unweighted_percent": round(sum(percentages) / len(percentages), 4) if percentages else None,
                             "basis": "Reported compact solver percentages; lane limits are per SKU and week."}
        comparison = payload.get("comparison")
        if isinstance(comparison, dict):
            evidence["comparison"] = {key: value for key, value in comparison.items()
                if key in set(metric_names) | {"closing_inventory", "constraint_violations", "otif"}}
        evidence["assumption"] = "Stored executed evidence may predate current edits; check execution time and rerun after changes."
        break
    return base, evidence


def _run(prompt, params, body, base, user, store, test=False, evidence=None):
    started = time.monotonic()
    resolved, validation = resolve_prompt(prompt["prompt_text"], params, body.parameters, base)
    supported, reason = _support(prompt)
    if not supported:
        raise HTTPException(422, reason)
    if not validation["valid"]:
        raise HTTPException(422, {"message": "Prompt parameters are invalid", "validation": validation})
    from ai_providers import generate_proposals, generate_text
    if prompt.get("output_type", "constraints") == "text":
        result = generate_text(resolved, body.provider, user, context={"synthetic": True,
                               "periods": base["periods"], "executed_evidence": evidence or {"available": False},
                               "expected_output": prompt.get("expected_output", ""),
                               "instruction": "Explain only stored executed evidence. This prompt does not run optimization. "
                                   "If evidence is unavailable, ask the user to run the selected scenario. "
                                   "Label hypotheses and stale evidence; never invent metrics or OTIF."})
    else:
        result = generate_proposals(resolved, base, body.provider, user)
    result = dict(result or {})
    proposals = result.get("proposals", [])
    if proposals:
        from constraint_workbench import validate_proposals
        checked = validate_proposals(proposals, base, user)
        result["proposals"] = checked.get("proposals", [])
        result["proposal_validation"] = checked.get("validation", [])
        validation["valid"] = bool(checked.get("valid"))
        if not validation["valid"]:
            validation["errors"].append("One or more AI proposals require correction")
    result.setdefault("proposals", [])
    result.setdefault("response", result.get("answer", result.get("text", "")))
    result.setdefault("errors", [])
    if result["errors"]:
        validation["valid"] = False
    result["resolved_prompt"] = resolved
    result["validation"] = validation
    result["duration_ms"] = result.get("duration_ms", round((time.monotonic() - started) * 1000))
    result["applied"] = False
    result["requires_confirmation"] = True
    result["prompt_id"] = prompt.get("prompt_id")
    result["prompt_version"] = int(prompt.get("version") or 1)
    result["scenario_id"] = body.scenario_id or "draft:" + _uid(user)
    if prompt.get("output_type") == "text":
        result["executed_evidence"] = evidence or {"available": False}
    if store is not None:
        with store.transaction() as tx:
            tx.rows(USAGE).append({"execution_id": _id("EXE"), "prompt_id": prompt["prompt_id"],
                "prompt_version": prompt["version"], "user_id": _uid(user), "scenario_id": body.scenario_id or "",
                "provider": result.get("provider", body.provider), "model": result.get("model", ""),
                "status": "ERROR" if result["errors"] else "VALIDATED" if validation["valid"] else "INVALID",
                "duration_ms": str(result["duration_ms"]), "executed_at": _now(), "kind": "TEST" if test else "EXECUTE"})
    return result


def _seed(store):
    if store.read(PROMPTS):
        return
    seed_dir = ROOT / "data" / "workspace_seed"
    with store.transaction() as tx:
        if tx.rows(PROMPTS):
            return
        for table in (PROMPTS, PARAMETERS, VERSIONS):
            path = seed_dir / (table + ".csv")
            if path.exists():
                with path.open(newline="", encoding="utf-8-sig") as stream:
                    tx.replace(table, list(csv.DictReader(stream)))


def _safe_cell(value):
    value = str(value or "")
    if value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        return "'" + value
    return value


def _export(records, store, parameter_rows=None):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=EXPORT_FIELDS)
    writer.writeheader()
    for prompt in records:
        row = {field: prompt.get(field, "") for field in EXPORT_FIELDS}
        row["parameters"] = json.dumps(_decoded_parameters(parameter_rows if parameter_rows is not None else store.read(PARAMETERS), prompt["prompt_id"]), ensure_ascii=False)
        writer.writerow({key: _safe_cell(value) for key, value in row.items()})
    return stream.getvalue()


def _parse_import(content, existing_ids):
    try:
        reader = csv.DictReader(io.StringIO(content, newline=""))
        if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
            raise ValueError("CSV headers are missing or duplicated")
        required = {"title", "prompt_text"}
        if not required.issubset(reader.fieldnames):
            raise ValueError("CSV requires title and prompt_text columns")
        if set(reader.fieldnames) - set(EXPORT_FIELDS):
            raise ValueError("Unknown CSV columns: " + ", ".join(sorted(set(reader.fieldnames) - set(EXPORT_FIELDS))))
        prepared, errors, seen = [], [], set()
        for number, row in enumerate(reader, 2):
            if number > 502:
                raise ValueError("Import is limited to 500 prompts")
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("Malformed column count")
                key = row.get("prompt_id", "").strip()
                if key and (key in seen or key in existing_ids):
                    raise ValueError("Duplicate prompt identifier: " + key)
                if key and not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", key):
                    raise ValueError("Invalid prompt identifier")
                if key:
                    seen.add(key)
                definitions = json.loads(row.get("parameters") or "[]")
                tags = json.loads(row.get("tags") or "[]")
                if not isinstance(definitions, list) or not all(isinstance(item, dict) for item in definitions):
                    raise ValueError("Parameters must be a JSON array of parameter objects")
                if not isinstance(tags, list) or not all(isinstance(tag, str) for tag in tags):
                    raise ValueError("Tags must be a JSON array of strings")
                for item in definitions:
                    item.pop("parameter_id", None)
                    item.pop("prompt_id", None)
                body = PromptInput(title=row["title"], description=row.get("description", ""),
                    category=row.get("category") or "General", prompt_text=row["prompt_text"],
                    tags=tags, visibility="PRIVATE", status="DRAFT",
                    parameters=definitions, expected_output=row.get("expected_output", ""),
                    use_case=row.get("use_case", ""), output_type=row.get("output_type") or "constraints")
                _validate_prompt(body)
                prepared.append((key or None, body))
            except (ValueError, TypeError, KeyError) as exc:
                errors.append({"row": number, "message": str(exc)[:500]})
        if not prepared and not errors:
            errors.append({"row": 1, "message": "CSV contains no prompt records"})
        return prepared, errors
    except (csv.Error, ValueError, UnicodeError) as exc:
        return [], [{"row": 1, "message": str(exc)}]


def create_router(default_base, validate_scenario):
    router = APIRouter(prefix="/api/prompts", tags=["AI prompt workspace"])

    def repository():
        store = CsvStore()
        _seed(store)
        return store

    @router.get("")
    def catalogue(request: Request, view: str = "all", search: str = "", category: str = "", sort: str = "updated"):
        user, store = get_current_user(request), repository()
        tables = store.read_many((PROMPTS, PARAMETERS, SHARES, USAGE, FAVORITES, RATINGS))
        visible = [_card(row, store, user, tables) for row in tables[PROMPTS]
                   if _permission(row, user, tables[SHARES])]
        dashboard = {"total": len(visible), "active": sum(row["status"] == "ACTIVE" for row in visible),
                     "private": sum(row["visibility"] == "PRIVATE" for row in visible),
                     "shared": sum(row["visibility"] == "SHARED" for row in visible),
                     "draft": sum(row["status"] == "DRAFT" for row in visible),
                     "archived": sum(row["status"] == "ARCHIVED" for row in visible),
                     "total_executions": sum(row.get("status") != "OPENED" and
                         row.get("prompt_id") in {item["prompt_id"] for item in visible} for row in tables[USAGE])}
        rows = visible
        if view in {"mine", "my"}:
            rows = [row for row in rows if row["owner_user_id"] == _uid(user)]
        elif view == "shared":
            rows = [row for row in rows if row["visibility"] == "SHARED" and row["owner_user_id"] != _uid(user)]
        elif view == "favorites":
            rows = [row for row in rows if row["favorite"]]
        elif view in {"recent", "recently_used"}:
            rows = [row for row in rows if row["last_used_at"]]
        if search:
            term = search.casefold()
            rows = [row for row in rows if term in " ".join([row["title"], row["description"],
                        row["category"], row["owner_user_id"], " ".join(row["tags"])]).casefold()]
        if category:
            rows = [row for row in rows if row["category"] == category]
        if sort == "title":
            rows.sort(key=lambda row: row["title"].casefold())
        elif sort in {"usage", "rating"}:
            rows.sort(key=lambda row: row["usage_count"] if sort == "usage" else row["rating"] or 0, reverse=True)
        else:
            rows.sort(key=lambda row: row["last_used_at"] or "" if view in {"recent", "recently_used"} else row["updated_at"], reverse=True)
        return {"prompts": rows, "dashboard": dashboard, "categories": sorted({row["category"] for row in visible})}

    @router.get("/options")
    def options(request: Request, scenario_id: str | None = None):
        user = get_current_user(request)
        source, _ = _scenario_context(repository(), default_base, scenario_id, user)
        return {"parameter_types": PARAMETER_TYPES, "master_data": _master_data(source)}

    @router.get("/export")
    def export(request: Request, ids: str = ""):
        user, store = get_current_user(request), repository()
        selected = set(filter(None, ids.split(",")))
        snapshot = store.read_many((PROMPTS, SHARES, PARAMETERS))
        rows = [row for row in snapshot[PROMPTS] if _permission(row, user, snapshot[SHARES])
                and (not selected or row["prompt_id"] in selected)]
        if selected and selected != {row["prompt_id"] for row in rows}:
            raise HTTPException(404, "One or more selected prompts are unavailable")
        content = _export(rows, store, snapshot[PARAMETERS])
        if "application/json" in request.headers.get("accept", ""):
            return {"content": content, "filename": "ai_prompts.csv"}
        return Response(content, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="ai_prompts.csv"'})

    @router.get("/template")
    def template(request: Request):
        get_current_user(request)
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=EXPORT_FIELDS)
        writer.writeheader()
        writer.writerow({"title": "Capacity review", "description": "Review a temporary plant capacity change",
            "category": "production_capacity", "prompt_text": "Reduce production capacity at {{plant}} by {{percentage}}% during weeks {{start_week}} to {{end_week}}.",
            "visibility": "PRIVATE", "status": "DRAFT", "tags": '["production"]', "output_type": "constraints",
            "parameters": json.dumps([{"parameter_name": "plant", "data_type": "plant"},
                    {"parameter_name": "percentage", "data_type": "percentage", "min_value": 0, "max_value": 100},
                    {"parameter_name": "start_week", "data_type": "planning_period", "default_value": 1},
                    {"parameter_name": "end_week", "data_type": "planning_period", "default_value": 2}])})
        if "application/json" in request.headers.get("accept", ""):
            return {"content": stream.getvalue(), "filename": "prompt_import_template.csv"}
        return Response(stream.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="prompt_import_template.csv"'})

    @router.post("/import")
    def import_csv(body: ImportInput, request: Request):
        user, store = get_current_user(request), repository()
        prepared, errors = _parse_import(body.content, {row["prompt_id"] for row in store.read(PROMPTS)})
        result = {"valid": not errors, "errors": errors, "count": len(prepared), "confirmed": body.confirmed,
                  "preview": [{"prompt_id": key, "title": item.title, "category": item.category,
                               "parameters": detect_parameters(item.prompt_text), "visibility": "PRIVATE",
                               "status": "DRAFT"} for key, item in prepared]}
        if not body.confirmed or errors:
            return result
        ids = []
        with store.transaction() as tx:
            existing = {row["prompt_id"] for row in tx.rows(PROMPTS)}
            for key, item in prepared:
                if key and key in existing:
                    raise HTTPException(409, "A prompt identifier was created since import preview; preview again")
                row, params = _make_prompt(item, user, key)
                existing.add(row["prompt_id"])
                tx.rows(PROMPTS).append(row)
                tx.rows(PARAMETERS).extend(_parameter_rows(row["prompt_id"], params))
                _record_version(tx, row, params, user, "Imported CSV as a private draft")
                ids.append(row["prompt_id"])
        result["imported"] = ids
        return result

    @router.post("/playground")
    def playground(body: PlaygroundInput, request: Request):
        user = get_current_user(request)
        try:
            params = _parameters(body.prompt_text, body.parameter_definitions)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        source, evidence = _scenario_context(repository(), default_base, body.scenario_id, user)
        return _run({"prompt_text": body.prompt_text, "output_type": body.output_type, "version": "1"},
                    params, body, source, user, None, test=True, evidence=evidence)

    @router.post("")
    def create(body: PromptInput, request: Request):
        return _save(repository(), body, get_current_user(request), change="Created prompt")

    @router.get("/{prompt_id}")
    def detail(prompt_id: str, request: Request):
        user, store = get_current_user(request), repository()
        tables = store.read_many((PROMPTS, PARAMETERS, SHARES, USAGE, FAVORITES, RATINGS))
        return _card(_find(store, prompt_id, user, tables=tables), store, user, tables)

    @router.put("/{prompt_id}")
    def update(prompt_id: str, body: PromptInput, request: Request):
        return _save(repository(), body, get_current_user(request), prompt_id)

    @router.delete("/{prompt_id}")
    def delete(prompt_id: str, request: Request):
        user, store = get_current_user(request), repository()
        _owner(_find(store, prompt_id, user), user)
        with store.transaction() as tx:
            for table in (PROMPTS, PARAMETERS, SHARES, FAVORITES, RATINGS):
                tx.replace(table, [row for row in tx.rows(table) if row.get("prompt_id") != prompt_id])
            # Version/usage attribution remains for governance, inaccessible once deleted.
        return {"deleted": True, "prompt_id": prompt_id}

    @router.post("/{prompt_id}/duplicate")
    def duplicate(prompt_id: str, request: Request):
        user, store = get_current_user(request), repository()
        original = _find(store, prompt_id, user)
        body = PromptInput(title=(original["title"] + " (copy)")[:160], description=original["description"],
            category=original["category"], prompt_text=original["prompt_text"], tags=_json(original.get("tags"), []),
            parameters=_decoded_parameters(store.read(PARAMETERS), prompt_id),
            expected_output=original.get("expected_output", ""), use_case=original.get("use_case", ""),
            output_type=original.get("output_type", "constraints"))
        return _save(store, body, user, change="Duplicated from " + prompt_id + " by " + original["owner_user_id"])

    @router.post("/{prompt_id}/render")
    def render(prompt_id: str, body: ExecutionInput, request: Request):
        user, store = get_current_user(request), repository()
        tables = store.read_many((PROMPTS, SHARES, PARAMETERS))
        prompt = _find(store, prompt_id, user, tables=tables)
        source, _ = _scenario_context(store, default_base, body.scenario_id, user)
        resolved, validation = resolve_prompt(prompt["prompt_text"],
            _decoded_parameters(tables[PARAMETERS], prompt_id), body.parameters, source)
        return {"resolved_prompt": resolved, "validation": validation, "prompt_version": int(prompt["version"])}

    @router.post("/{prompt_id}/test")
    def test(prompt_id: str, body: ExecutionInput, request: Request):
        user, store = get_current_user(request), repository()
        tables = store.read_many((PROMPTS, SHARES, PARAMETERS))
        prompt = _find(store, prompt_id, user, "EXECUTE", tables)
        if prompt["status"] == "ARCHIVED":
            raise HTTPException(409, "Restore the archived prompt before testing")
        source, evidence = _scenario_context(store, default_base, body.scenario_id, user)
        return _run(prompt, _decoded_parameters(tables[PARAMETERS], prompt_id),
                    body, source, user, store, test=True, evidence=evidence)

    @router.post("/{prompt_id}/execute")
    def execute(prompt_id: str, body: ExecutionInput, request: Request):
        user, store = get_current_user(request), repository()
        tables = store.read_many((PROMPTS, SHARES, PARAMETERS))
        prompt = _find(store, prompt_id, user, "EXECUTE", tables)
        if prompt["status"] != "ACTIVE":
            raise HTTPException(409, "Publish the prompt before catalogue execution; use Test for drafts")
        source, evidence = _scenario_context(store, default_base, body.scenario_id, user)
        return _run(prompt, _decoded_parameters(tables[PARAMETERS], prompt_id),
                    body, source, user, store, evidence=evidence)

    @router.post("/{prompt_id}/use")
    def use(prompt_id: str, body: ExecutionInput, request: Request):
        user, store = get_current_user(request), repository()
        tables = store.read_many((PROMPTS, SHARES, PARAMETERS))
        prompt = _find(store, prompt_id, user, "EXECUTE", tables)
        if prompt["status"] != "ACTIVE":
            raise HTTPException(409, "Publish or restore the prompt before catalogue reuse")
        supported, reason = _support(prompt)
        if not supported:
            raise HTTPException(422, reason)
        source, _ = _scenario_context(store, default_base, body.scenario_id, user)
        resolved, validation = resolve_prompt(prompt["prompt_text"],
            _decoded_parameters(tables[PARAMETERS], prompt_id), body.parameters, source)
        if validation["valid"]:
            with store.transaction() as tx:
                tx.rows(USAGE).append({"execution_id": _id("USE"), "prompt_id": prompt_id,
                    "prompt_version": prompt["version"], "user_id": _uid(user), "scenario_id": body.scenario_id or "",
                    "provider": "", "model": "", "status": "OPENED", "duration_ms": "0", "executed_at": _now(), "kind": "USE"})
        return {"resolved_prompt": resolved, "validation": validation,
                "destination": "assistant" if prompt.get("output_type", "constraints") == "constraints" else "planner",
                "prompt_id": prompt_id, "prompt_version": int(prompt["version"])}

    def transition(prompt_id, user, status):
        store = repository()
        current = _find(store, prompt_id, user)
        _owner(current, user)
        body = PromptInput(title=current["title"], description=current["description"], category=current["category"],
            prompt_text=current["prompt_text"], tags=_json(current.get("tags"), []),
            parameters=_decoded_parameters(store.read(PARAMETERS), prompt_id),
            visibility=current["visibility"], status=status, expected_version=int(current["version"]),
            expected_output=current.get("expected_output", ""), use_case=current.get("use_case", ""),
            output_type=current.get("output_type", "constraints"))
        return _save(store, body, user, prompt_id, "Changed status to " + status)

    @router.post("/{prompt_id}/publish")
    def publish(prompt_id: str, request: Request):
        return transition(prompt_id, get_current_user(request), "ACTIVE")

    @router.post("/{prompt_id}/archive")
    def archive(prompt_id: str, request: Request):
        return transition(prompt_id, get_current_user(request), "ARCHIVED")

    @router.post("/{prompt_id}/restore")
    def restore(prompt_id: str, request: Request, body: RestoreInput | None = None):
        user, store = get_current_user(request), repository()
        current = _find(store, prompt_id, user)
        _owner(current, user)
        if body is None or body.version is None:
            return transition(prompt_id, user, "DRAFT")
        record = next((row for row in store.read(VERSIONS) if row.get("prompt_id") == prompt_id
                       and int(row["version"]) == body.version), None)
        if not record:
            raise HTTPException(404, "Prompt version not found")
        snapshot = _json(record.get("snapshot"), {})
        prior = snapshot.get("prompt", {})
        data = {field: prior.get(field, current.get(field, "")) for field in
                ("title", "description", "category", "prompt_text", "expected_output", "use_case", "output_type")}
        data.update(tags=_json(prior.get("tags"), []), parameters=snapshot.get("parameters", []),
                    visibility=current["visibility"], status="DRAFT", expected_version=int(current["version"]))
        return _save(store, PromptInput(**data), user, prompt_id, "Restored version " + str(body.version))

    @router.get("/{prompt_id}/versions")
    def versions(prompt_id: str, request: Request):
        user, store = get_current_user(request), repository()
        _find(store, prompt_id, user)
        rows = [{key: value for key, value in row.items() if key != "snapshot"}
                for row in store.read(VERSIONS) if row.get("prompt_id") == prompt_id]
        rows.sort(key=lambda row: int(row["version"]), reverse=True)
        return {"versions": rows}

    @router.get("/{prompt_id}/shares")
    def shares(prompt_id: str, request: Request):
        user, store = get_current_user(request), repository()
        _owner(_find(store, prompt_id, user), user)
        return {"shares": [row for row in store.read(SHARES) if row.get("prompt_id") == prompt_id]}

    @router.post("/{prompt_id}/shares")
    def share(prompt_id: str, body: ShareInput, request: Request):
        user, store = get_current_user(request), repository()
        prompt = _find(store, prompt_id, user)
        _owner(prompt, user)
        from workspace_access import registered_users
        recipient = (body.user_id or body.shared_with_user_id or "").casefold()
        registered = {_uid(row) for row in registered_users()}
        if recipient not in registered or recipient == prompt["owner_user_id"]:
            raise HTTPException(422, "Select a different active registered user")
        with store.transaction() as tx:
            current = next(row for row in tx.rows(PROMPTS) if row["prompt_id"] == prompt_id)
            if current["visibility"] != "SHARED":
                raise HTTPException(409, "Set prompt visibility to SHARED before granting access")
            rows = tx.rows(SHARES)
            existing = next((row for row in rows if row["prompt_id"] == prompt_id
                             and row["shared_with_user_id"] == recipient), None)
            entry = {"share_id": existing["share_id"] if existing else _id("SHR"), "prompt_id": prompt_id,
                     "shared_by_user_id": _uid(user), "shared_with_user_id": recipient,
                     "permission": body.permission, "created_at": existing["created_at"] if existing else _now()}
            if existing:
                rows[rows.index(existing)] = entry
            else:
                rows.append(entry)
        return entry

    @router.delete("/{prompt_id}/shares/{share_id}")
    def revoke(prompt_id: str, share_id: str, request: Request):
        user, store = get_current_user(request), repository()
        _owner(_find(store, prompt_id, user), user)
        with store.transaction() as tx:
            rows = tx.rows(SHARES)
            if not any(row["share_id"] == share_id and row["prompt_id"] == prompt_id for row in rows):
                raise HTTPException(404, "Share not found")
            tx.replace(SHARES, [row for row in rows if not (row["share_id"] == share_id and row["prompt_id"] == prompt_id)])
        return {"revoked": True}

    @router.post("/{prompt_id}/favorite")
    def favorite(prompt_id: str, body: FavoriteInput, request: Request):
        user, store = get_current_user(request), repository()
        _find(store, prompt_id, user)
        with store.transaction() as tx:
            rows = [row for row in tx.rows(FAVORITES) if not
                    (row["prompt_id"] == prompt_id and row["user_id"] == _uid(user))]
            if body.favorite:
                rows.append({"prompt_id": prompt_id, "user_id": _uid(user), "created_at": _now()})
            tx.replace(FAVORITES, rows)
        return {"favorite": body.favorite}

    @router.post("/{prompt_id}/rating")
    def rating(prompt_id: str, body: RatingInput, request: Request):
        user, store = get_current_user(request), repository()
        _find(store, prompt_id, user)
        with store.transaction() as tx:
            rows = [row for row in tx.rows(RATINGS) if not
                    (row["prompt_id"] == prompt_id and row["user_id"] == _uid(user))]
            rows.append({"prompt_id": prompt_id, "user_id": _uid(user), "rating": str(body.rating), "updated_at": _now()})
            tx.replace(RATINGS, rows)
        return {"rating": body.rating}

    return router
