"""Dashboard evidence reconciles physical flows, shared labor and LP cost units."""
from copy import deepcopy
import json
import pytest
from generate_data import generate
from solver import optimize


def network(periods=1):
    return {
        'periods': periods,
        'skus': {'A': {'labor_hours': 1, 'bom': {'X': 1}},
                 'B': {'labor_hours': 2, 'bom': {'X': 1}}},
        'plants': {'P': {'capacity': [50]*periods, 'labor_hours': [300]*periods,
                         'unit_cost': 2, 'components': {'X': [5000]*periods}}},
        'dcs': {'D': {'opening_inventory': {'A': 0, 'B': 0}, 'safety_stock': {'A': 0, 'B': 0}}},
        'markets': {'M': {'priority': 1}},
        'demand': {'M': {'A': [50]*periods, 'B': [50]*periods}},
        'inbound_lanes': [{'from': 'P', 'to': 'D', 'capacity': 50, 'cost': 0.5, 'lead_periods': 0}],
        'outbound_lanes': [{'from': 'D', 'to': 'M', 'capacity': 50, 'cost': 1}],
        'shortage_penalty': 200,
    }


def test_european_dashboard_reconciles_existing_solver_evidence():
    source = generate(periods=3)
    unchanged = deepcopy(source)
    result = optimize(source)
    assert source == unchanged
    weekly = result['weekly_summary']
    assert [row['week'] for row in weekly] == [1, 2, 3]
    for key in ('demand', 'fulfilled', 'shortage'):
        assert sum(row[key] for row in weekly) == pytest.approx(result[key], abs=0.03)
    for row in weekly:
        assert row['fulfilled'] + row['shortage'] == pytest.approx(row['demand'], abs=0.01)
    assert sum(row['production'] for row in weekly) == pytest.approx(
        sum(plant['produced'] for plant in result['production_utilization'].values()), abs=0.04)
    cost = sum(result[key] for key in ('production_cost_eur', 'freight_cost_eur', 'inventory_holding_cost_eur'))
    assert cost == pytest.approx(result['physical_cost_eur'], abs=0.02)
    production_cost = sum(flow['quantity']*source['plants'][flow['route'][0]]['unit_cost']
                          for flow in result['flows'] if flow['kind'] == 'prod')
    assert result['production_cost_eur'] == pytest.approx(production_cost, abs=0.02)
    for plant, labor in result['labor_utilization'].items():
        used = sum(flow['quantity']*source['skus'][flow['route'][1]]['labor_hours']
                   for flow in result['flows'] if flow['kind'] == 'prod' and flow['route'][0] == plant)
        assert labor['used_hours'] == pytest.approx(used, abs=0.02)
        assert labor['used_hours'] <= labor['available_hours'] + 0.01
    for dc, stock in result['inventory_by_dc'].items():
        inbound = sum(flow['quantity'] for flow in result['flows']
                      if flow['kind'] == 'in' and flow['route'][1] == dc)
        assert stock['opening'] + inbound - stock['shipped'] == pytest.approx(stock['closing'], abs=0.02)
        assert stock['closing'] == pytest.approx(sum(result['closing_inventory'][dc].values()), abs=0.02)
        assert stock['closing'] - stock['safety_target'] == pytest.approx(stock['buffer'], abs=0.01)
    assert all(lane['utilization_percent'] is None or lane['utilization_percent'] <= 100.01
               for lane in result['lane_utilization'])


@pytest.mark.parametrize('policy', ['balanced', 'service_first', 'cost_first'])
def test_two_sku_lane_peak_uses_each_actual_bound_instead_of_aggregate(policy):
    result = optimize(network(), policy)
    assert result['weekly_summary'] == [{'week': 1, 'demand': 100, 'fulfilled': 100,
                                         'shortage': 0, 'production': 100}]
    assert result['production_cost_eur'] == 200
    assert result['freight_cost_eur'] == 150
    assert result['inventory_holding_cost_eur'] == 0
    assert result['physical_cost_eur'] == 350
    assert result['labor_utilization']['P'] == {'used_hours': 150, 'available_hours': 300, 'utilization_percent': 50}
    assert result['inventory_by_dc']['D'] == {'opening': 0, 'shipped': 100, 'closing': 0, 'safety_target': 0, 'buffer': 0}
    for lane in result['lane_utilization']:
        assert lane['total_quantity'] == 100
        assert lane['peak_quantity'] == lane['capacity'] == 50
        assert lane['utilization_percent'] == 100
        assert lane['peak_week'] == 1 and lane['peak_sku'] in {'A', 'B'}
        assert lane['capacity_basis'] == 'per_sku_per_week'
        assert lane['per_sku_capacity'] is True


def test_shared_labor_binding_is_measured_independently_of_per_sku_capacity():
    source = network()
    source['plants']['P']['labor_hours'] = [60]
    result = optimize(source)
    assert result['fulfilled'] == 55 and result['shortage'] == 45
    assert result['weekly_summary'][0]['production'] == 55
    assert result['labor_utilization']['P'] == {'used_hours': 60, 'available_hours': 60, 'utilization_percent': 100}
    assert result['production_cost_eur'] == 110
    assert result['freight_cost_eur'] == 82.5
    assert result['physical_cost_eur'] == 192.5


