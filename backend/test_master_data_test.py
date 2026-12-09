"""Integrity checks for the supplemental synthetic master-data fixture."""
import csv
import json
from datetime import date
from pathlib import Path

from generate_master_data_test import OUTPUT, SOURCE, build

ROOT = Path(__file__).resolve().parent.parent


def rows(folder, name):
    with (folder / name).open(newline='', encoding='utf-8-sig') as stream:
        return list(csv.DictReader(stream))


def ids(folder, name, key):
    return {row[key] for row in rows(folder, name)}


def test_supplemental_master_data_joins_to_enterprise_europe():
    source = SOURCE
    fixture = OUTPUT
    source_skus = ids(source, 'skus.csv', 'sku_id')
    source_plants = ids(source, 'plants.csv', 'plant_id')
    source_dcs = ids(source, 'distribution_centers.csv', 'dc_id')
    source_markets = ids(source, 'markets.csv', 'market_id')
    source_components = ids(source, 'components.csv', 'component_id')
    source_lanes = ids(source, 'inbound_lanes.csv', 'lane_id') | ids(source, 'outbound_lanes.csv', 'lane_id')
    source_capabilities = {
        (row['plant_id'], row['sku_id'])
        for row in rows(source, 'plant_sku_capability.csv')
    }

    sku_attributes = rows(fixture, 'sku_product_attributes.csv')
    assert {row['sku_id'] for row in sku_attributes} == source_skus
    assert all(float(row['storage_temp_min_c']) <= float(row['storage_temp_max_c'])
               for row in sku_attributes)
    assert {row['sku_id'] for row in rows(fixture, 'recipe_versions.csv')} == source_skus
    assert {row['sku_id'] for row in rows(fixture, 'quality_specifications.csv')} == source_skus

    assert ids(fixture, 'component_attributes.csv', 'component_id') == source_components
    for row in rows(fixture, 'approved_substitutions.csv'):
        assert row['sku_id'] in source_skus
        assert row['component_id'] in source_components
        assert row['approved_alternate_component_id'] in source_components
    assert ids(fixture, 'plant_attributes.csv', 'plant_id') == source_plants

    lines = {row['line_id']: row for row in rows(fixture, 'production_lines.csv')}
    assert all(row['plant_id'] in source_plants for row in lines.values())
    for row in rows(fixture, 'line_sku_capabilities.csv'):
        line = lines[row['line_id']]
        assert (line['plant_id'], row['sku_id']) in source_capabilities
        assert int(row['minimum_batch_units']) <= int(row['maximum_batch_units'])
    assert all(row['line_id'] in lines for row in rows(fixture, 'line_allergen_rules.csv'))
    assert all(int(row['changeover_minutes']) >= 0 for row in rows(fixture, 'line_changeovers.csv'))

    suppliers = ids(fixture, 'suppliers.csv', 'supplier_id')
    for row in rows(fixture, 'supplier_material_terms.csv'):
        assert row['supplier_id'] in suppliers
        assert row['component_id'] in source_components
        assert int(row['weekly_capacity_units']) > 0
        assert int(row['minimum_order_quantity']) > 0
    for row in rows(fixture, 'certifications.csv'):
        assert row['entity_type'] in {'COMPONENT', 'SUPPLIER'}
        if row['entity_type'] == 'COMPONENT':
            assert row['entity_id'] in source_components
        else:
            assert row['entity_id'] in suppliers

    zones = {row['zone_id']: row for row in rows(fixture, 'warehouse_zones.csv')}
    assert {row['dc_id'] for row in zones.values()} == source_dcs
    for row in rows(fixture, 'dc_sku_zone_compatibility.csv'):
        assert row['dc_id'] in source_dcs and row['sku_id'] in source_skus
        assert zones[row['zone_id']]['dc_id'] == row['dc_id']
        assert row['compatible'] == 'true'
    assert {row['market_id'] for row in rows(fixture, 'customer_service_rules.csv')} == source_markets
    assert {row['lane_id'] for row in rows(fixture, 'transport_lane_rules.csv')} == source_lanes

    for row in rows(fixture, 'resource_shift_calendar.csv'):
        assert row['resource_id'] in lines
        assert 1 <= int(row['week']) <= 52
        assert 0 <= int(row['available_hours']) <= 8
    for row in rows(fixture, 'harvest_windows.csv'):
        assert row['component_id'] in source_components
        assert 1 <= int(row['start_week']) <= int(row['end_week']) <= 52
    for row in rows(fixture, 'unit_conversions.csv'):
        assert float(row['factor']) > 0

    lots = {row['lot_id']: row for row in rows(fixture, 'test_lots.csv')}
    for lot in lots.values():
        assert lot['entity_type'] in {'COMPONENT', 'SKU'}
        assert lot['entity_id'] in (source_components if lot['entity_type'] == 'COMPONENT' else source_skus)
        end_date = date.fromisoformat(lot['expiry_date'])
        start_date = date.fromisoformat(lot['received_date'] or lot['production_date'])
        assert end_date > start_date
    for row in rows(fixture, 'lot_genealogy_test.csv'):
        assert row['input_lot_id'] in lots and row['output_lot_id'] in lots
        assert lots[row['input_lot_id']]['entity_type'] == 'COMPONENT'
        assert lots[row['output_lot_id']]['entity_type'] == 'SKU'

    manifest = json.loads((fixture / 'manifest.json').read_text(encoding='utf-8'))
    assert manifest['synthetic_test_data_only'] is True
    assert manifest['not_used_by_solver'] is True
    assert manifest['supplemental_tables'] == 26


def test_generated_fixture_is_reproducible(tmp_path):
    generated = tmp_path / 'master_data_test'
    build(SOURCE, generated)
    expected = {path.name for path in OUTPUT.iterdir() if path.is_file()}
    actual = {path.name for path in generated.iterdir() if path.is_file()}
    assert actual == expected
    for filename in expected:
        assert (generated / filename).read_bytes() == (OUTPUT / filename).read_bytes()
