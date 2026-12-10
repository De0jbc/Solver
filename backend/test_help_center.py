"""Documentation contracts: actual routes, capability references, links and searchable content."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parent.parent
HELP = ROOT / "backend" / "static" / "help"
CONTENT = HELP / "content"

def read(path):
    return json.loads(path.read_text(encoding="utf-8"))

def chapters():
    return [read(path) for path in sorted((CONTENT / "chapters").glob("*.json"))]

def test_manual_has_all_eighteen_populated_chapters_and_fifty_faqs():
    docs = chapters()
    assert len(docs) == 18
    assert len({c["id"] for c in docs}) == 18
    assert sum(len(s.get("faqs", [])) for c in docs for s in c["sections"]) >= 50
    for chapter in docs:
        assert chapter["summary"] and chapter["minutes"] > 0
        assert chapter["level"] and len(chapter["sections"]) >= 2
        assert len({s["id"] for s in chapter["sections"]}) == len(chapter["sections"])
        for section in chapter["sections"]:
            assert re.fullmatch(r"[a-z0-9-]+", section["id"])
            assert section["title"]
            assert all(key in section for key in ("what", "why", "when", "steps", "example",
                                                  "interpretation", "decision", "mistakes", "related"))
            assert len(json.dumps(section, ensure_ascii=False)) > 250

def test_links_contextual_hints_images_and_route_coverage_match_application():
    docs = {c["id"]: c for c in chapters()}
    coverage = read(CONTENT / "coverage.json")
    links = [link for c in docs.values() for s in c["sections"] for link in s.get("related", [])]
    links += coverage["routes"] + coverage["fields"]
    for link in links:
        assert link["chapter"] in docs, link
        assert not link.get("section") or link["section"] in {s["id"] for s in docs[link["chapter"]]["sections"]}, link
    for c in docs.values():
        for section in c["sections"]:
            for image in section.get("images", []):
                assert image["alt"]
                relative = image["src"].removeprefix("/ui/help/")
                path = (HELP / relative).resolve()
                path.relative_to(HELP.resolve())
                assert path.is_file(), image
    core = (ROOT / "backend/static/enterprise-core.js").read_text(encoding="utf-8")
    routes = set(re.findall(r"\['([a-z][a-z0-9-]+)','[^']+','[a-z]+'\]", core))
    assert routes == {r["route"] for r in coverage["routes"]}
    for row in coverage["fields"] + coverage["capabilityReferences"]:
        assert row["needle"] in (ROOT / row["source"]).read_text(encoding="utf-8"), row

def test_index_is_current_and_covers_every_section():
    subprocess.run([sys.executable, str(ROOT / "backend/tools/build_help.py"), "--check"],
                   check=True, capture_output=True, text=True)
    index = read(CONTENT / "search-index.json")
    assert {(c["id"], s["id"]) for c in chapters() for s in c["sections"]} == {
        (r["chapter"], r["section"]) for r in index}
    assert all(r["text"] for r in index)

def test_search_deep_links_and_escaping_use_actual_javascript():
    node = os.getenv("SOLVER_NODE") or shutil.which("node")
    if not node:
        pytest.skip("Optional JavaScript helper checks require Node; the application does not")
    script = r"""
import fs from 'node:fs';
import assert from 'node:assert/strict';
const source=fs.readFileSync(process.argv[1],'utf8');
globalThis.SUPPLY_SOLVER_HELP_BASE='http://localhost/ui/help/';
const module=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const index=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
assert(module.searchDocumentation(index,'safety stock').some(r=>r.chapter==='inventory'));
assert(module.searchDocumentation(index,'INFEASIBLE').some(r=>r.chapter==='troubleshooting'));
assert.equal(module.searchDocumentation(index,'zzzzunknowntermzzzz').length,0);
assert.equal(module.searchDocumentation(index,'').length,0);
assert(module.searchDocumentation(index,'capacity',2).length<=2);
assert.deepEqual(module.readHelpLocation('#help?chapter=inventory&section=safety-and-coverage'),
 {chapter:'inventory',section:'safety-and-coverage'});
assert.equal(module.helpLink('a b','a&b'),'#help?chapter=a%20b&section=a%26b');
assert.equal(module.escapeHTML('<img src=x onerror="x">'),'&lt;img src=x onerror=&quot;x&quot;&gt;');
"""
    result = subprocess.run([node, "--input-type=module", "-e", script,
                             str(ROOT / "backend/static/help-center.js"), str(CONTENT / "search-index.json")],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr

def test_print_and_download_assets_are_local_and_real():
    assert (HELP / "manual.html").is_file()
    pdf = (HELP / "SupplySolver_Planner_Manual.pdf").read_bytes()
    assert pdf.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) >= 18, "The PDF must contain the complete manual, not an error page"
    assert (CONTENT / "pdf-content-sha256.txt").read_text() == (CONTENT / "content-sha256.txt").read_text()
    assert (HELP / "samples/training-baseline.json").is_file()
    assert (HELP / "samples/training-alternative.json").is_file()
    source = (ROOT / "backend/static/help-center.js").read_text(encoding="utf-8")
    assert "navigator.clipboard.writeText" in source
    assert "renderPrintableManual" in source and "aria-modal" in source
    assert "https://" not in source and "http://" not in source
