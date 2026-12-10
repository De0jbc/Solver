# European Supply Chain Solver — VS Code project

The integrated **Help Center** is available from the main Help navigation in both interfaces. It includes an 18-chapter English planner manual, local search, contextual guides, interactive exercises, downloadable PDF and isolated synthetic training scenarios. Reading Help does not require an AI provider. See [Help maintenance and coverage](docs/HELP_CENTER_MAINTENANCE.md) for content, rebuilding and verification instructions.

Runnable **reduced-scope** prototype connected to the Solution Design v2.2.
The application is a functional demonstration, **not** the complete advanced
MILP/enterprise product described in that document.

## Quick start in Visual Studio Code (no npm, no Node.js)

This version contains a **self-contained HTML/CSS/JavaScript control tower**
served by FastAPI from `backend/static/index.html`. It mirrors the essential
screens from the React project and requires no browser CDN or frontend build.
The React control tower in `frontend/` has the screenshot-based dark dashboard; run it separately with Node.js as described below.

1. Open the `europe_solver_vscode` folder in VS Code.
2. Open a terminal and run:

   ```powershell
   cd backend
   python -m pip install -r requirements.txt
   python app.py
   ```

3. Create a local user from the project root, then open **http://localhost:8000**:

   ```powershell
   python backend/manage_users.py add My.User --display-name "My User"
   ```

   Enter and confirm a password at the hidden prompts.
4. Optional: **http://localhost:8000/docs** for REST API documentation.

The local UI includes scenario data maintenance, versioning, what-if planning,
six real solver stages with measured timings, Europe CSV downloads, the
interactive OpenAI/Ollama/offline AI decision workbench, Before/After comparisons, per-market flow
tables and approval/mock publication. No `npm install` is needed.

### Sign-in with a private user registry

Both interfaces require username/password sign-in before loading dashboard or
business API data. Create accounts with `backend/manage_users.py`; passwords
are entered at hidden prompts and stored as salted PBKDF2-HMAC-SHA256 hashes.

The default registry is the private, Git-ignored **`data/users.csv`** file.
Never commit or publish it. Usernames are case-insensitive; passwords are
case-sensitive. The registry is not exposed through the web API.

For Render, set `INITIAL_ADMIN_USERNAME` and `INITIAL_ADMIN_PASSWORD` as
service environment variables before the first login: open the service's
**Environment** page and set both values there. `render.yaml` declares these
as unsynced variables so secret values are not stored in Git. The app creates
`data/users.csv` on first sign-in and stores only a salted password hash. The
Render free filesystem is ephemeral: the initial account can be recreated from
those environment variables after a restart, but any additional users or
password changes in the CSV will not persist across redeploys. Persistent
multi-user registries require a persistent disk and `USERS_CSV_PATH` set to its
mount path.

To add a user or change a password, run the administrator utility from the
project root. Passwords are entered through a hidden prompt:

```powershell
python backend/manage_users.py add New.User --display-name "New User"
python backend/manage_users.py update Fernando
python backend/manage_users.py update Fernando --active false --keep-password
```

Changes use an atomic CSV replacement. Existing sessions are revoked when their
user is removed, disabled or has a changed password hash. `USERS_CSV_PATH` can
point the backend and utility to another private CSV; `--file` overrides the
utility destination. Keep the five-column header and use `true`/`false` in the
`active` column. The credentials file is never exposed by the file download API.

Sessions expire after eight hours and are lost on backend restart. The browser
keeps its bearer session token in tab-scoped sessionStorage; logout revokes the
session and clears the dashboard. Requests with an expired session return to
sign-in. Failed sign-ins are rate limited. CSV downloads use short-lived,
single-use tickets so large files can still download directly.

`POST /auth/login` accepts `{username,password}` and returns
`{access_token,token_type,expires_at,user}`. Business API requests require
`Authorization: Bearer <access_token>`. `GET /auth/me` verifies the session;
`POST /auth/logout` revokes it. The user interfaces handle these headers and
`POST /auth/download-ticket` automatically. `/health`, the login screen and
static assets remain public for initial loading and deployment health checks.
This adds CSV-based sign-in; the existing approval headers still demonstrate
mock plan roles rather than enterprise role administration.

### Solver-ready demand stress-test scenarios

The default compact JSON scenario is intentionally supply-sufficient. To test
shortages and visibly different solver KPIs, the separate
`data/stress_test_scenarios/` folder contains a baseline and 2x, 5x and 10x
demand variants. Supply and network capacity stay unchanged; only demand is
multiplied. These JSON files can be passed directly to the compact solver.
They do not overwrite `data/europe_synthetic.json` or the enterprise CSV
fixtures. The enterprise CSV data gateway only stages CSV files and is not
connected to the compact solver.

