"""Prototype API: deterministic solver, offline AI planner and controlled mock publishing."""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
import csv,io,json,sqlite3,uuid
import os
from fastapi import FastAPI,HTTPException,Header
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field
from solver import optimize
from generate_data import generate
from master_data_scenario import build_test_scenario
from ai_agent import reply as agent_reply
from decision_lab import OPTIONS, evaluate
from planning_report import create_report
from ollama_agent import status as ollama_status
from planning_catalog import get_catalogues
from implementation_readiness import get_implementation_readiness

ROOT=Path(__file__).resolve().parent.parent
DB=Path(os.getenv('PLANS_DB_PATH') or ROOT/'data'/'plans.db')
DB.parent.mkdir(exist_ok=True)
app=FastAPI(title='European Supply Solver MVP',version='0.2')
from auth import install_auth
install_auth(app)
cors_origins=['http://localhost:5173','http://127.0.0.1:5173']
cors_origins.extend(origin.strip() for origin in os.getenv('CORS_ORIGINS','').split(',') if origin.strip())
app.add_middleware(CORSMiddleware,allow_origins=cors_origins,allow_methods=['*'],allow_headers=['*'])
BASE=generate()
ENTERPRISE=ROOT/'data'/'enterprise_europe'
STATIC=Path(__file__).resolve().parent/'static'

def connect():
    con=sqlite3.connect(DB)
    con.row_factory=sqlite3.Row
    con.execute('CREATE TABLE IF NOT EXISTS plans (id TEXT PRIMARY KEY, status TEXT, policy TEXT, scenario TEXT, result TEXT, created_at TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, plan_id TEXT, type TEXT, created_at TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS scenarios (id TEXT PRIMARY KEY, name TEXT, snapshot TEXT, created_at TEXT)')
    con.commit()
    return con

def event(con,plan_id,kind):
    con.execute('INSERT INTO events VALUES (?,?,?,?)',(str(uuid.uuid4()),plan_id,kind,datetime.now(timezone.utc).isoformat()))

class SolveRequest(BaseModel):
    scenario:dict|None=None
    policy:str='balanced'
    save:bool=True

class PlannerRequest(BaseModel):
    question:str=Field(min_length=3,max_length=1200)

class AgentRequest(BaseModel):
    question:str=Field(min_length=3,max_length=1200)
    use_llm:bool=True
    provider:str=Field(default='auto',pattern='^(auto|openai|ollama|offline)$')

class CompareRequest(BaseModel):
    scenario:dict
    policy:str='balanced'
    baseline:dict|None=None

class DecisionLabRequest(BaseModel):
    decisions:list[dict]=Field(default_factory=list,max_length=8)
    policy:str='balanced'
    baseline:dict|None=None

class ReportRequest(DecisionLabRequest):
    format:str=Field(default='markdown',pattern='^(markdown|pptx)$')
    use_llm:bool=True
    provider:str=Field(default='auto',pattern='^(auto|openai|ollama|offline)$')

class ScenarioDraft(BaseModel):
    name:str=Field(min_length=1,max_length=80)
    scenario:dict

def guard(role,expected):
    if role!=expected:raise HTTPException(403,f'Prototype role {expected} required')

@app.head('/health',include_in_schema=False)
@app.get('/health')
def health():return {'status':'ok','mode':'local-demo'}

@app.get('/planning/catalogues')
def planning_catalogues():return get_catalogues()

@app.get('/implementation/readiness')
def implementation_readiness():
    try:return get_implementation_readiness()
    except ValueError as exc:raise HTTPException(503,str(exc)) from exc

@app.get('/scenario')
def scenario():return BASE

@app.get('/scenario/master-data-test')
def master_data_test_scenario(periods:int=4,sku_count:int=2,plant_count:int=3,dc_count:int=3,market_count:int=4):
    try:
        return build_test_scenario(periods,sku_count,plant_count,dc_count,market_count)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc

def validate_scenario_data(data):
    for required in ('periods','skus','plants','dcs','markets','demand','inbound_lanes','outbound_lanes'):
        if required not in data:raise HTTPException(422,f'Missing scenario field: {required}')
    try:
        periods=int(data['periods'])
        if periods<1 or periods>52:raise ValueError('Expected 1–52 periods')
        for p,props in data['plants'].items():
            for field in ('capacity','labor_hours'):
                if len(props[field])!=periods or any(float(v)<0 for v in props[field]):raise ValueError(f'Invalid {field} for {p}')
        for m,by_sku in data['demand'].items():
            if m not in data['markets']:raise ValueError(f'Unknown market {m}')
            for s,values in by_sku.items():
                if s not in data['skus'] or len(values)!=periods or any(float(v)<0 for v in values):raise ValueError(f'Invalid demand {m}/{s}')
    except (KeyError,TypeError,ValueError) as exc:raise HTTPException(422,str(exc)) from exc
    return {'valid':True,'periods':periods,'market_count':len(data['markets']),'sku_count':len(data['skus'])}

@app.post('/scenarios/validate')
def scenario_validation(data:dict):return validate_scenario_data(data)

@app.post('/compare')
def compare(req:CompareRequest):
    source=req.baseline or BASE
    validate_scenario_data(source);validate_scenario_data(req.scenario)
    if source['periods']!=req.scenario['periods'] or set(source['markets'])!=set(req.scenario['markets']) or set(source['skus'])!=set(req.scenario['skus']):
        raise HTTPException(422,'Baseline and candidate must share periods, SKUs and markets')
    try:
        before=optimize(source,req.policy);after=optimize(req.scenario,req.policy)
    except (ValueError,KeyError,RuntimeError) as exc:raise HTTPException(422,str(exc)) from exc
    metrics=('fill_rate','shortage','physical_cost_eur','fulfilled')
    delta={metric:round(after[metric]-before[metric],2) for metric in metrics}
    markets={m:{'before':before['service_by_market'][m],
                'after':after['service_by_market'][m],
                'fill_rate_delta_pp':round(after['service_by_market'][m]['fill_rate']-before['service_by_market'][m]['fill_rate'],2)} for m in source['markets']}
    return {'baseline':before,'candidate':after,'delta':delta,'markets':markets,'comparable':True,
            'note':'Identical horizon, SKU and market sets; no plans saved or published.'}

@app.post('/agent/chat')
def agent_chat(req:AgentRequest):
    return agent_reply(req.question,BASE,use_llm=req.use_llm,provider=req.provider)

@app.get('/agent/providers')
def agent_providers():
    return {'available':['offline','openai','ollama'], 'ollama':ollama_status(),
            'openai_configured':bool(__import__('os').getenv('OPENAI_API_KEY'))}

@app.get('/decision-options')
def decision_options():return {'options':{key:list(fields) for key,fields in OPTIONS.items()},'max_steps':8}

@app.post('/decision-lab')
def decision_lab(req:DecisionLabRequest):
    source=req.baseline or BASE
    validate_scenario_data(source)
    try:return evaluate(source,req.decisions,req.policy)
    except (ValueError,TypeError,KeyError,RuntimeError) as exc:raise HTTPException(422,str(exc)) from exc

@app.post('/reports/scenario')
def report_scenario(req:ReportRequest):
    source=req.baseline or BASE
    validate_scenario_data(source)
    try:assessment=evaluate(source,req.decisions,req.policy)
    except (ValueError,TypeError,KeyError,RuntimeError) as exc:raise HTTPException(422,str(exc)) from exc
    report=create_report(assessment,use_llm=req.use_llm,provider=req.provider)
    if req.format=='pptx':
        from powerpoint_report import create_powerpoint_report
        return create_powerpoint_report(report)
    return report

@app.post('/scenarios')
def save_scenario(req:ScenarioDraft):
    validate_scenario_data(req.scenario)
    sid=str(uuid.uuid4())
    with connect() as con:
        con.execute('INSERT INTO scenarios VALUES (?,?,?,?)',(sid,req.name,json.dumps(req.scenario),datetime.now(timezone.utc).isoformat()))
    return {'id':sid,'name':req.name}

@app.get('/scenarios')
def list_scenarios():
    with connect() as con:return [dict(r) for r in con.execute('SELECT id,name,created_at FROM scenarios ORDER BY created_at DESC LIMIT 50')]

