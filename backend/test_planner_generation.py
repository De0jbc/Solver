"""Generation payload regressions without a live model or solver execution."""
import json
from generate_data import generate
import planner_workbench


def _capture(monkeypatch, count):
    payload = {}
    cards = [{'id': f'MODEL-{index}', 'title': 'Capacity hypothesis',
              'category': 'production', 'description': 'Test existing manufacturing capacity.',
              'rationale': 'Measure the modeled service trade-off.',
              'actions': [{'type': 'plant_capacity', 'plant': 'PLANT_ES', 'factor': 1.1,
                           'start_week': 1, 'end_week': 4}]}
             for index in range(count)]

    def request(path, body, timeout):
        assert path == '/api/chat'
        assert timeout == 120
        payload.update(body)
        return {'message': {'content': json.dumps({'planning_objective': 'Improve service',
                                                   'recommendations': cards})}}

    monkeypatch.setattr('ollama_agent._request', request)
    return payload


def _variant(schema, category):
    return next(variant for variant in schema['$defs']['Recommendation']['anyOf']
                if variant['properties']['category'].get('const') == category)


def test_compact_generation_uses_exact_count_and_server_status_defaults(monkeypatch):
    payload = _capture(monkeypatch, 3)
    source = generate()
    bundle = planner_workbench._generate('Suggest three planning options.', source)
    schema = payload['format']
    production = _variant(schema, 'production')
    cards = production['properties']
    assert schema['properties']['recommendations']['minItems'] == 3
    assert schema['properties']['recommendations']['maxItems'] == 3
    assert cards['actions']['minItems'] == 1
    assert cards['actions']['maxItems'] == 1
    assert cards['supported']['const'] is True
    assert 'supported' in production['required']
    assert cards['description']['maxLength'] == 180
    assert not {'selected', 'estimated_impact', 'solver_status', 'requires_confirmation'} & cards.keys()
    definitions = schema['$defs']
    assert definitions['PlantCapacity']['properties']['plant']['enum'] == list(source['plants'])
    assert definitions['PlantCapacity']['properties']['start_week']['maximum'] == source['periods']
    assert definitions['PlantCapacity']['properties']['end_week']['maximum'] == source['periods']
    assert definitions['DemandChange']['properties']['market']['enum'] == list(source['markets'])
    assert 'DC_ES' not in definitions['DemandChange']['properties']['market']['enum']
    assert definitions['SafetyStock']['properties']['dc']['enum'] == list(source['dcs'])
    assert definitions['SafetyStock']['properties']['sku']['enum'] == list(source['skus'])
    assert 'CAN' in definitions['ComponentSupply']['properties']['component']['enum']
    expected = {'production': {'PlantCapacity', 'PlantLabor', 'ComponentSupply'},
                'transportation': {'LaneCapacity', 'LaneCost'},
                'inventory': {'SafetyStock', 'OpeningInventory'},
                'demand_service': {'DemandChange', 'MarketPriority'}}
    for category, actions in expected.items():
        properties = _variant(schema, category)['properties']
        references = properties['actions']['items']['anyOf']
        assert {reference['$ref'].split('/')[-1] for reference in references} == actions
    unsupported = next(item for item in definitions['Recommendation']['anyOf']
                       if item['properties']['supported']['const'] is False)
    assert unsupported['properties']['actions']['maxItems'] == 0
    assert 'supported' in unsupported['required']
    assert sum(len(message['content']) for message in payload['messages']) < 7500
    network = json.loads(payload['messages'][1]['content'])['network']
    assert network['skus'] == list(source['skus'])
    assert network['inbound_routes'] == [[lane['from'], lane['to']] for lane in source['inbound_lanes']]
    assert all('components' in data and 'unit_cost' not in data for data in network['plants'].values())
    assert payload['options']['num_predict'] == 1800
    for card in planner_workbench._cards(bundle, source):
        assert card['supported'] is True
        assert card['selected'] is False
        assert card['estimated_impact'] is None
        assert card['solver_status'] == 'not_executed'
        assert card['requires_confirmation'] is True


def test_coordinated_schema_and_contradictory_model_cards(monkeypatch):
    payload = _capture(monkeypatch, 2)
    source = generate()
    bundle = planner_workbench._generate('Suggest two coordinated scenarios across production and transport.', source)
    schema = payload['format']
    assert len(bundle.recommendations) == 2
    assert schema['properties']['recommendations']['minItems'] == 2
    assert schema['properties']['recommendations']['maxItems'] == 2
    combined = _variant(schema, 'combined')['properties']['actions']
    assert combined['minItems'] == 2
    assert combined['maxItems'] == 8
    assert len(combined['items']['anyOf']) == 9
    original = bundle.recommendations[0]
    contradictions = [original.model_copy(update={'supported': False}),
                      original.model_copy(update={'category': 'inventory'}),
                      original.model_copy(update={'category': 'combined'})]
    for recommendation in contradictions:
        bad_bundle = bundle.model_copy(update={'recommendations': [recommendation]})
        card = planner_workbench._cards(bad_bundle, source)[0]
        assert card['supported'] is False
        assert card['validation_status'] == 'invalid'
        assert card['validation_errors']


def test_offline_directions_are_scoped_to_the_changed_input():
    source = generate()
    cases = [
        ('Suggest eight options. Reduce production capacity.', 'plant_capacity', 0.85),
        ('Suggest eight options. Reduce lane capacity.', 'lane_capacity', 0.8),
        ('Suggest eight options. Decrease demand forecasts.', 'demand_change', 0.8),
        ('Suggest eight options. Reduce transportation costs.', 'plant_capacity', 1.15),
        ('Suggest eight options. Increase production capacity while reducing cost.', 'plant_capacity', 1.15),
    ]
    for question, kind, factor in cases:
        bundle = planner_workbench._offline_bundle(question, source)
        actions = [action for card in bundle.recommendations for action in card.actions if action.type == kind]
        assert actions, question
        assert all(action.factor == factor for action in actions), question


def test_offline_closure_and_stock_increase_keep_the_requested_direction():
    source = generate()
    for question in ('The Spanish plant is closed.', 'Close the Spanish plant.', 'Analyze a plant outage in Spain.'):
        first = planner_workbench._offline_bundle(question, source).recommendations[0]
        assert first.actions[0].type == 'plant_capacity'
        assert first.actions[0].plant == 'PLANT_ES'
        assert first.actions[0].factor == 0
    for question in ('Suggest eight options. Increase safety stock.', 'Suggest eight options. Increase inventory.'):
        bundle = planner_workbench._offline_bundle(question, source)
        action = next(action for card in bundle.recommendations for action in card.actions if action.type == 'safety_stock')
        assert action.quantity > source['dcs'][action.dc]['safety_stock'][action.sku]