Regenerate the files from the `backend/` directory:

```powershell
python generate_stress_scenarios.py
```

Run the focused checks from the same directory:

```powershell
python -m pytest -q test_stress_scenarios.py
```

### AI Supply Planner: interactive decision workbench

Both the React screen and the Python-only dashboard now show structured,
editable recommendation cards. OpenAI and local Ollama use a strict JSON
schema. The backend checks every action against real plants,
DCs, SKUs, components, existing routes and the planning horizon. Unsupported
features are explicitly marked **not implemented**. AI input proposals are
unverified hypotheses; impact KPIs remain empty until HiGHS executes.

1. Open **AI Planner**, choose **Automatic**, **OpenAI**, **Ollama local**, or
   **Offline deterministic**, enter a planning objective, and generate options.
   Automatic uses OpenAI when `AI_PROVIDER=openai` or an OpenAI key is set;
   otherwise it uses local Ollama. The React planner starts from the loaded
   baseline; its context controls can explicitly adopt the plan in view or a
   working-draft snapshot. The Python-only planner captures a baseline when
   generating options and labels its snapshot.
2. Select cards or use **Add to scenario**. Edit parameters, remove actions and
   reorder the composition. Plant shutdown is a capacity factor of zero.
3. Choose **Independent comparison** to evaluate each option against the same
   baseline, or **Combined scenario** to apply actions in the chosen sequence.
   There is a maximum of **eight underlying actions**, including multi-action
   options. Multipliers compound and absolute values overwrite in sequence.
4. **Validate Selection**, review the warnings, then explicitly confirm the
   simulation. Selection and validation do not run the solver. Every completed
   step has measured KPIs; infeasible steps retain previous feasible evidence
   and display the solver failure without claiming a final solution.
5. Compare saved simulations and select a successful result to show its
   before/after network and KPIs. **Reset to Baseline** restores the input
   baseline. Editing the composition invalidates its validation and confirmation.
6. **Generate AI Report** uses the saved execution ID and case ID. It does not
   rerun edited inputs. Numeric findings are rendered deterministically from
   stored solver evidence; OpenAI or local AI can add model-written commentary.
   The report downloads automatically as an editable PowerPoint (`.pptx`). Use **Download PowerPoint** to download the same generated file again.

For local development, install Ollama separately from https://ollama.com/download, run
`ollama pull llama3.2`, then start the server normally with `python app.py`.
To choose another installed local model, set `$env:OLLAMA_MODEL = "model:tag"`
before starting Python. To use OpenAI locally, set `OPENAI_API_KEY` in the
server environment; optional `OPENAI_MODEL` selects the model (default
`gpt-5-mini`). For Render, add `OPENAI_API_KEY` under the service's Environment
settings as a secret; `render.yaml` sets `AI_PROVIDER=openai`. The OpenAI
analytics page is not an API key page—create a key at
https://platform.openai.com/api-keys. API usage may incur charges. If a
provider is unavailable or returns invalid structured output, the UI labels
the fallback and returns deterministic templates grounded in the loaded
network.
The older `/agent/chat` endpoint remains available for API compatibility.

Workbench API:

| Endpoint | Purpose |
|---|---|
| `GET /planner/capabilities` | Nine action schemas, limits and unsupported features |
| `POST /planner/recommendations` | `{question, baseline?, provider, policy}`; no solver execution |
| `POST /planner/validate` | `{baseline?, policy, mode, options, action_order?}`; input compatibility only |
| `POST /planner/simulate` | Same selection plus `confirmed: true`; returns run ID and measured cases |
| `POST /planner/runs/{run_id}/report` | `{case_id, provider, use_llm, format}`; report from stored results |

An option has `{id, title, actions}`. `mode` is `independent` or `combined`.
Action order entries use `OPTION_ID:zero_based_action_index` and must form an
exact permutation of the selected actions. Simulation revalidates the request
on the server, including the confirmation flag and action limit.

Run evidence is kept in local process memory for **one hour**, with a maximum
of **24 runs**, and is lost on backend restart. Simulations do not save, approve
or publish operational plans. Safety stock is an end-of-horizon minimum;
opening stock excludes acquisition cost, and plant capacity is a per-SKU bound
in the current compact LP. Fill rate is quantity based rather than OTIF.

Ollama structured-output contract:
https://docs.ollama.com/capabilities/structured-outputs

### PowerPoint planning reports

**Generate AI Report (PowerPoint)** in the AI Planner and **Generate PowerPoint
report** in Decision Lab create an editable 16:9 presentation with measured
baseline/final KPIs, intervention parameters, step progression, market effects,
production utilization, interpretation and model limitations. The report is
built from solver evidence; the saved-run AI Planner report does not rerun the
solver. AI commentary uses the selected provider and keeps its provenance.

