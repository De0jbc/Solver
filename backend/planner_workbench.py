"""Human-reviewed planning options, strict solver edits, and immutable run evidence.

Ollama schema contract: https://docs.ollama.com/capabilities/structured-outputs
Runs are local process memory, expire after one hour, and never publish plans.
"""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from datetime import datetime, timezone
from math import isfinite
from threading import RLock
from time import monotonic
from typing import Annotated, Literal
from uuid import uuid4
import json
import os
import re

from fastapi import APIRouter, HTTPException
from openai import OpenAIError
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from decision_lab import OPTIONS, evaluate, modify
from planning_report import create_report
from solver import optimize
import ollama_agent

Policy = Literal['balanced', 'service_first', 'cost_first']
Category = Literal['production', 'transportation', 'inventory', 'demand_service', 'combined']
Identifier = Annotated[str, Field(min_length=1, max_length=100)]
OptionID = Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{1,64}$')]
Week = Annotated[int, Field(ge=1, le=52)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, allow_inf_nan=False)


class Window(StrictModel):
    start_week: Week
    end_week: Week


class PlantCapacity(Window):
    type: Literal['plant_capacity']
    plant: Identifier
    factor: float = Field(ge=0, le=2)


class PlantLabor(Window):
    type: Literal['plant_labor']
    plant: Identifier
    delta_hours: float = Field(ge=-100000, le=100000)


class ComponentSupply(Window):
    type: Literal['component_supply']
    plant: Identifier
    component: Identifier
    delta_quantity: float = Field(ge=-10000000, le=10000000)


class LaneCapacity(StrictModel):
    type: Literal['lane_capacity']
    lane_type: Literal['inbound', 'outbound']
    source: Identifier
    target: Identifier
    factor: float = Field(ge=0, le=5)


class LaneCost(LaneCapacity):
    type: Literal['lane_cost']


class DemandChange(Window):
    type: Literal['demand_change']
    market: Identifier
    sku: Identifier
    factor: float = Field(ge=0, le=5)


class MarketPriority(StrictModel):
    type: Literal['market_priority']
    market: Identifier
    priority: float = Field(ge=0.1, le=20)


class SafetyStock(StrictModel):
    type: Literal['safety_stock']
    dc: Identifier
    sku: Identifier
    quantity: float = Field(ge=0, le=100000000)


class OpeningInventory(SafetyStock):
    type: Literal['opening_inventory']


Action = Annotated[PlantCapacity | PlantLabor | ComponentSupply | LaneCapacity |
                   LaneCost | DemandChange | MarketPriority | SafetyStock |
                   OpeningInventory, Field(discriminator='type')]
ACTION = TypeAdapter(Action)


class Recommendation(StrictModel):
    id: OptionID
    title: str = Field(min_length=1, max_length=160)
    category: Category
    description: str = Field(min_length=1, max_length=700)
    rationale: str = Field(min_length=1, max_length=700)
    actions: list[Action] = Field(max_length=8)
    supported: bool = True
    selected: Literal[False] = False
    estimated_impact: None = None
    solver_status: Literal['not_executed'] = 'not_executed'
    requires_confirmation: Literal[True] = True
    assumptions: list[str] = Field(default_factory=list, max_length=8)


class RecommendationBundle(StrictModel):
    planning_objective: str = Field(min_length=1, max_length=1200)
    recommendations: list[Recommendation] = Field(min_length=1, max_length=8)


class RecommendationRequest(StrictModel):
    question: str = Field(min_length=3, max_length=1200)
    baseline: dict | None = None
    provider: Literal['auto', 'openai', 'ollama', 'offline'] = 'auto'
    policy: Policy = 'balanced'


class SelectedOption(StrictModel):
    id: OptionID
    title: str = Field(min_length=1, max_length=160)
    actions: list[dict] = Field(min_length=1, max_length=64)


class SelectionRequest(StrictModel):
    baseline: dict | None = None
    policy: Policy = 'balanced'
    mode: Literal['combined', 'independent'] = 'combined'
    options: list[SelectedOption] = Field(default_factory=list, max_length=8)
    action_order: list[str] | None = Field(default=None, max_length=64)


class SimulationRequest(SelectionRequest):
    confirmed: bool = False


class RunReportRequest(StrictModel):
    format: Literal['markdown', 'pptx'] = 'markdown'
    case_id: str = 'combined'
    provider: Literal['auto', 'openai', 'ollama', 'offline'] = 'auto'
    use_llm: bool = True


NOT_IMPLEMENTED = ['plant consolidation', 'arbitrary route creation', 'vehicle scheduling',
                   'inventory transfers', 'ABC classification',
                   'plant-SKU manufacturing eligibility changes']
