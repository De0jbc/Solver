"""Optional real-API browser smoke for the shared operational planning module.

Uses a temporary synthetic registry, CSV workspace and plans database. Node,
Playwright and Edge are optional QA tools, not application dependencies.
"""
from pathlib import Path
import argparse
import csv
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parent.parent

def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        return sock.getsockname()[1]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--backend-python',default=sys.executable)
    parser.add_argument('--output')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='solver-planning-ui-') as temporary:
        directory=Path(temporary);origin='http://127.0.0.1:'+str(port())
        hashed=subprocess.check_output([args.backend_python,'-c',
            "from auth import hash_password; print(hash_password('PlanningSmoke!2026'))"],cwd=ROOT/'backend',text=True).strip()
        with (directory/'users.csv').open('w',encoding='utf-8',newline='') as stream:
            writer=csv.DictWriter(stream,fieldnames=['username','display_name','password_hash','active'])
            writer.writeheader();writer.writerow({'username':'Planning.Smoke','display_name':'Planning Smoke','password_hash':hashed,'active':'true'})
        env=dict(os.environ,USERS_CSV_PATH=str(directory/'users.csv'),WORKSPACE_DATA_DIR=str(directory/'workspace'),
            PLANS_DB_PATH=str(directory/'plans.db'),AI_PROVIDER='offline',WORKSPACE_ADMIN_USERS='Planning.Smoke')
        with (directory/'server.log').open('w',encoding='utf-8') as log:
            process=subprocess.Popen([args.backend_python,'-c',
                "import uvicorn,app; uvicorn.run(app.app,host='127.0.0.1',port="+origin.rsplit(':',1)[1]+",log_level='warning')"],
                cwd=ROOT/'backend',env=env,stdout=log,stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            try:
                for _ in range(100):
                    if process.poll() is not None:raise RuntimeError((directory/'server.log').read_text(encoding='utf-8'))
                    try:
                        urllib.request.urlopen(origin+'/health',timeout=1).close();break
                    except Exception:time.sleep(.1)
                else:raise RuntimeError('Test server did not start')
                with sync_playwright() as play:
                    browser=play.chromium.launch(channel='msedge',headless=True)
                    page=browser.new_page(viewport={'width':1440,'height':1000})
                    errors=[];executions=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    page.on('request',lambda request:executions.append(request.url) if '/api/ui/execute' in request.url else None)
                    page.goto(origin+'/health')
                    page.set_content('<!doctype html><html lang="en"><head><meta charset="utf-8"><link rel="stylesheet" href="/ui/enterprise-design.css"><link rel="stylesheet" href="/ui/planning-workspaces.css"><style>body{margin:0;padding:24px;background:var(--ss-background)}main{min-width:0;max-width:1800px;margin:auto}</style></head><body><main id="host"></main></body></html>')
                    page.evaluate("""async()=>{
                      const login=await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:'Planning.Smoke',password:'PlanningSmoke!2026'})}).then(r=>r.json());
                      window.api=async(path,options={})=>{const response=await fetch(path,{...options,headers:{'Content-Type':'application/json',Authorization:'Bearer '+login.access_token,...options.headers}}),data=await response.json();if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));return data;};
                      const boot=await api('/api/ui/bootstrap');window.ctx=boot.context;window.source=boot.scenario;window.snapshots=[];window.events=[];
                      const module=await import('/ui/planning-workspaces.js');window.pw=module.mountPlanningWorkspace({
                        root:document.getElementById('host'),route:'planning',call:window.api,context:ctx,scenario:source,
                        onNavigate:route=>pw.update({route}),
                        onScenario:(scenario,before,after,meta)=>{snapshots.push({scenario,before,after,meta});if(meta.context)ctx=meta.context;},
                        onEvent:event=>events.push(event),
                        onContextChange:async patch=>{
                          if(patch.version){ctx={...patch};source=patch.draft_scenario||source;}
                          else{
                            const allowed=['company','industry','dataset_id','scenario_id','horizon','granularity','selected_plants','policy','language'];
                            const body=Object.fromEntries(allowed.filter(k=>patch[k]!==undefined).map(k=>[k,patch[k]]));if(patch.draft_scenario)body.scenario=patch.draft_scenario;
                            const saved=await api('/api/ui/context',{method:'PUT',body:JSON.stringify(body)});ctx=saved.context;source=saved.scenario;
                          }
                          pw.update({context:ctx,scenario:source});
                        }
                      });
                    }""")
                    page.wait_for_selector('[data-pw-action="load-dataset"]')
                    assert not executions,'Opening a workspace must not execute optimization'
                    page.locator('[data-pw-action="validate-data"]').click()
                    page.wait_for_selector('.pw-notice.pw-success')
                    page.evaluate("pw.update({route:'decision-lab'})")
                    page.locator('[data-pw-action="lab-add"]').click()
                    page.locator('[data-pw-lab-field="factor"]').fill('0.7')
                    page.locator('[data-pw-lab-field="factor"]').blur()
                    page.locator('[data-pw-action="lab-duplicate"]').click()
                    page.locator('[data-pw-action="lab-up"]').click()
                    page.locator('[name="lab-enabled"]').uncheck()
                    page.locator('[data-pw-action="lab-save"]').click()
                    page.wait_for_function("document.getElementById('host').textContent.includes('Decision sequence saved')")
                    page.locator('[data-pw-action="lab-evaluate"]').click()
                    page.wait_for_selector('.pw-lab-impact .pw-metric')
                    assert page.evaluate('snapshots.at(-1).after.status')=='optimal'
                    assert page.evaluate('snapshots.at(-1).before.status')=='optimal'
                    page.evaluate("pw.update({route:'master-data'})")
                    page.locator('[data-pw-action="edit-row"]').first.click()
                    page.locator('[data-pw-edit-value="0"]').fill('123')
                    page.locator('[data-pw-action="apply-edit"]').click()
                    page.wait_for_function("document.getElementById('host').textContent.includes('Working inputs updated')")
                    page.evaluate("pw.update({route:'data-import'})")
                    page.wait_for_function("document.querySelector('[data-pw-action=import-step]')!==null")
                    page.locator('[data-pw-action="import-step"][data-step="2"]').click()
                    with (ROOT/'data'/'enterprise_europe'/'plants.csv').open(encoding='utf-8-sig',newline='') as stream:
                        reader=csv.DictReader(stream);rows=[next(reader)];columns=list(reversed(reader.fieldnames))
                    content=io.StringIO(newline='');writer=csv.DictWriter(content,fieldnames=columns);writer.writeheader();writer.writerows(rows)
                    page.locator('[data-pw-upload]').set_input_files({'name':'plants.csv','mimeType':'text/csv','buffer':content.getvalue().encode('utf-8')})
                    page.wait_for_selector('[data-pw-mapping]')
                    page.locator('[data-pw-action="import-step"][data-step="5"]').click()
                    page.locator('[data-pw-action="import-validate"]').click()
                    page.locator('[data-pw-action="import-step"][data-step="6"]').click()
                    page.locator('[data-pw-action="import-confirm"]').click()
                    page.wait_for_function("document.getElementById('host').textContent.includes('STAGED_ONLY')")
                    page.evaluate("pw.update({route:'planning'})")
                    page.locator('[data-pw-action="guide-step"][data-step="5"]').click()
                    page.locator('[data-pw-action="run-optimization"]').click()
                    page.wait_for_function("window.snapshots.length>=2",timeout=45000)
                    assert page.evaluate('snapshots.at(-1).after.status')=='optimal'
                    assert page.evaluate('snapshots.at(-1).before===null||snapshots.at(-1).before.status==="optimal"')
                    assert page.evaluate('!!snapshots.at(-1).meta.baselineInput.plants')
                    assert page.evaluate('!!snapshots.at(-1).meta.context.version')
                    page.evaluate("pw.update({route:'decision-lab'})")
                    for width in [1920,1440,1366,1280,1024,768,390]:
                        page.set_viewport_size({'width':width,'height':900})
                        page.wait_for_timeout(40)
                        assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),f'Unintended horizontal overflow at {width}px'
                    if args.output:
                        output=Path(args.output);output.mkdir(parents=True,exist_ok=True)
                        page.set_viewport_size({'width':1440,'height':1000})
                        page.screenshot(path=str(output/'planning-workspaces.png'),full_page=True)
                    browser.close()
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