Install the updated backend requirements (`python -m pip install -r
backend/requirements.txt`) to include `python-pptx`. Microsoft PowerPoint and
LibreOffice are not required on the server. Both the React frontend and the
Python-only UI download a `.pptx` automatically and offer a repeat download.

Both report APIs accept `"format":"pptx"` and return a `presentation` object
with `filename`, `mime_type`, `content_base64` and `slide_count`, alongside the
source `report` and `evidence`. Markdown remains the API default for existing
clients. The stored-run report still requires a successful, unexpired run and
case ID. Numeric findings use the executed solver metrics.

### New: Decision Lab, mathematical stages and CSV input gateway

- **Decision Lab**: add up to eight sequential, independently solved planning
  interventions. Nine bounded types are supported: plant capacity, labor,
  component supply, inbound/outbound lane capacity and cost, market/SKU demand,
  market priority, DC safety stock and opening inventory. The solver recomputes
  KPIs after each intervention, and supports three objective profiles. Endpoint:
  `POST /decision-lab`; discover parameter schemas at `GET /decision-options`.
- **Planning report**: `POST /reports/scenario` produces an evidence-grounded
  Markdown narrative describing before/after KPI changes and market effects.
  An optional OpenAI Responses API writer runs only when the server has a key;
  without one, the report generator uses a deterministic offline writer.
  Reports are downloadable from both interfaces. Model-written commentary is
  not validated operational advice.
- **Mathematical execution screen**: six measured LP phases, mathematical
  variable indexing, objective and key flow/resource constraints, model matrix
  dimensions, objective value, status and cumulative timings. Measurements are
  returned after the synchronous solve, not streamed live.
- **16-file CSV Input Gateway**: `GET /datasets/schema` documents every
  template, required columns and purpose. `POST /datasets/stage` accepts a JSON
  batch of `{name, content}` CSV objects, validates recognized filenames,
  headers and row width, and writes a unique *staging-only* batch under
  `backend/staged_csv/` (200 MB aggregate limit). Both the Python-only interface
  and React interface offer multiselect upload, feedback and template links.
  This is *not* a complete ETL/integrity validation or integration with the
  compact solver. Never upload confidential business data to this demo.
- **Geographic network map (React)**: an illustrative Europe SVG with flows
  before/after per market, weighted arcs, selectable topology view and route
  explanations. Node locations use approximate **country centroids**: they are
  not actual facilities, road routes or freight distances. The Python-only
  UI retains textual flow comparisons and step details.

### New: diversified European FMCG company with 1,000 SKUs

The `data/enterprise_fmcg_1000/` directory contains **16 downloadable synthetic
CSV input files** and a detailed `DATA_DICTIONARY.md` representing the planning
complexity of a large European consumer-goods business with personal-care,
home-care, food, ice-cream, nutrition, beauty and tea product families.

| Dimension | Value |
|---|---:|
| SKUs | 1,000 |
| European markets | 40 |
| Manufacturing plants | 60 |
| Distribution centers | 70 |
| Components | 24 |
| Planning horizon | 13 weeks |
| Customer segments | 2 |
| Demand CSV rows | 1,040,000 |

The generator is deterministic (seed `20261201`); all values are fictional.
The input schemas match the existing 16-file CSV gateway, so you can download,
examine and stage the files through either the React or no-npm control tower.
There is a separate API catalog: `GET /datasets/fmcg1000`, and individual CSVs
can be downloaded at `/datasets/fmcg1000/{filename}`.

To reproduce it locally from `backend/`:

```bash
python generate_enterprise_csv.py --out ../data/enterprise_fmcg_1000 --seed 20261201 --weeks 13 --skus 1000 --plants 60 --dcs 70 --portfolio diversified
python test_fmcg1000_dataset.py
```

For a full year, choose a **different output directory** and use
`--weeks 52`. This produces 4,160,000 weekly demand records and requires
considerably more disk space. The current 13-week fixture keeps the complete
VS Code ZIP manageable. No real Unilever products, commercial data, facility
coordinates, pricing or performance metrics are included; it is *similar in
diversified portfolio complexity*, not a representation of Unilever itself.

**Critical boundary:** the existing interactive solver is still the compact
40-market/2-SKU JSON LP demo. Neither the 1,000-SKU CSV fixture nor the original
80-SKU CSV fixture is optimized end-to-end. The CSV gateway validates
file names, headers and row widths only; it does not implement joins,
referential integrity or a production-scale scenario converter. The separate
`test_fmcg1000_dataset.py` verifies principal cross-file references in the
generated sample.

### Optional OpenAI Supply Planner