CATEGORY_ACTIONS = {
    'production': {'plant_capacity': 'PlantCapacity', 'plant_labor': 'PlantLabor',
                   'component_supply': 'ComponentSupply'},
    'transportation': {'lane_capacity': 'LaneCapacity', 'lane_cost': 'LaneCost'},
    'inventory': {'safety_stock': 'SafetyStock', 'opening_inventory': 'OpeningInventory'},
    'demand_service': {'demand_change': 'DemandChange', 'market_priority': 'MarketPriority'},
}
METRICS = ('fill_rate', 'shortage', 'physical_cost_eur', 'freight_cost_eur')
WARNING = ('Hypothetical planning inputs; no operational plan is approved or published. '
           'Opening inventory excludes acquisition cost. Safety stock applies at horizon end.')
_RUNS: OrderedDict[str, tuple[float, dict]] = OrderedDict()
_RUN_LOCK = RLock()
RUN_LIMIT = 24
RUN_TTL_SECONDS = 3600


def capabilities():
    return {'options': {name: list(fields) for name, fields in OPTIONS.items()},
            'max_steps': 8, 'not_implemented': NOT_IMPLEMENTED,
            'notes': ['Plant capacity is a per-SKU weekly upper bound in this compact LP.',
                      'Labor and components are shared across SKUs.',
                      'Safety stock is a terminal target; routes are existing lanes only.',
                      'Fill rate is modeled volume service, not order-level OTIF.']}


def _source(candidate, default_base, validate_scenario):
    source = deepcopy(default_base if candidate is None else candidate)
    # Existing API validation is intentionally compact; check the remaining LP data
    # before recommending edits, without running the mathematical solver.
    def number(value, label):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
            raise ValueError(f'{label} must be a finite nonnegative number')
    def series(values, label):
        if not isinstance(values, list) or len(values) != source['periods']:
            raise ValueError(f'{label} must match the planning horizon')
        for value in values:
            number(value, label)
    try:
        if type(source.get('periods')) is not int or not 1 <= source['periods'] <= 52:
            raise ValueError('periods must be an integer between one and fifty-two')
        validate_scenario(source)
        for key in ('plants', 'dcs', 'markets', 'skus'):
            if not isinstance(source[key], dict) or not source[key]:
                raise ValueError(f'{key} must contain network entities')
        for plant, data in source['plants'].items():
            series(data['capacity'], f'{plant} capacity')
            series(data['labor_hours'], f'{plant} labor')
            number(data['unit_cost'], f'{plant} cost')
            for component, values in data['components'].items():
                series(values, f'{plant}/{component}')
        for sku, data in source['skus'].items():
            number(data['labor_hours'], f'{sku} labor')
            for component, value in data['bom'].items():
                number(value, f'{sku}/{component}')
        for dc, data in source['dcs'].items():
            for field in ('opening_inventory', 'safety_stock'):
                for sku, value in data[field].items():
                    if sku not in source['skus']:
                        raise ValueError(f'Unknown SKU in {dc}/{field}')
                    number(value, f'{dc}/{sku}/{field}')
        for market, data in source['markets'].items():
            number(data['priority'], f'{market} priority')
            for sku in source['skus']:
                series(source['demand'][market][sku], f'{market}/{sku} demand')
        for lane_type, origin, destination in [('inbound', 'plants', 'dcs'), ('outbound', 'dcs', 'markets')]:
            seen = set()
            for lane in source[lane_type + '_lanes']:
                route = (lane['from'], lane['to'])
                if route in seen or route[0] not in source[origin] or route[1] not in source[destination]:
                    raise ValueError(f'Invalid or duplicate {lane_type} route')
                seen.add(route)
                number(lane['capacity'], 'Lane capacity')
                number(lane['cost'], 'Lane cost')
                if lane_type == 'inbound' and (type(lane['lead_periods']) is not int or lane['lead_periods'] < 0):
                    raise ValueError('Inbound lead periods must be nonnegative integers')
        number(source.get('shortage_penalty', 500), 'Shortage penalty')
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        raise HTTPException(422, f'Invalid baseline: {exc}') from exc
    return source


def _action(raw, source):
    decision = ACTION.validate_python(raw).model_dump()
    # modify validates real plants, DCs, markets, SKUs, plant components, exact
    # existing routes and horizon-relative week ranges on an isolated copy.
    modify(source, decision)
    return decision


def _error_text(exc):
    if isinstance(exc, ValidationError):
        return '; '.join('.'.join(map(str, issue['loc'])) + ': ' + issue['msg']
                         for issue in exc.errors(include_url=False, include_input=False))
    return str(exc)


