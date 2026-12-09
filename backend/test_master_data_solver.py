import pytest

from master_data_scenario import build_test_scenario
from solver import InfeasiblePlanError, optimize


def small_network():
    return {
        'periods': 1,
        'skus': {'A': {'labor_hours': 1, 'bom': {'X': 1}}},
        'plants': {
            'P': {
                'capacity': [10],
                'labor_hours': [10],
                'unit_cost': 1,
                'components': {'X': [10]},
            },
        },
        'dcs': {'D': {'opening_inventory': {'A': 0}, 'safety_stock': {'A': 0}}},
        'markets': {'M': {'priority': 1}},
        'demand': {'M': {'A': [5]}},
        'inbound_lanes': [
            {'from': 'P', 'to': 'D', 'capacity': 10, 'cost': 0.1, 'lead_periods': 0},
        ],
        'outbound_lanes': [
            {'from': 'D', 'to': 'M', 'capacity': 10, 'cost': 0.1},
        ],
        'shortage_penalty': 500,
    }


def test_master_data_adapter_builds_bounded_existing_solver_input():
    scenario = build_test_scenario()

    assert scenario['metadata']['synthetic_only'] is True
    assert scenario['metadata']['source_dataset'] == 'enterprise_europe'
    assert scenario['strict_production_capabilities'] is True
    assert scenario['line_capabilities']
    assert scenario['supplier_sources']
    assert scenario['storage_capacity']
    assert scenario['market_service_targets']
    assert 'opening_inventory_factor' not in scenario['metadata']


def test_line_selection_obeys_minimum_and_maximum_batch_bounds():
    scenario = small_network()
    scenario['strict_production_capabilities'] = True
    scenario['plant_sku_capacity'] = {'P': {'A': [10]}}
    scenario['line_capabilities'] = {
        'P': {
            'A': [{
                'line_id': 'L1',
                'capacity_by_week': [10],
                'minimum_batch_units': 3,
                'maximum_batch_units': 4,
            }],
        },
    }

    result = optimize(scenario)

    assert result['solver_engine'] == 'scipy_highs_milp'
    assert result['weekly_summary'][0]['production'] == pytest.approx(4)
    assert result['production_by_line'][0]['quantity'] == pytest.approx(4)
    assert result['shortage'] == pytest.approx(1)


def test_supplier_purchase_respects_minimum_order_and_supplier_capacity():
    scenario = small_network()
    scenario['supplier_sources'] = [{
        'supplier_id': 'S1',
        'plant_id': 'P',
        'component_id': 'X',
        'capacity_by_week': [10],
        'unit_cost': 0.25,
        'minimum_order_quantity': 4,
    }]
    scenario['supplier_material_capacity'] = {'S1': {'X': [10]}}

    result = optimize(scenario)

    assert result['solver_engine'] == 'scipy_highs_milp'
    assert result['sourcing_decisions'][0]['quantity'] == pytest.approx(5)
    assert result['procurement_cost_eur'] == pytest.approx(1.25)
    assert result['weekly_summary'][0]['production'] == pytest.approx(5)


def test_milp_execution_does_not_disrupt_a_subsequent_lp():
    mixed_integer = small_network()
    mixed_integer['supplier_sources'] = [{
        'supplier_id': 'S1',
        'plant_id': 'P',
        'component_id': 'X',
        'capacity_by_week': [10],
        'unit_cost': 0.25,
        'minimum_order_quantity': 4,
    }]
    mixed_integer['supplier_material_capacity'] = {'S1': {'X': [10]}}

    assert optimize(mixed_integer)['solver_engine'] == 'scipy_highs_milp'
    assert optimize(small_network())['solver_engine'] == 'scipy_highs_lp'


def test_strict_plant_cap_and_dc_compatibility_are_enforced():
    scenario = small_network()
    scenario['strict_production_capabilities'] = True
    scenario['plant_sku_capacity'] = {'P': {'A': [2]}}

    result = optimize(scenario)

    assert result['weekly_summary'][0]['production'] == pytest.approx(2)
    assert result['shortage'] == pytest.approx(3)

    scenario['dc_sku_compatible'] = {'D': {'A': False}}
    result = optimize(scenario)
    assert result['fulfilled'] == pytest.approx(0)
    assert all(flow['kind'] == 'short' for flow in result['flows'])


def test_unattainable_market_fill_target_is_reported_as_infeasible():
    scenario = small_network()
    scenario['strict_production_capabilities'] = True
    scenario['plant_sku_capacity'] = {'P': {'A': [2]}}
    scenario['market_service_targets'] = {'M': 0.9}

    with pytest.raises(InfeasiblePlanError):
        optimize(scenario)