The offline planner works without a key. To enable live LLM responses with
bounded, read-only tool calling, set an API key **only on the Python server**.
In Windows PowerShell, before launching `python app.py`:

```powershell
$env:OPENAI_API_KEY = "YOUR_API_KEY"
$env:OPENAI_MODEL = "gpt-5-mini"
python app.py
```

The model can call `get_network_overview`, `get_market_service` and
`simulate_plant_outage`. All tool arguments are validated; no AI tool can
approve, publish, edit the database or modify an ERP. Live OpenAI calls incur
API usage charges. The live API path requires your own key and has **not been
tested against a live OpenAI account** in this project build.

**Security warning:** demonstration approval roles are passed in request
headers and are not suitable for real enterprise authentication. Do not
expose this server to a public network or use real business data.

## Deploying to Render

The root `render.yaml` defines a free Python web service. In Render, create a
new Blueprint from this GitHub repository and deploy the `europe-supply-solver`
service. It installs `backend/requirements.txt`, serves the FastAPI app, and
uses `/health` for health checks. The demo uses local SQLite and in-memory
workbench state; these are not durable across service restarts on the free
instance. Ollama runs on the developer's machine and is not available to the
hosted service by default. The Blueprint selects OpenAI for the planner; add
`OPENAI_API_KEY` as a secret in the Render service's Environment settings.
Create the key at https://platform.openai.com/api-keys; the analytics URL is
not a key. OpenAI API usage may incur charges. This prototype's demo approval
roles are not production authentication.

## Publish the React app to GitHub Pages

The **Publish React to GitHub Pages** workflow builds the `frontend/` app and
deploys it under the `/Solver/` project path.

1. In GitHub, open **Settings → Pages** and set **Source** to **GitHub Actions**.
2. Under **Settings → Secrets and variables → Actions → Variables**, add
   `RENDER_API_URL` with the HTTPS base URL of the deployed Render service,
   for example `https://europe-supply-solver.onrender.com` (no path).
3. Ensure the Render service has `CORS_ORIGINS` set to
   `https://de0jbc.github.io`. The root `render.yaml` sets this for Blueprint
   deployments.
4. Open **Actions → Publish React to GitHub Pages → Run workflow**.
5. After deployment completes, open
   `https://de0jbc.github.io/Solver/`.

`RENDER_API_URL` is public build configuration, not a secret. The workflow
fails clearly if the variable is missing. Deployment is manual; run the
workflow again after frontend changes.

## Optional React development with Node.js

1. In a VS Code terminal:

   ```bash
   cd backend
   python -m venv .venv
   # Windows PowerShell: .venv\Scripts\Activate.ps1
   # macOS / Linux: source .venv/bin/activate
   pip install -r requirements.txt
   python generate_data.py
   python -m uvicorn app:app --reload --port 8000
   ```

2. In a second terminal:

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

3. Open http://localhost:5173. API docs: http://127.0.0.1:8000/docs.
4. Run tests from `backend`: `python -m pytest -q`.

VS Code: press **F5** for the Python API debugging configuration; use
**Terminal → Run Task → Frontend dev server** for React.

## React control tower dashboard

The React interface at http://localhost:5173 uses the SupplySolver enterprise
shell: a collapsible, grouped sidebar; workspace breadcrumbs; persistent
scenario and planning-horizon context; a light theme by default with a
persisted dark-theme option; and a contextual AI Copilot shortcut. Existing
route IDs and their legacy aliases remain supported.

The Overview resolves and validates the active dataset, scenario, horizon and
objective before enabling **Run Optimization**. Starting a run is asynchronous;
the interface polls the owned execution record and displays the actual solver
result when complete, including after a page refresh. The readiness panel shows
the effective configuration and keeps **Advanced Configuration** available.
Copilot also accepts exact “run optimization” commands in English, Spanish or
Catalan; voice recognition is browser-dependent, and other spoken instructions
are shown for review rather than applied.

The Control Tower prioritizes total physical cost, customer fill rate, closing
inventory in cases and aggregate plant labour utilization, followed by
unserved demand, production and transportation cost. The weekly chart, cost
split, plant labour, lowest-service markets, DC inventory and bottlenecks use
the selected solver result and its scenario inputs; values are not mock KPIs.
Labour is shared across SKUs. Lane alerts compare the peak **SKU-week** flow
with its capacity bound; 99.5% is the alert threshold. Geographic outlines
are bundled locally from Natural Earth v5.1.2 public-domain data; node
positions are representative and curves are shipment relationships.

The shell keeps ten existing business workspaces available: the Control
Tower, network, scenario comparison and management, Decision Lab, AI planner
and prompt tools, constraint workbench, master-data maintenance, reports,
solver diagnostics and implementation readiness. Planner selections and
completed evaluations stay mounted when navigating. Context changes discard
responses belonging to an older input snapshot.