def _selection(req, source):
    errors, warnings, options, flat = [], [], [], []
    ids = [option.id for option in req.options]
    if not ids:
        errors.append({'option_id': None, 'action_index': None, 'message': 'Select at least one option'})
    if len(ids) != len(set(ids)):
        errors.append({'option_id': None, 'action_index': None, 'message': 'Option IDs must be unique'})
    count = sum(len(option.actions) for option in req.options)
    if count > 8:
        errors.append({'option_id': None, 'action_index': None,
                       'message': 'Maximum eight underlying solver actions; select a smaller combination'})
    touched = set()
    for option in req.options:
        issues = []
        for index, raw in enumerate(option.actions):
            try:
                action = _action(raw, source)
                flat.append((f'{option.id}:{index}', option.id, action))
                identity = (action['type'],) + tuple(str(action.get(k, '')) for k in
                                                    ('plant', 'dc', 'market', 'sku', 'component', 'lane_type', 'source', 'target'))
                if identity in touched and req.mode == 'combined':
                    warnings.append('Overlapping ' + action['type'] + ' edits: multipliers compound; absolute values overwrite in the chosen sequence.')
                touched.add(identity)
                if action['type'] == 'opening_inventory':
                    warnings.append('Opening inventory assumes external stock availability; acquisition cost is excluded.')
                if action['type'] == 'safety_stock':
                    warnings.append('Safety stock constrains closing inventory at the final week only.')
                if action['type'] == 'demand_change':
                    warnings.append('Demand changes alter the service denominator; compare demand and fulfilled cases alongside fill rate.')
                if action['type'] == 'lane_cost':
                    warnings.append('Transport cost changes are unverified input assumptions requiring commercial review.')
            except (ValidationError, ValueError, KeyError, TypeError, OverflowError) as exc:
                message = _error_text(exc)
                issues.append(message)
                errors.append({'option_id': option.id, 'action_index': index, 'message': message})
        options.append({'id': option.id, 'valid': not issues, 'errors': issues})
    if req.mode == 'combined' and req.action_order is not None:
        expected = [f'{option.id}:{index}' for option in req.options for index in range(len(option.actions))]
        if len(req.action_order) != len(expected) or set(req.action_order) != set(expected):
            errors.append({'option_id': None, 'action_index': None,
                           'message': 'action_order must be an exact permutation of every selected option ID and action index'})
        elif not errors:
            lookup = {key: (key, option_id, action) for key, option_id, action in flat}
            flat = [lookup[key] for key in req.action_order]
    warnings.append('Input validation checks compatibility; mathematical feasibility is established only by simulation.')
    return {'valid': not errors, 'errors': errors, 'warnings': list(dict.fromkeys(warnings)),
            'action_count': count, 'max_actions': 8, 'options': options}, flat


