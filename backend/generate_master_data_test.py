"""Generate synthetic supplemental master-data fixtures; these are not solver inputs."""
import argparse
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'data' / 'enterprise_europe'
OUTPUT = ROOT / 'data' / 'master_data_test'
SEED = 20261209
VALID_FROM = '2027-01-01'
VALID_TO = '2027-12-31'
UPDATED_AT = '2026-12-09T00:00:00Z'
PACKAGING_TOKENS = ('CAN', 'PET', 'CARTON', 'FILM', 'LABEL', 'PALLET', 'BOTTLE',
                    'PUMP', 'TUBE', 'JAR', 'CAP', 'WRAPPER')


def read_rows(folder, filename):
    with (folder / filename).open(newline='', encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def write_rows(folder, filename, headers, rows):
    with (folder / filename).open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)


def build(source_dir=SOURCE, output_dir=OUTPUT, seed=SEED):
    rng = random.Random(seed)
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    skus = read_rows(source_dir, 'skus.csv')
    plants = read_rows(source_dir, 'plants.csv')
    dcs = read_rows(source_dir, 'distribution_centers.csv')
    markets = read_rows(source_dir, 'markets.csv')
    components = read_rows(source_dir, 'components.csv')
    bom = read_rows(source_dir, 'bom.csv')
    capabilities = read_rows(source_dir, 'plant_sku_capability.csv')
    inbound = read_rows(source_dir, 'inbound_lanes.csv')
    outbound = read_rows(source_dir, 'outbound_lanes.csv')
    segments = read_rows(source_dir, 'customer_segments.csv')
    weeks = read_rows(source_dir, 'calendar.csv')

    categories = sorted({row['category'] for row in skus})
    component_ids = [row['component_id'] for row in components]
    component_costs = {row['component_id']: float(row['unit_cost_eur']) for row in components}
    component_uoms = {row['component_id']: row['uom'] for row in components}
    sku_by_id = {row['sku_id']: row for row in skus}
    week_by_number = {int(row['week']): row for row in weeks}
    period_count = len(weeks)

    product_attributes = []
    quality_specs = []
    for index, sku in enumerate(skus):
        sku_id = sku['sku_id']
        category = sku['category']
        chilled = category.lower() == 'ice cream' or index % 17 == 0
        unit_volume = round(rng.uniform(0.2, 0.8), 3)
        net_weight = round(rng.uniform(0.15, 1.5), 3)
        spec_id = 'QSP_' + sku_id
        product_attributes.append({
            'sku_id': sku_id,
            'description': 'Synthetic ' + category + ' product ' + sku_id,
            'package_format': '{}x{}ml'.format(sku['units_per_case'], int(unit_volume * 1000)),
            'net_weight_kg_per_case': net_weight,
            'volume_l_per_case': round(unit_volume * int(sku['units_per_case']), 3),
            'storage_temp_min_c': -18 if chilled else 5,
            'storage_temp_max_c': -5 if chilled else 25,
            'quality_spec_id': spec_id,
            'active': 'true',
            'organic_eligible': 'true' if index % 4 == 0 else 'false',
            'valid_from': VALID_FROM,
            'valid_to': VALID_TO,
        })
        quality_specs.append({
            'quality_spec_id': spec_id,
            'sku_id': sku_id,
            'specification_name': 'Synthetic release specification',
            'minimum_net_weight_kg': round(net_weight * 0.97, 3),
            'maximum_net_weight_kg': round(net_weight * 1.03, 3),
            'maximum_defect_rate': round(rng.uniform(0.005, 0.03), 4),
            'inspection_required': 'true',
            'valid_from': VALID_FROM,
            'valid_to': VALID_TO,
        })
    attribute_by_sku = {row['sku_id']: row for row in product_attributes}
    write_rows(output_dir, 'sku_product_attributes.csv', [
        'sku_id', 'description', 'package_format', 'net_weight_kg_per_case',
        'volume_l_per_case', 'storage_temp_min_c', 'storage_temp_max_c',
        'quality_spec_id', 'active', 'organic_eligible', 'valid_from', 'valid_to',
    ], product_attributes)
    write_rows(output_dir, 'quality_specifications.csv', [
        'quality_spec_id', 'sku_id', 'specification_name', 'minimum_net_weight_kg',
        'maximum_net_weight_kg', 'maximum_defect_rate', 'inspection_required',
        'valid_from', 'valid_to',
    ], quality_specs)

    recipe_versions = [{
        'recipe_id': 'RCP_' + row['sku_id'],
        'sku_id': row['sku_id'],
        'version': '1',
        'valid_from': VALID_FROM,
        'valid_to': VALID_TO,
        'expected_yield': round(rng.uniform(0.94, 0.995), 4),
        'approval_status': 'APPROVED',
        'quality_spec_id': 'QSP_' + row['sku_id'],
        'use_restriction': 'APPROVED_ALTERNATES_ONLY',
    } for row in skus]
    write_rows(output_dir, 'recipe_versions.csv', [
        'recipe_id', 'sku_id', 'version', 'valid_from', 'valid_to',
        'expected_yield', 'approval_status', 'quality_spec_id', 'use_restriction',
    ], recipe_versions)

    component_groups = {}
    component_attributes = []
    allergen_declarations = []
    certifications = []
    traceability = []
    for index, component in enumerate(components):
        component_id = component['component_id']
        packaging = any(token in component_id.upper() for token in PACKAGING_TOKENS)
        group = 'PACKAGING' if packaging else 'INGREDIENT'
        component_groups.setdefault(group, []).append(component_id)
        component_attributes.append({
            'component_id': component_id,
            'material_type': group,
            'specification_code': 'MAT-SPEC-{:03d}'.format(index + 1),
            'uom': component['uom'],
            'shelf_life_days': rng.choice([180, 270, 365, 540]),
            'organic_eligible': 'true' if not packaging and index % 3 == 0 else 'false',
            'substitution_group': group + '_{:02d}'.format(index % 4),
            'compatible_storage_class': 'COLD' if index % 11 == 0 else 'AMBIENT',
            'valid_from': VALID_FROM,
            'valid_to': VALID_TO,
        })
        allergen_id = 'ALG_{:02d}'.format(index % 6 + 1)
        allergen_declarations.append({
            'entity_type': 'COMPONENT',
            'entity_id': component_id,
            'declaration_status': 'DECLARED' if index % 3 == 0 else 'NONE_DECLARED',
            'allergen_id': allergen_id if index % 3 == 0 else '',
            'may_contain': 'true' if index % 3 == 0 else 'false',
            'valid_from': VALID_FROM,
            'valid_to': VALID_TO,
        })
        traceability.append({
            'entity_type': 'COMPONENT',
            'entity_id': component_id,
            'lot_tracking_required': 'true',
            'genealogy_required': 'true',
            'retention_days': 1095,
            'traceability_level': 'LOT',
        })
        if index % 3 == 0:
            certifications.append({
                'certificate_id': 'CERT-MAT-{:04d}'.format(index + 1),
                'entity_type': 'COMPONENT',
                'entity_id': component_id,
                'certification_type': 'ORGANIC',
                'status': 'VALID',
                'valid_from': VALID_FROM,
                'valid_to': VALID_TO,
                'synthetic_test_record': 'true',
            })
    write_rows(output_dir, 'component_attributes.csv', [
        'component_id', 'material_type', 'specification_code', 'uom',
        'shelf_life_days', 'organic_eligible', 'substitution_group',
        'compatible_storage_class', 'valid_from', 'valid_to',
    ], component_attributes)

    substitutions = []
    for sku_bom in bom:
        component_id = sku_bom['component_id']
        group = next((name for name, members in component_groups.items()
                      if component_id in members), None)
        if group and len(component_groups[group]) > 1:
            members = component_groups[group]
            alternate = members[(members.index(component_id) + 1) % len(members)]
            substitutions.append({
                'sku_id': sku_bom['sku_id'],
                'component_id': component_id,
                'approved_alternate_component_id': alternate,
                'quantity_factor': round(rng.uniform(0.95, 1.05), 3),
                'approval_status': 'APPROVED',
                'valid_from': VALID_FROM,
                'valid_to': VALID_TO,
            })
    write_rows(output_dir, 'approved_substitutions.csv', [
        'sku_id', 'component_id', 'approved_alternate_component_id',
        'quantity_factor', 'approval_status', 'valid_from', 'valid_to',
    ], substitutions)

    plant_attributes = []
    lines = []
    lines_by_plant = {}
    for index, plant in enumerate(plants):
        plant_id = plant['plant_id']
        plant_attributes.append({
            'plant_id': plant_id,
            'site_code': 'SYN-SITE-' + plant_id,
            'active': 'true',
            'synthetic_latitude': round(38 + index * 0.37, 4),
            'synthetic_longitude': round(-8 + index * 0.61, 4),
            'fixed_annual_cost_eur': round(rng.uniform(250000, 900000), 2),
            'storage_capacity_units': rng.randrange(80000, 220000),
            'storage_temp_min_c': 5,
            'storage_temp_max_c': 25,
            'valid_from': VALID_FROM,
            'valid_to': VALID_TO,
        })
        plant_lines = []
        for line_index in range(2):
            line_id = '{}_LINE_{:02d}'.format(plant_id, line_index + 1)
            plant_lines.append(line_id)
            lines.append({
                'line_id': line_id,
                'plant_id': plant_id,
                'line_type': 'MANUFACTURING' if line_index == 0 else 'PACKAGING',
                'maximum_units_per_hour': rng.randrange(250, 900),
                'shift_count': 2,
                'minimum_batch_units': rng.choice([100, 250, 500]),
                'maximum_batch_units': rng.randrange(3000, 9000),
                'packaging_capable': 'true' if line_index == 1 else 'false',
                'organic_segregation_capable': 'true' if line_index == 1 else 'false',
                'active': 'true',
            })
        lines_by_plant[plant_id] = plant_lines
    write_rows(output_dir, 'plant_attributes.csv', [
        'plant_id', 'site_code', 'active', 'synthetic_latitude',
        'synthetic_longitude', 'fixed_annual_cost_eur', 'storage_capacity_units',
        'storage_temp_min_c', 'storage_temp_max_c', 'valid_from', 'valid_to',
    ], plant_attributes)
    write_rows(output_dir, 'production_lines.csv', [
        'line_id', 'plant_id', 'line_type', 'maximum_units_per_hour',
        'shift_count', 'minimum_batch_units', 'maximum_batch_units',
        'packaging_capable', 'organic_segregation_capable', 'active',
    ], lines)

    line_capabilities = []
    for capability in capabilities:
        options = lines_by_plant[capability['plant_id']]
        line_id = options[int(capability['sku_id'][-4:]) % len(options)]
        line_capabilities.append({
            'line_id': line_id,
            'sku_id': capability['sku_id'],
            'maximum_units_per_week': capability['max_units_per_week'],
            'minimum_batch_units': capability['min_batch_units'],
            'maximum_batch_units': max(int(capability['max_units_per_week']),
                                       int(capability['min_batch_units'])),
            'expected_yield': round(rng.uniform(0.94, 0.995), 4),
            'packaging_rate_units_per_hour': rng.randrange(200, 800),
        })
    write_rows(output_dir, 'line_sku_capabilities.csv', [
        'line_id', 'sku_id', 'maximum_units_per_week', 'minimum_batch_units',
        'maximum_batch_units', 'expected_yield', 'packaging_rate_units_per_hour',
    ], line_capabilities)

    changeovers = []
    for source_category in categories:
        for target_category in categories:
            changeovers.append({
                'from_category': source_category,
                'to_category': target_category,
                'changeover_minutes': 0 if source_category == target_category else rng.randrange(20, 121),
                'cleaning_minutes': 0 if source_category == target_category else rng.randrange(15, 91),
                'cleaning_cost_eur': 0 if source_category == target_category else round(rng.uniform(25, 180), 2),
                'allergen_validation_required': 'true' if source_category != target_category else 'false',
            })
    write_rows(output_dir, 'line_changeovers.csv', [
        'from_category', 'to_category', 'changeover_minutes', 'cleaning_minutes',
        'cleaning_cost_eur', 'allergen_validation_required',
    ], changeovers)
    allergens = ['ALG_{:02d}'.format(i) for i in range(1, 7)]
    line_allergen_rules = [{
        'line_id': line['line_id'],
        'allergen_id': allergen,
        'allowed': 'true' if (index + int(allergen[-2:])) % 5 != 0 else 'false',
        'validated_cleaning_minutes': rng.randrange(20, 91),
        'segregation_required': 'true',
    } for index, line in enumerate(lines) for allergen in allergens]
    write_rows(output_dir, 'line_allergen_rules.csv', [
        'line_id', 'allergen_id', 'allowed', 'validated_cleaning_minutes',
        'segregation_required',
    ], line_allergen_rules)

    supplier_count = max(3, min(12, len(component_ids)))
    supplier_ids = ['SUP-{:03d}'.format(i + 1) for i in range(supplier_count)]
    suppliers = [{
        'supplier_id': supplier_id,
        'supplier_name': 'Synthetic Supplier {}'.format(i + 1),
        'country': markets[i % len(markets)]['country'],
        'active': 'true',
        'reliability_score': round(rng.uniform(0.82, 0.99), 3),
        'valid_from': VALID_FROM,
        'valid_to': VALID_TO,
    } for i, supplier_id in enumerate(supplier_ids)]
    for index, supplier in enumerate(suppliers):
        if index % 2 == 0:
            certifications.append({
                'certificate_id': 'CERT-SUP-{:04d}'.format(index + 1),
                'entity_type': 'SUPPLIER',
                'entity_id': supplier['supplier_id'],
                'certification_type': 'QUALITY' if index % 4 == 0 else 'ORGANIC',
                'status': 'VALID',
                'valid_from': VALID_FROM,
                'valid_to': VALID_TO,
                'synthetic_test_record': 'true',
            })
    supplier_terms = []
    for index, component_id in enumerate(component_ids):
        for supplier_index in sorted({index % supplier_count, (index + 1) % supplier_count}):
            supplier_id = supplier_ids[supplier_index]
            supplier_terms.append({
                'supplier_material_id': '{}_{}'.format(supplier_id, component_id),
                'supplier_id': supplier_id,
                'component_id': component_id,
                'approved': 'true',
                'weekly_capacity_units': rng.randrange(5000, 40000),
                'lead_time_days': rng.randrange(3, 29),
                'minimum_order_quantity': rng.choice([100, 250, 500]),
                'order_multiple': rng.choice([1, 10, 25, 50]),
                'unit_price_eur': round(component_costs[component_id] * rng.uniform(0.9, 1.25), 4),
                'contract_id': 'CTR-{:04d}'.format(index * 2 + supplier_index + 1),
                'valid_from': VALID_FROM,
                'valid_to': VALID_TO,
            })
    write_rows(output_dir, 'suppliers.csv', [
        'supplier_id', 'supplier_name', 'country', 'active',
        'reliability_score', 'valid_from', 'valid_to',
    ], suppliers)
    write_rows(output_dir, 'supplier_material_terms.csv', [
        'supplier_material_id', 'supplier_id', 'component_id', 'approved',
        'weekly_capacity_units', 'lead_time_days', 'minimum_order_quantity',
        'order_multiple', 'unit_price_eur', 'contract_id', 'valid_from', 'valid_to',
    ], supplier_terms)
    write_rows(output_dir, 'certifications.csv', [
        'certificate_id', 'entity_type', 'entity_id', 'certification_type',
        'status', 'valid_from', 'valid_to', 'synthetic_test_record',
    ], certifications)

    warehouse_zones = []
    zone_ids_by_dc = {}
    for dc in dcs:
        dc_id = dc['dc_id']
        capacity = int(dc['storage_capacity_units'])
        zone_ids = [dc_id + '_AMBIENT', dc_id + '_COLD']
        zone_ids_by_dc[dc_id] = zone_ids
        warehouse_zones.extend([
            {
                'zone_id': zone_ids[0], 'dc_id': dc_id, 'storage_class': 'AMBIENT',
                'capacity_units': int(capacity * 0.75), 'temperature_min_c': 5,
                'temperature_max_c': 25, 'allergen_segregation': 'true',
                'organic_segregation': 'true', 'active': 'true',
            },
            {
                'zone_id': zone_ids[1], 'dc_id': dc_id, 'storage_class': 'COLD',
                'capacity_units': capacity - int(capacity * 0.75), 'temperature_min_c': -18,
                'temperature_max_c': 5, 'allergen_segregation': 'true',
                'organic_segregation': 'true', 'active': 'true',
            },
        ])
    write_rows(output_dir, 'warehouse_zones.csv', [
        'zone_id', 'dc_id', 'storage_class', 'capacity_units',
        'temperature_min_c', 'temperature_max_c', 'allergen_segregation',
        'organic_segregation', 'active',
    ], warehouse_zones)
    zone_compatibility = []
    for dc in dcs:
        for sku in skus:
            cold = float(attribute_by_sku[sku['sku_id']]['storage_temp_min_c']) < 0
            zone_compatibility.append({
                'dc_id': dc['dc_id'],
                'sku_id': sku['sku_id'],
                'zone_id': zone_ids_by_dc[dc['dc_id']][1 if cold else 0],
                'compatible': 'true',
            })
    write_rows(output_dir, 'dc_sku_zone_compatibility.csv', [
        'dc_id', 'sku_id', 'zone_id', 'compatible',
    ], zone_compatibility)

    customers = []
    for index, market in enumerate(markets):
        segment = segments[index % len(segments)]
        excluded_category = categories[(index + 1) % len(categories)] if index % 5 == 0 else ''
        customers.append({
            'customer_id': 'CUST-' + market['market_id'],
            'market_id': market['market_id'],
            'customer_name': 'Synthetic customer {}'.format(market['market_id']),
            'segment_id': segment['segment_id'],
            'minimum_fill_rate': segment['target_fill_rate'],
            'delivery_weekdays': 'MON;WED;FRI',
            'excluded_categories': excluded_category,
            'active': 'true',
            'valid_from': VALID_FROM,
            'valid_to': VALID_TO,
        })
    write_rows(output_dir, 'customer_service_rules.csv', [
        'customer_id', 'market_id', 'customer_name', 'segment_id',
        'minimum_fill_rate', 'delivery_weekdays', 'excluded_categories',
        'active', 'valid_from', 'valid_to',
    ], customers)

    lane_rules = []
    for lane in inbound:
        lane_rules.append({
            'lane_id': lane['lane_id'], 'lane_type': 'INBOUND',
            'transport_mode': rng.choice(['ROAD', 'RAIL', 'SEA']),
            'operating_weekdays': 'MON;TUE;WED;THU;FRI',
            'allowed_categories': 'ALL',             'cold_chain_required': 'true' if len(lane_rules) % 7 == 0 else 'false',
            'fixed_dispatch_cost_eur': round(rng.uniform(50, 250), 2),
            'active': 'true',
        })
    for lane in outbound:
        lane_rules.append({
            'lane_id': lane['lane_id'], 'lane_type': 'OUTBOUND',
            'transport_mode': rng.choice(['ROAD', 'RAIL']),
            'operating_weekdays': 'MON;TUE;WED;THU;FRI',
            'allowed_categories': 'ALL',             'cold_chain_required': 'true' if len(lane_rules) % 7 == 0 else 'false',
            'fixed_dispatch_cost_eur': lane['fixed_dispatch_cost_eur'],
            'active': 'true',
        })
    write_rows(output_dir, 'transport_lane_rules.csv', [
        'lane_id', 'lane_type', 'transport_mode', 'operating_weekdays',
        'allowed_categories', 'cold_chain_required', 'fixed_dispatch_cost_eur', 'active',
    ], lane_rules)

    resource_calendar = []
    line_ids = [line['line_id'] for line in lines]
    for line_id in line_ids:
        for week in range(1, period_count + 1):
            for shift_number in (1, 2):
                calendar_row = week_by_number[week]
                maintenance = 2 if (week + shift_number) % 17 == 0 else 0
                resource_calendar.append({
                    'resource_id': line_id,
                    'week': week,
                    'start_date': calendar_row['start_date'],
                    'shift_id': 'SHIFT-{}'.format(shift_number),
                    'available_hours': max(0, 8 - maintenance),
                    'maintenance_hours': maintenance,
                    'holiday_days': 1 if week % 13 == 0 else 0,
                    'working_days': 5,
                })
    write_rows(output_dir, 'resource_shift_calendar.csv', [
        'resource_id', 'week', 'start_date', 'shift_id', 'available_hours',
        'maintenance_hours', 'holiday_days', 'working_days',
    ], resource_calendar)

    harvest_windows = []
    agricultural = [component_id for component_id in component_ids
                    if any(token in component_id.upper() for token in
                           ('POTATO', 'OIL', 'SEASONING', 'TEA', 'VEGETABLE', 'SUGAR', 'COCOA'))]
    for index, component_id in enumerate(agricultural):
        window_width = min(8, period_count)
        start_week = 1 + (index * 7) % max(1, period_count - window_width + 1)
        harvest_windows.append({
            'component_id': component_id,
            'origin_country': markets[index % len(markets)]['country'],
            'start_week': start_week,
            'end_week': min(period_count, start_week + window_width - 1),
            'available_quantity': rng.randrange(5000, 25000),
            'quality_grade': rng.choice(['A', 'B']),
            'season_name': 'SYNTHETIC_HARVEST',
        })
    write_rows(output_dir, 'harvest_windows.csv', [
        'component_id', 'origin_country', 'start_week', 'end_week',
        'available_quantity', 'quality_grade', 'season_name',
    ], harvest_windows)

    cost_rates = []
    for plant in plants:
        cost_rates.append({
            'entity_type': 'PLANT', 'entity_id': plant['plant_id'],
            'cost_type': 'LABOR', 'rate': round(rng.uniform(18, 38), 2),
            'currency': 'EUR', 'unit': 'hour',
        })
    for line in lines:
        cost_rates.extend([
            {'entity_type': 'LINE', 'entity_id': line['line_id'], 'cost_type': 'ENERGY',
             'rate': round(rng.uniform(0.02, 0.12), 4), 'currency': 'EUR', 'unit': 'unit'},
            {'entity_type': 'LINE', 'entity_id': line['line_id'], 'cost_type': 'CLEANING',
             'rate': round(rng.uniform(25, 180), 2), 'currency': 'EUR', 'unit': 'event'},
        ])
    for dc in dcs:
        cost_rates.append({
            'entity_type': 'DC', 'entity_id': dc['dc_id'], 'cost_type': 'STORAGE',
            'rate': round(rng.uniform(0.001, 0.02), 5), 'currency': 'EUR', 'unit': 'unit_week',
        })
    for sku in skus:
        cost_rates.extend([
            {'entity_type': 'SKU', 'entity_id': sku['sku_id'], 'cost_type': 'WASTE',
             'rate': round(rng.uniform(0.05, 0.8), 3), 'currency': 'EUR', 'unit': 'unit'},
            {'entity_type': 'SKU', 'entity_id': sku['sku_id'], 'cost_type': 'CAPITAL_CARRY',
             'rate': round(rng.uniform(0.04, 0.15), 4), 'currency': 'EUR', 'unit': 'fraction_year'},
        ])
    write_rows(output_dir, 'cost_rates.csv', [
        'entity_type', 'entity_id', 'cost_type', 'rate', 'currency', 'unit',
    ], cost_rates)

    sku_allergens = []
    for index, sku in enumerate(skus):
        sku_allergens.append({
            'entity_type': 'SKU',
            'entity_id': sku['sku_id'],
            'declaration_status': 'DECLARED' if index % 4 == 0 else 'NONE_DECLARED',
            'allergen_id': 'ALG_{:02d}'.format(index % 6 + 1) if index % 4 == 0 else '',
            'may_contain': 'true' if index % 4 == 0 else 'false',
            'valid_from': VALID_FROM,
            'valid_to': VALID_TO,
        })
    allergen_declarations.extend(sku_allergens)
    write_rows(output_dir, 'allergen_declarations.csv', [
        'entity_type', 'entity_id', 'declaration_status', 'allergen_id',
        'may_contain', 'valid_from', 'valid_to',
    ], allergen_declarations)

    for supplier in suppliers:
        traceability.append({
            'entity_type': 'SUPPLIER',
            'entity_id': supplier['supplier_id'],
            'lot_tracking_required': 'true',
            'genealogy_required': 'true',
            'retention_days': 1095,
            'traceability_level': 'LOT',
        })
    for sku in skus:
        traceability.append({
            'entity_type': 'SKU',
            'entity_id': sku['sku_id'],
            'lot_tracking_required': 'true',
            'genealogy_required': 'true',
            'retention_days': 1095,
            'traceability_level': 'LOT',
        })
    write_rows(output_dir, 'traceability_profiles.csv', [
        'entity_type', 'entity_id', 'lot_tracking_required',
        'genealogy_required', 'retention_days', 'traceability_level',
    ], traceability)

    base_date = date(2027, 1, 5)
    component_lots = {}
    sku_lots = {}
    test_lots = []
    for index, component in enumerate(components):
        component_id = component['component_id']
        lot_id = 'LOT-CMP-{:04d}'.format(index + 1)
        component_lots[component_id] = lot_id
        terms = next(row for row in supplier_terms if row['component_id'] == component_id)
        received = base_date + timedelta(days=index)
        shelf_life = next(row['shelf_life_days'] for row in component_attributes
                          if row['component_id'] == component_id)
        test_lots.append({
            'lot_id': lot_id,
            'entity_type': 'COMPONENT',
            'entity_id': component_id,
            'supplier_id': terms['supplier_id'],
            'plant_id': '',
            'dc_id': dcs[index % len(dcs)]['dc_id'],
            'production_date': '',
            'received_date': received.isoformat(),
            'expiry_date': (received + timedelta(days=int(shelf_life))).isoformat(),
            'quantity_units': rng.randrange(1000, 10000),
            'quality_status': 'RELEASED',
            'organic_status': 'CERTIFIED' if component_attributes[index]['organic_eligible'] == 'true' else 'NOT_CERTIFIED',
        })
    plant_for_sku = {}
    for capability in capabilities:
        plant_for_sku.setdefault(capability['sku_id'], capability['plant_id'])
    for index, sku in enumerate(skus):
        sku_id = sku['sku_id']
        lot_id = 'LOT-SKU-{:04d}'.format(index + 1)
        sku_lots[sku_id] = lot_id
        production = base_date + timedelta(days=14 + index)
        expiry = production + timedelta(weeks=int(sku['shelf_life_weeks']))
        test_lots.append({
            'lot_id': lot_id,
            'entity_type': 'SKU',
            'entity_id': sku_id,
            'supplier_id': '',
            'plant_id': plant_for_sku.get(sku_id, plants[index % len(plants)]['plant_id']),
            'dc_id': dcs[index % len(dcs)]['dc_id'],
            'production_date': production.isoformat(),
            'received_date': '',
            'expiry_date': expiry.isoformat(),
            'quantity_units': rng.randrange(100, 1500),
            'quality_status': 'RELEASED',
            'organic_status': 'CERTIFIED' if product_attributes[index]['organic_eligible'] == 'true' else 'NOT_CERTIFIED',
        })
    write_rows(output_dir, 'test_lots.csv', [
        'lot_id', 'entity_type', 'entity_id', 'supplier_id', 'plant_id',
        'dc_id', 'production_date', 'received_date', 'expiry_date',
        'quantity_units', 'quality_status', 'organic_status',
    ], test_lots)

    lot_genealogy = []
    for row in bom:
        lot_genealogy.append({
            'event_id': 'GEN-{}-{}'.format(row['sku_id'], row['component_id']),
            'input_lot_id': component_lots[row['component_id']],
            'output_lot_id': sku_lots[row['sku_id']],
            'activity': 'MANUFACTURING_CONSUMPTION',
            'input_quantity': round(float(row['quantity_per_case']) * 100, 4),
            'input_uom': row['uom'],
            'output_quantity': 100,
            'output_uom': 'case',
            'event_date': '2027-01-20',
        })
    write_rows(output_dir, 'lot_genealogy_test.csv', [
        'event_id', 'input_lot_id', 'output_lot_id', 'activity',
        'input_quantity', 'input_uom', 'output_quantity', 'output_uom', 'event_date',
    ], lot_genealogy)

    unit_conversions = []
    for sku in skus:
        attr = attribute_by_sku[sku['sku_id']]
        unit_conversions.extend([
            {'entity_type': 'SKU', 'entity_id': sku['sku_id'], 'from_unit': 'case',
             'to_unit': 'each', 'factor': sku['units_per_case']},
            {'entity_type': 'SKU', 'entity_id': sku['sku_id'], 'from_unit': 'case',
             'to_unit': 'kg', 'factor': attr['net_weight_kg_per_case']},
            {'entity_type': 'SKU', 'entity_id': sku['sku_id'], 'from_unit': 'case',
             'to_unit': 'liter', 'factor': attr['volume_l_per_case']},
        ])
    for component in components:
        unit_conversions.append({
            'entity_type': 'COMPONENT', 'entity_id': component['component_id'],
            'from_unit': component['uom'], 'to_unit': 'kg',
            'factor': round(rng.uniform(0.05, 1.5), 4),
        })
    write_rows(output_dir, 'unit_conversions.csv', [
        'entity_type', 'entity_id', 'from_unit', 'to_unit', 'factor',
    ], unit_conversions)

    registry_entities = []
    registry_entities.extend(('SKU', row['sku_id']) for row in skus)
    registry_entities.extend(('RECIPE', row['recipe_id']) for row in recipe_versions)
    registry_entities.extend(('COMPONENT', row['component_id']) for row in components)
    registry_entities.extend(('PLANT', row['plant_id']) for row in plants)
    registry_entities.extend(('LINE', row['line_id']) for row in lines)
    registry_entities.extend(('SUPPLIER', row['supplier_id']) for row in suppliers)
    registry_entities.extend(('DC', row['dc_id']) for row in dcs)
    registry_entities.extend(('CUSTOMER', row['customer_id']) for row in customers)
    registry_entities.extend(('MARKET', row['market_id']) for row in markets)
    registry_entities.extend(('INBOUND_LANE', row['lane_id']) for row in inbound)
    registry_entities.extend(('OUTBOUND_LANE', row['lane_id']) for row in outbound)
    registry_entities.extend(('WAREHOUSE_ZONE', row['zone_id']) for row in warehouse_zones)
    governance = [{
        'entity_type': entity_type,
        'entity_id': entity_id,
        'status': 'ACTIVE',
        'source_system': 'SYNTHETIC_TEST',
        'record_version': '1',
        'valid_from': VALID_FROM,
        'valid_to': VALID_TO,
        'updated_at': UPDATED_AT,
    } for entity_type, entity_id in registry_entities]
    write_rows(output_dir, 'master_data_governance.csv', [
        'entity_type', 'entity_id', 'status', 'source_system',
        'record_version', 'valid_from', 'valid_to', 'updated_at',
    ], governance)

    manifest = {
        'seed': seed,
        'source_dataset': 'enterprise_europe',
        'source_dimensions': {
            'skus': len(skus), 'plants': len(plants), 'distribution_centers': len(dcs),
            'markets': len(markets), 'components': len(components),
        },
        'supplemental_tables': 26,
        'synthetic_test_data_only': True,
        'not_used_by_solver': True,
        'source': 'Fully synthetic test values; not real company master data.',
    }
    (output_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, default=SOURCE)
    parser.add_argument('--out', type=Path, default=OUTPUT)
    parser.add_argument('--seed', type=int, default=SEED)
    args = parser.parse_args()
    print(json.dumps(build(args.source, args.out, args.seed), indent=2))
