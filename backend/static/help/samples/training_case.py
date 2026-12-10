"""Reproduce the isolated SupplySolver Academy training case.

Run from the repository root:
  python backend/static/help/samples/training_case.py
Only the fixed files beside this script are written. No workspace, users,
operational datasets or approved plans are read or modified.
"""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import csv
import json
import sys

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from planner_workbench import _source
from solver import optimize

VERSION = "1.0"
FACTORS = [0.85, 0.95, 1.05, 1.20, 1.25, 1.10, 1.00, 0.90]
PLANTS = ["TRAIN_PLANT_A", "TRAIN_PLANT_B", "TRAIN_PLANT_C"]
DCS = ["TRAIN_DC_" + str(index) for index in range(1, 6)]
MARKETS = ["TRAIN_MARKET_" + str(index) for index in range(1, 6)]
SKUS = ["TRAIN_SKU_" + str(index).zfill(2) for index in range(1, 21)]


def build_baseline():
    periods = 8
    plants = {}
    for index, plant in enumerate(PLANTS):
        plants[plant] = {"name": ["North plant", "Central plant", "South plant"][index],
            "capacity": [100.0] * periods, "labor_hours": [[900, 850, 650][index]] * periods,
            "unit_cost": [1.80, 2.15, 2.55][index],
            "components": {component: [[1100, 1000, 900][index]] * periods for component in ("BASE_MIX", "PACK")}}
    source = {"metadata": {"name": "Academy consumer goods baseline", "synthetic_only": True,
        "training_case_version": VERSION, "currency": "EUR synthetic", "unit": "cases",
        "warning": "Training only. Line capacities are per SKU/week; labor is shared. Supplier order lead times, batch expiry and food safety are not modeled.",
        "reference_only_supplier_lead_times": "supplier-lead-times.csv"},
        "periods": periods,
        "skus": {sku: {"name": "Training product " + str(index + 1), "labor_hours": 1.0,
                      "bom": {"BASE_MIX": 1.0, "PACK": 1.0}} for index, sku in enumerate(SKUS)},
        "plants": plants,
        "dcs": {dc: {"opening_inventory": {sku: 20.0 for sku in SKUS},
                     "safety_stock": {sku: 5.0 for sku in SKUS}} for dc in DCS},
        "markets": {market: {"priority": 2.0 if index < 2 else 1.0} for index, market in enumerate(MARKETS)},
        "demand": {market: {sku: [round((20 + (index % 5) * 2 + market_index) * factor, 2)
                                 for factor in FACTORS] for index, sku in enumerate(SKUS)}
                   for market_index, market in enumerate(MARKETS)},
        "inbound_lanes": [{"from": plant, "to": dc, "capacity": 180.0,
            "cost": round(0.20 + dc_index * 0.05 + plant_index * 0.04, 2),
            "lead_periods": 1 if plant_index == 2 else 0}
            for plant_index, plant in enumerate(PLANTS) for dc_index, dc in enumerate(DCS)],
        "outbound_lanes": [{"from": dc, "to": MARKETS[index], "capacity": 80.0,
                            "cost": round(0.30 + index * 0.10, 2)} for index, dc in enumerate(DCS)],
        "shortage_penalty": 200.0,
        "strict_production_capabilities": True,
        "plant_sku_capacity": {plant: {sku: [100.0] * periods for sku in SKUS} for plant in PLANTS},
        "line_capabilities": {plant: {sku: [{"line_id": plant + "_LINE_" + str(index % 2 + 1),
            "capacity_by_week": [100.0] * periods, "minimum_batch_units": 0.0, "maximum_batch_units": 100.0}]
            for index, sku in enumerate(SKUS)} for plant in PLANTS},
        "supplier_sources": [], "supplier_material_capacity": {
            "TRAIN_SUPPLIER_BASE": {"BASE_MIX": [1600.0] * periods},
            "TRAIN_SUPPLIER_FLEX": {"BASE_MIX": [1100.0] * periods},
            "TRAIN_SUPPLIER_PACK": {"PACK": [3000.0] * periods}},
        "storage_capacity": {dc: 600.0 for dc in DCS},
        "storage_volume_by_sku": {sku: 1.0 for sku in SKUS},
        "dc_sku_compatible": {dc: {sku: True for sku in SKUS} for dc in DCS},
        "market_service_targets": {market: 0.90 for market in MARKETS},
        "material_holding_cost": 0.005}
    for index, plant in enumerate(PLANTS):
        for supplier, component, capacity, price in (
                ("TRAIN_SUPPLIER_BASE", "BASE_MIX", [600, 550, 450][index], 0.70),
                ("TRAIN_SUPPLIER_FLEX", "BASE_MIX", [500, 450, 450][index], 0.95),
                ("TRAIN_SUPPLIER_PACK", "PACK", [1100, 1000, 900][index], 0.12)):
            source["supplier_sources"].append({"supplier_id": supplier, "plant_id": plant,
                "component_id": component, "capacity_by_week": [float(capacity)] * periods,
                "unit_cost": price, "minimum_order_quantity": 50.0})
    return source


