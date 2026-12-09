"""Build a bounded solver scenario from the synthetic enterprise master-data fixtures."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data' / 'enterprise_europe'
MASTER_DATA = ROOT / 'data' / 'master_data_test'


def _read(folder, filename):
    with (folder / filename).open(newline='', encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def _positive_int(value, name, maximum):
    if isinstance(value, bool) or not isinstance(value, int) or value < 1 or value > maximum:
        raise ValueError(f'{name} must be an integer between 1 and {maximum}')
    return value


def build_test_scenario(periods=4, sku_count=2, plant_count=3, dc_count=3, market_count=4):
    """Convert a small, selected enterprise fixture into the existing solver schema."""
    periods = _positive_int(periods, 'periods', 8)
    sku_count = _positive_int(sku_count, 'sku_count', 8)
    plant_count = _positive_int(plant_count, 'plant_count', 8)
    dc_count = _positive_int(dc_count, 'dc_count', 8)
    market_count = _positive_int(market_count, 'market_count', 8)

    markets_source = _read(DATA, 'markets.csv')
    plants_source = _read(DATA, 'plants.csv')
    skus_source = _read(DATA, 'skus.csv')
    bom_source = _read(DATA, 'bom.csv')
    plant_calendar_source = _read(DATA, 'plant_calendar.csv')
    capability_source = _read(DATA, 'plant_sku_capability.csv')
    supply_source = _read(DATA, 'component_supply.csv')
    opening_source = _read(DATA, 'opening_inventory.csv')
    inbound_source = _read(DATA, 'inbound_lanes.csv')
    outbound_source = _read(DATA, 'outbound_lanes.csv')
    demand_source = _read(DATA, 'weekly_demand.csv')

    sku_attributes = {row['sku_id']: row for row in _read(MASTER_DATA, 'sku_product_attributes.csv')}
    shelf_life_by_sku = {row['sku_id']: int(row['shelf_life_weeks']) for row in skus_source}
    line_rows = _read(MASTER_DATA, 'production_lines.csv')
    line_capability_rows = _read(MASTER_DATA, 'line_sku_capabilities.csv')
    shift_rows = _read(MASTER_DATA, 'resource_shift_calendar.csv')
    supplier_terms = _read(MASTER_DATA, 'supplier_material_terms.csv')
    warehouse_zones = _read(MASTER_DATA, 'warehouse_zones.csv')
    zone_compatibility = _read(MASTER_DATA, 'dc_sku_zone_compatibility.csv')
    customer_rules = _read(MASTER_DATA, 'customer_service_rules.csv')

    selected_skus = [row['sku_id'] for row in skus_source[:sku_count]]
    selected_sku_set = set(selected_skus)
    bom_by_sku = {sku: {} for sku in selected_skus}
    components_needed = set()
    for row in bom_source:
        if row['sku_id'] in selected_sku_set:
            bom_by_sku[row['sku_id']][row['component_id']] = float(row['quantity_per_case'])
            components_needed.add(row['component_id'])
    component_master_ids = {row['component_id'] for row in _read(DATA, 'components.csv')}
    if not components_needed.issubset(component_master_ids):
        raise ValueError('Selected SKU BOM references a missing component master')

    capability_pairs = {
        (row['plant_id'], row['sku_id'])
        for row in capability_source if row['sku_id'] in selected_sku_set
    }
    selected_plants = []
    for plant in plants_source:
        plant_id = plant['plant_id']
        if any((plant_id, sku) in capability_pairs for sku in selected_skus):
            selected_plants.append(plant_id)
        if len(selected_plants) >= plant_count and all(
            any((plant_id, sku) in capability_pairs for plant_id in selected_plants)
            for sku in selected_skus
        ):
            break
    if not selected_plants or any(
        not any((plant_id, sku) in capability_pairs for plant_id in selected_plants)
        for sku in selected_skus
    ):
        raise ValueError('Selected SKUs do not have production capability at the selected plants')
    selected_plant_set = set(selected_plants)

    selected_dcs = []
    for lane in inbound_source:
        if lane['plant_id'] in selected_plant_set and lane['dc_id'] not in selected_dcs:
            selected_dcs.append(lane['dc_id'])
        if len(selected_dcs) == dc_count:
            break
    if not selected_dcs:
        raise ValueError('No inbound DC is reachable from selected plants')
    selected_dc_set = set(selected_dcs)

    selected_markets = []
    for lane in outbound_source:
        if lane['dc_id'] in selected_dc_set and lane['market_id'] not in selected_markets:
            selected_markets.append(lane['market_id'])
        if len(selected_markets) == market_count:
            break
    if not selected_markets:
        raise ValueError('No market is reachable from selected DCs')
    selected_market_set = set(selected_markets)
    if any(not bom_by_sku[sku] for sku in selected_skus):
        raise ValueError('A selected SKU has no BOM components')

    plant_calendar = {}
    for row in plant_calendar_source:
        if row['plant_id'] in selected_plant_set and int(row['week']) <= periods:
            plant_calendar[(row['plant_id'], int(row['week']))] = row
    supply = {}
    for row in supply_source:
        key = (row['plant_id'], row['component_id'])
        week = int(row['week'])
        if row['plant_id'] in selected_plant_set and row['component_id'] in components_needed and week <= periods:
            supply.setdefault(key, [0.0] * periods)[week - 1] = float(row['available_quantity'])

    plants = {}
    plant_sku_capacity = {}
    for plant_id in selected_plants:
        source_plant = next(row for row in plants_source if row['plant_id'] == plant_id)
        capacity = []
        labor = []
        for week in range(1, periods + 1):
            row = plant_calendar[(plant_id, week)]
            factor = float(row['capacity_multiplier'])
            capacity.append(float(source_plant['weekly_nominal_capacity_units']) * factor)
            labor.append(float(row['available_labor_hours']))
        plant_components = {component: supply.get((plant_id, component), [0.0] * periods)
                            for component in components_needed}
        plants[plant_id] = {
            'capacity': capacity,
            'labor_hours': labor,
            'unit_cost': float(source_plant['cost_eur_per_unit']),
            'components': plant_components,
        }
    for row in capability_source:
        if row['plant_id'] in selected_plant_set and row['sku_id'] in selected_sku_set:
            plant_sku_capacity.setdefault(row['plant_id'], {})[row['sku_id']] = [
                float(row['max_units_per_week'])
            ] * periods

    skus = {}
    for row in skus_source:
        sku_id = row['sku_id']
        if sku_id in selected_sku_set:
            skus[sku_id] = {
                'labor_hours': float(row['production_labor_hours_per_case']),
                'bom': bom_by_sku[sku_id],
            }

    dcs = {}
    opening_by_dc_sku = {}
    for row in opening_source:
        if row['dc_id'] in selected_dc_set and row['sku_id'] in selected_sku_set:
            key = (row['dc_id'], row['sku_id'])
            age = int(row['age_weeks'])
            shelf = shelf_life_by_sku[row['sku_id']]
            available = max(0.0, float(row['quantity_units']) - float(row['reserved_units']))
            opening_by_dc_sku[key] = opening_by_dc_sku.get(key, 0.0) + (available if age < shelf else 0.0)
    zone_capacity = {}
    for row in warehouse_zones:
        if row['dc_id'] in selected_dc_set:
            zone_capacity[row['dc_id']] = zone_capacity.get(row['dc_id'], 0.0) + float(row['capacity_units'])
    for dc_id in selected_dcs:
        dcs[dc_id] = {
            'opening_inventory': {
                sku: opening_by_dc_sku.get((dc_id, sku), 0.0) for sku in selected_skus
            },
            'safety_stock': {
                sku: max((float(row['safety_stock_units']) for row in opening_source
                          if row['dc_id'] == dc_id and row['sku_id'] == sku), default=0.0)
                for sku in selected_skus
            },
        }

    markets = {}
    source_markets = {row['market_id']: row for row in markets_source}
    for market_id in selected_markets:
        tier = source_markets[market_id]['priority_tier']
        markets[market_id] = {'priority': 4 if tier == 'TIER_1' else 1}
    demand = {market: {sku: [0.0] * periods for sku in selected_skus} for market in selected_markets}
    for row in demand_source:
        week = int(row['week'])
        if row['market_id'] in selected_market_set and row['sku_id'] in selected_sku_set and week <= periods:
            demand[row['market_id']][row['sku_id']][week - 1] += float(row['forecast_cases'])

    inbound = [{
        'from': row['plant_id'], 'to': row['dc_id'],
        'capacity': float(row['weekly_capacity_units']),
        'cost': float(row['variable_cost_eur_per_unit']),
        'lead_periods': int(row['lead_time_weeks']),
    } for row in inbound_source if row['plant_id'] in selected_plant_set and row['dc_id'] in selected_dc_set]
    outbound = [{
        'from': row['dc_id'], 'to': row['market_id'],
        'capacity': float(row['weekly_capacity_units']),
        'cost': float(row['variable_cost_eur_per_unit']),
    } for row in outbound_source if row['dc_id'] in selected_dc_set and row['market_id'] in selected_market_set]
    if not inbound or not outbound:
        raise ValueError('Selected network has no usable inbound or outbound lanes')

    line_by_id = {row['line_id']: row for row in line_rows}
    shifts_by_line_week = {}
    for row in shift_rows:
        if row['resource_id'] in line_by_id and int(row['week']) <= periods:
            key = (row['resource_id'], int(row['week']))
            shifts_by_line_week[key] = shifts_by_line_week.get(key, 0.0) + float(row['available_hours'])
    line_capabilities = {}
    for row in line_capability_rows:
        line = line_by_id.get(row['line_id'])
        if not line or line['plant_id'] not in selected_plant_set or row['sku_id'] not in selected_sku_set:
            continue
        capacities = []
        for week in range(1, periods + 1):
            shift_hours = shifts_by_line_week.get((row['line_id'], week), 0.0)
            line_rate = float(line['maximum_units_per_hour'])
            capacities.append(min(float(row['maximum_units_per_week']), line_rate * shift_hours))
        line_capabilities.setdefault(line['plant_id'], {}).setdefault(row['sku_id'], []).append({
            'line_id': row['line_id'],
            'capacity_by_week': capacities,
            'minimum_batch_units': float(row['minimum_batch_units']),
            'maximum_batch_units': float(row['maximum_batch_units']),
        })

    component_terms = {}
    for row in supplier_terms:
        if row['component_id'] in components_needed and row['approved'].lower() == 'true':
            component_terms.setdefault(row['component_id'], []).append(row)
    supplier_sources = []
    supplier_capacity = {}
    for plant_id in selected_plants:
        for component_id in components_needed:
            terms = component_terms.get(component_id, [])
            total_term_capacity = sum(float(row['weekly_capacity_units']) for row in terms)
            plant_supply = plants[plant_id]['components'][component_id]
            for term in terms:
                supplier_id = term['supplier_id']
                weight = float(term['weekly_capacity_units']) / total_term_capacity if total_term_capacity else 0
                source_capacity = [min(plant_supply[t] * weight, float(term['weekly_capacity_units']))
                                   for t in range(periods)]
                supplier_sources.append({
                    'supplier_id': supplier_id,
                    'plant_id': plant_id,
                    'component_id': component_id,
                    'capacity_by_week': source_capacity,
                    'unit_cost': float(term['unit_price_eur']),
                    'minimum_order_quantity': float(term['minimum_order_quantity']),
                })
                supplier_capacity.setdefault(supplier_id, {})[component_id] = [
                    float(term['weekly_capacity_units'])
                ] * periods

    compatibility = {dc: {sku: False for sku in selected_skus} for dc in selected_dcs}
    for row in zone_compatibility:
        if row['dc_id'] in selected_dc_set and row['sku_id'] in selected_sku_set:
            compatibility[row['dc_id']][row['sku_id']] = row['compatible'].lower() == 'true'
    if any(not compatible for dc in compatibility.values() for compatible in dc.values()):
        raise ValueError('Selected DC/SKU sample contains an incompatible product-location pair')

    service_targets = {}
    for row in customer_rules:
        if row['market_id'] in selected_market_set:
            service_targets[row['market_id']] = float(row['minimum_fill_rate'])

    return {
        'metadata': {
            'name': 'Synthetic enterprise master-data test scenario',
            'source_dataset': 'enterprise_europe',
            'source_master_data': 'master_data_test',
            'synthetic_only': True,
            'solver_mode': 'milp',
        },
        'periods': periods,
        'skus': skus,
        'plants': plants,
        'dcs': dcs,
        'markets': markets,
        'demand': demand,
        'inbound_lanes': inbound,
        'outbound_lanes': outbound,
        'shortage_penalty': 500,
        'plant_sku_capacity': plant_sku_capacity,
        'strict_production_capabilities': True,
        'line_capabilities': line_capabilities,
        'supplier_sources': supplier_sources,
        'supplier_material_capacity': supplier_capacity,
        'storage_capacity': zone_capacity,
        'storage_volume_by_sku': {
            sku: float(sku_attributes[sku]['volume_l_per_case']) for sku in selected_skus
        },
        'dc_sku_compatible': compatibility,
        'market_service_targets': service_targets,
        'material_holding_cost': 0.005,
        'model_stats': {
            'selected_skus': len(selected_skus),
            'selected_plants': len(selected_plants),
            'selected_dcs': len(selected_dcs),
            'selected_markets': len(selected_markets),
            'selected_components': len(components_needed),
        },
    }
