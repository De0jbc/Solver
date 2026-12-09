import csv
from pathlib import Path

from implementation_readiness import get_implementation_readiness
from planning_catalog import CONSTRAINTS, DECISIONS, KPIS, OBJECTIVES, get_catalogues

ROOT = Path(__file__).resolve().parent.parent


def test_catalogue_ids_domains_and_references_are_consistent():
    decision_ids = [item['id'] for item in DECISIONS]
    constraint_ids = {item[0] for item in CONSTRAINTS}
    objective_ids = {item['id'] for item in OBJECTIVES}
    assert len(decision_ids) == len(set(decision_ids)) == 57
    assert {item['domain'] for item in DECISIONS} == {
        'Production', 'Location', 'Calendar', 'Purchasing', 'Inventory',
    }
    assert all(
        set(item['constraint_ids']) <= constraint_ids
        and set(item['objective_ids']) <= objective_ids
        for item in DECISIONS
    )
    assert all(kpi['id'] and kpi['formula'] and kpi['unit'] for kpi in KPIS)
    assert get_catalogues()['notes']


def test_backlog_and_traceability_cover_all_30_roadmap_requirements():
    backlog = get_implementation_readiness()
    assert backlog['summary']['total'] == 30
    assert backlog['traceability'] == {'requirements': 30, 'unmapped_requirements': []}
    assert {priority: values['total'] for priority, values in backlog['by_priority'].items()} == {
        'P0': 6, 'P1': 8, 'P2': 5, 'P3': 5, 'P4': 6,
    }
    assert backlog['overall_status'] == 'NOT_READY'
    assert backlog['food_safety_gate']['ready'] is False
    assert backlog['summary']['business_readiness_percent'] == 0
    assert not backlog['evidence']['missing_files']


def test_roadmap_csv_rows_have_the_declared_shapes():
    for filename, required in (
        ('implementation_backlog.csv', {'requirement_id', 'priority', 'implementation_status', 'evidence'}),
        ('requirements_traceability.csv', {'requirement_id', 'traceability_status'}),
    ):
        with (ROOT / 'docs' / filename).open(newline='', encoding='utf-8-sig') as stream:
            reader = csv.DictReader(stream)
            rows = list(reader)
            assert required <= set(reader.fieldnames or [])
            assert len(rows) == 30
            assert all(None not in row and all(value is not None for value in row.values()) for row in rows)


def test_benchmark_csv_records_measured_compact_baseline():
    with (ROOT / 'docs' / 'solver_benchmark_baseline.csv').open(
            newline='', encoding='utf-8-sig') as stream:
        reader = csv.DictReader(stream)
        rows = list(reader)
    assert len(rows) == 1
    row = rows[0]
    assert row['solver_status'] == 'optimal'
    assert row['solver'] == 'scipy_highs_lp'
    assert row['median_solver_runtime_ms'] == '52.20'
    assert 'transient peak not measured' in row['memory_measurement']