def _offline_bundle(question, base):
    q = question.lower()
    def direction(noun_pattern):
        # Read the closest directional verb next to this particular input.
        # A request to reduce cost must not silently reduce plant capacity.
        negative = {'reduce', 'reduced', 'reducing', 'reduction', 'decrease', 'decreased',
                    'decreasing', 'lower', 'lowered', 'cut'}
        positive = {'increase', 'increased', 'increasing', 'raise', 'raised', 'expand',
                    'expanded', 'boost', 'improve', 'more', 'higher'}
        vocabulary = negative | positive
        for match in re.finditer(noun_pattern, q):
            before = re.split(r'[.;!?]', q[:match.start()])[-1].split()[-3:]
            after = re.split(r'[.;!?]', q[match.end():])[0].split()[:3]
            nearby = [word.strip(',():') for word in before if word.strip(',():') in vocabulary]
            if nearby:
                return -1 if nearby[-1] in negative else 1
            nearby = [word.strip(',():') for word in after if word.strip(',():') in vocabulary]
            if nearby:
                return -1 if nearby[0] in negative else 1
        return 0
    production_direction = direction(r'\b(?:production|plant|manufacturing)\s+capacity\b')
    lane_direction = direction(r'\b(?:lane|transport(?:ation)?|corridor|inbound|outbound)\s+capacity\b')
    demand_direction = direction(r'\b(?:demand(?:\s+forecasts?)?|forecasts?)\b')
    inventory_direction = direction(r'\b(?:safety\s+stock|inventory|terminal\s+stock)\b')
    closure = bool(re.search(r'\b(?:shutdown|outage|closed|close|closing)\b', q))
    aliases = {'spain': 'ES', 'spanish': 'ES', 'france': 'FR', 'french': 'FR',
               'germany': 'DE', 'german': 'DE', 'poland': 'PL', 'italy': 'IT',
               'united kingdom': 'UK', 'britain': 'UK'}
    preferred = next((code for word, code in aliases.items() if word in q), None)
    plant = next((p for p in base['plants'] if p.lower() in q), None)
    plant = plant or next((p for p in base['plants'] if preferred and p.endswith('_' + preferred)), next(iter(base['plants'])))
    dc = next((d for d in base['dcs'] if preferred and d.endswith('_' + preferred)), next(iter(base['dcs'])))
    sku = next((s for s in base['skus'] if s.lower() in q), next(iter(base['skus'])))
    market = next((m for m in base['markets'] if m.lower() in q),
                  max(base['markets'], key=lambda m: sum(sum(v) for v in base['demand'][m].values())))
    window = {'start_week': 1, 'end_week': base['periods']}
    capacity = {'type': 'plant_capacity', 'plant': plant, 'factor': 0.85 if production_direction < 0 else 1.15, **window}
    choices = []
    def add(key, title, category, description, rationale, actions, assumptions=None):
        choices.append((key, {'id': 'OPT-' + str(len(choices) + 1).zfill(3), 'title': title,
                       'category': category, 'description': description, 'rationale': rationale,
                       'actions': actions, 'assumptions': assumptions or ['Unverified hypothesis; no impact has been simulated.']}))
    add('capacity', f'Test capacity at {plant}', 'production', 'Evaluate an edited weekly production bound at the existing plant.',
        'Test whether capacity can relieve shortages given shared labor, component and transport constraints.', [capacity])
    lanes = base['inbound_lanes'] + base['outbound_lanes']
    lane = next((l for l in base['inbound_lanes'] if l['from'] == plant), lanes[0] if lanes else None)
    lane_action = None
    if lane:
        lane_type = 'inbound' if lane in base['inbound_lanes'] else 'outbound'
        lane_action = {'type': 'lane_capacity', 'lane_type': lane_type, 'source': lane['from'], 'target': lane['to'], 'factor': 0.8 if lane_direction < 0 else 1.2}
        add('transport', f'Test existing corridor {lane["from"]} to {lane["to"]}', 'transportation',
            'Evaluate a changed capacity assumption on a validated existing transport lane.',
            'Test whether the current corridor restricts feasible supply.', [lane_action])
        add('cost', 'Test transport cost assumptions', 'transportation', 'Evaluate a lower transport tariff on the same existing lane.',
            'Test the routing and modeled cost response to a commercially unverified tariff assumption.',
            [{**lane_action, 'type': 'lane_cost', 'factor': 0.9}])
    stock = base['dcs'][dc]['safety_stock'].get(sku, 0)
    increase = inventory_direction > 0 or any(word in q for word in ('protect', 'critical', 'higher stock'))
    quantity = stock + 50 if increase else stock * 0.8
    add('inventory', f'Review terminal stock at {dc}', 'inventory', 'Evaluate an edited terminal inventory target for a validated SKU.',
        'Test the service and inventory trade-off; the solver enforces safety stock at horizon end only.',
        [{'type': 'safety_stock', 'dc': dc, 'sku': sku, 'quantity': quantity}])
    add('priority', f'Protect {market}', 'demand_service', 'Evaluate a higher shortage-penalty priority for the selected market.',
        'Test how relative market protection redistributes supply during shortages.',
        [{'type': 'market_priority', 'market': market, 'priority': min(20, base['markets'][market]['priority'] + 1)}])
    add('demand', f'Test demand assumptions in {market}', 'demand_service', 'Evaluate a demand variation hypothesis for an existing market and SKU.',
        'Stress-test the supply plan; a changed demand denominator affects service comparisons.',
        [{'type': 'demand_change', 'market': market, 'sku': sku, 'factor': 0.8 if demand_direction < 0 else 1.2, **window}])
    add('labor', f'Test labor availability at {plant}', 'production', 'Evaluate additional weekly labor hours at the existing plant.',
        'Test whether shared labor restricts production while keeping other limits unchanged.',
        [{'type': 'plant_labor', 'plant': plant, 'delta_hours': 40, **window}])
    if base['plants'][plant]['components']:
        component = next(iter(base['plants'][plant]['components']))
        add('component', f'Test {component} availability', 'production', 'Evaluate additional component supply at the existing plant.',
            'Test whether the selected material restricts feasible production.',
            [{'type': 'component_supply', 'plant': plant, 'component': component, 'delta_quantity': 500, **window}])
    if lane_action:
        add('combined', 'Coordinate production and transport', 'combined', 'Evaluate manufacturing capacity and its existing transport corridor together.',
            'Test whether coordinated changes overcome interacting bounds.', [capacity, lane_action])
    add('opening', f'Test available opening stock at {dc}', 'inventory', 'Evaluate an external opening stock availability assumption.',
        'Measure service conditional on stock already being available; procurement cost is not modeled.',
        [{'type': 'opening_inventory', 'dc': dc, 'sku': sku,
          'quantity': base['dcs'][dc]['opening_inventory'].get(sku, 0) + 100}])
    add('shutdown', f'Stress-test shutdown of {plant}', 'production', 'Set the existing plant capacity bound to zero over the planning horizon.',
        'Measure network resilience to this hypothetical manufacturing outage.', [{**capacity, 'factor': 0}])
    priorities = ['shutdown'] if closure else []
    for terms, key in [(('shutdown', 'outage', 'close plant'), 'shutdown'),
                       (('combined', 'coordinate', 'combination'), 'combined'),
                       (('labor', 'hours', 'staff'), 'labor'), (('component', 'material'), 'component'),
                       (('promotion', 'demand', 'forecast'), 'demand'),
                       (('critical', 'priority', 'protect'), 'priority'),
                       (('opening',), 'opening'), (('inventory', 'stock'), 'inventory'),
                       (('cost', 'tariff', 'freight'), 'cost'),
                       (('transport', 'lane', 'corridor'), 'transport')]:
        if any(term in q for term in terms):
            priorities.append(key)
    priorities += ['capacity', 'transport', 'inventory']
    indexed = dict(choices)
    ordered = list(dict.fromkeys(priorities + list(indexed)))
    words = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8}
    count = next((n for word, n in words.items() if re.search(r'\b' + word + r'\b', q)), 3)
    match = re.search(r'\b([1-8])\s+(?:options|scenarios|recommendations)', q)
    if match:
        count = int(match.group(1))
    recommendations = [indexed[key] for key in ordered if key in indexed][:count]
    unsupported = next((name for name in NOT_IMPLEMENTED if name.lower() in q), None)
    if unsupported:
        recommendations = [{'id': 'FUTURE', 'title': unsupported.title(), 'category': 'combined',
                            'description': 'This capability has no implemented mathematical formulation in the current solver.',
                            'rationale': 'Use supported parameter changes below as separate planning hypotheses.',
                            'actions': [], 'supported': False}] + recommendations[:max(0, count - 1)]
    for index, item in enumerate(recommendations, 1):
        item['id'] = f'OPT-{index:03d}'
    return RecommendationBundle.model_validate({'planning_objective': question, 'recommendations': recommendations})