**Start guided demo** opens eight steps. **Simulate +30% demand** explicitly
evaluates Italy and France across every modeled SKU and week without changing
the original baseline. The header can switch between this result, AI/Decision
Lab runs, working-draft optimizations and saved plans. The saved-plan API
includes its scenario inputs alongside its result.

**AI Reports** generates an editable PowerPoint for an executed supported
scenario and lists reports generated in either planning workbench. Its archive
lasts for the signed-in page session; refresh or logout clears it. Saved plans
remain in SQLite. Reports from stored AI runs require that run to remain
available on the backend.

The FastAPI-only interface at http://localhost:8000 remains the separate
no-Node interface. To see the new React design, use the frontend URL or its
GitHub Pages deployment. Set VITE_API_URL before building if the API is hosted
elsewhere, and include the frontend origin in backend CORS_ORIGINS.

## What is implemented

- Deterministic Europe sample (EU27, UK, EFTA and selected other countries),
  with 40 markets, 6 plants/DCs, 2 SKUs, 2 BOM components per SKU and 4 weeks.
- SciPy/HiGHS continuous linear programming across plants, DCs, SKUs and weeks.
  Plant capacity, labor, component BOM availability, lane capacity, inbound lead
  periods, DC stock carryover, simple end-stock safety minimum and unmet demand.
- Balanced, service-first and cost-first penalty profiles.
- FastAPI service, SQLite plan persistence and event history.
- Before/After scenario comparison with consistent horizons and market-level
  service deltas; production utilization, closing inventory and freight cost.
- Approval then **mock** publication, with demonstration header roles.
- Restricted offline natural-language parser for simple plant outage requests.
- Optional OpenAI Responses API tool-calling agent for network overview,
  market service and bounded plant-outage simulations (read-only).
- React dashboard with KPIs, market fill-rate bars, what-if edits, scenario
  comparison, schematic supply network per market, Before/After KPIs,
  AI planner, plan approval, event history and enterprise CSV downloads.
- Dedicated **Data Management** screen for maintaining the solver's compact
  working scenario: edit market/SKU demand by week, plant capacity and labor
  by week, DC opening inventory and safety stock; validate, persist versions in
  local SQLite and import/export scenario JSON.
- Dedicated **Solver Steps** screen with the six actual backend phases,
  cumulative wall-clock timestamps, model dimensions and result KPIs. The
  trace is returned after each synchronous solve, not streamed in real time.

## Enterprise-scale European CSV test inputs

The project includes **16 synthetic CSV files** under
`data/enterprise_europe/`, plus `manifest.json`. This is an illustrative
FMCG network sized for larger data ingestion and optimization benchmarking:

- 40 markets: EU27, four EFTA countries, UK and eight additional European markets.
- 30 manufacturing plants, 45 distribution centers, 80 SKUs, 12 components.
- 52 weeks, two customer segments, 332,800 demand lines.
- BOM, plant calendars, SKU manufacturing capabilities, component supply,
  opening age-bucket inventory, reservations, safety stock, inbound/outbound
  lanes, fixed truck dispatch costs, promotional demand and disruptions.
- Seed `20261130`; generated values and prices are fictional EUR modeling
  values, not actual PepsiCo volumes, facilities, costs or performance.

Regenerate with:

```bash
cd backend
python generate_enterprise_csv.py
# Smaller test fixture:
python generate_enterprise_csv.py --weeks 8 --skus 12 --out ../data/enterprise_small
```

React displays network dimensions and provides downloads for each CSV. The
API exposes `GET /datasets/enterprise` and
`GET /datasets/enterprise/{filename}`. **This is a stress-test data contract,
not a solved 332,800-demand-row model**: the present interactive solver
continues to use the compact 40-market, 6-plant, 2-SKU, 4-week JSON example.
The large dataset requires ETL normalization and a sparse scalable MILP model
before it can be optimized in its entirety.

The Data Management screen intentionally edits the compact, JSON-format
interactive solver scenario. The large CSV collection is a **read-only
stress-test catalog** in React: it can be regenerated through the script, but
the UI does not claim to persist edits to all 332,800 enterprise demand rows.

### Supplemental synthetic master-data fixtures

`data/master_data_test/` contains 26 supplemental CSV tables with synthetic
test values for product/quality attributes, recipe versions, materials,
production lines, suppliers, warehouse zones, customer rules, transport,
resource calendars, costs, allergen controls, certifications, traceability
profiles, unit conversions, and example lot/expiry genealogy records. Their
IDs link to the `enterprise_europe` fixture and are **synthetic test data only**.