def build_alternative(baseline=None):
    source = deepcopy(baseline if baseline is not None else build_baseline())
    source["metadata"]["name"] = "Academy promotion with additional South labor"
    source["metadata"]["changes"] = [
        "TRAIN_SKU_01 demand +30% in all five markets, weeks 3-6.",
        "TRAIN_PLANT_C available labor +200 hours per week, weeks 3-6; hypothetical business assumption."]
    for market in MARKETS:
        for period in range(2, 6):
            source["demand"][market][SKUS[0]][period] = round(source["demand"][market][SKUS[0]][period] * 1.30, 2)
    for period in range(2, 6):
        source["plants"][PLANTS[2]]["labor_hours"][period] += 200.0
    return source


def validate(source):
    return _source(source, source, lambda data: {"valid": True})


def summarize(result):
    fields = ("status", "solver_engine", "policy", "demand", "fulfilled", "shortage", "fill_rate",
        "physical_cost_eur", "production_cost_eur", "procurement_cost_eur", "freight_cost_eur",
        "inventory_holding_cost_eur", "raw_material_holding_cost_eur", "constraint_penalty_cost",
        "objective_with_penalties", "weekly_summary", "labor_utilization", "inventory_by_dc",
        "production_by_line", "sourcing_decisions", "service_by_market", "model_stats", "runtime_ms")
    evidence = {key: result[key] for key in fields}
    evidence["closing_inventory_units"] = round(sum(sum(values.values()) for values in result["closing_inventory"].values()), 2)
    evidence["production_units"] = round(sum(row["production"] for row in result["weekly_summary"]), 2)
    return evidence


def reproduce():
    baseline = validate(build_baseline())
    alternative = validate(build_alternative(baseline))
    before = summarize(optimize(baseline, "balanced"))
    after = summarize(optimize(alternative, "balanced"))
    metrics = ("demand", "fulfilled", "shortage", "fill_rate", "physical_cost_eur",
               "production_units", "closing_inventory_units", "procurement_cost_eur")
    return baseline, alternative, {
        "case_version": VERSION, "measured_at": datetime.now(timezone.utc).isoformat(),
        "method": "Actual optimize() calls, balanced policy, same eight weeks/entities; no AI estimates.",
        "counts": {"plants": 3, "distribution_centers": 5, "skus": 20, "weeks": 8, "production_lines": 6, "suppliers": 3},
        "baseline": before, "alternative": after,
        "delta": {metric: round(after[metric] - before[metric], 4) for metric in metrics},
        "comparison_note": "Demand and labor assumptions differ, so cost changes include different served volumes. Fill-rate differences are percentage points.",
        "limitations": ["Supplier lead times are reference data, not modeled purchase-to-receipt lags.",
            "Production lines have per-SKU bounds; line-wide shared capacity is not modeled as a separate aggregate.",
            "No batch expiry, FEFO, allergens, separate packaging line or OTIF.",
            "Additional labor is a hypothetical new scenario input; it does not relax the baseline's physical constraints.",
            "The 90% market targets are hard aggregate horizon minima, not order-level service promises.",
            "Raw-material opening stock is zero; supplier receipts are in the purchase period."]}


def write_artifacts():
    baseline, alternative, evidence = reproduce()
    for name, value in (("training-baseline.json", baseline), ("training-alternative.json", alternative),
                        ("training-results.json", evidence)):
        (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (HERE / "supplier-lead-times.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["supplier_id", "order_lead_time_weeks", "integration_status"])
        writer.writerows([["TRAIN_SUPPLIER_BASE", 1, "REFERENCE_ONLY_NOT_ENFORCED"],
                         ["TRAIN_SUPPLIER_FLEX", 2, "REFERENCE_ONLY_NOT_ENFORCED"],
                         ["TRAIN_SUPPLIER_PACK", 0, "REFERENCE_ONLY_NOT_ENFORCED"]])
    print(json.dumps({"baseline": {key: evidence["baseline"][key] for key in ("fill_rate", "shortage", "physical_cost_eur", "runtime_ms")},
                      "alternative": {key: evidence["alternative"][key] for key in ("fill_rate", "shortage", "physical_cost_eur", "runtime_ms")},
                      "delta": evidence["delta"]}, indent=2))


if __name__ == "__main__":
    write_artifacts()