def _openai_schema(schema):
    normalized = deepcopy(schema)
    normalized.get('$defs', {}).pop('Action', None)

    def convert(node):
        if isinstance(node, dict):
            const = node.pop('const', None)
            if const is not None:
                node['enum'] = [const]
            node.pop('discriminator', None)
            for value in node.values():
                convert(value)
        elif isinstance(node, list):
            for value in node:
                convert(value)

    convert(normalized)
    return normalized


def _generate(question, base, provider='ollama'):
    # Keep the decoder schema strict while avoiding status metadata and repeated
    # schemas in the language-model context. Small local models are sensitive to
    # both prompt size and verbose output on CPU-only installations.
    schema = RecommendationBundle.model_json_schema()
    # Constrain the local decoder to this exact network and planning horizon;
    # server-side action validation still checks route and component pairings.
    identifiers = {'plant': list(base['plants']), 'dc': list(base['dcs']),
                   'market': list(base['markets']), 'sku': list(base['skus']),
                   'component': sorted({component for data in base['plants'].values()
                                        for component in data['components']})}
    for definition in schema.get('$defs', {}).values():
        properties = definition.get('properties', {})
        for field, values in identifiers.items():
            if field in properties and values:
                properties[field]['enum'] = values
        for field in ('start_week', 'end_week'):
            if field in properties:
                properties[field]['maximum'] = base['periods']
    q = question.lower()
    counts = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
              'six': 6, 'seven': 7, 'eight': 8}
    count = next((value for word, value in counts.items()
                  if re.search(r'\b' + word + r'\b', q)), 3)
    match = re.search(r'\b([1-8])\s+(?:options|scenarios|recommendations)', q)
    if match:
        count = int(match.group(1))
    schema['properties']['planning_objective']['maxLength'] = 220
    schema['properties']['recommendations'].update({'minItems': count, 'maxItems': count})
    card_schema = schema['$defs']['Recommendation']['properties']
    for field in ('selected', 'estimated_impact', 'solver_status', 'requires_confirmation', 'assumptions'):
        card_schema.pop(field, None)
    card_schema['title']['maxLength'] = 100
    card_schema['description']['maxLength'] = 180
    card_schema['rationale']['maxLength'] = 180
    combined = any(word in q for word in ('combined', 'combination', 'coordinat', 'simultaneous',
                                          'multiple intervention', ' plus ', 'together'))
    card_schema['actions']['maxItems'] = 8 if combined else 1
    # Correlate category, executable status and actual solver action types.
    # Whole object alternatives keep the Ollama grammar explicit and avoid
    # contradictory supported=false cards containing executable interventions.
    template = schema['$defs']['Recommendation']
    variants = []
    groups = dict(CATEGORY_ACTIONS)
    if combined:
        groups['combined'] = {kind: definition for group in CATEGORY_ACTIONS.values()
                              for kind, definition in group.items()}
    for category, action_definitions in groups.items():
        variant = deepcopy(template)
        properties = variant['properties']
        properties['category'] = {'type': 'string', 'const': category}
        properties['supported'] = {'type': 'boolean', 'const': True}
        properties['actions'] = {'type': 'array', 'minItems': 2 if category == 'combined' else 1,
                                 'maxItems': 8 if combined else 1,
                                 'items': {'anyOf': [{'$ref': '#/$defs/' + definition}
                                                      for definition in action_definitions.values()]}}
        variant['required'] = list(dict.fromkeys(variant['required'] + ['supported']))
        variants.append(variant)
    unsupported = deepcopy(template)
    unsupported['properties']['supported'] = {'type': 'boolean', 'const': False}
    unsupported['properties']['actions'] = {'type': 'array', 'maxItems': 0}
    unsupported['required'] = list(dict.fromkeys(unsupported['required'] + ['supported']))
    variants.append(unsupported)
    schema['$defs']['Recommendation'] = {'anyOf': variants}
    network = {
        'periods': base['periods'],
        'plants': {plant: {'components': list(data['components']),
                   'weekly_capacity_range': [min(data['capacity']), max(data['capacity'])],
                   'weekly_labor_hours_range': [min(data['labor_hours']), max(data['labor_hours'])]}
                   for plant, data in base['plants'].items()},
        'dcs': {dc: {'opening_inventory': data['opening_inventory'], 'safety_stock': data['safety_stock']}
                for dc, data in base['dcs'].items()},
        'skus': list(base['skus']),
        'markets': [[market, data['priority']] for market, data in base['markets'].items()],
        'inbound_routes': [[lane['from'], lane['to']] for lane in base['inbound_lanes']],
        'outbound_routes': [[lane['from'], lane['to']] for lane in base['outbound_lanes']],
    }
    instruction = (
        f'Return exactly {count} concise planning options as JSON: planning_objective and recommendations. '
        'Each option has id, title, category, description, rationale, actions, supported. '
        'Use one short sentence for description and rationale. Omit all optional metadata. '
        'Use ONLY the provided entity IDs and existing routes. Input changes are unverified hypotheses; '
        'never claim simulated impacts, savings or numerical improvements. '
        'Categories: production, transportation, inventory, demand_service, combined. '
        'All action fields are required as listed below. Plant shutdown: plant_capacity factor=0. '
        'Capacity bounds are per SKU and week; labor and components are shared. '
        'Safety stock is terminal; opening inventory excludes acquisition cost. '
        'Not implemented: plant consolidation, route creation, vehicle scheduling, inventory transfers, '
        'ABC classification and manufacturing eligibility changes. Such options use supported=false, actions=[]. '
        'For windowed actions use integer weeks within the network horizon. '
        'Supported actions and required fields: ' + json.dumps({key: list(value) for key, value in OPTIONS.items()}))
    user_input = json.dumps({'question': question, 'network': network}, separators=(',', ':'))
    if provider == 'openai':
        import os
        from openai import OpenAI

        if not os.getenv('OPENAI_API_KEY'):
            raise ValueError('OPENAI_API_KEY is not configured')
        response = OpenAI(timeout=60, max_retries=1).responses.create(
            model=os.getenv('OPENAI_MODEL', 'gpt-5-mini'),
            instructions=instruction,
            input=user_input,
            text={'format': {'type': 'json_schema', 'name': 'planning_recommendations',
                             'strict': True, 'schema': _openai_schema(schema)}},
            max_output_tokens=4000,
            store=False,
        )
        return RecommendationBundle.model_validate_json(response.output_text)

    payload = {'model': ollama_agent.model_name(),
               'messages': [{'role': 'system', 'content': instruction},
                            {'role': 'user', 'content': user_input}],
               'format': schema, 'stream': False,
               'options': {'temperature': 0, 'num_predict': 1800}}
    response = ollama_agent._request('/api/chat', payload, timeout=120)
    return RecommendationBundle.model_validate_json(response['message']['content'])