`GET /scenario/master-data-test` builds a bounded scenario from the enterprise
CSV fixture and the supplemental tables. Its default is 2 SKUs, 3 plants, 3 DCs,
4 markets and 4 weeks; dimensions can be set up to 8. Submit the returned
scenario to the existing `POST /solve` endpoint. It uses the existing solver,
not a separate optimization engine.

The adapter currently models SKU/plant production limits, weekly production
line capacity and min/max batch bounds, supplier/material capacity and minimum
orders, warehouse capacity, DC/SKU compatibility, and market fill-rate targets.
The rest of the supplemental tables (including allergens, organic
certification, expiry, and traceability) remain test data and are not yet
enforced by the optimization model. The bounded line formulation represents at
most one batch per line/SKU/week; sequencing, changeovers, shifts as decisions,
and order-level traceability are not implemented.

Regenerate from the repository root with:

```powershell
python backend/generate_master_data_test.py
```

Validate the fixture from `backend/` with:

```powershell
python -m pytest -q test_master_data_test.py
```

## Important limitations versus v2.2 design

| Capability | This repository |
|---|---|
| Multi-period, SKU, BOM/labor, inbound lead time | Implemented (LP) |
| SKU/plant eligibility, line selection and batch bounds | Partial (bounded MILP; one batch per line/SKU/week) |
| Supplier selection, minimum order quantities and raw-material inventory | Partial (bounded MILP) |
| DC/SKU compatibility, storage capacity and market fill-rate targets | Implemented for the bounded master-data scenario |
| Age buckets, expiry, reservations, shelf-life, FEFO | Not implemented |
| Sequence-dependent setup/changeover, overtime and shift selection | Not implemented |
| Integer vehicles, departures, freight consolidation | Not implemented |
| Order-level service constraints and true OTIF | Not implemented; market fill-rate targets are aggregate |
| Real RabbitMQ broker/worker and Postgres migrations | Not implemented; synchronous local API + SQLite |
| Authentication | CSV-backed sign-in, expiring sessions and logout implemented; enterprise SSO and role administration are outside this prototype |
| Real ERP/o9/WMS publication | Not implemented; mock state transition only |
| Local Ollama model | Structured recommendations and qualitative reports; deterministic fallback |
| OpenAI-hosted LLM planner | Optional live adapter; not verified with a live API key |

All data and model costs are synthetic. The interface shows **fill rate, not
OTIF**. Shortage penalties are optimization weights, not cash costs. This
application is for learning and prototype validation only.

## Unified Planning Studio

The React workspace and Python-served UI expose a Planning Studio with
AI-Assisted and Manual tabs. Both operate on the active dataset/scenario and
the existing constraint workbench; the shared **Validate & Run Solver** action
uses the authenticated asynchronous execution pipeline. Manual controls do not
call an LLM. Configurations can be saved as versioned planning sessions, and
the solver capability catalogue labels partial and unsupported decisions and
constraints rather than presenting them as executable.

The deterministic validation step checks scenario structure and conflicts
between active business constraints. Solver feasibility is decided by the
mathematical run itself. Existing constraint records are audited by the
workbench API; planning-session snapshots include scope, objective strategy,
decision capability references, constraint versions, validation state and a
bounded UI audit history.

Open the [Planning Studio Help chapter](./backend/static/planning-studio-help.html)
from either interface for workflow guidance and the current model limitations.
The optimizer still supports only its documented weekly strategies and
variables; it does not implement every advanced objective, fixed-decision
mode, order-level OTIF, expiry, allergen scheduling or traceability capability.

## Intelligent Constraint Workbench and AI Prompt Workspace

The Constraint Workbench and AI Workspace are available in both the React
application and the Python-served Render dashboard. They share the same
authenticated APIs and UI module in `backend/static/workspace.js`.

### Local startup

Install `backend/requirements.txt`, create a user with `backend/manage_users.py`,
then run `python backend/app.py` and open http://127.0.0.1:8000. The Python-only
interface requires no Node installation. React can still be started with
`cd frontend` and `npm install` / `npm run dev`.

Environment variables must be set in the process environment; `.env.example`
is a configuration reference and is not automatically loaded.

```powershell
$env:AI_PROVIDER = 'ollama'
$env:OLLAMA_BASE_URL = 'http://localhost:11434'
$env:OLLAMA_MODEL = 'llama3.2'
$env:WORKSPACE_ADMIN_USERS = 'Your.Registered.Username'
$env:WORKSPACE_DATA_DIR = 'C:\SolverData\workspace'
python backend/app.py
```

