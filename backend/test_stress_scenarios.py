import json

from generate_stress_scenarios import build
from solver import optimize


def test_stress_scenarios_are_solver_ready_and_exceed_supply(tmp_path):
    manifest = build(tmp_path)
    assert manifest['supply_changed'] is False
    assert [item['demand_multiplier'] for item in manifest['scenarios']] == [1, 2, 5, 10]

    results = {}
    for item in manifest['scenarios']:
        scenario = json.loads((tmp_path / item['file']).read_text(encoding='utf-8'))
        assert scenario['metadata']['demand_multiplier'] == item['demand_multiplier']
        results[item['demand_multiplier']] = optimize(scenario)

    assert results[1]['shortage'] == 0
    assert results[2]['shortage'] == 0
    assert results[5]['shortage'] > 0
    assert results[10]['shortage'] > results[5]['shortage']
    assert results[5]['fill_rate'] < results[1]['fill_rate']


def test_stress_generator_does_not_modify_baseline_data(tmp_path):
    from generate_data import generate

    baseline_before = generate()
    build(tmp_path)
    assert generate() == baseline_before