def _resolve_provider(requested):
    if requested != 'auto':
        return requested
    configured = os.getenv('AI_PROVIDER', '').strip().lower()
    if configured in {'openai', 'ollama', 'offline'}:
        return configured
    return 'openai' if os.getenv('OPENAI_API_KEY') else 'ollama'


def _cards(bundle, source):
    cards = []
    for index, recommendation in enumerate(bundle.recommendations, 1):
        card = recommendation.model_dump()
        card['id'] = f'OPT-{index:03d}'
        issues = []
        if recommendation.supported and not recommendation.actions:
            issues.append('Executable recommendations must contain at least one supported action')
        if not recommendation.supported and recommendation.actions:
            issues.append('Unsupported recommendations cannot contain executable actions')
        if recommendation.supported:
            allowed = CATEGORY_ACTIONS.get(recommendation.category)
            if allowed is not None and any(action.type not in allowed for action in recommendation.actions):
                issues.append('Recommendation category does not match its solver actions')
            if recommendation.category == 'combined' and len(recommendation.actions) < 2:
                issues.append('Combined recommendations require at least two solver actions')
        for action in recommendation.actions:
            try:
                _action(action.model_dump(), source)
            except (ValidationError, ValueError, KeyError, TypeError, OverflowError) as exc:
                issues.append(_error_text(exc))
        card['supported'] = recommendation.supported and not issues
        card['validation_status'] = 'invalid' if issues else ('valid' if card['supported'] else 'not_implemented')
        card['validation_errors'] = issues
        card['assumptions'] = list(dict.fromkeys(card['assumptions'] + ['Unverified hypothesis; solver impacts have not been calculated.']))
        cards.append(card)
    return cards