def test_lead_time_inventory_and_holding_cost_follow_period_conservation():
    source = network(periods=2)
    source['plants']['P']['labor_hours'] = [200, 200]
    source['dcs']['D'] = {'opening_inventory': {'A': 10, 'B': 5}, 'safety_stock': {'A': 4, 'B': 3}}
    source['demand']['M'] = {'A': [8, 20], 'B': [4, 10]}
    source['inbound_lanes'][0]['lead_periods'] = 1
    result = optimize(source)
    assert result['weekly_summary'] == [
        {'week': 1, 'demand': 12, 'fulfilled': 12, 'shortage': 0, 'production': 34},
        {'week': 2, 'demand': 30, 'fulfilled': 30, 'shortage': 0, 'production': 0},
    ]
    assert result['inventory_by_dc']['D'] == {'opening': 15, 'shipped': 42, 'closing': 7, 'safety_target': 7, 'buffer': 0}
    assert result['production_cost_eur'] == 68
    assert result['freight_cost_eur'] == 59
    # End-of-week inventory is (2+1) after week one and (4+3) after week two.
    assert result['inventory_holding_cost_eur'] == 0.5
    assert result['physical_cost_eur'] == 127.5
    assert result['labor_utilization']['P'] == {'used_hours': 46, 'available_hours': 400, 'utilization_percent': 11.5}
    inbound, outbound = result['lane_utilization']
    assert (inbound['kind'], inbound['peak_sku'], inbound['peak_week'], inbound['peak_quantity']) == ('inbound', 'A', 1, 22)
    assert (outbound['kind'], outbound['peak_sku'], outbound['peak_week'], outbound['peak_quantity']) == ('outbound', 'A', 2, 20)
    assert inbound['utilization_percent'] == 44
    assert outbound['utilization_percent'] == 40


def test_outage_and_zero_capacity_metrics_do_not_invent_utilization():
    outage = network()
    outage['plants']['P']['capacity'] = [0]
    outage['dcs']['D']['opening_inventory'] = {'A': 10, 'B': 5}
    result = optimize(outage)
    assert result['fulfilled'] == 15 and result['shortage'] == 85
    assert result['weekly_summary'][0]['production'] == 0
    assert result['production_cost_eur'] == 0 and result['physical_cost_eur'] == 15
    assert result['labor_utilization']['P']['used_hours'] == 0
    assert result['labor_utilization']['P']['utilization_percent'] == 0
    assert result['inventory_by_dc']['D'] == {'opening': 15, 'shipped': 15, 'closing': 0, 'safety_target': 0, 'buffer': 0}
    assert result['lane_utilization'][0]['peak_quantity'] == 0
    assert result['lane_utilization'][0]['peak_week'] is None
    assert result['lane_utilization'][0]['peak_sku'] is None
    zero = network()
    zero['plants']['P']['capacity'] = zero['plants']['P']['labor_hours'] = [0]
    zero['demand']['M'] = {'A': [0], 'B': [0]}
    for lane in zero['inbound_lanes'] + zero['outbound_lanes']:
        lane['capacity'] = 0
    result = optimize(zero)
    assert result['physical_cost_eur'] == 0
    assert result['labor_utilization']['P']['utilization_percent'] is None
    assert all(lane['utilization_percent'] is None for lane in result['lane_utilization'])
    assert all(lane['peak_quantity'] == 0 for lane in result['lane_utilization'])
    json.dumps(result, allow_nan=False)


def test_subcent_flow_uses_original_vector_for_cost_labor_and_lane_peak():
    source = network()
    source['skus'] = {'A': {'labor_hours': 1000, 'bom': {'X': 1}}}
    source['plants']['P'].update(capacity=[1], labor_hours=[10], unit_cost=10000)
    source['dcs']['D'] = {'opening_inventory': {'A': 0}, 'safety_stock': {'A': 0}}
    source['demand']['M'] = {'A': [0.004]}
    source['shortage_penalty'] = 100000000
    source['inbound_lanes'][0].update(capacity=1, cost=1000)
    source['outbound_lanes'][0].update(capacity=1, cost=2000)
    result = optimize(source)
    # Existing display flow records lose this quantity to two-decimal rounding.
    assert next(flow['quantity'] for flow in result['flows'] if flow['kind'] == 'prod') == 0
    assert result['production_cost_eur'] == 40
    assert result['freight_cost_eur'] == 12
    assert result['inventory_holding_cost_eur'] == 0
    assert result['physical_cost_eur'] == 52
    assert result['labor_utilization']['P'] == {'used_hours': 4, 'available_hours': 10, 'utilization_percent': 40}
    assert all(lane['peak_quantity'] == 0.004 for lane in result['lane_utilization'])
    assert all(lane['utilization_percent'] == 0.4 for lane in result['lane_utilization'])


def test_optional_missing_safety_stock_remains_compatible():
    source = network()
    source['dcs']['D']['safety_stock'] = None
    result = optimize(source)
    assert result['physical_cost_eur'] == 350
    assert result['inventory_by_dc']['D']['safety_target'] == 0
    assert result['inventory_by_dc']['D']['closing'] == 0
    assert result['inventory_by_dc']['D']['buffer'] == 0
