"""Optional Help Center browser QA and publication artifacts.

Run from a Python environment containing Playwright and installed Edge:
  python backend/smoke_help_browser.py --backend-python python --node PATH_TO_NODE --output REVIEW_DIR
  python backend/smoke_help_browser.py --backend-python python --pdf-only

All accounts, CSV workspace data and plans databases are temporary and synthetic.
The application itself does not require Node, Playwright or browser automation.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
HELP = ROOT / "backend/static/help"
CONTENT = HELP / "content"
ASSETS = HELP / "assets"
PDF = HELP / "SupplySolver_Planner_Manual.pdf"


def free_port():
    with socket.socket() as connection:
        connection.bind(("127.0.0.1", 0))
        return connection.getsockname()[1]


def wait_ready(url, process, log_path):
    for _ in range(160):
        if process.poll() is not None:
            raise RuntimeError("QA server stopped: " + log_path.read_text(encoding="utf-8", errors="replace")[-3000:])
        try:
            with urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(.15)
    raise RuntimeError("QA server did not start: " + log_path.read_text(encoding="utf-8", errors="replace")[-2000:])


def stop(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def api(origin, path, token, body=None):
    request = Request(origin + path, headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
                      data=None if body is None else json.dumps(body).encode("utf-8"))
    with urlopen(request, timeout=45) as response:
        return json.load(response)


def load_manual():
    manifest_path = CONTENT / "manifest.json"
    if not manifest_path.is_file():
        raise RuntimeError("Build Help metadata first: python backend/tools/build_help.py")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if len(manifest["chapters"]) != 18:
        raise RuntimeError("PDF and browser QA require all 18 chapters")
    chapters = []
    for row in manifest["chapters"]:
        path = (HELP / row["file"]).resolve()
        path.relative_to(HELP.resolve())
        chapters.append(json.loads(path.read_text(encoding="utf-8")))
    return manifest, chapters


def route(page, chapter, section=""):
    target = "help?chapter=" + chapter + ("&section=" + section if section else "")
    page.evaluate("(hash) => { location.hash = hash; }", target)
    page.locator(".hc-reading > article > header > h1").wait_for(timeout=20000)
    page.wait_for_function(
        "(id) => document.querySelector('.hc-reading > article')?.querySelector('[data-section]')?.id.startsWith(id+'--')",
        arg=chapter, timeout=20000)
    if section:
        page.locator('.hc-reading [data-section="' + section + '"]').wait_for()


def capture_illustration(page, destination):
    page.evaluate("document.activeElement?.blur(); window.scrollTo({top:0,left:0,behavior:'instant'});")
    page.wait_for_timeout(120)
    page.screenshot(path=str(destination), full_page=False)


def assert_no_overflow(page, label):
    values = page.evaluate("({viewport:innerWidth,document:document.documentElement.scrollWidth})")
    assert values["document"] <= values["viewport"] + 2, label + ": horizontal overflow " + str(values)


def set_theme(page, theme, react):
    if react:
        profile = page.locator("details.ss-profile")
        if not profile.evaluate("(el)=>el.open"):
            profile.locator("summary").click()
        action = "Dark theme" if theme == "dark" else "Light theme"
        button = profile.get_by_role("button", name=action, exact=True)
        if button.count():
            button.click()
        if profile.evaluate("(el)=>el.open"):
            profile.locator("summary").click()
        page.wait_for_function("(theme)=>document.querySelector('.workspace-app')?.dataset.theme===theme", arg=theme)
    else:
        page.locator(".ss2-header [data-ss-action=profile]").click()
        page.locator("select[data-theme]").select_option(theme)
        page.locator("[data-ss-action=modal-close]").click()
        page.wait_for_function("(theme)=>document.body.dataset.theme===theme", arg=theme)


def seed_storage(context, origin, login, react):
    token = login["access_token"]
    value = json.dumps({"version": 1, "access_token": token, "expires_at": login["expires_at"]})
    key = "europe-supply-session-v1" if react else "europe_solver_session"
    context.add_init_script(
        "if(location.origin===" + json.dumps(origin) + "){"
        "sessionStorage.setItem(" + json.dumps(key) + "," + json.dumps(value if react else token) + ");"
        "localStorage.setItem('supplysolver-language','en');"
        "localStorage.setItem('supplysolver-v2-language','en');"
        "localStorage.setItem('supply-control-theme','light');"
        "localStorage.setItem('supplysolver-v2-theme',JSON.stringify('light'));"
        "}")


def interactive_checks(page, chapters):
    quiz_done = calculator_done = copy_done = False
    for chapter in chapters:
        for section in chapter["sections"]:
            if not quiz_done and section.get("quiz"):
                route(page, chapter["id"], section["id"])
                form = page.locator('.hc-reading [data-section="' + section["id"] + '"] .hc-quiz')
                form.locator('input[value="' + str(section["quiz"]["answer"]) + '"]').check()
                form.get_by_role("button", name="Check answer").click()
                assert form.locator("output").inner_text().startswith("Correct."), "Knowledge check did not validate"
                quiz_done = True
            if not calculator_done and section.get("calculator"):
                route(page, chapter["id"], section["id"])
                form = page.locator('.hc-reading [data-section="' + section["id"] + '"] [data-calculator]')
                form.locator("input").first.fill("12345")
                assert form.locator("output").inner_text(), "Business calculator did not produce an explanation"
                calculator_done = True
            if not copy_done and section.get("prompts"):
                route(page, chapter["id"], section["id"])
                copy = page.locator('.hc-reading [data-section="' + section["id"] + '"] [data-copy]').first
                expected = copy.get_attribute("data-copy")
                copy.click()
                status = copy.locator("..").locator("[role=status]")
                page.wait_for_function(
                    "()=>[...document.querySelectorAll('.hc-copy-status')].some(el=>el.textContent.includes('Copied.'))")
                assert page.evaluate("navigator.clipboard.readText()") == expected
                assert "Copied." in status.inner_text()
                copy_done = True
    assert quiz_done and calculator_done and copy_done, "Missing a documented interactive learning control"


def smoke_surface(browser, origin, backend_origin, login, chapters, output, react=False):
    label = "react" if react else "standalone"
    print("Help browser QA: " + label, flush=True)
    context = browser.new_context(viewport={"width": 1440, "height": 1000},
                                  permissions=["clipboard-read", "clipboard-write"])
    seed_storage(context, origin, login, react)
    page = context.new_page()
    errors, execute_requests, training_requests = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    def request_observer(request):
        if request.method != "POST":
            return
        path = request.url.split("?", 1)[0]
        if path.endswith(("/api/ui/execute", "/api/ui/executions", "/solve", "/planner/simulate")):
            execute_requests.append(path)
        if path.endswith("/api/constraints/scenarios"):
            training_requests.append(path)
    page.on("request", request_observer)
    try:
        # Capture the actual planning workspace, before opening documentation.
        page.goto(origin + "/#planning-studio", wait_until="domcontentloaded")
        page.locator("button").filter(has_text="Manual Planning").first.wait_for(timeout=30000)
        page.locator("button").filter(has_text="Manual Planning").first.click()
        page.locator('[data-action="step"][data-id="5"]').click()
        description = page.locator('[name="description"]').first
        description.wait_for()
        if not react:
            capture_illustration(page, ASSETS / "quick-start.png")
        sentinel = "Keep this unsaved synthetic planning note while reading Help."
        description.fill(sentinel)
        baseline_context = api(backend_origin, "/api/ui/context", login["access_token"])["context"]

        # Contextual drawer and embedded chapter do not replace the planning form.
        page.locator(".hc-context-launcher").wait_for()
        page.locator(".hc-context-launcher").click()
        page.locator(".hc-context-dialog [data-read-guide]").click()
        page.locator(".hc-context-reader .hc-reading > article > header > h1").wait_for()
        page.locator(".hc-context-close").click()
        assert description.input_value() == sentinel, "Contextual help discarded an unsaved planning value"

        # Opening the complete manual parks, rather than discards, that same view.
        if react:
            page.locator('.ss-react-header button[title="Help"]').click()
        else:
            page.locator('.ss2-header [data-ss-action="help"]').click()
        first_section = next(chapter for chapter in chapters if chapter["id"] == "quick-start")["sections"][0]["id"]
        route(page, "quick-start", first_section)
        if not react:
            capture_illustration(page, ASSETS / "help-desktop.png")
            page.set_viewport_size({"width": 390, "height": 844})
            capture_illustration(page, ASSETS / "help-mobile.png")
            page.set_viewport_size({"width": 1440, "height": 1000})
        assert "chapter=quick-start" in page.url and ("section=" + first_section) in page.url

        # Use the actual chapter navigation and verify all eighteen documents.
        for chapter in chapters:
            details = page.locator(".hc-chapters details").filter(
                has=page.locator('a[href="#help?chapter=' + chapter["id"] + '"]')).first
            if not details.evaluate("(el)=>el.open"):
                details.locator("summary").click()
            details.locator('a[href="#help?chapter=' + chapter["id"] + '"]').click()
            page.wait_for_function(
                "(id)=>document.querySelector('.hc-reading [data-section]')?.id.startsWith(id+'--')",
                arg=chapter["id"])
            assert page.locator(".hc-reading > article > header > h1").inner_text() == chapter["title"]

        route(page, "inventory")
        page.locator(".hc-search").fill("safety stock")
        page.locator(".hc-search-results a").first.wait_for()
        assert page.locator(".hc-search-results a").count() > 0
        page.locator(".hc-search-results a").first.click()
        assert "chapter=" in page.url
        interactive_checks(page, chapters)
        print(label + ": all chapters, search and interactive examples passed", flush=True)

        # No training data exists until the explicit checkbox and action.
        route(page, "case-study")
        count_before = len(training_requests)
        page.locator('[data-training-create="baseline"]').click()
        assert "confirmation checkbox" in page.locator(".hc-training-status").inner_text()
        assert len(training_requests) == count_before
        page.locator("[data-training-confirm]").check()
        page.locator('[data-training-create="baseline"]').click()
        page.wait_for_function("()=>document.querySelector('.hc-training-status')?.textContent.startsWith('Created ')")
        after = api(backend_origin, "/api/ui/context", login["access_token"])["context"]
        assert after["scenario_id"] == baseline_context["scenario_id"], "Training changed the active scenario"
        assert after["dataset_id"] == baseline_context["dataset_id"]
        assert len(training_requests) == count_before + 1
        print(label + ": explicit training creation preserved the active context", flush=True)

        # Validate both themes and viewport sizes using the real application controls.
        route(page, "quick-start")
        for theme in ("light", "dark"):
            set_theme(page, theme, react)
            for width in (1440, 768, 390):
                page.set_viewport_size({"width": width, "height": 900})
                page.wait_for_timeout(120)
                assert_no_overflow(page, label + " " + theme + " " + str(width))
        set_theme(page, "light", react)
        page.set_viewport_size({"width": 1440, "height": 1000})
        if output:
            page.screenshot(path=str(output / ("help-" + label + ".png")), full_page=True)

        page.evaluate("location.hash='planning-studio'")
        page.locator("button").filter(has_text="Manual Planning").first.wait_for()
        page.locator("button").filter(has_text="Manual Planning").first.click()
        page.locator('[data-action="step"][data-id="5"]').click()
        assert page.locator('[name="description"]').first.input_value() == sentinel, "Returning from Help discarded the draft"
        set_theme(page, "dark", react)
        page.locator(".hc-context-launcher").click()
        contrast = page.locator(".hc-context-dialog").evaluate("""element=>{
          const style=getComputedStyle(element),rgb=value=>(value.match(/[\\d.]+/g)||[]).slice(0,3).map(Number);
          const light=values=>values.map(v=>{v/=255;return v<=.04045?v/12.92:((v+.055)/1.055)**2.4;}).reduce((sum,v,i)=>sum+v*[.2126,.7152,.0722][i],0);
          const background=light(rgb(style.backgroundColor)),text=light(rgb(style.color));
          return {background:style.backgroundColor,text:style.color,background_luminance:background,ratio:(Math.max(background,text)+.05)/(Math.min(background,text)+.05)};
        }""")
        assert contrast["ratio"] >= 4.5, "Contextual help has insufficient text contrast: " + str(contrast)
        assert contrast["background_luminance"] < .25, "Contextual help did not follow dark theme: " + str(contrast)
        page.locator(".hc-context-close").click()
        set_theme(page, "light", react)
        assert not execute_requests, "Documentation reading unexpectedly executed optimization: " + str(execute_requests)
        assert not errors, "Browser errors: " + "; ".join(errors)
        return {"surface": label, "chapters": len(chapters), "viewports": [1440, 768, 390],
                "themes": ["light", "dark"], "unexpected_executions": len(execute_requests),
                "explicit_training_scenarios": 1, "contextual_help_dark": contrast, "javascript_errors": errors}
    except Exception:
        if output:
            page.screenshot(path=str(output / ("failure-help-" + label + ".png")), full_page=True)
            (output / ("failure-help-" + label + ".html")).write_text(page.content(), encoding="utf-8")
        raise
    finally:
        context.close()


def generate_pdf(browser, backend_origin, login):
    print("Generating complete English planner manual PDF", flush=True)
    checksum = CONTENT / "content-sha256.txt"
    if not checksum.is_file():
        raise RuntimeError("Generate current content-sha256.txt before publishing the PDF")
    before = checksum.read_bytes()
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    seed_storage(page.context, backend_origin, login, False)
    try:
        page.goto(backend_origin + "/ui/help/manual.html", wait_until="domcontentloaded")
        page.locator(".hc-print-manual[data-ready=true]").wait_for(timeout=45000)
        page.evaluate("""async()=>{
          await document.fonts.ready;
          document.querySelectorAll('img').forEach(image=>image.loading='eager');
          await Promise.all([...document.images].map(image=>image.complete?Promise.resolve():new Promise(resolve=>{
            image.addEventListener('load',resolve,{once:true});image.addEventListener('error',resolve,{once:true});
          })));
        }""")
        broken = page.evaluate("()=>[...document.images].filter(image=>!image.naturalWidth).map(image=>image.getAttribute('src'))")
        assert not broken, "Manual contains unavailable illustration assets: " + str(broken)
        assert page.locator(".hc-print-manual > article").count() == 18
        page.emulate_media(media="print")
        page.pdf(path=str(PDF), format="A4", print_background=True, display_header_footer=True,
                 header_template='<div style="font:8px Arial;color:#667085;margin:0 16mm">SupplySolver Academy · Planner Manual</div>',
                 footer_template='<div style="font:8px Arial;color:#667085;margin:0 16mm;width:100%;display:flex;justify-content:space-between"><span>English edition · Synthetic planning examples</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>',
                 margin={"top": "18mm", "bottom": "18mm", "left": "14mm", "right": "14mm"},
                 prefer_css_page_size=True)
        assert PDF.read_bytes().startswith(b"%PDF-")
        if checksum.read_bytes() != before:
            raise RuntimeError("Documentation changed during PDF generation; regenerate the PDF")
        shutil.copyfile(checksum, CONTENT / "pdf-content-sha256.txt")
        page.emulate_media(media="screen")
        with page.expect_download() as downloaded:
            page.goto(backend_origin + "/#help?chapter=quick-start")
            page.locator('a[download][href*="SupplySolver_Planner_Manual.pdf"]').wait_for()
            page.locator('a[download][href*="SupplySolver_Planner_Manual.pdf"]').click()
        assert downloaded.value.suggested_filename == PDF.name
        return {"pdf": str(PDF.relative_to(ROOT)), "bytes": PDF.stat().st_size, "chapters": 18}
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-python", default=sys.executable)
    parser.add_argument("--node", help="Optional Node binary to test React through the existing Vite dev server")
    parser.add_argument("--output", help="Review screenshots, failure HTML and the JSON QA report")
    parser.add_argument("--pdf-only", action="store_true", help="Regenerate the printable manual/PDF using existing illustrations")
    parser.add_argument("--skip-pdf", action="store_true", help="Run interactive browser QA without publishing PDF artifacts")
    args = parser.parse_args()
    _, chapters = load_manual()
    ASSETS.mkdir(parents=True, exist_ok=True)
    output = Path(args.output).resolve() if args.output else None
    if output:
        output.mkdir(parents=True, exist_ok=True)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise SystemExit("Optional QA requires Playwright in the Python environment running this script.") from error
    with tempfile.TemporaryDirectory(prefix="supplysolver-help-qa-") as temporary:
        temporary = Path(temporary)
        backend_port, frontend_port = free_port(), free_port()
        backend_origin = "http://127.0.0.1:" + str(backend_port)
        frontend_origin = "http://127.0.0.1:" + str(frontend_port)
        password = secrets.token_urlsafe(24)
        username = "Academy.QA." + secrets.token_hex(4)
        environment = dict(os.environ, USERS_CSV_PATH=str(temporary / "users.csv"),
                           WORKSPACE_DATA_DIR=str(temporary / "workspace"), PLANS_DB_PATH=str(temporary / "plans.db"),
                           AI_PROVIDER="offline", WORKSPACE_ADMIN_USERS=username, CORS_ORIGINS=frontend_origin,
                           INITIAL_ADMIN_USERNAME=username, INITIAL_ADMIN_PASSWORD=password)
        hashed = subprocess.check_output([args.backend_python, "-c",
            "from auth import hash_password; import sys; print(hash_password(sys.argv[1]))", password],
            cwd=ROOT / "backend", env=environment, text=True).strip()
        with (temporary / "users.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=["username", "display_name", "password_hash", "active"])
            writer.writeheader()
            writer.writerow({"username": username, "display_name": "Academy Training", "password_hash": hashed, "active": "true"})
        backend_process = frontend_process = None
        reports = []
        with (temporary / "backend.log").open("w", encoding="utf-8") as backend_log, (temporary / "frontend.log").open("w", encoding="utf-8") as frontend_log:
            try:
                backend_process = subprocess.Popen(
                    [args.backend_python, "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(backend_port),
                     "--log-level", "warning"], cwd=ROOT / "backend", env=environment,
                    stdout=backend_log, stderr=backend_log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                wait_ready(backend_origin + "/health", backend_process, temporary / "backend.log")
                login = api(backend_origin, "/auth/login", "", {"username": username, "password": password})
                if args.node and not args.pdf_only:
                    frontend_process = subprocess.Popen(
                        [args.node, "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", str(frontend_port), "--strictPort"],
                        cwd=ROOT / "frontend", env=dict(environment, VITE_API_URL=backend_origin),
                        stdout=frontend_log, stderr=frontend_log, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
                    wait_ready(frontend_origin, frontend_process, temporary / "frontend.log")
                with sync_playwright() as play:
                    browser = play.chromium.launch(channel="msedge", headless=True)
                    try:
                        if not args.pdf_only:
                            reports.append(smoke_surface(browser, backend_origin, backend_origin, login, chapters, output))
                            if args.node:
                                reports.append(smoke_surface(browser, frontend_origin, backend_origin, login, chapters, output, react=True))
                        if not args.skip_pdf:
                            reports.append(generate_pdf(browser, backend_origin, login))
                    finally:
                        browser.close()
            finally:
                stop(frontend_process)
                stop(backend_process)
        report = {"checks": reports}
        if output:
            (output / "help-qa-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