def _delta(result, reference):
    return {key: round(result[key] - reference[key], 2) for key in METRICS}


def _execute(source, entries, baseline, policy):
    current = deepcopy(source)
    steps = [{'index': 0, 'label': 'Baseline', 'decision': None, 'result': baseline}]
    assessment = {'steps': steps, 'scenario': current, 'policy': policy, 'warning': WARNING,
                  'total_delta': _delta(baseline, baseline)}
    for index, (action_key, option_id, action) in enumerate(entries, 1):
        try:
            proposed, label = modify(current, action)
            result = optimize(proposed, policy)
        except (ValueError, RuntimeError, KeyError, TypeError, OverflowError) as exc:
            assessment['failed_step'] = {'index': index, 'decision': action, 'option_id': option_id,
                                         'action_key': action_key, 'error': str(exc)}
            return 'failed', assessment, str(exc)
        steps.append({'index': index, 'label': label, 'decision': action, 'option_id': option_id,
                      'action_key': action_key, 'result': result,
                      'delta_from_previous': _delta(result, steps[-1]['result'])})
        current = proposed
        assessment['scenario'] = current
        assessment['total_delta'] = _delta(result, baseline)
    return 'optimal', assessment, None


def _purge_runs():
    now = monotonic()
    expired = [key for key, (stored, _) in _RUNS.items() if now - stored > RUN_TTL_SECONDS]
    for key in expired:
        _RUNS.pop(key, None)
    while len(_RUNS) > RUN_LIMIT:
        _RUNS.popitem(last=False)


