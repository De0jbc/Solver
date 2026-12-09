import React,{useCallback,useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import DataManagement from './DataManagement.jsx';
import SolverSteps from './SolverSteps.jsx';
import NetworkView from './NetworkView.jsx';
import BeforeAfter from './BeforeAfter.jsx';
import DecisionLab from './DecisionLab.jsx';
import AIPlanner from './AIPlanner.jsx';
import AIWorkspace from './AIWorkspace.jsx';
import CSVUpload from './CSVUpload.jsx';
import FmcgDataset from './FmcgDataset.jsx';
import Auth,{ProtectedCsvLink,SessionControls} from './Auth.jsx';
import {request as call} from './authClient.js';
import {downloadPowerPoint} from './reportDownload.js';
import ExecutiveDashboard from './ExecutiveDashboard.jsx';
import GuidedDemo from './GuidedDemo.jsx';
import ImplementationReadiness from './ImplementationReadiness.jsx';
import {Icon} from './icons.jsx';
import './style.css';
import './workspace.css';

const NAV=[
 ['dashboard','Executive Dashboard','dashboard'],
 ['network','Network Visualization','map'],
 ['before-after','Before / After','compare'],
 ['ai','AI Supply Planner','bot'],
 ['decision-lab','Decision Lab','flask'],
 ['solver-steps','Solver Execution','cpu'],
 ['manage','Data Management','database'],
 ['scenarios','Scenario Management','layers'],
 ['reports','AI Reports','file'],
 ['constraint-builder','Manual Constraint Builder','gauge'],
 ['constraint-assistant','AI Constraint Assistant','bot'],
 ['constraints','Active Constraints','layers'],
 ['constraint-violations','Constraint Violations','alert'],
 ['prompt-catalogue','AI Prompt Catalogue','file'],
 ['prompt-management','AI Prompt Management','database'],
 ['prompt-playground','Prompt Playground','flask'],
 ['readiness','Implementation Readiness','activity']
];
const WORKSPACE_ROUTES=['constraint-builder','constraint-assistant','constraints','constraint-violations','prompt-catalogue','prompt-management','prompt-playground'];
const NAV_GROUPS=[['Control Tower',NAV.filter(item=>item[0]!=='ai'&&!WORKSPACE_ROUTES.includes(item[0]))],['Constraint Workbench',NAV.filter(item=>item[0].startsWith('constraint'))],['AI Workspace',NAV.filter(item=>item[0]==='ai'||item[0].startsWith('prompt-'))]];
const TOUR_ROUTES=['dashboard','scenarios','network','before-after','ai','decision-lab','solver-steps','reports'];
const ALIASES={overview:'dashboard',markets:'dashboard',dataset:'manage','csv-upload':'manage',approvals:'scenarios',events:'scenarios'};
const copy=value=>structuredClone(value);
const fmt=value=>Number.isFinite(Number(value))?Number(value).toLocaleString('en-GB',{maximumFractionDigits:2}):'--';
const date=value=>new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Madrid'}).format(new Date(value));
function currentRoute(){const id=location.hash.slice(1);return NAV.some(item=>item[0]===id)?id:ALIASES[id]||'dashboard';}
function comparable(a,b){return !!a&&!!b&&a.periods===b.periods&&['markets','skus'].every(key=>JSON.stringify(Object.keys(a[key]).sort())===JSON.stringify(Object.keys(b[key]).sort()));}
function PageHeading({eyebrow,title,children}){return <div className="workspace-page-heading"><span className="workspace-eyebrow">{eyebrow}</span><h1>{title}</h1>{children&&<p>{children}</p>}</div>;}
function EmptyPanel({children}){return <section className="panel workspace-empty"><Icon name="activity" size={28}/><p>{children}</p></section>;}

function App(){
 const[active,setActive]=useState(currentRoute),[menuOpen,setMenuOpen]=useState(false);
 const[theme,setTheme]=useState(()=>{try{return localStorage.getItem('supply-control-theme')==='light'?'light':'dark';}catch{return 'dark';}});
 const[original,setOriginal]=useState(null),[working,setWorking]=useState(null),[baseline,setBaseline]=useState(null);
 const[snapshots,setSnapshots]=useState([]),[selectedId,setSelectedId]=useState('baseline');
 const[loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[apiOnline,setApiOnline]=useState(null),[planLoading,setPlanLoading]=useState(false);
 const[plans,setPlans]=useState([]),[events,setEvents]=useState([]),[dataset,setDataset]=useState(null),[benchmark,setBenchmark]=useState(null);
 const[plant,setPlant]=useState('PLANT_ES'),[outage,setOutage]=useState(false),[policy,setPolicy]=useState('balanced'),[comparisons,setComparisons]=useState([]);
 const[networkMarket,setNetworkMarket]=useState('All');
 const[plannerBase,setPlannerBase]=useState(null),[plannerLabel,setPlannerLabel]=useState('Baseline plan'),[plannerPrompt,setPlannerPrompt]=useState(null);
 const[labBase,setLabBase]=useState(null),[labLabel,setLabLabel]=useState('Baseline plan');
 const[reports,setReports]=useState([]),[reportProvider,setReportProvider]=useState('auto'),[reportBusy,setReportBusy]=useState(false),[reportError,setReportError]=useState('');
 const[tourOpen,setTourOpen]=useState(false),[tourStep,setTourStep]=useState(0),[demoBusy,setDemoBusy]=useState(false),[demoError,setDemoError]=useState(''),[demoId,setDemoId]=useState(null);
 const mounted=useRef(true),snapshotsRef=useRef([]),knownResults=useRef(new WeakMap()),serial=useRef(0),tourPlanner=useRef(null);
 const baselinePlan={id:'baseline',title:'Baseline plan',scenario:original,result:baseline,before:baseline,baselineScenario:original,source:'Baseline',createdAt:null};
 const selected=snapshots.find(item=>item.id===selectedId)||baselinePlan;
 const selectedResult=selected.result,selectedScenario=selected.scenario||original;
 const referencePlan=selected.before||(comparable(original,selectedScenario)?baseline:null);
 const marketList=selectedScenario?['All',...Object.keys(selectedScenario.markets)]:['All'];
 const busyAny=busy||demoBusy||planLoading;
 useEffect(()=>{mounted.current=true;const changed=()=>{setActive(currentRoute());setMenuOpen(false);};window.addEventListener('hashchange',changed);return()=>{mounted.current=false;window.removeEventListener('hashchange',changed);};},[]);
 useEffect(()=>{document.body.classList.add('workspace-mounted');document.documentElement.style.colorScheme=theme;try{localStorage.setItem('supply-control-theme',theme);}catch{}return()=>{document.body.classList.remove('workspace-mounted');document.documentElement.style.colorScheme='';};},[theme]);
 useEffect(()=>{window.scrollTo({top:0,left:0,behavior:'instant'});},[active]);
 useEffect(()=>{const close=e=>{if(e.key==='Escape')setMenuOpen(false);};window.addEventListener('keydown',close);return()=>window.removeEventListener('keydown',close);},[]);
 const navigate=useCallback(id=>{setActive(id);setMenuOpen(false);if(location.hash!=='#'+id)history.replaceState(null,'','#'+id);window.scrollTo({top:0,left:0,behavior:'instant'});},[]);
 const refresh=useCallback(async()=>{const values=await Promise.allSettled([call('/plans'),call('/events')]);if(!mounted.current)return;if(values[0].status==='fulfilled')setPlans(values[0].value);if(values[1].status==='fulfilled')setEvents(values[1].value);},[]);
 useEffect(()=>{
  let alive=true;
  const check=()=>call('/health').then(data=>{if(alive)setApiOnline(data.status==='ok');}).catch(()=>{if(alive)setApiOnline(false);});
  check();const timer=setInterval(check,30000);
  (async()=>{try{
   const source=await call('/scenario');if(!alive)return;
   setOriginal(source);setWorking(copy(source));setPlannerBase(source);setLabBase(source);
   const resources=Promise.allSettled([call('/datasets/enterprise'),call('/datasets/fmcg1000'),call('/plans'),call('/events')]).then(values=>{if(!alive)return;[setDataset,setBenchmark,setPlans,setEvents].forEach((setter,index)=>{if(values[index].status==='fulfilled')setter(values[index].value);});});
   const result=await call('/solve',{method:'POST',body:JSON.stringify({scenario:source,policy:'balanced',save:false})});
   if(alive)setBaseline(result);await resources;
  }catch(exc){if(alive)setError(exc.message);}finally{if(alive)setLoading(false);}})();
  return()=>{alive=false;clearInterval(timer);};
 },[]);
 const recordSnapshot=useCallback(details=>{
  let id=details.id||knownResults.current.get(details.result);
  let snapshot=id?snapshotsRef.current.find(item=>item.id===id):null;
  if(!snapshot){
   id=id||'snapshot-'+crypto.randomUUID();serial.current++;
   snapshot={...details,id,title:details.title||details.source+' '+serial.current,createdAt:details.createdAt||new Date().toISOString()};
   snapshotsRef.current=[...snapshotsRef.current,snapshot].slice(-24);setSnapshots(snapshotsRef.current);
   if(details.result&&typeof details.result==='object')knownResults.current.set(details.result,id);
  }
  if(details.select!==false)setSelectedId(id);
  return snapshot;
 },[]);
 const captureReport=useCallback((response,title)=>{
  if(!response?.presentation)return;
  setReports(all=>[{id:crypto.randomUUID(),title:title||'Planning scenario report',createdAt:new Date().toISOString(),response},...all].slice(0,20));
 },[]);
 const acceptScenario=useCallback((source,scenario,before,after,meta,contextBase)=>{
  if(!after)return;
  setWorking(copy(scenario));
  if(before===after&&original&&JSON.stringify(scenario)===JSON.stringify(original)){setSelectedId('baseline');return;}
  const reportContext=meta?.runId?{kind:'stored',runId:meta.runId,caseId:meta.caseId}:meta?.decisions?{kind:'scenario',baseline:copy(contextBase),decisions:copy(meta.decisions),policy:after.policy}:null;
  recordSnapshot({source,title:meta?.title,scenario:copy(scenario),result:after,before,baselineScenario:contextBase,reportContext});
 },[original,recordSnapshot]);
 const acceptAI=useCallback((scenario,before,after,meta)=>acceptScenario('AI scenario',scenario,before,after,meta,plannerBase),[acceptScenario,plannerBase]);
 const acceptLab=useCallback((scenario,before,after,meta)=>acceptScenario('Decision Lab',scenario,before,after,meta,labBase),[acceptScenario,labBase]);
 const onAIReport=useCallback(response=>captureReport(response,'AI Supply Planner'),[captureReport]);
 const onLabReport=useCallback(response=>captureReport(response,'Decision Lab'),[captureReport]);
 function openPlanner(){
  if(!selectedScenario)return;
  setPlannerBase(selectedScenario);setPlannerLabel(selected.title);
  const applied=selected.demoSignal?.applied;
  setPlannerPrompt({id:crypto.randomUUID(),text:applied?'Analyze the executed Italy and France demand uplift scenario. Suggest three supported options to protect customer service while controlling transport and inventory costs.':'Analyze the European supply network and suggest three executable scenarios to improve customer service while controlling production, transportation and inventory costs.'});
  navigate('ai');
 }
 async function selectPlan(value){
  if(value==='baseline'||snapshotsRef.current.some(item=>item.id===value)){setSelectedId(value);return;}
  if(!value.startsWith('saved:'))return;
  setPlanLoading(true);setError('');
  try{const item=await call('/plans/'+encodeURIComponent(value.slice(6)));
   if(!item.scenario)throw Error('This API does not include saved scenario inputs. Restart the backend to load complete plan snapshots.');
   recordSnapshot({id:value,title:'Saved '+item.result.policy+' plan '+item.id.slice(0,6),source:'Saved plan',scenario:item.scenario,result:item.result,before:comparable(original,item.scenario)?baseline:null,baselineScenario:original,planId:item.id});
  }catch(exc){setError(exc.message);}finally{setPlanLoading(false);}
 }
 function candidate(){
  const source=copy(working);const chosen=source.plants[plant]?plant:Object.keys(source.plants)[0];
  if(outage){source.plants[chosen].capacity=source.plants[chosen].capacity.map(()=>0);source.plants[chosen].labor_hours=source.plants[chosen].labor_hours.map(()=>0);}
  return source;
 }
 async function runOptimization(){
  if(!working||!original)return;setBusy(true);setError('');
  try{const source=candidate(),comparison=await call('/compare',{method:'POST',body:JSON.stringify({baseline:original,scenario:source,policy})});
   const result=await call('/solve',{method:'POST',body:JSON.stringify({scenario:source,policy,save:true})});
   const chosen=source.plants[plant]?plant:Object.keys(source.plants)[0];
   const hours=Math.max(0,...working.plants[chosen].labor_hours);
   const decisions=outage?[{type:'plant_capacity',plant:chosen,factor:0,start_week:1,end_week:working.periods},{type:'plant_labor',plant:chosen,delta_hours:-hours,start_week:1,end_week:working.periods}]:[];
   recordSnapshot({source:'What-if scenario',title:outage?'Plant outage - '+plant:'Working draft - '+policy,scenario:source,result,before:comparison.baseline,baselineScenario:original,planId:result.plan_id,reportContext:JSON.stringify(working)===JSON.stringify(original)&&(!outage||hours<=100000)?{kind:'scenario',baseline:copy(original),decisions,policy}:null});
   await refresh();navigate('before-after');
  }catch(exc){setError(exc.message);}finally{setBusy(false);}
 }
 async function comparePolicies(){
  if(!working||!original)return;setBusy(true);setError('');
  try{const source=candidate(),items=[];
   for(const profile of ['balanced','service_first','cost_first']){
    const response=await call('/compare',{method:'POST',body:JSON.stringify({baseline:original,scenario:source,policy:profile})});
    items.push(recordSnapshot({source:'Policy comparison',title:profile.replaceAll('_',' ')+' - comparison',scenario:copy(source),result:response.candidate,before:response.baseline,baselineScenario:original,select:false}));
   }
   setComparisons(items);setSelectedId(items[0].id);
  }catch(exc){setError(exc.message);}finally{setBusy(false);}
 }
 async function repeatBaseline(){
  if(!original)return;setLoading(true);setError('');
  try{const result=await call('/solve',{method:'POST',body:JSON.stringify({scenario:original,policy:'balanced',save:false})});setBaseline(result);}
  catch(exc){setError(exc.message);}finally{setLoading(false);}
 }
 async function act(path,role){setBusy(true);setError('');try{await call(path,{method:'POST',headers:{'x-demo-role':role}});await refresh();}catch(exc){setError(exc.message);}finally{setBusy(false);}}
 async function applyDemandDemo(){
  if(!original||demoBusy)return;setDemoBusy(true);setDemoError('');setError('');
  try{
   if(demoId&&snapshotsRef.current.some(item=>item.id===demoId)){setSelectedId(demoId);return;}
   const markets=['Italy','France'].filter(id=>original.markets[id]);
   const actions=markets.flatMap(market=>Object.keys(original.skus).map(sku=>({type:'demand_change',market,sku,factor:1.3,start_week:1,end_week:original.periods})));
   if(markets.length!==2||actions.length>8)throw Error('This guided scenario requires Italy and France and at most four SKUs within the eight-action limit.');
   const run=await call('/planner/simulate',{method:'POST',body:JSON.stringify({baseline:original,policy:'balanced',mode:'combined',options:[{id:'ITALY_FRANCE_DEMO',title:'Italy and France demand +30%',actions}],confirmed:true})});
   const item=run.cases[0];if(item.status!=='optimal')throw Error(item.error||'The demand scenario has no feasible final solution.');
   const snapshot=recordSnapshot({source:'Guided demo',title:'Italy & France - demand +30%',scenario:item.assessment.scenario,result:item.assessment.steps.at(-1).result,before:run.baseline,baselineScenario:original,reportContext:{kind:'stored',runId:run.run_id,caseId:item.id},demoSignal:{applied:true,markets,factor:1.3}});
   setDemoId(snapshot.id);setWorking(copy(snapshot.scenario));
  }catch(exc){setDemoError(exc.message);throw exc;}finally{setDemoBusy(false);}
 }
 function startTour(){setTourStep(0);setTourOpen(true);navigate('dashboard');}
 function tourChange(index){
  setTourStep(index);
  if(index===2&&demoId)setSelectedId(demoId);
  if(index===4&&tourPlanner.current!==selected.id){tourPlanner.current=selected.id;openPlanner();}
  else navigate(TOUR_ROUTES[index]);
 }
 async function generateCurrentReport(){
  const context=selected.reportContext;if(!context)return;setReportBusy(true);setReportError('');
  try{const response=context.kind==='stored'?await call('/planner/runs/'+context.runId+'/report',{method:'POST',body:JSON.stringify({case_id:context.caseId,provider:reportProvider,use_llm:reportProvider!=='offline',format:'pptx'})}):await call('/reports/scenario',{method:'POST',body:JSON.stringify({baseline:context.baseline,decisions:context.decisions,policy:context.policy,provider:reportProvider,use_llm:reportProvider!=='offline',format:'pptx'})});
   downloadPowerPoint(response);captureReport(response,selected.title);
  }catch(exc){setReportError(exc.message);}finally{setReportBusy(false);}
 }
 function downloadReport(item){setReportError('');try{downloadPowerPoint(item.response);}catch(exc){setReportError(exc.message);}}
 const status=apiOnline===false?'offline':baseline?'online':'connecting';
 const demoSignal=selected.demoSignal||{applied:false,markets:['Italy','France'],factor:1.3};
 return <div className="workspace-app" data-theme={theme}>
  <a className="workspace-skip" href="#workspace-main" onClick={event=>{event.preventDefault();document.getElementById("workspace-main")?.focus();}}>Skip to content</a>
  {menuOpen&&<button className="workspace-scrim" aria-label="Close navigation" onClick={()=>setMenuOpen(false)}/>}
  <aside className={'workspace-sidebar '+(menuOpen?'is-open':'')}>
   <button className="workspace-brand" onClick={()=>navigate('dashboard')} aria-label="European Supply Control Tower home"><span className="workspace-brand-mark"><Icon name="activity" size={30}/></span><span><small>EUROPEAN</small><strong>Supply Control Tower</strong></span></button>
   <nav aria-label="Main navigation">{NAV_GROUPS.map(([group,items])=><React.Fragment key={group}><span className="workspace-nav-group">{group}</span>{items.map(([id,label,icon])=><a key={id} href={'#'+id} className={'workspace-nav-item '+(active===id?'is-active':'')} aria-current={active===id?'page':undefined} onClick={event=>{event.preventDefault();navigate(id);}}><Icon name={icon} size={20}/><span>{label}</span></a>)}</React.Fragment>)}</nav>
   <div className="workspace-sidebar-footer"><div className="workspace-guide-launcher"><strong>Guided product demo</strong><p>Walk through the Italy &amp; France demand scenario in eight steps.</p><button onClick={startTour}><Icon name="compass" size={18}/> Start guided demo</button></div><SessionControls/></div>
  </aside>
  <div className="workspace-main" id="workspace-main" tabIndex="-1">
   <div className="workspace-topbar"><div className="workspace-plan-picker"><button className="workspace-menu-button" onClick={()=>setMenuOpen(!menuOpen)} aria-label="Toggle navigation" aria-expanded={menuOpen}><Icon name="menu"/></button><label htmlFor="plan-in-view">PLAN IN VIEW</label><select id="plan-in-view" value={selected.id} onChange={event=>selectPlan(event.target.value)} disabled={planLoading}><option value="baseline">Baseline plan</option>{snapshots.map(item=><option key={item.id} value={item.id}>{item.title}</option>)}{plans.filter(item=>!snapshots.some(snapshot=>snapshot.planId===item.id)).length>0&&<optgroup label="Saved plans">{plans.filter(item=>!snapshots.some(snapshot=>snapshot.planId===item.id)).map(item=><option key={item.id} value={'saved:'+item.id}>{item.policy} - {item.id.slice(0,6)}</option>)}</optgroup>}</select>{planLoading&&<span className="workspace-small-status">Loading snapshot...</span>}</div><div className="workspace-topbar-tools"><span className={'workspace-live '+status}><i/>{status==='online'?'Live solver online':status==='offline'?'API unavailable':'Connecting to solver'}</span><button className="workspace-icon-button" onClick={()=>setTheme(theme==='dark'?'light':'dark')} aria-label={theme==='dark'?'Switch to light theme':'Switch to dark theme'} title={theme==='dark'?'Light theme':'Dark theme'}><Icon name={theme==='dark'?'sun':'moon'} size={20}/></button></div></div>
   <main className="workspace-content">
    {error&&<div className="alert workspace-alert" role="alert"><div><Icon name="alert" size={20}/><span>{error}</span></div><button onClick={()=>setError('')} aria-label="Dismiss error"><Icon name="close" size={18}/></button></div>}
    <div className="workspace-view" data-view="dashboard" hidden={active!=='dashboard'}><ExecutiveDashboard scenario={selectedScenario} plan={selectedResult} baselineScenario={selected.baselineScenario||original} onNavigate={navigate} onOpenPlanner={openPlanner} demoSignal={demoSignal}/>{!baseline&&!loading&&<button className="workspace-retry" onClick={repeatBaseline}><Icon name="refresh" size={17}/> Solve baseline</button>}</div>
    <div className="workspace-view" data-view="network" hidden={active!=='network'}><PageHeading eyebrow="NETWORK VISUALIZATION" title="Explore the European supply network">Compare executed flows and inspect the plants, distribution centers and markets serving the plan in view.</PageHeading>{selectedResult&&original?<NetworkView baseline={referencePlan} candidate={selectedResult} market={marketList.includes(networkMarket)?networkMarket:'All'} onMarketChange={setNetworkMarket} marketList={marketList} scenario={selectedScenario} baselineScenario={selected.baselineScenario||original}/>:<EmptyPanel>The baseline solver snapshot is loading.</EmptyPanel>}</div>
    <div className="workspace-view" data-view="before-after" hidden={active!=='before-after'}><PageHeading eyebrow="BEFORE / AFTER" title="Understand the effect of every decision">Compare the plan in view with its executed reference baseline. All differences are measured solver outputs.</PageHeading>{selectedResult?<BeforeAfter baseline={referencePlan} candidate={selectedResult}/>:<EmptyPanel>Solve a scenario to compare its service and cost outcomes.</EmptyPanel>}</div>
    <div className="workspace-view" data-view="ai" hidden={active!=='ai'}><div className="workspace-context-bar"><span>Planning context: <strong>{plannerLabel}</strong></span><div><button className="outline" disabled={!selectedScenario} onClick={()=>{setPlannerBase(selectedScenario);setPlannerLabel(selected.title);}}>Use plan in view</button><button className="outline" disabled={!working} onClick={()=>{setPlannerBase(copy(working));setPlannerLabel('Working draft snapshot');}}>Use working draft</button></div></div><AIPlanner base={plannerBase} call={call} onScenarioReady={acceptAI} onReportGenerated={onAIReport} promptRequest={plannerPrompt}/></div>
    <div className="workspace-view" data-view="decision-lab" hidden={active!=='decision-lab'}><div className="workspace-context-bar"><span>Reference scenario: <strong>{labLabel}</strong></span><button className="outline" disabled={!selectedScenario} onClick={()=>{setLabBase(selectedScenario);setLabLabel(selected.title);}}>Use plan in view</button></div><DecisionLab base={labBase} call={call} onScenarioReady={acceptLab} onReportGenerated={onLabReport}/></div>
    <div className="workspace-view" data-view="solver-steps" hidden={active!=='solver-steps'}><PageHeading eyebrow="SOLVER EXECUTION" title="From planning inputs to an optimal plan">Inspect the real modeling stages, mathematical formulation and execution trace of the plan in view.</PageHeading><SolverSteps result={selectedResult} loading={loading||busy||demoBusy}/></div>
    <div className="workspace-view" data-view="manage" hidden={active!=='manage'}><PageHeading eyebrow="DATA MANAGEMENT" title="Maintain the planning inputs">Edit the working scenario, import a version or stage the synthetic CSV templates. Existing solved snapshots retain their original inputs.</PageHeading><DataManagement scenario={working} onChange={setWorking} call={call}/><CSVUpload call={call} dataset={dataset} benchmark={benchmark}/><FmcgDataset benchmark={benchmark}/><section id="dataset" className="panel dataset"><h2>European enterprise CSV inputs</h2><p>Downloadable synthetic templates. The interactive LP uses the compact scenario shown in Data Management.</p>{dataset?<><div className="dataset-stats">{[['Markets',dataset.manifest.markets],['Plants',dataset.manifest.plants],['DCs',dataset.manifest.distribution_centers],['SKUs',dataset.manifest.skus],['Weeks',dataset.manifest.periods],['Demand rows',dataset.manifest.weekly_demand_rows.toLocaleString()]].map(([label,value])=><div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div><div className="file-list">{dataset.files.map(file=><ProtectedCsvLink key={file.name} path={'/datasets/enterprise/'+file.name}>{file.name}<small>{fmt(file.size_bytes/1024)} KB</small></ProtectedCsvLink>)}</div></>:<div className="empty">Dataset catalog unavailable.</div>}</section></div>
    <div className="workspace-view" data-view="scenarios" hidden={active!=='scenarios'}><PageHeading eyebrow="SCENARIO MANAGEMENT" title="Build and compare planning alternatives">Run the working draft, evaluate an outage or compare objective policies against the same source network.</PageHeading><div className="workspace-scenario-grid"><section className="panel"><div className="workspace-panel-title"><Icon name="flask"/><h2>What-if optimization</h2></div><p>Changes apply to the working draft. An explicit run calculates a new plan and saves a local draft.</p><label>Plant<select value={working?.plants[plant]?plant:Object.keys(working?.plants||{})[0]||''} onChange={event=>setPlant(event.target.value)}>{Object.keys(working?.plants||{}).map(id=><option key={id}>{id}</option>)}</select></label><label>Solver objective<select value={policy} onChange={event=>setPolicy(event.target.value)}>{['balanced','service_first','cost_first'].map(id=><option key={id} value={id}>{id.replaceAll('_',' ')}</option>)}</select></label><label className="check"><input type="checkbox" checked={outage} onChange={event=>setOutage(event.target.checked)}/> Simulate complete plant outage</label><div className="actions"><button disabled={!working||busyAny} onClick={runOptimization}><Icon name="play" size={17}/>{busy?'Calculating...':'Run optimization'}</button><button className="outline" disabled={!working||busyAny} onClick={comparePolicies}>Compare policies</button></div></section><section className="panel"><div className="workspace-panel-title"><Icon name="compass"/><h2>Italy &amp; France demand scenario</h2></div><p>Increase demand by 30% in Italy and France for every SKU and week. The baseline stays unchanged and the solver evaluates the interventions in sequence.</p><span className="workspace-outline-tag">Synthetic planning experiment</span><button className="workspace-demo-apply" disabled={!original||demoBusy} onClick={()=>applyDemandDemo().catch(()=>{})}><Icon name="flask" size={17}/>{demoBusy?'Simulating...':demoId?'View computed demand scenario':'Simulate +30% demand'}</button>{demoError&&<p className="workspace-error" role="alert">{demoError}</p>}</section></div>{comparisons.length>0&&<section className="panel"><h2>Policy comparison</h2><div className="workspace-table-scroll"><table><thead><tr><th>Profile</th><th>Fill rate</th><th>Shortage</th><th>Physical cost</th><th/></tr></thead><tbody>{comparisons.map(item=><tr key={item.id}><td>{item.result.policy}</td><td>{fmt(item.result.fill_rate)}%</td><td>{fmt(item.result.shortage)}</td><td>EUR {fmt(item.result.physical_cost_eur)}</td><td><button className="outline tiny" onClick={()=>{recordSnapshot(item);navigate('dashboard');}}>View plan</button></td></tr>)}</tbody></table></div></section>}<section id="approvals" className="panel"><h2>Plan approvals</h2><p>Local demonstration roles. Publication uses a mock adapter.</p>{plans.slice(0,8).map(item=><div className="plan" key={item.id}><div><strong>{item.policy}</strong><small>{item.id.slice(0,8)} | {item.status}</small></div><div>{item.status==='DRAFT'&&<button className="tiny" disabled={busy} onClick={()=>act('/plans/'+item.id+'/approve','approver')}>Approve</button>}{item.status==='APPROVED'&&<button className="tiny" disabled={busy} onClick={()=>act('/plans/'+item.id+'/publish','publisher')}>Mock publish</button>}</div></div>)}{!plans.length&&<div className="empty">Saved draft plans appear here after running an optimization.</div>}</section><section id="events" className="panel"><h2>Recent planning events</h2><div className="timeline">{events.slice(0,8).map(item=><div key={item.id}><b>{item.type}</b><span>{item.plan_id.slice(0,8)}</span><small>{item.created_at}</small></div>)}</div>{!events.length&&<div className="empty">No saved planning events yet.</div>}</section></div>
    <div className="workspace-view" data-view="reports" hidden={active!=='reports'}><PageHeading eyebrow="AI REPORTS" title="Turn solver evidence into a decision brief">Editable PowerPoint reports with actual KPIs, intervention details, market effects and the selected AI provider's interpretation.</PageHeading><section className="panel workspace-report-generator"><div><Icon name="file" size={28}/><h2>{selected.title}</h2><p>{selected.reportContext?'Generate a report for this executed scenario.':'Choose an executed AI or Decision Lab scenario, or generate a report from either planning workbench.'}</p></div><div className="workspace-report-controls"><label>Report writer<select value={reportProvider} onChange={event=>setReportProvider(event.target.value)}><option value="auto">Automatic</option><option value="offline">Deterministic offline</option><option value="openai">OpenAI</option><option value="ollama">Ollama local</option></select></label><button disabled={!selected.reportContext||reportBusy} onClick={generateCurrentReport}><Icon name="download" size={17}/>{reportBusy?'Generating PowerPoint...':'Generate PowerPoint'}</button></div></section>{reportError&&<div className="alert" role="alert">{reportError}</div>}<section className="panel"><div className="workspace-section-heading"><h2>Generated reports</h2><span className="workspace-outline-tag">{reports.length} reports this session</span></div>{reports.length?<div className="workspace-report-list">{reports.map(item=><article key={item.id}><div className="workspace-report-icon"><Icon name="file" size={23}/></div><div><strong>{item.title}</strong><small>{item.response.presentation.filename}</small><span>{item.response.presentation.slide_count} slides | {item.response.mode} | {date(item.createdAt)}</span></div><button className="outline" onClick={()=>downloadReport(item)}><Icon name="download" size={17}/> Download .pptx</button></article>)}</div>:<div className="workspace-report-empty"><Icon name="file" size={38}/><h3>Your decision briefs will appear here</h3><p>Generate a report after simulating a scenario. Its downloadable PowerPoint stays available while this session is open.</p><div className="actions"><button className="outline" onClick={()=>navigate('ai')}>Open AI Supply Planner</button><button className="outline" onClick={()=>navigate('decision-lab')}>Open Decision Lab</button></div></div>}</section></div>
    <div className="workspace-view" hidden={!WORKSPACE_ROUTES.includes(active)}>{original&&<AIWorkspace route={WORKSPACE_ROUTES.includes(active)?active:"constraint-builder"} baseline={selectedScenario||original} call={call} onNavigate={navigate} onScenario={(scenario,before,after,meta)=>acceptScenario("Constraint Workbench",scenario,before,after,meta,selectedScenario||original)} onPrompt={text=>{setPlannerBase(selectedScenario||original);setPlannerLabel(selected.title);setPlannerPrompt({id:crypto.randomUUID(),text});navigate("ai");}}/>}</div>
    <p className="workspace-data-note">All network data is synthetic and built for this demonstration. It describes no real company, facility or market.</p>
    <div className="workspace-view" data-view="readiness" hidden={active!=='readiness'}><ImplementationReadiness call={call}/></div>
   </main>
   <footer className="workspace-footer">Product demonstration on a synthetic network. Results come from the European Supply Chain Solver LP engine (HiGHS); a reduced-scope model for planning exploration.</footer>
  </div>
  <GuidedDemo open={tourOpen} step={tourStep} onStepChange={tourChange} onClose={()=>setTourOpen(false)} onApplyDemo={applyDemandDemo} applying={demoBusy} applied={Boolean(demoId)} error={demoError}/>
 </div>;
}
createRoot(document.getElementById('root')).render(<Auth><App/></Auth>);
