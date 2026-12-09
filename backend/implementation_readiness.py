"""Read-only readiness metrics derived from the implementation backlog and RTM."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import csv

ROOT = Path(__file__).resolve().parent.parent
BACKLOG_PATH = ROOT / 'docs' / 'implementation_backlog.csv'
TRACEABILITY_PATH = ROOT / 'docs' / 'requirements_traceability.csv'

BACKLOG_FIELDS = (
    'requirement_id', 'priority', 'business_domain', 'requirement_description',
    'business_owner', 'technical_owner', 'dependencies', 'implementation_status',
    'mathematical_implementation_status', 'data_model_status',
    'ui_implementation_status', 'standard_solver_integration_status',
    'ai_solver_integration_status', 'automated_test_status',
    'business_validation_status', 'estimated_effort', 'actual_effort',
    'acceptance_criteria', 'evidence', 'blockers', 'last_updated',
)
TRACEABILITY_FIELDS = ('requirement_id', 'traceability_status')
REQUIREMENT_STATUSES = {
    'NOT_STARTED', 'ANALYSIS', 'IN_PROGRESS', 'BLOCKED',
    'TECHNICALLY_VALIDATED', 'BUSINESS_VALIDATED',
}
MILESTONE_STATUSES = {
    'NOT_STARTED', 'NOT_IMPLEMENTED', 'NOT_ASSESSED', 'NOT_APPLICABLE',
    'PARTIAL', 'ANALYSIS', 'IN_PROGRESS', 'BLOCKED',
    'TECHNICALLY_VALIDATED', 'BUSINESS_VALIDATED',
}
IMPLEMENTED_STATUSES = {'PARTIAL', 'TECHNICALLY_VALIDATED', 'BUSINESS_VALIDATED'}
VALIDATED_STATUSES = {'TECHNICALLY_VALIDATED', 'BUSINESS_VALIDATED'}
TECHNICAL_REQUIREMENTS = (
    'mathematical_implementation_status', 'data_model_status',
    'ui_implementation_status', 'standard_solver_integration_status',
    'ai_solver_integration_status', 'automated_test_status',
)


def _read_csv(path: Path, required_fields: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with path.open(newline='', encoding='utf-8-sig') as stream:
            reader = csv.DictReader(stream)
            fields = reader.fieldnames or []
            if len(fields) != len(set(fields)) or not set(required_fields).issubset(fields):
                raise ValueError(f'{path.name} is missing required or unique CSV columns')
            rows = list(reader)
    except (OSError, UnicodeError, csv.Error) as exc:
        raise ValueError(f'Cannot read readiness source {path.name}') from exc
    for row_number, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f'{path.name} contains a malformed row at line {row_number}')
    return rows


def _validate_backlog(rows: list[dict[str, str]]) -> None:
    ids = [row['requirement_id'] for row in rows]
    if not rows or len(ids) != len(set(ids)) or any(not item for item in ids):
        raise ValueError('Implementation backlog must contain unique requirement IDs')
    for row in rows:
        if row['implementation_status'] not in REQUIREMENT_STATUSES:
            raise ValueError(f"Unknown implementation status for {row['requirement_id']}")
        for field in BACKLOG_FIELDS[8:15]:
            if row[field] not in MILESTONE_STATUSES:
                raise ValueError(f"Unknown {field} for {row['requirement_id']}")


def _evidence_files(row: dict[str, str]) -> tuple[list[str], list[str]]:
    refs = [
        item.strip() for item in row['evidence'].split(';')
        if item.strip() and item.strip().casefold() not in {'none', 'not available'}
    ]
    existing, missing = [], []
    for ref in refs:
        target = (ROOT / ref).resolve()
        if not target.is_relative_to(ROOT.resolve()):
            missing.append(ref)
        elif target.is_file():
            existing.append(ref)
        else:
            missing.append(ref)
    return existing, missing


def _coverage(rows: list[dict[str, str]], field: str) -> dict:
    statuses = Counter(row[field] for row in rows)
    applicable = len(rows) - statuses['NOT_APPLICABLE']
    implemented = sum(statuses[value] for value in IMPLEMENTED_STATUSES)
    validated = sum(statuses[value] for value in VALIDATED_STATUSES)
    return {
        'implemented': implemented,
        'validated': validated,
        'not_implemented': statuses['NOT_IMPLEMENTED'],
        'not_assessed': statuses['NOT_ASSESSED'],
        'not_applicable': statuses['NOT_APPLICABLE'],
        'applicable': applicable,
        'coverage_percent': round(implemented * 100 / applicable, 1) if applicable else 0,
    }


def get_implementation_readiness() -> dict:
    """Return a live summary; technical and business gates remain distinct."""
    backlog = _read_csv(BACKLOG_PATH, BACKLOG_FIELDS)
    traceability = _read_csv(TRACEABILITY_PATH, TRACEABILITY_FIELDS)
    _validate_backlog(backlog)

    backlog_ids = {row['requirement_id'] for row in backlog}
    traceability_ids = {row['requirement_id'] for row in traceability}
    if len(traceability_ids) != len(traceability) or backlog_ids != traceability_ids:
        raise ValueError('Backlog and requirements traceability IDs must match exactly')

    by_priority = {}
    for priority in sorted({row['priority'] for row in backlog}):
        subset = [row for row in backlog if row['priority'] == priority]
        counts = Counter(row['implementation_status'] for row in subset)
        by_priority[priority] = {
            'total': len(subset),
            **{status.lower(): counts[status] for status in sorted(REQUIREMENT_STATUSES)},
        }

    counts = Counter(row['implementation_status'] for row in backlog)
    evidence = {row['requirement_id']: _evidence_files(row) for row in backlog}
    evidenced = sum(bool(existing) for existing, _ in evidence.values())
    missing_evidence = [
        {'requirement_id': row['requirement_id'], 'files': missing}
        for row in backlog
        for _, missing in [evidence[row['requirement_id']]]
        if missing
    ]

    technically_ready_ids = []
    for row in backlog:
        milestones_ready = all(
            row[field] in VALIDATED_STATUSES | {'NOT_APPLICABLE'}
            for field in TECHNICAL_REQUIREMENTS
        )
        files_exist = bool(evidence[row['requirement_id']][0]) and not evidence[row['requirement_id']][1]
        if (row['implementation_status'] in VALIDATED_STATUSES
                and milestones_ready and files_exist):
            technically_ready_ids.append(row['requirement_id'])

    food_safety = [row for row in backlog if row['priority'] == 'P2']
    food_safety_blockers = [
        row['requirement_id'] for row in food_safety
        if row['implementation_status'] not in VALIDATED_STATUSES
        or row['mathematical_implementation_status'] not in VALIDATED_STATUSES
        or row['automated_test_status'] not in VALIDATED_STATUSES
        or row['business_validation_status'] != 'BUSINESS_VALIDATED'
    ]
    return {
        'as_of': max(row['last_updated'] for row in backlog),
        'overall_status': 'READY' if counts['BUSINESS_VALIDATED'] == len(backlog) else 'NOT_READY',
        'summary': {
            'total': len(backlog),
            'completed': counts['BUSINESS_VALIDATED'],
            'technically_validated': counts['TECHNICALLY_VALIDATED'],
            'business_validated': counts['BUSINESS_VALIDATED'],
            'in_progress': counts['IN_PROGRESS'],
            'analysis': counts['ANALYSIS'],
            'not_started': counts['NOT_STARTED'],
            'blocked': counts['BLOCKED'],
            'technical_readiness_percent': round(len(technically_ready_ids) * 100 / len(backlog), 1),
            'business_readiness_percent': round(counts['BUSINESS_VALIDATED'] * 100 / len(backlog), 1),
        },
        'coverage': {
            key: _coverage(backlog, field)
            for key, field in (
                ('mathematical', 'mathematical_implementation_status'),
                ('data_model', 'data_model_status'),
                ('ui', 'ui_implementation_status'),
                ('standard_solver', 'standard_solver_integration_status'),
                ('ai_solver', 'ai_solver_integration_status'),
                ('automated_tests', 'automated_test_status'),
                ('business_validation', 'business_validation_status'),
            )
        },
        'by_priority': by_priority,
        'food_safety_gate': {
            'ready': not food_safety_blockers,
            'blocking_requirements': food_safety_blockers,
        },
        'traceability': {
            'requirements': len(traceability_ids),
            'unmapped_requirements': sorted(backlog_ids - traceability_ids),
        },
        'evidence': {
            'requirements_with_existing_files': evidenced,
            'requirements_without_existing_files': len(backlog) - evidenced,
            'missing_files': missing_evidence,
        },
        'requirements': backlog,
    }