Pull the configured model with Ollama before use. Local AI requires no OpenAI
key. For cloud AI set `AI_PROVIDER=openai`, `OPENAI_API_KEY` and `OPENAI_MODEL`
on the backend. `AI_TIMEOUT_SECONDS` defaults to 60. `AI_PROVIDER=offline`
uses a limited deterministic parser and keeps all manual features available.
Provider errors are returned explicitly, without an automatic cloud fallback.
Only usernames configured in `WORKSPACE_ADMIN_USERS` (or the initial administrator
when that variable is absent) may select another provider or create global constraints.
These permissions do not use the legacy client-controlled demo role headers.

### Constraints and solver behavior

The six-step builder creates the same validated constraint records used by
the AI assistant. AI generation and prompt testing create proposals only.
Users can edit or reject proposals, then explicitly confirm them before adding
them to a scenario. Optimization is a separate action.

Supported categories are production capacity, material availability, opening
inventory, safety stock, transportation capacity, inbound transportation lead
time, demand, sourcing restrictions on existing lanes, minimum fill rate and
production calendar/labor. Valid operations, units, periods and priority choices
are supplied by `/api/constraints/capabilities`.

Mandatory business rows remain hard. Flexible and Preferred targets add
nonnegative slack variables and configurable objective penalties; Preferred
uses one tenth of the configured penalty. Original conservation equations,
nonnegativity, physical plant/labor/component/lane bounds and original terminal
safety minima remain hard. Business targets can tighten those limits; an
increase cannot manufacture physical capacity beyond the selected baseline.
Demand, opening inventory and lead-time edits are hard scenario assumptions,
not soft constraints. Opening stock is applicable only at week 1.

Percent changes are calculated from a frozen scenario baseline, not compounded
against previous edits. Hard conflicts are rejected. HiGHS infeasibility is
returned as an infeasible result with its actual status and diagnostics; it is
never converted to a successful or automatically relaxed plan. Violation
quantities and penalties come from the solution vector.

The horizon follows the loaded scenario (the default compact network has four
weeks). Plant and lane capacities are per SKU/week; labor and material are shared.
Selectors use active solver IDs with matching CSV reference metadata. Enterprise
CSV entities that are not loaded into the compact model cannot be selected.
Production lines, customer entities and product-category aggregation are unavailable.
Warehouse capacity, production lead time, frozen horizons, budgets and sustainability
remain disabled. Order-level OTIF is unavailable and is never substituted with fill rate.

Global business constraints and overrides of mandatory global rules require
administrator permission. Scenario overrides
and saved scenario snapshots preserve their input baseline. Each solve audits the
effective constraint versions, measured result, and supplied prompt/version references.
The legacy planning APIs and existing approval/mock-publication flow remain available.

### Prompt catalogue, permissions and testing

The catalogue is seeded with 25 system-owned public templates and their parameter
definitions. Public means all authenticated application users. Unsupported
mathematical templates are labelled and blocked from constraint execution.
Users can duplicate system/shared templates into private drafts.

The editor detects `{{parameter}}` placeholders, supports typed defaults/ranges,
and generates parameter forms. Business IDs are checked against active master
data. Prompt versions retain editor attribution. Catalogue filters, favorites,
ratings, sharing, draft/publication/archive/restore, CSV import/export and the
playground use backend permission checks. Owners manage VIEW, EXECUTE and EDIT
grants; private prompts remain owner-only. CSV imports preview before confirmation,
create private drafts, and reject duplicate identifiers/invalid metadata.
Spreadsheet exports neutralize formula prefixes and include only authorized prompts.

Prompt tests and executions record the provider/model, duration, prompt version,
user and status. They do not solve a plan or modify master data/constraints.
Validated proposals can be explicitly transferred to the Constraint Workbench.
AI narrative remains unverified until compared with actual solver evidence.

### CSV persistence and Render

`WORKSPACE_DATA_DIR` defaults to `data/workspace`; relative paths resolve from
the repository root. This directory contains the requested
constraint, audit, scenario and prompt CSV tables. Related table updates use
UTF-8 CSV escaping, a process/thread writer lock and immutable generation
directories. `manifest.json` points to the committed `.generations/<id>` snapshot;
readers see one complete generation. Existing flat CSV files are used as the
initial source when no manifest exists. Seeding never overwrites existing IDs.
Keep historical generations together with the manifest when backing up.

User-created workspace data is ignored by Git. Seed templates are committed in
`data/workspace_seed/`. The private users CSV and API secrets are never exported.

Render's default filesystem is ephemeral. For durable user data, attach a
persistent disk on a supported paid service and set, for example:

```text
WORKSPACE_DATA_DIR=/var/data/workspace
USERS_CSV_PATH=/var/data/users.csv
PLANS_DB_PATH=/var/data/plans.db
WORKSPACE_ADMIN_USERS=Your.Registered.Username
AI_PROVIDER=openai
OPENAI_API_KEY=<Render secret>
OPENAI_MODEL=gpt-5-mini
```

