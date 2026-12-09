"""Optional browser regression for both UIs, with isolated synthetic accounts/data.

Run with a Python environment containing Playwright and an installed Edge:
  python backend/smoke_workspace_browser.py --backend-python PATH_TO_PROJECT_PYTHON --node PATH_TO_NODE
No live AI provider or real user registry is used.
"""
from pathlib import Path
import argparse
import csv
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent

def port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]

def ready(url, process):
    for _ in range(120):
        if process.poll() is not None:
            raise RuntimeError('Smoke server exited; inspect server.log')
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(.25)
    raise RuntimeError('Smoke server did not become ready')

def smoke(page, origin, react=False, solve=False):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(origin)
    page.locator('input[autocomplete="username"]').fill('Browser.Owner')
    page.locator('input[autocomplete="current-password"]').fill('WorkspaceSmoke!2026')
    page.locator('form button[type="submit"]').click()
    page.locator('input[autocomplete="username"]').wait_for(state='hidden')
    def route(name):
        page.evaluate('(name)=>{location.hash=name}', name)
        page.locator('.intelligent-workspace[aria-busy="false"]').first.wait_for()
        page.wait_for_timeout(350)
    print('Browser: '+('React' if react else 'standalone')+' manual constraint', flush=True)
    route('constraint-builder')
    page.locator('[data-action="category"][data-id="PRODUCTION_CAPACITY"]').click()
    page.locator('[data-choice="entity_ids"]').first.check()
    page.locator('[data-action="next"]').click()
    page.locator('[name="operation"]').select_option('REDUCE_PERCENT')
    page.locator('[name="value"]').fill('30')
    for _ in range(3):
        page.locator('[data-action="next"]').click()
    page.locator('[data-action="preview"]').click()
    page.locator('[data-action="constraint-save"]').wait_for(state='visible')
    with page.expect_response(lambda response: response.url.split('?')[0].endswith('/api/constraints') and response.request.method == 'POST') as saved:
        page.locator('[data-action="constraint-save"]').click()
    assert saved.value.status == 200, saved.value.text()
    assert saved.value.json()['operation'] == 'reduce_percent'
    if solve:
        with page.expect_response(lambda response: response.url.endswith('/api/constraints/run'), timeout=60000) as executed:
            page.locator('[data-action="optimize"]').first.click()
        result = executed.value.json()
        assert result['status'] == 'optimal', result
        assert 'fill_rate' in result['result']
    route('constraint-assistant')
    page.locator('[name="question"]').fill('Close manufacturing plant in Spain for two weeks')
    with page.expect_response(lambda response: '/api/constraints/ai/propose' in response.url) as proposal:
        page.locator('[data-action="propose"]').click()
    answer = proposal.value.json()
    assert answer['proposals'] and answer['valid'], answer
    with page.expect_response(lambda response: '/api/constraints/ai/confirm' in response.url) as confirmed:
        page.locator('[data-action="proposal-confirm"]').first.click()
    assert confirmed.value.status == 200, confirmed.value.text()
    route('prompt-management')
    page.locator('[data-action="prompt-new"]').click()
    page.locator('[name="p-title"]').fill('Browser capacity review')
    page.locator('[name="p-prompt_text"]').fill('Reduce production capacity at {{plant}} by {{percentage}}% in week 1')
    page.locator('[name="p-title"]').click()
    page.locator('[name="p-status"]').select_option('ACTIVE')
    with page.expect_response(lambda response: response.url.endswith('/api/prompts') and response.request.method == 'POST') as prompt:
        page.locator('[data-action="prompt-save"]').click()
    assert prompt.value.status == 200, prompt.value.text()
    page.locator('[data-action="editor-test"]').click()
    page.locator('[data-play-param="plant"]').select_option('PLANT_ES')
    page.locator('[data-play-param="percentage"]').fill('20')
    with page.expect_response(lambda response: response.url.endswith('/test') or response.url.endswith('/playground')) as tested:
        page.locator('[data-action="prompt-execute"]').click()
    output = tested.value.json()
    assert output['validation']['valid'] and output['proposals'], output
    assert output['applied'] is False
    for name in ['constraints','constraint-violations','prompt-catalogue','prompt-management','prompt-playground']:
        route(name)
        assert not page.locator('.intelligent-workspace .wb-alert[role="alert"]').count(), name
    page.set_viewport_size({'width':390,'height':844})
    print('Browser: '+('React' if react else 'standalone')+' mobile layout', flush=True)
    route('constraint-builder')
    overflow = page.evaluate('document.documentElement.scrollWidth > innerWidth + 2')
    assert not overflow, 'Mobile horizontal overflow'
    page.set_viewport_size({'width':1440,'height':1000})
    route('prompt-catalogue')
    assert not errors, errors
    return {'interface':'react' if react else 'standalone','browser_errors':errors,'mobile_overflow':overflow,
            'manual_creation':True,'ai_confirm':True,'prompt_parameters_and_test':True,'solver_checked':solve}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backend-python', default=sys.executable)
    parser.add_argument('--node')
    parser.add_argument('--solve', action='store_true')
    parser.add_argument('--output')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='solver-workspace-browser-') as temporary:
        directory = Path(temporary)
        hashed = subprocess.check_output([args.backend_python, '-c',
            "from auth import hash_password; print(hash_password('WorkspaceSmoke!2026'))"], cwd=ROOT/'backend', text=True).strip()
        registry = directory/'users.csv'
        with registry.open('w',newline='',encoding='utf-8') as stream:
            writer=csv.DictWriter(stream,fieldnames=['username','display_name','password_hash','active'])
            writer.writeheader()
            writer.writerow({'username':'Browser.Owner','display_name':'Browser Owner','password_hash':hashed,'active':'true'})
            writer.writerow({'username':'Browser.Reader','display_name':'Browser Reader','password_hash':hashed,'active':'true'})
        backend_port, frontend_port = port(), port()
        origin = 'http://127.0.0.1:'+str(backend_port)
        frontend = 'http://127.0.0.1:'+str(frontend_port)
        env = dict(os.environ, USERS_CSV_PATH=str(registry), WORKSPACE_DATA_DIR=str(directory/'workspace'),
            PLANS_DB_PATH=str(directory/'plans.db'), AI_PROVIDER='offline', WORKSPACE_ADMIN_USERS='Browser.Owner',
            CORS_ORIGINS=frontend)
        creation = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
        processes=[]
        with (directory/'server.log').open('w',encoding='utf-8') as log:
            try:
                backend = subprocess.Popen([args.backend_python,'-c',
                    "import uvicorn,app; uvicorn.run(app.app,host='127.0.0.1',port="+str(backend_port)+",log_level='warning')"],
                    cwd=ROOT/'backend',env=env,stdout=log,stderr=log,creationflags=creation)
                processes.append(backend)
                ready(origin+'/health',backend)
                if args.node:
                    dev = subprocess.Popen([args.node,'node_modules/vite/bin/vite.js','--host','127.0.0.1','--port',str(frontend_port),'--strictPort'],
                        cwd=ROOT/'frontend',env=dict(env,VITE_API_URL=origin),stdout=log,stderr=log,creationflags=creation)
                    processes.append(dev)
                    ready(frontend,dev)
                with sync_playwright() as play:
                    browser=play.chromium.launch(channel='msedge',headless=True)
                    results=[]
                    for url,react in [(origin,False)]+([(frontend,True)] if args.node else []):
                        context=browser.new_context(viewport={'width':1440,'height':1000})
                        page=context.new_page()
                        try:
                            results.append(smoke(page,url,react,args.solve))
                        except Exception:
                            if args.output:
                                output=Path(args.output)
                                output.mkdir(parents=True,exist_ok=True)
                                page.screenshot(path=str(output/('failure-'+('react' if react else 'standalone')+'.png')),full_page=True)
                                (output/'failure.html').write_text(page.content(),encoding='utf-8')
                            raise
                        if args.output:
                            output=Path(args.output)
                            output.mkdir(parents=True,exist_ok=True)
                            page.screenshot(path=str(output/('workspace-'+('react' if react else 'standalone')+'.png')),full_page=True)
                        context.close()
                        reader_context=browser.new_context(viewport={'width':1440,'height':1000})
                        reader=reader_context.new_page()
                        reader.goto(url)
                        reader.locator('input[autocomplete="username"]').fill('Browser.Reader')
                        reader.locator('input[autocomplete="current-password"]').fill('WorkspaceSmoke!2026')
                        reader.locator('form button[type="submit"]').click()
                        reader.locator('input[autocomplete="username"]').wait_for(state='hidden')
                        reader.evaluate("location.hash='prompt-catalogue'")
                        reader.locator('.intelligent-workspace[aria-busy="false"]').first.wait_for()
                        seed=reader.locator('.wb-prompt-card').filter(has_text='Manufacturing plant closure').first
                        seed.wait_for()
                        assert seed.get_by_role('button',name='Edit',exact=True).count()==0
                        assert seed.get_by_role('button',name='Share',exact=True).count()==0
                        assert reader.get_by_text('Browser capacity review',exact=True).count()==0
                        results[-1]['private_prompt_isolation']=True
                        reader_context.close()
                    browser.close()
                    print(json.dumps(results,indent=2))
            except Exception:
                print((directory/'server.log').read_text(encoding='utf-8')[-6000:],file=sys.stderr)
                raise
            finally:
                for process in reversed(processes):
                    process.terminate()
                    try:process.wait(timeout=10)
                    except subprocess.TimeoutExpired:process.kill();process.wait()

if __name__ == '__main__':
    main()
