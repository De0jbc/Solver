import React,{Suspense,lazy,useCallback,useEffect,useLayoutEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {createPortal} from 'react-dom';
import Auth from './Auth.jsx';
import {request as call} from './authClient.js';
import {downloadPowerPoint} from './reportDownload.js';
import {startExecution,waitForExecution} from '../../backend/static/execution-client.js';
import {Icon} from './icons.jsx';
import EnterpriseShell from './EnterpriseShell.jsx';
import {getRoute,navigationTarget,routeInfo,t,getLanguage,subscribeLanguage,translateDOM} from '../../backend/static/enterprise-core.js';
import './style.css';
import './workspace.css';
import '../../backend/static/enterprise-design.css';
const ExecutiveDashboard=lazy(()=>import('./ExecutiveDashboard.jsx'));
const NetworkView=lazy(()=>import('./NetworkView.jsx'));
const BeforeAfter=lazy(()=>import('./BeforeAfter.jsx'));
const AIPlanner=lazy(()=>import('./AIPlanner.jsx'));
const AIWorkspace=lazy(()=>import('./AIWorkspace.jsx'));
const PlanningWorkspaces=lazy(()=>import('./PlanningWorkspaces.jsx'));
const PlanningStudio=lazy(()=>import('./PlanningStudio.jsx'));
const ImplementationReadiness=lazy(()=>import('./ImplementationReadiness.jsx'));
const GuidedDemo=lazy(()=>import('./GuidedDemo.jsx'));
const HelpCenter=lazy(()=>import('./HelpCenter.jsx'));
const WORKSPACE_ROUTES=['constraint-builder','constraint-assistant','constraints','constraint-violations','prompt-catalogue','prompt-management','prompt-playground'];
const PLANNING_ROUTES=['planning','decisions','decision-lab','objectives','master-data','data-import','data-quality','sample-data','analytics','solver-steps','before-after'];
const TOUR_ROUTES=['dashboard','scenarios','network','before-after','ai','decision-lab','solver-steps','reports'];
const copy=value=>structuredClone(value);
const fmt=value=>Number.isFinite(Number(value))?Number(value).toLocaleString(getLanguage()==='en'?'en-GB':getLanguage()==='ca'?'ca-ES':'es-ES',{maximumFractionDigits:2}):t('Unavailable');
const date=value=>value?new Intl.DateTimeFormat(getLanguage()==='en'?'en-GB':getLanguage()==='ca'?'ca-ES':'es-ES',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Madrid'}).format(new Date(typeof value==='object'?value.executed_at||value.created_at:value)):t('Not executed');
function comparable(a,b){return !!a&&!!b&&a.periods===b.periods&&['markets','skus'].every(key=>JSON.stringify(Object.keys(a[key]||{}).sort())===JSON.stringify(Object.keys(b[key]||{}).sort()));}
function PageHeading({eyebrow,title,children,actions}){return <div className="workspace-page-heading ss-page-heading"><div><span className="workspace-eyebrow">{t(eyebrow)}</span><h1>{t(title)}</h1>{children&&<p>{children}</p>}</div>{actions&&<div className="actions">{actions}</div>}</div>;}
function EmptyPanel({children,onNavigate}){return <section className="panel ss-empty"><Icon name="activity" size={30}/><h2>{t('No optimization results available.')}</h2><p>{children||t('Select and validate a dataset, then run optimization to calculate planning performance.')}</p>{onNavigate&&<button onClick={()=>onNavigate('planning')}>{t('Start Planning')}</button>}</section>;}
function WorkspaceCache({cacheKey,children}){
 const host=useRef(null),entries=useRef(new Map());
 if(!entries.current.has(cacheKey))entries.current.set(cacheKey,{node:document.createElement('div'),element:null});
 const entry=entries.current.get(cacheKey);entry.element=children;
 useLayoutEffect(()=>{host.current.replaceChildren(entry.node);return()=>entry.node.remove();},[cacheKey]);
 return <><div ref={host} className="ss-active-workspace"/>{[...entries.current].map(([key,item])=>createPortal(item.element,item.node,key))}</>;
}
function App(){
 const [active,setActive]=useState(getRoute),[language,setLanguage]=useState(getLanguage),[theme,setTheme]=useState(()=>{try{return localStorage.getItem('supply-control-theme')==='dark'?'dark':'light';}catch{return 'light';}});
 const [uiContext,setUiContext]=useState(null),[datasets,setDatasets]=useState([]),[uiUser,setUiUser]=useState(null),[scenarioOptions,setScenarioOptions]=useState([]),[failure,setFailure]=useState(null),[proposalRequest,setProposalRequest]=useState(null),[readiness,setReadiness]=useState(null);
 const [original,setOriginal]=useState(null),[working,setWorking]=useState(null),[baseline,setBaseline]=useState(null);
 const [snapshots,setSnapshots]=useState([]),[selectedId,setSelectedId]=useState('baseline');
 const [loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[apiOnline,setApiOnline]=useState(null),[planLoading,setPlanLoading]=useState(false);
 const [plans,setPlans]=useState([]),[events,setEvents]=useState([]),[dataset,setDataset]=useState(null),[benchmark,setBenchmark]=useState(null);
 const [plant,setPlant]=useState('PLANT_ES'),[outage,setOutage]=useState(false),[policy,setPolicy]=useState('balanced'),[comparisons,setComparisons]=useState([]);
 const [networkMarket,setNetworkMarket]=useState('All');
 const [plannerBase,setPlannerBase]=useState(null),[plannerLabel,setPlannerLabel]=useState('Baseline plan'),[plannerPrompt,setPlannerPrompt]=useState(null);
 const [labBase,setLabBase]=useState(null),[labLabel,setLabLabel]=useState('Baseline plan');
 const [reports,setReports]=useState([]),[reportProvider,setReportProvider]=useState('auto'),[reportBusy,setReportBusy]=useState(false),[reportError,setReportError]=useState('');
 const [tourOpen,setTourOpen]=useState(false),[tourStep,setTourStep]=useState(0),[demoBusy,setDemoBusy]=useState(false),[demoError,setDemoError]=useState(''),[demoId,setDemoId]=useState(null);
 const mounted=useRef(true),snapshotsRef=useRef([]),knownResults=useRef(new WeakMap()),serial=useRef(0),tourPlanner=useRef(null),contextRef=useRef(null),pendingProposals=useRef(null),monitoredExecutions=useRef(new Set());
 const baselinePlan={id:'baseline',title:t('Baseline plan'),scenario:original,result:baseline,before:baseline,baselineScenario:original,source:'Baseline',createdAt:null};
 const selected=snapshots.find(item=>item.id===selectedId)||baselinePlan;
 const selectedResult=selected.result,selectedScenario=selected.scenario||original;
 const referencePlan=selected.before||(comparable(original,selectedScenario)?baseline:null);
 const marketList=selectedScenario?['All',...Object.keys(selectedScenario.markets)]:['All'];
 const busyAny=busy||demoBusy||planLoading;
 const contextLabel=datasets.find(d=>d.id===uiContext?.dataset_id)?.name||uiContext?.company||'Planning scenario';
 const stale=!!selectedResult&&!!working&&JSON.stringify(working)!==JSON.stringify(selectedScenario)&&!selectedScenario?.workspace_constraints;
 contextRef.current={context:uiContext,scenario:working,result:selectedResult,selected,active};
 useEffect(()=>subscribeLanguage(()=>setLanguage(getLanguage())),[]);
 useEffect(()=>{const created=()=>{call('/api/constraints/scenarios').then(data=>{if(mounted.current)setScenarioOptions(data.scenarios||[]);}).catch(()=>{});};window.addEventListener('supplysolver-training-created',created);return()=>window.removeEventListener('supplysolver-training-created',created);},[]);
 useEffect(()=>{const changed=()=>setActive(getRoute());window.addEventListener('hashchange',changed);return()=>window.removeEventListener('hashchange',changed);},[]);
 useEffect(()=>{document.body.classList.add('workspace-mounted');document.documentElement.style.colorScheme=theme;try{localStorage.setItem('supply-control-theme',theme);}catch{}return()=>{document.body.classList.remove('workspace-mounted');document.documentElement.style.colorScheme='';};},[theme]);
 const navigate=useCallback(value=>{const id=getRoute(value),target=navigationTarget(value);setActive(id);if(location.hash!=='#'+target){if(id==='help'||getRoute()==='help')location.hash=target;else history.replaceState(null,'','#'+target);}window.scrollTo({top:0,left:0,behavior:'instant'});},[]);
 const refresh=useCallback(async()=>{const values=await Promise.allSettled([call('/api/ui/events'),call('/api/constraints/scenarios'),call('/api/ui/readiness')]);if(!mounted.current)return;if(values[0].status==='fulfilled')setEvents(values[0].value.events||[]);if(values[1].status==='fulfilled')setScenarioOptions(values[1].value.scenarios||[]);if(values[2].status==='fulfilled')setReadiness(values[2].value);},[]);
 useEffect(()=>{let alive=true;mounted.current=true;(async()=>{try{const boot=await call('/api/ui/bootstrap');if(!alive)return;setUiContext(boot.context);setDatasets(boot.datasets||[]);setUiUser(boot.user);setEvents(boot.events||[]);setReadiness(boot.readiness||null);setOriginal(boot.scenario);setWorking(copy(boot.scenario));setPolicy(boot.context?.policy||'balanced');setPlannerBase(boot.scenario);setLabBase(boot.scenario);setApiOnline(true);if(boot.execution?.result){const e=boot.execution;recordSnapshot({id:e.execution_id||e.id,title:t('Restored execution'),source:'Saved execution',scenario:e.scenario||boot.scenario,result:e.result,before:null,baselineScenario:boot.scenario,planId:e.plan_id,createdAt:e.executed_at||e.created_at});}await refresh();if(alive&&boot.readiness?.active_execution_id)void resumeOptimization(boot.readiness.active_execution_id,boot.scenario);}catch(exc){if(alive){setError(exc.message);setApiOnline(false);}}finally{if(alive)setLoading(false);}})();return()=>{alive=false;mounted.current=false;};},[]);
 useEffect(()=>{if(!['scenarios','approvals','reports'].includes(active))return;let alive=true;call('/plans').then(rows=>{if(alive)setPlans(rows);}).catch(exc=>{if(alive)setError(exc.message);});return()=>{alive=false;};},[active]);
 async function applyContext(next,{preferencesOnly=false}={}){
  const current=contextRef.current?.context||uiContext;
  const draft=next.draft_scenario;
  const changed=next.dataset_id!==undefined&&next.dataset_id!==current?.dataset_id||next.horizon!==undefined&&next.horizon!==current?.horizon||next.scenario_id!==undefined&&next.scenario_id!==current?.scenario_id;
  if(changed&&!preferencesOnly&&working&&original&&JSON.stringify(working)!==JSON.stringify(original)&&!window.confirm(t('Changing the planning context replaces the unsaved working draft. Continue?')))throw Error(t('Planning context unchanged.'));
  let response,version=next.version||current?.version;
  if(next.dataset_id&&next.dataset_id!==current?.dataset_id&&!draft){response=await call('/api/ui/datasets/'+encodeURIComponent(next.dataset_id)+'/load',{method:'POST',body:JSON.stringify({horizon:next.horizon})});version=response.context?.version;}
  const allowed=['company','industry','scenario_id','horizon','granularity','selected_plants','policy','language'];
  const patch=Object.fromEntries(allowed.filter(key=>next[key]!==undefined).map(key=>[key,next[key]]));
  if(response?.context?.scenario_id&&next.scenario_id===current?.scenario_id)patch.scenario_id=response.context.scenario_id;
  const result=await call('/api/ui/context',{method:'PUT',body:JSON.stringify({...patch,expected_version:version})});
  setUiContext(result.context);if(next.policy)setPolicy(next.policy);
  const source=draft||result.scenario||response?.scenario;
  if(draft&&!changed){setWorking(copy(draft));}else if(source&&changed){setOriginal(copy(source));setWorking(copy(source));setPlannerBase(copy(source));setLabBase(copy(source));setBaseline(null);setSelectedId('baseline');setFailure(null);}
  if(next.results_stale)setUiContext(c=>({...c,status:c.last_execution?'outdated':'not_executed'}));
  await refresh();
 }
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
  void call('/api/ui/events',{method:'POST',body:JSON.stringify({type:'report_generated',workspace:'reports',message:title||'Planning report'})}).then(refresh).catch(()=>{});
 },[]);
 const acceptScenario=useCallback((source,scenario,before,after,meta,contextBase)=>{
  if(!after||after.status!=='optimal')return;
  if(before?.status!=='optimal')before=null;
  if(meta?.context)setUiContext(meta.context);
  else setUiContext(current=>({...current,status:'completed',last_execution:new Date().toISOString()}));
  if(meta?.baselineInput&&!meta.baselineInput.workspace_constraints)setOriginal(copy(meta.baselineInput));
  setWorking(copy(scenario.workspace_constraints?(meta?.baselineInput||contextBase||original):scenario));
  if(!meta?.context)void call('/api/ui/events',{method:'POST',body:JSON.stringify({type:'scenario_changed',workspace:active,message:meta?.title||source,reference_id:meta?.executionId||meta?.runId||''})}).then(refresh).catch(()=>{});
  if(before===after&&original&&JSON.stringify(scenario)===JSON.stringify(original)){setSelectedId('baseline');return;}
  const reportContext=meta?.runId?{kind:'stored',runId:meta.runId,caseId:meta.caseId}:meta?.decisions?{kind:'scenario',baseline:copy(contextBase),decisions:copy(meta.decisions),policy:after.policy}:null;
  recordSnapshot({id:meta?.executionId,source,title:meta?.title,scenario:copy(scenario),result:after,before,baselineScenario:meta?.baselineInput||contextBase,createdAt:meta?.context?.last_execution,reportContext});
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
 function applyOptimizationResult(response,source){
  const result=response.result;
  if(response.baseline&&!response.baseline.workspace_constraints)setOriginal(copy(response.baseline));
  setUiContext(response.context||{...uiContext,status:response.status||result?.status,last_execution:new Date().toISOString()});
  if(response.status!=='completed'||result?.status!=='optimal'){
   setFailure({status:response.status||result?.status||'failed',error:response.error||result?.message,execution_id:response.execution_id});
   setBaseline(null);setSelectedId('baseline');return;
  }
  setFailure(null);
  const prior=selectedResult,scenario=response.scenario||source;
  recordSnapshot({id:response.execution_id,title:contextLabel+' · '+(response.effective_configuration?.policy||uiContext?.policy||policy),source:'Standard planning',scenario,result,before:prior&&comparable(selectedScenario,source)?prior:null,baselineScenario:original,planId:response.plan_id,createdAt:response.context?.last_execution});
  setWorking(copy(source));
 }
 async function resumeOptimization(executionId,fallbackScenario){
  if(monitoredExecutions.current.has(executionId))return;
  monitoredExecutions.current.add(executionId);setBusy(true);setError('');setUiContext(current=>({...current,status:'running'}));
  try{const response=await waitForExecution(call,executionId);if(mounted.current){applyOptimizationResult(response,response.baseline||fallbackScenario);await refresh();}}
  catch(exc){if(mounted.current){setError(exc.message);setFailure({status:'failed',error:exc.message});setUiContext(current=>({...current,status:'failed'}));}}
  finally{monitoredExecutions.current.delete(executionId);if(mounted.current)setBusy(false);}
 }
 async function runOptimization({channel='one_click',instruction=''}={}){
  if(!working||busy)return null;setBusy(true);setError('');setFailure(null);setUiContext(current=>({...current,status:'running'}));
  try{
   const source=candidate(),response=await startExecution(call,{scenario:source,policy:uiContext?.policy||policy,expected_version:uiContext?.version,channel,instruction},execution=>{
    if(execution.status==='queued'||execution.status==='running')setReadiness(current=>({...current,status:'EXECUTING',can_execute:false,active_execution_id:execution.execution_id}));
   });
   applyOptimizationResult(response,source);await refresh();return response;
  }catch(exc){setError(exc.message);setFailure({status:'failed',error:exc.message});setBaseline(null);setSelectedId('baseline');setUiContext(current=>({...current,status:'failed'}));return {status:'failed',error:exc.message};}
  finally{setBusy(false);}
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
 async function repeatBaseline(){return runOptimization();}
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

 function openCopilot(question){window.dispatchEvent(new CustomEvent('supplysolver-open-copilot',{detail:question}));}
 async function receiveProposals(response){
  if(response?.scenario_id&&response.scenario_id!==contextRef.current?.context?.scenario_id){try{await applyContext({scenario_id:response.scenario_id});}catch(exc){setError(exc.message);return;}}
  const proposals=Array.isArray(response)?response:response?.proposals||[response?.proposal||response].filter(Boolean);
  if(!proposals.length)return;
  setProposalRequest({id:crypto.randomUUID(),proposals,explanation:response?.explanation||response?.response||'',promptSource:response?.prompt_id?{prompt_id:response.prompt_id,prompt_version:response.prompt_version}:null});if(active!=='planning-studio')navigate('constraint-assistant');
 }
 async function createScenario(){setError('');try{const created=await call('/api/constraints/scenarios',{method:'POST',body:JSON.stringify({name:t('Planning scenario')+' '+new Date().toLocaleDateString(),scenario_id:uiContext?.scenario_id})});await applyContext({scenario_id:created.scenario_id||created.id});navigate('decisions');}catch(exc){setError(exc.message);}}
 async function postEvent(event){await call('/api/ui/events',{method:'POST',body:JSON.stringify(event)});await refresh();}
 const commonPlanning={call,userId:uiUser?.username||uiUser?.user_id,context:{...uiContext,active_workspace:active,results_stale:stale},scenario:working,result:selectedResult,baseline:referencePlan,plans:[...snapshots,...plans],onContextChange:applyContext,onScenario:(scenario,before,after,meta)=>acceptScenario('Planning workspace',scenario,before,after,meta,original),onNavigate:navigate,onOpenAI:openCopilot,onEvent:postEvent};
 function renderWorkspace(){
  if(active==='help')return <HelpCenter call={call} onNavigate={navigate}/>;
  if(loading)return <section className="panel ss-empty" role="status"><span className="ss-loading-dot"/><h2>{t('Loading planning context…')}</h2><p>{t('No optimization is started automatically.')}</p></section>;
  if(!original)return <EmptyPanel onNavigate={navigate}>{error||t('No dataset selected. Choose a validated dataset to begin.')}</EmptyPanel>;
  if(active==='dashboard'||active==='alerts')return <ExecutiveDashboard scenario={selectedScenario} plan={selectedResult} baselinePlan={referencePlan} baselineScenario={selected.baselineScenario||original} context={uiContext} readiness={readiness} status={busy?'running':failure?.status||uiContext?.status} stale={stale||['outdated','results_outdated'].includes(uiContext?.status)} failure={failure} events={events} alertsOnly={active==='alerts'} onNavigate={navigate} onOpenPlanner={()=>openCopilot()} onRun={runOptimization} loading={loading||busy} demoSignal={selected.demoSignal}/>;
  if(PLANNING_ROUTES.includes(active))return <PlanningWorkspaces {...commonPlanning} route={active}/>;
  if(active==='planning-studio')return <PlanningStudio context={uiContext} scenario={working} result={selectedResult} readiness={readiness} datasets={datasets} call={call} onContextChange={applyContext} onRun={runOptimization} onScenarioReady={acceptAI} onReportGenerated={onAIReport} proposalRequest={proposalRequest} onNavigate={navigate}/>;
  if(active==='network')return selectedResult?<><PageHeading eyebrow="Control Tower" title="Supply Chain Network">{t('Explore the actual executed flows in the selected planning scenario.')}</PageHeading><NetworkView baseline={referencePlan} candidate={selectedResult} market={marketList.includes(networkMarket)?networkMarket:'All'} onMarketChange={setNetworkMarket} marketList={marketList} scenario={selectedScenario} baselineScenario={selected.baselineScenario||original}/></>:<EmptyPanel onNavigate={navigate}/>;
  if(active==='ai')return <><div className="workspace-context-bar"><span>{t('Planning reference')}: <strong>{plannerLabel}</strong></span><button className="outline" onClick={()=>{setPlannerBase(working);setPlannerLabel(t('Working draft snapshot'));}}>{t('Use working draft')}</button></div><AIPlanner base={plannerBase} call={call} onScenarioReady={acceptAI} onReportGenerated={onAIReport} promptRequest={plannerPrompt}/></>;
  if(WORKSPACE_ROUTES.includes(active))return <AIWorkspace route={active} baseline={original} call={call} context={uiContext} onContextChange={applyContext} proposalsRequest={proposalRequest} onNavigate={navigate} onScenario={(scenario,before,after,meta)=>acceptScenario('Constraint Workbench',scenario,before,after,meta,original)} onPrompt={text=>{setPlannerBase(working||original);setPlannerLabel(t('Active planning context'));setPlannerPrompt({id:crypto.randomUUID(),text});navigate('ai');}}/>;
  if(active==='scenarios')return <><PageHeading eyebrow="Scenarios" title="Scenario Management" actions={<button onClick={createScenario}><Icon name="layers" size={16}/>{t('Create Scenario')}</button>}>{t('Keep the reference baseline unchanged while comparing validated planning alternatives.')}</PageHeading><div className="ss-scenario-layout"><section className="panel"><h2>{t('Run the working scenario')}</h2><div className="ss-form-grid"><label>{t('Plant')}<select value={working?.plants[plant]?plant:Object.keys(working?.plants||{})[0]||''} onChange={e=>setPlant(e.target.value)}>{Object.keys(working?.plants||{}).map(id=><option key={id}>{id}</option>)}</select></label><label>{t('Optimization objective')}<select value={uiContext?.policy||policy} onChange={e=>applyContext({policy:e.target.value}).catch(exc=>setError(exc.message))}>{['balanced','service_first','cost_first'].map(id=><option key={id} value={id}>{t(id.replaceAll('_',' '))}</option>)}</select></label></div><label className="check"><input type="checkbox" checked={outage} onChange={e=>setOutage(e.target.checked)}/>{t('Simulate complete plant outage')}</label><div className="actions"><button disabled={busyAny} onClick={runOptimization}><Icon name="play" size={16}/>{t(busy?'Running optimization…':'Run Optimization')}</button><button className="outline" disabled={busyAny} onClick={comparePolicies}>{t('Compare policies')}</button><button className="outline" onClick={()=>navigate('before-after')}>{t('Scenario Comparison')}</button></div></section><section className="panel"><h2>{t('Saved scenarios')}</h2>{scenarioOptions.length?<div className="ss-scenario-list">{scenarioOptions.map(s=><button key={s.id||s.scenario_id} className="outline" onClick={()=>applyContext({scenario_id:s.id||s.scenario_id}).catch(exc=>setError(exc.message))}><strong>{s.name}</strong><small>{t('Version')} {s.version} · {s.baseline_id}</small></button>)}</div>:<p>{t('Save a planning scenario to resume it later.')}</p>}</section></div><section className="panel"><h2>{t('Executed scenarios')}</h2>{snapshots.length?<div className="workspace-table-scroll"><table><thead><tr><th>{t('Scenario')}</th><th>{t('Fill rate')}</th><th>{t('Physical cost')}</th><th>{t('Executed')}</th><th/></tr></thead><tbody>{snapshots.map(s=><tr key={s.id}><td>{s.title}</td><td>{fmt(s.result?.fill_rate)}%</td><td>EUR {fmt(s.result?.physical_cost_eur)}</td><td>{date(s.createdAt)}</td><td><button className="outline tiny" onClick={()=>{setSelectedId(s.id);navigate('before-after');}}>{t('Compare')}</button></td></tr>)}</tbody></table></div>:<p>{t('No optimization results available.')}</p>}</section></>;
  if(active==='approvals')return <><PageHeading eyebrow="Approvals" title="Planning Approvals">{t('Review saved draft plans. Publication uses the existing mock adapter and mandatory validation gates.')}</PageHeading><section className="panel"><h2>{t('Saved plans')}</h2>{plans.length?plans.map(item=><div className="plan" key={item.id}><div><strong>{item.policy}</strong><small>{item.id.slice(0,8)} · {t(item.status)}</small></div><div>{item.status==='DRAFT'&&<button disabled={busy} onClick={()=>act('/plans/'+item.id+'/approve','approver')}>{t('Approve')}</button>}{item.status==='APPROVED'&&<button disabled={busy} onClick={()=>act('/plans/'+item.id+'/publish','publisher')}>{t('Mock publish')}</button>}</div></div>):<p>{t('Run and save a plan to start its approval workflow.')}</p>}</section></>;
  if(active==='reports')return <><PageHeading eyebrow="AI REPORTS" title="Turn solver evidence into a decision brief">Editable PowerPoint reports with actual KPIs, intervention details, market effects and the selected AI provider's interpretation.</PageHeading><section className="panel workspace-report-generator"><div><Icon name="file" size={28}/><h2>{selected.title}</h2><p>{selected.reportContext?'Generate a report for this executed scenario.':'Choose an executed AI or Decision Lab scenario, or generate a report from either planning workbench.'}</p></div><div className="workspace-report-controls"><label>Report writer<select value={reportProvider} onChange={event=>setReportProvider(event.target.value)}><option value="auto">Automatic</option><option value="offline">Deterministic offline</option><option value="openai">OpenAI</option><option value="ollama">Ollama local</option></select></label><button disabled={!selected.reportContext||reportBusy} onClick={generateCurrentReport}><Icon name="download" size={17}/>{reportBusy?'Generating PowerPoint...':'Generate PowerPoint'}</button></div></section>{reportError&&<div className="alert" role="alert">{reportError}</div>}<section className="panel"><div className="workspace-section-heading"><h2>Generated reports</h2><span className="workspace-outline-tag">{reports.length} reports this session</span></div>{reports.length?<div className="workspace-report-list">{reports.map(item=><article key={item.id}><div className="workspace-report-icon"><Icon name="file" size={23}/></div><div><strong>{item.title}</strong><small>{item.response.presentation.filename}</small><span>{item.response.presentation.slide_count} slides | {item.response.mode} | {date(item.createdAt)}</span></div><button className="outline" onClick={()=>downloadReport(item)}><Icon name="download" size={17}/> Download .pptx</button></article>)}</div>:<div className="workspace-report-empty"><Icon name="file" size={38}/><h3>Your decision briefs will appear here</h3><p>Generate a report after simulating a scenario. Its downloadable PowerPoint stays available while this session is open.</p><div className="actions"><button className="outline" onClick={()=>navigate('ai')}>Open AI Supply Planner</button><button className="outline" onClick={()=>navigate('decision-lab')}>Open Decision Lab</button></div></div>}</section></>;
  if(active==='readiness')return <ImplementationReadiness call={call}/>;
  if(active==='administration')return <Administration call={call} context={uiContext} user={uiUser} onNavigate={navigate} onTour={startTour}/>;
  return <EmptyPanel onNavigate={navigate}/>;
 }
 const cacheKey=WORKSPACE_ROUTES.includes(active)?'intelligent-workspace':PLANNING_ROUTES.includes(active)?'planning-workspaces':active;
 const planOptions=[{id:'baseline',title:t('Baseline plan')},...snapshots.map(s=>({id:s.id,title:s.title})),...plans.filter(p=>!snapshots.some(s=>s.planId===p.id)).map(p=>({id:'saved:'+p.id,title:p.policy+' · '+p.id.slice(0,6)}))];
 return <EnterpriseShell active={active} onNavigate={navigate} context={{...uiContext,available_plants:Object.keys(working?.plants||{})}} datasets={datasets} scenarioOptions={scenarioOptions} planOptions={planOptions} selectedPlan={selected.id} onSelectPlan={selectPlan} onApplyContext={applyContext} onRun={runOptimization} user={uiUser} events={events} call={call} getCopilotContext={()=>({...contextRef.current.context,workspace:contextRef.current.active,scenario:contextRef.current.scenario,plan_id:contextRef.current.selected?.planId})} onProposal={receiveProposals} theme={theme} onTheme={setTheme}>
  {error&&<div className="alert workspace-alert" role="alert"><div><Icon name="alert" size={19}/><span>{error}</span></div><button onClick={()=>setError('')} aria-label={t('Dismiss error')}><Icon name="close" size={17}/></button></div>}
  {busy&&<div className="ss-execution-banner" role="status"><span className="ss-loading-dot"/>{t('Optimization is running. You can continue navigating; results will appear when calculation completes.')}</div>}
  <Suspense fallback={<section className="panel ss-empty" role="status">{t('Loading workspace…')}</section>}><WorkspaceCache cacheKey={cacheKey}>{renderWorkspace()}</WorkspaceCache></Suspense>
  {tourOpen&&<Suspense fallback={null}><GuidedDemo open={tourOpen} step={tourStep} onStepChange={tourChange} onClose={()=>setTourOpen(false)} onApplyDemo={applyDemandDemo} applying={demoBusy} applied={Boolean(demoId)} error={demoError}/></Suspense>}
 </EnterpriseShell>;
}
function Administration({call,context,user,onNavigate,onTour}){
 const [providers,setProviders]=useState(null),[health,setHealth]=useState(null),[error,setError]=useState(''),[provider,setProvider]=useState(''),[busy,setBusy]=useState(false);
 useEffect(()=>{let alive=true;call('/api/ai/providers').then(data=>{if(alive){setProviders(data);setProvider(data.active_provider);}}).catch(exc=>{if(alive)setError(exc.message);});return()=>{alive=false;};},[call]);
 async function check(){setBusy(true);setError('');try{setHealth(await call('/api/ai/health'));}catch(exc){setError(exc.message);}finally{setBusy(false);}}
 async function select(){setBusy(true);setError('');try{await call('/api/ai/providers',{method:'PUT',body:JSON.stringify({provider})});setProviders(await call('/api/ai/providers'));}catch(exc){setError(exc.message);}finally{setBusy(false);}}
 return <><PageHeading eyebrow="Administration" title="Workspace Administration">{t('Manage personal context and configured provider settings within your authorization.')}</PageHeading><div className="ss-scenario-layout"><section className="panel"><h2>{t('Profile and preferences')}</h2><dl className="ss-detail-list"><div><dt>{t('User')}</dt><dd>{user?.display_name||user?.username}</dd></div><div><dt>{t('Role')}</dt><dd>{t(user?.is_admin?'Workspace administrator':'Planner')}</dd></div><div><dt>{t('Company')}</dt><dd>{context?.company}</dd></div><div><dt>{t('Industry')}</dt><dd>{context?.industry}</dd></div></dl><button onClick={()=>window.dispatchEvent(new Event('supplysolver-open-context'))}>{t('Edit planning context')}</button><p>{t('Language, theme and sign out are available in the user profile menu.')}</p></section><section className="panel"><h2>{t('AI Provider Settings')}</h2><p>{t('Manual planning stays available when AI is unavailable.')}</p>{providers&&<><p><strong>{providers.active_provider}</strong> · {providers.model}</p>{providers.can_select_provider&&<label>{t('Configured provider')}<select value={provider} onChange={e=>setProvider(e.target.value)}>{providers.providers.filter(p=>p.configured).map(p=><option key={p.provider} value={p.provider}>{p.provider} · {p.model}</option>)}</select></label>}<div className="actions"><button className="outline" disabled={busy} onClick={check}>{t('Check connection')}</button>{providers.can_select_provider&&<button disabled={busy} onClick={select}>{t('Set active provider')}</button>}</div></>}{health&&<pre className="ss-diagnostics-preview">{JSON.stringify(health,null,2)}</pre>}{error&&<div className="alert" role="alert">{error}</div>}</section></div><section className="panel"><h2>{t('Implementation and validation')}</h2><p>{t('Inspect implemented capabilities, documented limits and technical validation evidence.')}</p><div className="actions"><button onClick={()=>onNavigate('readiness')}>{t('Implementation Readiness')}</button><button className="outline" onClick={()=>onNavigate('solver-steps')}>{t('Solver Diagnostics')}</button><button className="outline" onClick={onTour}>{t('Start guided demo')}</button><button className="outline" onClick={()=>onNavigate('prompt-management')}>{t('Prompt Management')}</button></div></section></>;
}
createRoot(document.getElementById('root')).render(<Auth><App/></Auth>);
translateDOM(document.getElementById('root'));