@app.get('/scenarios/{sid}')
def load_scenario(sid:str):
    with connect() as con:r=con.execute('SELECT * FROM scenarios WHERE id=?',(sid,)).fetchone()
    if not r:raise HTTPException(404,'Scenario not found')
    return {'id':r['id'],'name':r['name'],'scenario':json.loads(r['snapshot'])}

@app.get('/datasets/enterprise')
def enterprise_dataset():
    manifest=ENTERPRISE/'manifest.json'
    if not manifest.exists():raise HTTPException(404,'Generate CSV dataset first')
    return {'manifest':json.loads(manifest.read_text()),
      'files':[{'name':f.name,'size_bytes':f.stat().st_size} for f in sorted(ENTERPRISE.glob('*.csv'))]}

@app.get('/datasets/enterprise/{filename}')
def enterprise_file(filename:str):
    if not filename.endswith('.csv') or '/' in filename or '\\' in filename:
        raise HTTPException(400,'Invalid filename')
    candidate=ENTERPRISE/filename
    if not candidate.is_file():raise HTTPException(404,'Dataset file not found')
    return FileResponse(candidate,media_type='text/csv',filename=filename)

FMCG1000=Path(__file__).resolve().parent.parent/'data'/'enterprise_fmcg_1000'

@app.get('/datasets/fmcg1000')
def fmcg1000_dataset():
    manifest=FMCG1000/'manifest.json'
    if not manifest.exists():raise HTTPException(404,'Generate 1,000-SKU synthetic dataset first')
    return {'manifest':json.loads(manifest.read_text()),
      'files':[{'name':f.name,'size_bytes':f.stat().st_size} for f in sorted(FMCG1000.glob('*.csv'))]}

@app.get('/datasets/fmcg1000/{filename}')
def fmcg1000_file(filename:str):
    if not filename.endswith('.csv') or '/' in filename or '\\' in filename:
        raise HTTPException(400,'Invalid filename')
    candidate=FMCG1000/filename
    if not candidate.is_file():raise HTTPException(404,'Dataset file not found')
    return FileResponse(candidate,media_type='text/csv',filename=filename)

class CSVUploadFile(BaseModel):
    name:str
    content:str

class CSVUploadRequest(BaseModel):
    files:list[CSVUploadFile]=Field(min_length=1,max_length=16)

@app.get('/datasets/schema')
def dataset_schema():
    files=[]
    for f in sorted(ENTERPRISE.glob('*.csv')):
        with f.open(newline='',encoding='utf-8-sig') as stream:
            reader=csv.reader(stream);columns=next(reader,[])
        files.append({'name':f.name,'required_columns':columns,
                      'description':CSV_DESCRIPTIONS.get(f.name,'European supply planning reference or transactional data')})
    return {'files':files,'note':'Uploading stages a validated CSV batch; it does not load the large dataset into the compact LP solver.'}

CSV_DESCRIPTIONS={
 'markets.csv':'European markets and location master data.', 'plants.csv':'Manufacturing locations, costs and capacities.',
 'distribution_centers.csv':'Warehouses and distribution network nodes.', 'skus.csv':'Products, units and attributes.',
 'components.csv':'Raw materials and packaging component master data.', 'bom.csv':'Component quantity required per SKU.',
 'calendar.csv':'Planning period calendar.', 'plant_calendar.csv':'Available plant operating and labor time.',
 'plant_sku_capability.csv':'Which plant can make each SKU and manufacturing parameters.',
 'component_supply.csv':'Component availability by site and period.',
 'opening_inventory.csv':'Inventory by DC, SKU and initial age bucket.',
 'inbound_lanes.csv':'Plant-to-DC routes, costs, capacity and lead time.',
 'outbound_lanes.csv':'DC-to-market routes, costs and service parameters.',
 'weekly_demand.csv':'Weekly customer demand by market, SKU and segment.',
 'customer_segments.csv':'Priority and service segment definitions.',
 'disruptions.csv':'Hypothetical supply chain disruption events.'}