def create_router(default_base, validate_scenario):
    router = APIRouter(prefix='/planner', tags=['AI planning workbench'])

    @router.get('/capabilities')
    def get_capabilities():
        return capabilities()

    @router.post('/recommendations')
    def recommendations(req: RecommendationRequest):
        source = _source(req.baseline, default_base, validate_scenario)
        provider = _resolve_provider(req.provider)
        mode, notice = 'offline', 'Deterministic planning templates; all impacts remain unverified.'
        if provider in {'openai', 'ollama'}:
            try:
                bundle = _generate(req.question, source, provider=provider)
                mode = provider
                notice = f'{provider.title()} structured output; validated hypotheses await human selection and simulation.'
            except (OpenAIError, OSError, ValueError, KeyError, TypeError, TimeoutError, ImportError) as exc:
                bundle = _offline_bundle(req.question, source)
                mode = 'offline_fallback'
                notice = f'{provider.title()} unavailable or invalid structured output ({type(exc).__name__}); deterministic templates returned.'
        else:
            bundle = _offline_bundle(req.question, source)
        return {'request_id': 'REQ-' + uuid4().hex[:12], 'planning_objective': bundle.planning_objective,
                'recommendations': _cards(bundle, source), 'mode': mode, 'notice': notice,
                'capabilities': capabilities()}

    @router.post('/validate')
    def validate(req: SelectionRequest):
        source = _source(req.baseline, default_base, validate_scenario)
        assessment, _ = _selection(req, source)
        return assessment

    @router.post('/simulate')
    def simulate(req: SimulationRequest):
        if not req.confirmed:
            raise HTTPException(409, 'Explicit human confirmation is required before solver execution')
        source = _source(req.baseline, default_base, validate_scenario)
        validation, entries = _selection(req, source)
        if not validation['valid']:
            raise HTTPException(422, validation)
        try:
            # Reuse Decision Lab baseline semantics; all independent cases share
            # exactly this same executed result and the same source snapshot.
            baseline = evaluate(source, [], req.policy)['steps'][0]['result']
        except (ValueError, RuntimeError, KeyError, TypeError, OverflowError) as exc:
            raise HTTPException(422, f'Baseline solver failed: {exc}') from exc
        cases = []
        groups = [('combined', 'Combined scenario', entries)] if req.mode == 'combined' else [
            (option.id, option.title, [entry for entry in entries if entry[1] == option.id]) for option in req.options]
        for case_id, title, actions in groups:
            status, assessment, error = _execute(source, actions, baseline, req.policy)
            cases.append({'id': case_id, 'title': title, 'status': status, 'assessment': assessment, 'error': error})
        result = {'run_id': 'RUN-' + uuid4().hex, 'created_at': datetime.now(timezone.utc).isoformat(),
                  'mode': req.mode, 'policy': req.policy, 'baseline': baseline, 'cases': cases,
                  'options': [option.model_dump() for option in req.options],
                  'action_order': [key for key, _, _ in entries], 'warnings': validation['warnings'],
                  'evidence_retention': 'Local process memory, up to 24 runs, one hour; lost on restart.'}
        with _RUN_LOCK:
            _RUNS[result['run_id']] = (monotonic(), deepcopy(result))
            _purge_runs()
        return result

    @router.post('/runs/{run_id}/report')
    def report(run_id: str, req: RunReportRequest):
        with _RUN_LOCK:
            _purge_runs()
            stored = _RUNS.get(run_id)
            if stored is None:
                raise HTTPException(404, 'Executed run not found or expired; simulate the scenario first')
            run = deepcopy(stored[1])
        case = next((item for item in run['cases'] if item['id'] == req.case_id), None)
        if case is None:
            raise HTTPException(404, 'Case not found in the executed run')
        if case['status'] != 'optimal':
            raise HTTPException(409, 'A failed scenario has no feasible final result to report')
        provider = _resolve_provider(req.provider)
        if req.use_llm and provider == 'openai':
            result = create_report(case['assessment'], use_llm=True, provider='openai')
            result['notice'] += ' Report is generated from stored solver evidence; no solver rerun.'
        else:
            result = create_report(case['assessment'], use_llm=False, provider='offline')
            result['notice'] = 'Measured report from stored solver evidence; no solver rerun.'
        if req.use_llm and provider == 'ollama':
            try:
                message = ollama_agent.chat([{'role': 'system', 'content':
                    'Write a short qualitative interpretation of the supplied synthetic solver evidence. '
                    'Discuss the observed trade-offs, assumptions and next human review. Do not include any digits, '
                    'numerical quantities, percentages, dates, numbered lists, or numeric result claims. '
                    'The application adds a deterministic measured KPI report. Never claim operational execution. '
                    'Compare directions of changes from the supplied evidence only.'},
                    {'role': 'user', 'content': json.dumps(result['evidence'])}])
                commentary = (message.get('content') or '').strip()
                if not commentary or re.search(r'\d', commentary):
                    raise ValueError('AI commentary was empty or contained numerical claims')
                result['report'] += '\n\n## AI qualitative interpretation\n\n' + commentary
                result['mode'] = 'ollama'
                result['notice'] += ' AI commentary is qualitative; all numerical findings use the deterministic evidence table.'
            except (OSError, ValueError, KeyError, TypeError, TimeoutError) as exc:
                result['mode'] = 'offline_fallback'
                result['notice'] += f' AI commentary unavailable or rejected ({type(exc).__name__}); measured report retained.'
        result.update({'run_id': run_id, 'case_id': case['id'], 'executed_at': run['created_at']})
        if req.format == 'pptx':
            from powerpoint_report import create_powerpoint_report
            return create_powerpoint_report(result)
        return result

    return router


