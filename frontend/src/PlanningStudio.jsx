import React,{useEffect,useMemo,useState} from 'react';
import AIPlanner from './AIPlanner.jsx';
import AIWorkspace from './AIWorkspace.jsx';
import './PlanningStudio.css';

const fmt=value=>Number.isFinite(Number(value))?Number(value).toLocaleString('en-GB',{maximumFractionDigits:2}):'Not modeled';
const label=value=>String(value||'').replaceAll('_',' ').replace(/\b\w/g,char=>char.toUpperCase());
const supported=status=>['TECHNICALLY_VALIDATED','SUPPORTED','PARTIAL'].includes(String(status||'').toUpperCase());

export default function PlanningStudio({context,scenario,result,readiness,datasets=[],call,onContextChange,onRun,onScenarioReady,onReportGenerated,proposalRequest,onNavigate}){
 const [mode,setMode]=useState('ai'),[aiView,setAiView]=useState('planner'),[scope,setScope]=useState({});
 const [catalogues,setCatalogues]=useState(null),[constraints,setConstraints]=useState([]),[sessions,setSessions]=useState([]);
 const [session,setSession]=useState(null),[audit,setAudit]=useState([]),[validation,setValidation]=useState(null);
 const [loading,setLoading]=useState(true),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
 const [scenarioName,setScenarioName]=useState('Planning Studio scenario'),[promptRequestLocal,setPromptRequestLocal]=useState(null);
 const activeDataset=useMemo(()=>datasets.find(item=>item.id===context?.dataset_id),[datasets,context?.dataset_id]);
 const knownDecisions=catalogues?.decisions||[];
 const knownConstraints=catalogues?.constraints||[];
 const availableDecisions=knownDecisions.filter(item=>supported(item.implementation_status||item.status));
 const unsupportedDecisions=knownDecisions.filter(item=>!supported(item.implementation_status||item.status));

 useEffect(()=>{
  setScope({dataset_id:context?.dataset_id||'',horizon:context?.horizon||scenario?.periods||1,selected_plants:context?.selected_plants||[]});
 },[context?.dataset_id,context?.horizon,context?.selected_plants,scenario?.periods]);

 useEffect(()=>{if(proposalRequest){setMode('ai');setAiView('constraints');}},[proposalRequest?.id]);

 useEffect(()=>{
  let alive=true;
  setLoading(true);setError('');
  const scenarioQuery=context?.scenario_id?'?scenario_id='+encodeURIComponent(context.scenario_id):'';
  Promise.all([
   call('/planning/catalogues'),
   call('/api/constraints'+scenarioQuery),
   call('/api/ui/sessions')
  ]).then(([catalogueData,constraintData,sessionData])=>{
   if(!alive)return;
   setCatalogues(catalogueData);
   setConstraints(constraintData.constraints||[]);
   setSessions((sessionData.sessions||[]).filter(item=>item.workspace==='planning-studio').sort((a,b)=>String(b.updated_at||'').localeCompare(String(a.updated_at||''))));
  }).catch(exc=>{if(alive)setError(exc.message);}).finally(()=>{if(alive)setLoading(false);});
  return()=>{alive=false;};
 },[call,context?.scenario_id]);

 function recordChange(source,parameter,previous,next){
  setAudit(items=>[{source,parameter,previous,next,changed_at:new Date().toISOString()},...items].slice(0,100));
 }

 async function applyScope(){
  const horizon=Number(scope.horizon);
  if(!Number.isInteger(horizon)||horizon<1||horizon>(activeDataset?.max_horizon||52))throw new Error('Choose a valid planning horizon for the active dataset.');
  const patch={dataset_id:scope.dataset_id,horizon};
  if(scope.dataset_id===context?.dataset_id)patch.selected_plants=scope.selected_plants||[];
  setValidation(null);
  recordChange('Manual Planner','planning scope',{dataset_id:context?.dataset_id,horizon:context?.horizon,selected_plants:context?.selected_plants},patch);
  await onContextChange(patch);
 }

 async function changePolicy(value,source='Manual Planner'){
  if(value===context?.policy)return;
  setValidation(null);
  recordChange(source,'optimization strategy',context?.policy,value);
  await onContextChange({policy:value});
 }

 async function validateConfiguration(manageBusy=true){
  if(!scenario)throw new Error('Load a solver-ready dataset before validating.');
  if(manageBusy)setBusy(true);setError('');setNotice('');
  try{
   const [scenarioCheck,constraintCheck]=await Promise.all([
    call('/scenarios/validate',{method:'POST',body:JSON.stringify(scenario)}),
    call('/api/constraints'+(context?.scenario_id?'?scenario_id='+encodeURIComponent(context.scenario_id):''))
   ]);
   const conflicts=constraintCheck.conflicts||[];
   const findings=[
    ...(scenarioCheck.valid?[]:[{severity:'blocking',message:'The active planning scenario failed structural validation.'}]),
    ...conflicts.map(item=>({severity:'blocking',message:item.message||JSON.stringify(item)}))
   ];
   const report={valid:findings.length===0,findings,checked_at:new Date().toISOString(),scenario_id:context?.scenario_id||null};
   setValidation(report);setConstraints(constraintCheck.constraints||[]);
   recordChange('System','validation',null,report.valid?'valid':'blocking findings');
   return report;
  }finally{if(manageBusy)setBusy(false);}
 }

 async function validateAndRun(){
  setBusy(true);setError('');setNotice('');
  try{
   const report=await validateConfiguration(false);
   if(!report.valid){setNotice('Resolve the blocking validation findings before running the solver.');return null;}
   const response=await onRun({channel:'one_click'});
   if(!response||!['completed','infeasible','failed'].includes(response.status)){
    setNotice('The solver did not return a terminal execution status.');
    return response;
   }
   setNotice(response.status==='completed'?'Solver completed. Results below are from the mathematical solver.':`Solver status: ${label(response.status)}.`);
   recordChange('System','solver execution',context?.status,response.status);
   return response;
  }catch(exc){setError(exc.message);return null;}
  finally{setBusy(false);}
 }

 async function saveConfiguration(){
  setBusy(true);setError('');setNotice('');
  try{
   const selectedSession=(session?.scenario_id===context?.scenario_id?session:null)||sessions.find(item=>item.scenario_id===context?.scenario_id)||null;
   const payload={
    id:selectedSession?.id,
    name:'Planning Studio · '+(context?.scenario_id||'active scenario'),
    workspace:'planning-studio',
    mode:mode==='ai'?'ai':'standard',
    policy:context?.policy||'balanced',
    scenario_id:context?.scenario_id||null,
    scenario,
    expected_version:selectedSession?.version,
    configuration:{
     schema_version:1,
     dataset_id:context?.dataset_id||null,
     dataset_version:activeDataset?.version||null,
     scenario_id:context?.scenario_id||null,
     planning_horizon:context?.horizon||scenario?.periods||null,
     planning_scope:{selected_plants:context?.selected_plants||[],markets:Object.keys(scenario?.markets||{}),products:Object.keys(scenario?.skus||{})},
     objective_strategy:context?.policy||'balanced',
     decisions:availableDecisions.map(item=>({id:item.id,mode:'OPTIMIZE',implementation_status:item.implementation_status||item.status})),
     constraints:constraints.map(item=>({constraint_id:item.constraint_id,version:item.version,active:item.active,classification:item.classification,category:item.category})),
     validation,
     execution_status:context?.status||'not_executed',
     audit_history:audit
    }
   };
   const saved=await call('/api/ui/sessions',{method:'POST',body:JSON.stringify(payload)});
   setSession(saved);setSessions(items=>[saved,...items.filter(item=>item.id!==saved.id)]);
   setNotice(`Configuration saved as version ${saved.version}.`);
   recordChange(mode==='ai'?'AI Assistant':'Manual Planner','configuration saved',selectedSession?.version||null,saved.version);
  }catch(exc){setError(exc.message);}
  finally{setBusy(false);}
 }

 async function loadConfiguration(){
  const selected=sessions[0];
  if(!selected)return;
  setBusy(true);setError('');setNotice('');
  try{
   const saved=await call('/api/ui/sessions/'+encodeURIComponent(selected.id));
   const config=saved.configuration||{};
   setSession(saved);setAudit(config.audit_history||[]);setValidation(config.validation||null);
   const savedScope=config.planning_scope||{};
   setScope({dataset_id:config.dataset_id||context?.dataset_id||'',horizon:config.planning_horizon||scenario?.periods||1,selected_plants:savedScope.selected_plants||[]});
   const patch={};
   if(saved.scenario_id&&saved.scenario_id!==context?.scenario_id)patch.scenario_id=saved.scenario_id;
   if(saved.policy&&saved.policy!==context?.policy)patch.policy=saved.policy;
   if(config.dataset_id&&config.dataset_id!==context?.dataset_id)patch.dataset_id=config.dataset_id;
   if(config.planning_horizon&&config.planning_horizon!==context?.horizon)patch.horizon=config.planning_horizon;
   if(Array.isArray(savedScope.selected_plants)&&JSON.stringify(savedScope.selected_plants)!==JSON.stringify(context?.selected_plants||[]))patch.selected_plants=savedScope.selected_plants;
   if(Object.keys(patch).length)await onContextChange(patch);
   setMode(saved.mode==='ai'?'ai':'manual');setNotice('Saved Planning Studio configuration loaded.');
  }catch(exc){setError(exc.message);}
  finally{setBusy(false);}
 }

 async function createScenario(){
  setBusy(true);setError('');setNotice('');
  try{
   const response=await call('/api/constraints/scenarios',{method:'POST',body:JSON.stringify({name:scenarioName,scenario_id:context?.scenario_id})});
   await onContextChange({scenario_id:response.scenario_id||response.id});
   setSession(null);setValidation(null);setNotice('A new scenario was created from the current baseline and constraints.');
   recordChange('Manual Planner','scenario',context?.scenario_id,response.scenario_id||response.id);
  }catch(exc){setError(exc.message);}
  finally{setBusy(false);}
 }

 const supportedObjectiveList=(catalogues?.objectives||[]).filter(item=>supported(item.status));
 const unsupportedConstraintList=knownConstraints.filter(item=>!supported(item.implementation_status||item.status));
 const currentResult=result?.result||result;
 const updateConstraintList=rows=>setConstraints(rows||[]);
 const aiWorkspaceProps={baseline:scenario,call,context,proposalsRequest:proposalRequest,onContextChange,onScenario:onScenarioReady,onNavigate,onRun:validateAndRun,onConstraintsChanged:updateConstraintList,onPrompt:text=>{setAiView('planner');setPromptRequestLocal({id:crypto.randomUUID(),text});}};

 return <section className="planning-studio">
  <header className="ps-header">
   <div><span className="ps-eyebrow">Unified planning workspace</span><h1>Planning Studio</h1><p>AI-assisted and manual planning share the active context, constraint catalogue and solver.</p></div>
   <a className="ps-help-link" href="#help?chapter=running-solver&section=standard-and-ai-run" onClick={event=>{event.preventDefault();onNavigate?.("help?chapter=running-solver&section=standard-and-ai-run");}}>Planning Studio Help</a>
  </header>
  <section className="ps-context" aria-label="Shared planning context">
   <div><small>Active dataset</small><strong>{activeDataset?.name||context?.dataset_id||'Not selected'}</strong></div>
   <div><small>Dataset version</small><strong>{activeDataset?.version||'Not versioned'}</strong></div>
   <div><small>Active scenario</small><strong>{context?.scenario_id||'Default scenario'}</strong></div>
   <div><small>Horizon</small><strong>{context?.horizon||scenario?.periods||'—'} weeks</strong></div>
   <div><small>Configuration</small><strong>Context v{context?.version||1}{session?` · Studio v${session.version}`:''}</strong></div>
   <div><small>Validation / execution</small><strong>{validation?(validation.valid?'Validated':'Action required'):label(readiness?.status||context?.status||'pending')}</strong></div>
   <div><small>Last execution</small><strong>{context?.last_execution?new Date(context.last_execution).toLocaleString():'Not executed'}</strong></div>
  </section>
  {error&&<div className="ps-alert" role="alert">{error}</div>}
  {notice&&<div className="ps-notice" role="status">{notice}</div>}
  {loading&&<p role="status">Loading solver capabilities and saved configuration…</p>}
  <div className="ps-tabs" role="tablist" aria-label="Planning mode">
   <button role="tab" aria-selected={mode==='ai'} onClick={()=>setMode('ai')}>AI-Assisted Planning</button>
   <button role="tab" aria-selected={mode==='manual'} onClick={()=>setMode('manual')}>Manual Planning</button>
  </div>
  <section className="ps-mode" hidden={mode!=='ai'}>
   <div className="ps-subtabs" role="tablist" aria-label="AI planning tools">
    <button role="tab" aria-selected={aiView==='planner'} onClick={()=>setAiView('planner')}>AI Supply Planner</button>
    <button role="tab" aria-selected={aiView==='constraints'} onClick={()=>setAiView('constraints')}>AI Constraint Assistant</button>
   </div>
   <div hidden={aiView!=='planner'}>
    {scenario&&<AIPlanner base={scenario} call={call} policy={context?.policy||'balanced'} onPolicyChange={value=>changePolicy(value,'AI Assistant').catch(exc=>setError(exc.message))} onScenarioReady={onScenarioReady} onReportGenerated={onReportGenerated} promptRequest={promptRequestLocal}/>}
   </div>
   <div hidden={aiView!=='constraints'}><AIWorkspace route="constraint-assistant" {...aiWorkspaceProps}/></div>
   <p className="ps-disclosure">AI proposals are previews until explicitly confirmed. Solver calculations remain deterministic and use the same validated configuration.</p>
  </section>
  <section className="ps-mode" hidden={mode!=='manual'}>
   <div className="ps-config-grid">
    <section className="ps-card">
     <h2>Planning scope</h2>
     <label>Dataset<select value={scope.dataset_id||''} onChange={event=>setScope(current=>({...current,dataset_id:event.target.value}))}>{datasets.map(item=><option key={item.id} value={item.id} disabled={!item.solver_ready}>{item.name}{!item.solver_ready?' · reference only':''}</option>)}</select></label>
     <label>Planning horizon (weeks)<input type="number" min="1" max={(datasets.find(item=>item.id===scope.dataset_id)?.max_horizon)||activeDataset?.max_horizon||52} value={scope.horizon||1} onChange={event=>setScope(current=>({...current,horizon:event.target.value===''?'':Number(event.target.value)}))}/></label>
     <label>Optimization strategy<select value={context?.policy||'balanced'} onChange={event=>changePolicy(event.target.value).catch(exc=>setError(exc.message))}><option value="balanced">Balanced</option><option value="service_first">Service first</option><option value="cost_first">Cost first</option></select></label>
     <label>Scenario name<input type="text" maxLength="160" value={scenarioName} onChange={event=>setScenarioName(event.target.value)}/></label>
     <fieldset><legend>Selected plants</legend><div className="ps-checkbox-list">{Object.keys(scenario?.plants||{}).map(plant=><label key={plant}><input type="checkbox" checked={(scope.selected_plants||[]).includes(plant)} onChange={event=>setScope(current=>({...current,selected_plants:event.target.checked?[...(current.selected_plants||[]),plant]:(current.selected_plants||[]).filter(item=>item!==plant)}))}/>{plant}</label>)}</div><small>Plant selection is a display scope; it does not disable solver plant variables.</small></fieldset>
     <p className="ps-disclosure">Only weekly, existing-network decisions are exposed by the current optimizer. Scope changes apply to the shared planning context.</p>
     <button disabled={busy} onClick={()=>applyScope().catch(exc=>setError(exc.message))}>Apply planning scope</button>
    </section>
    <section className="ps-card">
     <h2>Supported decisions</h2>
     <p>The mathematical model optimizes these variables automatically; manual settings do not claim unsupported decision controls.</p>
     <div className="ps-table-wrap"><table><thead><tr><th>Decision</th><th>Model mapping</th><th>Support</th></tr></thead><tbody>{availableDecisions.slice(0,18).map(item=><tr key={item.id}><td>{item.name}</td><td><code>{item.model_variable_mapping||'Solver mapping documented'}</code></td><td>{label(item.implementation_status||item.status)}</td></tr>)}</tbody></table></div>
     {unsupportedDecisions.length>0&&<details><summary>{unsupportedDecisions.length} decisions not currently supported</summary><ul>{unsupportedDecisions.slice(0,40).map(item=><li key={item.id}>{item.name} — {item.model_variable_mapping||item.implementation_status}</li>)}</ul></details>}
    </section>
    <section className="ps-card">
     <h2>Optimization objectives</h2>
     <p>Strategy weights and modeled cost terms are solver-defined. Additional objective weights are not exposed unless supported by the mathematical model.</p>
     <ul className="ps-status-list">{supportedObjectiveList.map(item=><li key={item.id}><strong>{item.name}</strong><span>{label(item.status)}</span><small>{item.double_counting_note||item.formula}</small></li>)}</ul>
     {catalogues?.objectives?.filter(item=>!supported(item.status)).map(item=><p className="ps-muted" key={item.id}>{item.name}: {item.formula}</p>)}
    </section>
    <section className="ps-card">
     <h2>Business constraints</h2>
     <p>Configure supported restrictions with the deterministic constraint builder. Hard physical invariants remain protected.</p>
     <div className="ps-table-wrap"><table><thead><tr><th>Constraint</th><th>Status</th><th>Reason</th></tr></thead><tbody>{knownConstraints.map(item=><tr key={item.id}><td>{item.name}</td><td>{label(item.implementation_status||item.status)}</td><td>{item.formulation_note||item.detail||item.description||'See implementation readiness evidence.'}</td></tr>)}</tbody></table></div>
     {unsupportedConstraintList.length>0&&<p className="ps-warning">{unsupportedConstraintList.length} constraint types are not implemented and cannot be configured as solver constraints.</p>}
    </section>
   </div>
   <section className="ps-card ps-builder"><h2>Manual constraint builder</h2><p>No language model is called from this form. Constraint support and validation come from the deterministic workbench API.</p><AIWorkspace route="constraint-builder" {...aiWorkspaceProps}/></section>
   <section className="ps-card"><h2>Active scenario constraints</h2>{constraints.length?<div className="ps-table-wrap"><table><thead><tr><th>Constraint</th><th>Scope</th><th>Class</th><th>Status</th><th>Version</th></tr></thead><tbody>{constraints.map(item=><tr key={item.constraint_id}><td>{item.description||item.category}</td><td>{item.scope}</td><td>{item.classification}</td><td>{item.active?'Active':'Inactive'}</td><td>{item.version}</td></tr>)}</tbody></table></div>:<p>No configurable constraints are attached to this scenario yet.</p>}</section>
  </section>
  {validation&&<section className={'ps-card ps-validation '+(validation.valid?'is-valid':'is-invalid')} aria-live="polite"><h2>{validation.valid?'Configuration validated':'Configuration needs attention'}</h2><p>Checked {new Date(validation.checked_at).toLocaleString()} · deterministic scenario and constraint validation.</p>{validation.findings.map((item,index)=><p key={index}>{label(item.severity)}: {item.message}</p>)}</section>}
  {currentResult&&<section className="ps-results"><h2>Shared solver results</h2><div className="ps-kpis">{[['Solver status',currentResult.status||context?.status],['Fill rate',Number.isFinite(Number(currentResult.fill_rate))?fmt(currentResult.fill_rate)+'%':'Not modeled'],['Unmet demand',fmt(currentResult.shortage)],['Modeled cost',fmt(currentResult.physical_cost_eur)],['Production cost',fmt(currentResult.production_cost_eur)],['Freight cost',fmt(currentResult.freight_cost_eur)],['Procurement cost',fmt(currentResult.procurement_cost_eur)],['Inventory holding',fmt(currentResult.inventory_holding_cost_eur)]].map(([name,value])=><article key={name}><small>{name}</small><strong>{value??'Not modeled'}</strong></article>)}</div><p>Order-level OTIF, dated expiry, waste and batch traceability are not calculated by the current model.</p></section>}
  <details className="ps-audit"><summary>Configuration audit history ({audit.length})</summary>{audit.length?<ol>{audit.map((entry,index)=><li key={index}><strong>{entry.source}</strong> · {entry.parameter}: {JSON.stringify(entry.previous)} → {JSON.stringify(entry.next)} <small>{new Date(entry.changed_at).toLocaleString()}</small></li>)}</ol>:<p>Changes made in the constraint workbench are separately audited by the backend.</p>}</details>
  <footer className="ps-action-bar">
   <div><button className="ps-secondary" disabled={busy||!sessions.length} onClick={()=>loadConfiguration().catch(exc=>setError(exc.message))}>{sessions.length?'Load saved configuration':'No saved configuration'}</button><button className="ps-secondary" disabled={busy||!scenario} onClick={()=>createScenario().catch(exc=>setError(exc.message))}>Create scenario</button></div>
   <div><button className="ps-secondary" disabled={busy||!scenario} onClick={()=>validateConfiguration().catch(exc=>setError(exc.message))}>Validate</button><button className="ps-secondary" disabled={busy||!scenario} onClick={()=>saveConfiguration()}>{busy?'Working…':'Save configuration'}</button><button className="ps-primary" disabled={busy||!scenario} onClick={()=>validateAndRun()}>{busy?'Validating / Running…':'Validate & Run Solver'}</button></div>
  </footer>
 </section>;
}