@app.post('/datasets/stage')
def stage_csv(req:CSVUploadRequest):
    schemas={row['name']:row['required_columns'] for row in dataset_schema()['files']}
    if len({f.name for f in req.files})!=len(req.files):raise HTTPException(422,'Duplicate CSV filename')
    if sum(len(f.content.encode('utf-8')) for f in req.files)>200_000_000:
        raise HTTPException(413,'CSV batch exceeds 200 MB limit')
    checked=[]
    for f in req.files:
        if f.name not in schemas:raise HTTPException(422,f'Unexpected CSV file: {f.name}')
        if len(f.content.encode('utf-8'))>180_000_000:raise HTTPException(413,f'{f.name}: maximum 180 MB')
        try:
            reader=csv.DictReader(io.StringIO(f.content, newline=''))
            if reader.fieldnames!=schemas[f.name]:raise ValueError('Column headers differ from required template')
            count=0
            for row in reader:
                count+=1
                if None in row or any(value is None for value in row.values()):
                    raise ValueError(f'Malformed column count at data row {count}')
            if count<1:raise ValueError('No data rows')
        except (csv.Error,UnicodeError,ValueError) as exc:
            raise HTTPException(422,f'{f.name}: {exc}') from exc
        checked.append({'name':f.name,'rows':count,'columns':len(schemas[f.name]),'bytes':len(f.content.encode('utf-8'))})
    batch_id=uuid.uuid4().hex
    directory=Path(__file__).resolve().parent/'staged_csv'/batch_id
    directory.mkdir(parents=True,exist_ok=False)
    for f in req.files:(directory/f.name).write_text(f.content,encoding='utf-8')
    return {'batch_id':batch_id,'files':checked,'complete':set(schemas)=={f.name for f in req.files},
      'missing':sorted(set(schemas)-{f.name for f in req.files}),
      'status':'STAGED_ONLY','notice':'Header and row-shape validated; referential integrity, business rules and full-scale optimization are not performed.'}

def save_plan_snapshot(source,output,policy):
    """Persist already-calculated evidence without a second optimization."""
    pid=str(uuid.uuid4())
    with connect() as con:
        con.execute('INSERT INTO plans VALUES (?,?,?,?,?,?)',(pid,'DRAFT',policy,
          json.dumps(source),json.dumps(output),datetime.now(timezone.utc).isoformat()))
        event(con,pid,'SOLVED')
    return {'plan_id':pid,'plan_status':'DRAFT'}

@app.post('/solve')
def solve(req:SolveRequest):
    validate_scenario_data(req.scenario or BASE)
    try:output=optimize(req.scenario or BASE,req.policy)
    except (ValueError,KeyError,RuntimeError) as ex:raise HTTPException(422,str(ex)) from ex
    if not req.save:return output
    return {**save_plan_snapshot(req.scenario or BASE,output,req.policy),**output}

@app.get('/plans')
def plans():
    with connect() as con:
        return [{'id':r['id'],'status':r['status'],'policy':r['policy'],'created_at':r['created_at']} for r in con.execute('SELECT id,status,policy,created_at FROM plans ORDER BY created_at DESC LIMIT 50')]

@app.get('/plans/{pid}')
def plan(pid:str):
    with connect() as con:
        r=con.execute('SELECT * FROM plans WHERE id=?',(pid,)).fetchone()
    if not r:raise HTTPException(404,'Plan not found')
    return {'id':pid,'status':r['status'],'policy':r['policy'],'scenario':json.loads(r['scenario']),'result':json.loads(r['result'])}

@app.post('/plans/{pid}/approve')
def approve(pid:str,x_demo_role:str|None=Header(default=None)):
    guard(x_demo_role,'approver')
    with connect() as con:
        r=con.execute('SELECT status FROM plans WHERE id=?',(pid,)).fetchone()
        if not r:raise HTTPException(404,'Plan not found')
        if r['status']!='DRAFT':raise HTTPException(409,'Only draft plans may be approved')
        con.execute('UPDATE plans SET status=? WHERE id=?',('APPROVED',pid));event(con,pid,'APPROVED')
    return {'plan_id':pid,'status':'APPROVED'}