The supplied free-service blueprint keeps its existing plan; configuring a
persistent mount is an operator deployment step. See
[Render persistent disks](https://render.com/docs/disks). Localhost Ollama is
blocked on Render; use OpenAI or an explicitly configured reachable Ollama server.
Use one application instance with this CSV repository. Replicated services need
a shared transactional storage design. Historical CSV generations grow over time
and should be included in operational retention planning.

### Workspace API and verification

New routes use `/api/constraints`, `/api/prompts`, `/api/ai/providers`,
`/api/ai/health` and `/api/workspace/users`. Existing routes keep their original
URLs. All business routes require the existing bearer session.

Run automated checks from `backend/` with `python -m pytest -q`.
Provider tests use mocked OpenAI/Ollama responses; a passing test does not verify
live credentials or a cloud deployment. Live provider health is available in
the workspace. Build React with `npm run build` in `frontend/`.

### Workspace implementation files

| Change | File |
|---|---|
| Created | `backend/ai_providers.py` |
| Created | `backend/constraint_workbench.py` |
| Created | `backend/prompt_workspace.py` |
| Created | `backend/workspace_access.py` |
| Created | `backend/workspace_store.py` |
| Created | `backend/smoke_workspace_browser.py` |
| Created | `backend/test_constraint_workbench.py` |
| Created | `backend/test_prompt_workspace.py` |
| Created | `backend/test_workspace_providers.py` |
| Created | `backend/static/workspace.js` |
| Created | `backend/static/workspace.css` |
| Created | `backend/static/standalone-workspace.js` |
| Created | `frontend/src/AIWorkspace.jsx` |
| Created | `data/workspace_seed/ai_prompts.csv` |
| Created | `data/workspace_seed/ai_prompt_parameters.csv` |
| Created | `data/workspace_seed/ai_prompt_versions.csv` |
| Modified | `backend/app.py` |
| Modified | `backend/solver.py` |
| Modified | `backend/ollama_agent.py` |
| Modified | `backend/static/index.html` |
| Modified | `frontend/src/main.jsx` |
| Modified | `backend/.env.example` |
| Modified | `render.yaml` |
| Modified | `.gitignore` |
| Modified | `README.md` |

Optional browser regression requires the Playwright Python package and an
installed Microsoft Edge. It starts isolated local servers, uses synthetic
accounts and temporary storage, and checks both interfaces when Node is supplied:

```powershell
python -m pip install playwright
python backend/smoke_workspace_browser.py --solve --node C:\path\to\node.exe
```

Without `--node`, the script checks the standalone interface. With different
Python environments, `--backend-python` selects the interpreter containing the
backend dependencies. `--output` optionally saves synthetic test screenshots.

## Project structure

- `backend/solver.py`: LP model and solution KPI output.
- `backend/generate_data.py`: deterministic synthetic network generator.
- `backend/app.py`: API and local plan lifecycle.
- `backend/planner_workbench.py`: validated recommendations, composition, simulations and run reports.
- `frontend/src/AIPlanner.jsx`: React interactive decision workbench.
- `backend/static/planner.js`: Python-only interactive decision workbench.
- `backend/test_app.py`: automated test suite.
- `frontend/src/`: React control tower.
- `.vscode/`: Python debugger and tasks.

## Open-source stack

Python (PSF), SciPy (BSD), HiGHS (MIT), FastAPI (MIT), React (MIT),
SQLite (public domain), Vite (MIT). No commercial solver license or paid LLM
subscription is required. Hosting, compute and support may still have costs.

## Decision Management foundation

The authenticated **Implementation Readiness** view is available in both
interfaces. It reads the 30-item P0–P4 delivery backlog and the matching
requirements traceability matrix from `docs/implementation_backlog.csv` and
`docs/requirements_traceability.csv`. Its technical and business gates are
separate; evidence-path checks confirm that referenced files exist, not that
their tests have passed or business owners have approved them.

`GET /planning/catalogues` exposes the read-only catalogue of 57 decisions
across Production, Location, Calendar, Purchasing and Inventory, plus objective,
KPI, constraint and master-data definitions. `GET /implementation/readiness`
returns priority counts, implementation coverage, food-safety gate blockers and
traceability metrics. Both endpoints require an authenticated session.

This is the framework foundation, not a configurable decision-authorization
feature: `FIXED` and `BOUNDED` modes are catalogued but not configurable in the
solver, and the catalogue does not enable unimplemented food-safety constraints.
The current backlog therefore reports no technically or business-validated
requirements. `docs/solver_benchmark_baseline.csv` records the compact LP
baseline and its measurement limitations; it is not an enterprise-scale
performance certification. All repository example data remains synthetic.
