"""Optional Node checks exercise the actual shared CSV helpers without browser mocks."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import pytest

MODULE = Path(__file__).parent / 'static' / 'planning-workspaces.js'

@pytest.fixture(scope='module')
def node():
    candidate = os.getenv('SOLVER_NODE') or shutil.which('node')
    if not candidate:
        pytest.skip('Optional UI helper checks require Node; Python-only execution remains supported')
    return candidate

def run_check(node, assertions):
    script = r"""
import fs from 'node:fs';
import assert from 'node:assert/strict';
const source=fs.readFileSync(process.argv[1],'utf8');
const start=source.indexOf('export function* parseCSVRows');
const end=source.indexOf('function download(',start);
assert(start>=0&&end>start,'Shared CSV exports must exist');
const actual=new Function(source.slice(start,end).replaceAll('export ','')+';return {parseCSV,encodeCSV};')();
const {parseCSV,encodeCSV}=actual;
""" + assertions
    result = subprocess.run([node, '--input-type=module', '-e', script, str(MODULE)],
                            text=True,capture_output=True,timeout=20)
    assert result.returncode == 0,result.stdout+result.stderr

def test_csv_roundtrip_preserves_quotes_newlines_and_unicode(node):
    run_check(node, r"""
const rows=[['id','description'],['1','Madrid, España'],['2','Quote "inside"'],['3','Two\nlines'],['4','']];
assert.deepEqual(parseCSV(encodeCSV(rows)),rows);
assert.deepEqual(parseCSV('\uFEFFid,name\r\n1,Product\r\n'),[['id','name'],['1','Product']]);
""")

def test_csv_parser_rejects_malformed_quoted_fields(node):
    run_check(node, r"""
assert.throws(()=>parseCSV('id,name\n1,"unclosed'),/Unclosed quote/);
assert.throws(()=>parseCSV('id,name\n1,bad"quote'),/Unexpected quote/);
assert.throws(()=>parseCSV('id,name\n1,"valid"junk'),/Unexpected text/);
""")

def test_spreadsheet_exports_neutralize_formula_prefixes(node):
    run_check(node, r"""
const csv=encodeCSV([['value'],['=SUM(A1:A2)'],[' +cmd'],['-2'],['@formula'],['safe']],{spreadsheet:true});
assert.deepEqual(parseCSV(csv),[['value'],["'=SUM(A1:A2)"],["' +cmd"],["'-2"],["'@formula"],['safe']]);
""")

def test_csv_mapping_changes_order_without_changing_values(node):
    run_check(node, r"""
const csvSource=parseCSV('quantity,sku_id\n12,A\n0,B');
const [headers,...rows]=csvSource,expected=['sku_id','quantity'],mapping={sku_id:'sku_id',quantity:'quantity'};
const content=encodeCSV([expected,...rows.map(row=>expected.map(key=>row[headers.indexOf(mapping[key])]))]);
assert.equal(content,'sku_id,quantity\r\nA,12\r\nB,0');
""")