@app.post('/plans/{pid}/publish')
def publish(pid:str,x_demo_role:str|None=Header(default=None)):
    guard(x_demo_role,'publisher')
    with connect() as con:
        r=con.execute('SELECT status FROM plans WHERE id=?',(pid,)).fetchone()
        if not r:raise HTTPException(404,'Plan not found')
        if r['status']!='APPROVED':raise HTTPException(409,'Only approved plans may be published')
        con.execute('UPDATE plans SET status=? WHERE id=?',('PUBLISHED_MOCK',pid));event(con,pid,'PUBLISHED_MOCK')
    return {'plan_id':pid,'status':'PUBLISHED_MOCK','target':'mock-adapter-only'}

@app.get('/events')
def events():
    with connect() as con:
        return [dict(r) for r in con.execute('SELECT * FROM events ORDER BY created_at DESC LIMIT 100')]

@app.post('/planner/propose')
def propose(req:PlannerRequest):
    # Clearly limited offline parser; does not fabricate an LLM result.
    q=req.question.lower()
    candidates={'spain':'PLANT_ES','france':'PLANT_FR','germany':'PLANT_DE',
      'poland':'PLANT_PL','italy':'PLANT_IT','uk':'PLANT_UK','britain':'PLANT_UK'}
    selected=next((value for key,value in candidates.items() if key in q),None)
    outage=any(w in q for w in ('close','shutdown','outage','offline','stop','unavailable'))
    if not selected or not outage:
        return {'mode':'offline-rules','supported':False,'message':'Try: What if Spain plant is closed?', 'patch':None}
    return {'mode':'offline-rules','supported':True,'message':f'Simulate closing {selected} for all planning periods.',
      'patch':{'type':'plant_outage','plant':selected,'periods':'all'},'requires_confirmation':True}

class PatchRequest(BaseModel):
    plant:str
    policy:str='balanced'

@app.post('/planner/run-outage')
def run_outage(req:PatchRequest):
    if req.plant not in BASE['plants']:raise HTTPException(422,'Unknown plant')
    candidate=deepcopy(BASE)
    candidate['plants'][req.plant]['capacity']=[0]*candidate['periods']
    candidate['plants'][req.plant]['labor_hours']=[0]*candidate['periods']
    return solve(SolveRequest(scenario=candidate,policy=req.policy))


# Structured planning workbench; recommendations do not execute the solver.
from planner_workbench import create_router
app.include_router(create_router(BASE, validate_scenario_data))

# Shared, authenticated workspace services; legacy APIs remain compatible.
from constraint_workbench import create_router as create_constraint_router
from prompt_workspace import create_router as create_prompt_router
from ai_providers import create_router as create_provider_router
_constraint_router=create_constraint_router(BASE, validate_scenario_data)
app.include_router(_constraint_router)
app.include_router(create_prompt_router(BASE, validate_scenario_data))
app.include_router(create_provider_router())

# Presentation orchestration reuses the same constraint compiler and solve services.
from enterprise_ui import create_router as create_ui_router
_ui_constraint_run=next(route.endpoint for route in _constraint_router.routes if route.path=='/api/constraints/run')
_ui_scenario_create=next(route.endpoint for route in _constraint_router.routes if route.path=='/api/constraints/scenarios' and 'POST' in route.methods)
def _run_ui_constraints(body,user):
    assessment=_ui_constraint_run(body,user)
    if assessment.get('status')=='optimal':
        saved=save_plan_snapshot(assessment['scenario'],assessment['result'],body.get('policy','balanced'))
        assessment.update(saved)
        assessment['result']={**assessment['result'],**saved}
    return assessment
app.include_router(create_ui_router(BASE,validate_scenario_data,
    lambda source,policy:solve(SolveRequest(scenario=source,policy=policy)),
    _run_ui_constraints,_ui_scenario_create))

# Standalone, npm-free frontend. The React/Vite source remains in /frontend.
app.mount('/ui',StaticFiles(directory=STATIC,html=True),name='static-ui')

@app.head('/',include_in_schema=False)
@app.get('/',include_in_schema=False)
def home():return FileResponse(STATIC/'index.html')


if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8000)
