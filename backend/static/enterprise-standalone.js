import {ROUTES,NAV_GROUPS,getRoute,navigationTarget,routeInfo,t,esc,icon,formatNumber as n,formatDate,getLanguage,setLanguage,subscribeLanguage,translateDOM,storageGet,storageSet} from './enterprise-core.js';
import {mountWorkspace,workRoutes} from './workspace.js';
import {mountPlanningWorkspace} from './planning-workspaces.js';
import {renderOverview} from './enterprise-overview.js';
import {mountUtilityWorkspace} from './enterprise-utility.js';
import {mountCopilot} from './enterprise-copilot.js';
import {startExecution,waitForExecution} from './execution-client.js';
for(const name of ['enterprise-design','enterprise-static','enterprise-copilot','planning-workspaces','readiness','help-center']){if(!document.querySelector('link[data-ss-style="'+name+'"]')){const link=document.createElement('link');link.rel='stylesheet';link.href='/ui/'+name+'.css';link.dataset.ssStyle=name;document.head.append(link);}}
document.title='SupplySolver | Supply Chain Overview';
const layout=document.querySelector('.layout'),sidebar=layout.querySelector('aside'),main=layout.querySelector('main');
const parking=document.createDocumentFragment(),legacy={};
for(const id of ['overview','decision-lab','csv-upload','manage','simulate','market','before-after','network','steps','ai','plans','enterprise']){const node=document.getElementById(id);if(node){legacy[id]=node;parking.append(node);}}
document.body.classList.add('enterprise-shell','ss2-body');document.body.dataset.workspaceActive='false';document.body.dataset.readinessActive='false';
layout.classList.add('ss2-shell');sidebar.className='ss2-sidebar';main.className='ss2-main';
const header=document.createElement('header'),host=document.createElement('div'),drawer=document.createElement('div'),modal=document.createElement('div'),cpHost=document.createElement('div');
header.className='ss2-header';host.className='ss2-workspace';drawer.className='ss2-context-drawer';drawer.hidden=true;modal.className='ss2-modal-root';main.replaceChildren(header,host);document.body.append(drawer,modal,cpHost);
const state={ready:false,error:'',route:getRoute(),context:null,scenario:null,result:null,resultScenario:null,baseline:null,user:null,events:[],datasets:[],plans:[],readiness:null,stale:false,busy:false,started:0,studioMode:'ai',palette:false,profile:false,notifications:false,contextOpen:false,menuOpen:false,collapsed:storageGet('supplysolver-static-sidebar-collapsed',false),groups:storageGet('supplysolver-v2-nav-groups',['Control Tower','Planning Workspace']),theme:storageGet('supplysolver-v2-theme','light')};
const scrim=document.createElement('button');scrim.className='ss2-sidebar-scrim';scrim.hidden=true;scrim.setAttribute('aria-label',t('Close navigation'));scrim.onclick=()=>{state.menuOpen=false;renderNav();};document.body.append(scrim);
const call=(...args)=>window.SupplyAuth.request(...args),post=(path,body={})=>call(path,{method:'POST',body:JSON.stringify(body)});
const helpHost=document.createElement('section');helpHost.className='help-center-workspace';helpHost.dataset.noTranslate='true';helpHost.dataset.userContent='true';helpHost.lang='en';
const opHost=document.createElement('div'),wbHost=document.createElement('div'),utilityHost=document.createElement('div');wbHost.id='intelligent-workspace-root';
let help=null,helpPromise=null,contextualHelp=null;
const helpAssetBase=new URL('./help/',import.meta.url).href;
const helpModule=()=>import('./help-center.js');
helpModule().then(module=>{contextualHelp=module.mountContextualHelp({root:document.body,workspace:state.route,assetBase:helpAssetBase,onNavigate:navigate});}).catch(()=>{/* Help's dedicated workspace provides visible loading errors and retry. */});
let op=null,wb=null,utility=null,searchTimer=null,renderEpoch=0,progressTimer=null,wbScenario='',bootPromise=null,monitoredExecution='';
function current(){return {...state,workspace:state.route,plan_id:state.result?.plan_id||null};}
const copilot=mountCopilot({root:cpHost,call,getContext:current,onNavigate:navigate,onProposal:payload=>{
 if(payload.scenario_id&&payload.scenario_id!==state.context?.scenario_id){state.error=t('The planning context changed. Review the proposal in its original scenario.');render();return;}
 navigate('constraint-assistant');ensureWorkbench();wb.update({route:'constraint-assistant',scenarioId:state.context?.scenario_id,proposals:payload.proposals,explanation:payload.explanation});
},onRun:options=>execute(options)});
function navigate(id){const next=getRoute(id),target=navigationTarget(id);if(location.hash!=='#'+target){location.hash=target;return;}state.route=next;state.menuOpen=false;render();window.scrollTo({top:0,behavior:'instant'});}
async function bootstrap(){
 if(bootPromise)return bootPromise;
 bootPromise=(async()=>{try{const data=await call('/api/ui/bootstrap');Object.assign(state,{ready:true,context:data.context,scenario:data.scenario,user:data.user,events:data.events||[],datasets:data.datasets||[],readiness:data.readiness||null,stale:data.context.status==='outdated'});if(data.execution?.result&&data.context.status!=='outdated'){state.result=data.execution.result;state.resultScenario=data.execution.scenario||data.scenario;}window.SolverWorkspaceBridge?.setSource(data.scenario);if(data.context.language!==getLanguage())setLanguage(data.context.language);render();if(data.readiness?.active_execution_id)void monitorExecution(data.readiness.active_execution_id);}catch(e){state.error=e.message;state.ready=true;render();}finally{bootPromise=null;}})();return bootPromise;
}
async function event(data){try{await post('/api/ui/events',{type:data.type||'planning_saved',workspace:data.workspace||state.route,message:data.message||'',reference_id:data.reference_id||''});state.events=(await call('/api/ui/events')).events;renderHeader();}catch{/* Activity logging cannot replace planning evidence. */}}
async function contextChange(patch){
 if(patch.results_stale){state.stale=true;state.context.status='outdated';await event({type:'scenario_changed',message:'Planning constraints changed'});render();return;}
 const body={...patch,expected_version:state.context?.version};delete body.results_stale;
 const data=await call('/api/ui/context',{method:'PUT',body:JSON.stringify(body)});Object.assign(state,{context:data.context,scenario:data.scenario,stale:data.context.status==='outdated',result:null,resultScenario:null});window.SolverWorkspaceBridge?.setSource(data.scenario);render();return data;
}
async function loadDataset(id){
 const data=await post('/api/ui/datasets/'+encodeURIComponent(id)+'/load',{expected_version:state.context?.version});Object.assign(state,{context:data.context,scenario:data.scenario,result:null,resultScenario:null,stale:false});window.SolverWorkspaceBridge?.setSource(data.scenario);render();return data;
}
function applyExecutionResult(response){
 Object.assign(state,{context:response.context||state.context,scenario:response.context?.status==='outdated'?state.scenario:response.baseline||state.scenario,result:response.result,resultScenario:response.scenario,stale:response.context?.status==='outdated'});
 if(response.status!=='completed'||response.result?.status!=='optimal')state.error=response.error||response.result?.message||t(response.status==='infeasible'?'Infeasible':'Optimization failed');
 else if(Array.isArray(response.result.flows))window.SolverWorkspaceBridge?.onScenario(response.scenario,state.baseline||response.result,response.result);
}
async function monitorExecution(executionId){
 if(state.busy||monitoredExecution===executionId)return;
 monitoredExecution=executionId;state.busy=true;state.error='';state.started=performance.now();state.context.status='running';render();progressTimer=setInterval(renderHeader,1000);
 try{const response=await waitForExecution(call,executionId,renderHeader);applyExecutionResult(response);state.events=(await call('/api/ui/events')).events;state.readiness=await call('/api/ui/readiness');}
 catch(e){state.error=e.message;state.context.status='failed';}
 finally{state.busy=false;monitoredExecution='';clearInterval(progressTimer);render();}
}
async function execute({channel='one_click',instruction=''}={}){
 if(state.busy||!state.scenario)return {status:state.busy?'running':'failed',error:state.busy?t('Optimization is already running.'):t('Select a planning scenario before running.')};state.busy=true;state.error='';state.started=performance.now();state.context.status='running';render();progressTimer=setInterval(renderHeader,1000);
 try{const response=await startExecution(call,{scenario:state.scenario,policy:state.context.policy,expected_version:state.context.version,channel,instruction},execution=>{
 if(execution.status==='queued'||execution.status==='running'){state.readiness={...state.readiness,status:'EXECUTING',can_execute:false,active_execution_id:execution.execution_id};render();}
 else renderHeader();
 });
 applyExecutionResult(response);state.events=(await call('/api/ui/events')).events;state.readiness=await call('/api/ui/readiness');
 return response;
 }catch(e){state.error=e.message;state.context.status='failed';return {status:'failed',error:e.message};}
 finally{state.busy=false;clearInterval(progressTimer);render();}
}
function acceptScenario(scenario,before,result,meta){
 state.result=result;state.resultScenario=scenario;state.baseline=before?.status==='optimal'?before:state.baseline;state.stale=false;state.context.status=result.status==='optimal'?'completed':result.status;state.context.last_execution=new Date().toISOString();
 if(meta?.scenarioId&&meta.scenarioId!==state.context.scenario_id)void contextChange({scenario_id:meta.scenarioId});
 render();
}
function ensureWorkbench(){
 if(!wb){wbScenario=state.context.scenario_id;wb=mountWorkspace({root:wbHost,call,baseline:state.scenario,scenarioId:wbScenario,route:state.route,onNavigate:navigate,onScenario:acceptScenario,onPrompt:text=>{window.SolverWorkspaceBridge?.openPrompt(text);navigate('ai');},onContextChange:patch=>void contextChange(patch),onRun:()=>execute({channel:'one_click'})});}
}
function operations(){
 if(!op)op=mountPlanningWorkspace({root:opHost,call,route:state.route,context:state.context,scenario:state.scenario,result:state.result,baseline:state.baseline,plans:state.plans,onContextChange:contextChange,onScenario:acceptScenario,onNavigate:navigate,onOpenAI:text=>copilot.open(text),onEvent:event});
 else op.update({route:state.route,context:state.context,scenario:state.scenario,result:state.result,baseline:state.baseline,plans:state.plans});
 return opHost;
}
function renderNav(){
 const active=routeInfo(state.route);if(state.route==='help'&&!state.groups.includes(active.group))state.groups.push(active.group);document.body.dataset.sidebarCollapsed=String(state.collapsed);layout.classList.toggle('is-collapsed',state.collapsed);sidebar.classList.toggle('is-mobile-open',state.menuOpen);scrim.hidden=!state.menuOpen;document.body.dataset.theme=state.theme;
 sidebar.innerHTML='<a class="ss2-brand" href="#dashboard" aria-label="SupplySolver">'+icon('layers',23)+'<strong>SupplySolver</strong></a><button class="ss2-company" data-ss-action="context"><span>'+esc(state.context?.company||'SupplySolver')+'</span><small>'+esc(t('Synthetic Data'))+'</small></button><nav aria-label="'+esc(t('Primary navigation'))+'">'+['Plan & Optimize','Manage & Monitor'].map(section=>'<div class="ss2-nav-section"><span>'+esc(t(section))+'</span>'+NAV_GROUPS.filter(([,routes])=>routes[0].section===section).map(([group,routes])=>'<div class="ss2-nav-group"><button class="ss2-group-toggle" data-group="'+esc(group)+'" aria-expanded="'+state.groups.includes(group)+'" title="'+esc(t(group))+'">'+icon(routes[0].icon,17)+'<span>'+esc(t(group))+'</span><b>⌄</b></button><div class="ss2-nav-items" '+(!state.groups.includes(group)&&!state.collapsed?'hidden':'')+'>'+routes.map(route=>'<a href="#'+route.id+'" title="'+esc(t(route.label))+'" '+(route.id===state.route?'aria-current="page"':'')+'>'+icon(route.icon,17)+'<span>'+esc(t(route.label))+'</span></a>').join('')+'</div></div>').join('')+'</div>').join('')+'</nav><div class="ss2-sidebar-bottom"><button data-ss-action="profile" class="ss2-user"><span class="ss2-avatar">'+esc((state.user?.display_name||'SS').split(/[ .]+/).map(x=>x[0]).slice(0,2).join(''))+'</span><span><strong>'+esc(state.user?.display_name||'SupplySolver')+'</strong><small>'+esc(t(state.user?.is_admin?'Administrator':'Planner'))+'</small></span></button><button data-ss-action="collapse" title="'+esc(t(state.collapsed?'Expand':'Collapse'))+'" aria-label="'+esc(t(state.collapsed?'Expand':'Collapse'))+'">'+icon('menu',18)+'</button></div>';
 sidebar.querySelectorAll('[data-group]').forEach(button=>button.onclick=()=>{const group=button.dataset.group;state.groups=state.groups.includes(group)?state.groups.filter(v=>v!==group):[...state.groups,group];storageSet('supplysolver-v2-nav-groups',state.groups);renderNav();});
 bindActions(sidebar);
}
function renderHeader(){
 const route=routeInfo(state.route),ctx=state.context||{};
 header.innerHTML='<button class="ss2-menu" data-ss-action="menu" aria-label="'+esc(t('Toggle navigation'))+'">'+icon('menu')+'</button><div class="ss2-breadcrumb"><span>'+esc(t(route.group))+'</span><b>/</b><strong>'+esc(t(route.label))+'</strong></div><button class="ss2-header-context" data-ss-action="context"><strong>'+esc(ctx.dataset_name||state.datasets.find(dataset=>dataset.id===ctx.dataset_id)?.name||ctx.dataset_id||t('Planning Context'))+'</strong><span>'+esc(n(ctx.horizon||state.scenario?.periods||0))+' '+esc(t('Weeks'))+' · '+esc(t(ctx.status||'Not Run'))+'</span></button><div class="ss2-header-tools"><button data-ss-action="help" aria-label="'+esc(t('Help'))+'" title="'+esc(t('Help'))+'">'+icon('help')+'</button><button data-ss-action="search" aria-label="'+esc(t('Search'))+'" title="Ctrl+K">'+icon('search')+'</button><button data-ss-action="notifications" aria-label="'+esc(t('Notifications'))+'">'+icon('bell')+'<span class="ss2-count">'+state.events.length+'</span></button><button class="ss2-ai-button" data-ss-action="copilot" aria-label="'+esc(t('Ask AI Copilot'))+'">'+icon('sparkles')+'<span>'+esc(t('AI Copilot'))+'</span></button><button data-ss-action="profile" class="ss2-avatar" aria-label="'+esc(t('Profile'))+'">'+esc((state.user?.display_name||'SS').split(/[ .]+/).map(x=>x[0]).slice(0,2).join(''))+'</button></div>'+(state.busy?'<div class="ss2-execution-status" role="status">'+esc(t('Running'))+' · '+Math.floor((performance.now()-state.started)/1000)+' s</div>':'');
 bindActions(header);
}
function renderPlanningStudio(){
 const studio=document.createElement('section');studio.className='panel ss2-planning-studio';
 const context=state.context||{},dataset=state.datasets.find(item=>item.id===context.dataset_id);
 studio.innerHTML='<div class="ss2-page-heading"><div><span>Planning Workspace</span><h1>Planning Studio</h1><p>AI-assisted and manual modes share this active planning context and solver.</p></div><a href="#help?chapter=running-solver&section=standard-and-ai-run">Planning Studio Help</a></div><div class="ss2-kpi-grid"><article><small>Dataset</small><strong>'+esc(dataset?.name||context.dataset_id||'Not selected')+'</strong></article><article><small>Scenario</small><strong>'+esc(context.scenario_id||'Default scenario')+'</strong></article><article><small>Horizon</small><strong>'+esc(context.horizon||state.scenario?.periods||'—')+' weeks</strong></article><article><small>Configuration / solver status</small><strong>v'+esc(context.version||1)+' · '+esc(t(context.status||'not_executed'))+'</strong></article></div><div class="ss2-studio-tabs" role="tablist"><button type="button" data-studio-mode="ai" aria-selected="'+(state.studioMode==='ai')+'">AI-Assisted Planning</button><button type="button" data-studio-mode="manual" aria-selected="'+(state.studioMode==='manual')+'">Manual Planning</button></div><div class="ss2-studio-content"></div><div class="ss2-actions"><button type="button" class="ss2-primary" data-ss-action="run" '+(state.busy?'disabled':'')+'>Validate &amp; Run Solver</button></div>';
 const content=studio.querySelector('.ss2-studio-content');
 ensureWorkbench();
 if(state.studioMode==='ai'){
  if(legacy.ai){const ai=document.createElement('div');ai.className='ss2-studio-ai-planner';ai.append(legacy.ai);content.append(ai);window.SolverWorkspaceBridge?.setSource(state.scenario);}
  const assistant=document.createElement('section');assistant.className='panel';assistant.innerHTML='<h2>AI Constraint Assistant</h2><p>Review and confirm proposals before they change this scenario.</p>';assistant.append(wbHost);content.append(assistant);
  wb.update({route:'constraint-assistant',baseline:state.scenario,scenarioId:context.scenario_id,context});
 }else{
  const summary=document.createElement('section');summary.className='panel';summary.innerHTML='<h2>Manual Planning</h2><p>Configure the planning horizon, selected plants and optimization strategy from the shared Planning Context control above. The constraint builder below is deterministic and does not call an LLM.</p><p><strong>Only supported mathematical constraints can be added.</strong> Weekly horizon: '+esc(state.scenario.periods)+' · objective: '+esc(t(context.policy||'balanced'))+'</p>';content.append(summary);
  content.append(wbHost);
  wb.update({route:'constraint-builder',baseline:state.scenario,scenarioId:context.scenario_id,context});
 }
 studio.querySelectorAll('[data-studio-mode]').forEach(button=>button.onclick=()=>{state.studioMode=button.dataset.studioMode;render();});
 return studio;
}
function renderHelp(){
 host.append(helpHost);
 if(help){help.update();return;}
 if(helpPromise)return;
 helpHost.replaceChildren();
 const loading=document.createElement('p');loading.setAttribute('role','status');loading.textContent='Loading the local Help Center…';helpHost.append(loading);
 helpPromise=helpModule().then(module=>{
  help=module.mountHelpCenter({root:helpHost,assetBase:helpAssetBase,onNavigate:navigate,call});
 }).catch(error=>{
  helpHost.replaceChildren();const heading=document.createElement('h1'),message=document.createElement('p'),retry=document.createElement('button');
  heading.textContent='Help Center';message.setAttribute('role','alert');message.textContent='The local manual could not be loaded. '+error.message;
  retry.type='button';retry.textContent='Retry';retry.onclick=()=>{helpPromise=null;renderHelp();};helpHost.append(heading,message,retry);
 });
}
function render(){
 if(!state.ready&&state.route!=='help')return;renderEpoch++;renderNav();renderHeader();contextualHelp?.update({workspace:state.route});const context=state.context;
 host.replaceChildren();if(state.route==='help'){renderHelp();return;}if(state.error){const alert=document.createElement('div');alert.className='ss2-error';alert.role='alert';alert.textContent=state.error;host.append(alert);}if(!context||!state.scenario){host.insertAdjacentHTML('beforeend','<section class="panel ss2-empty"><h1>'+esc(t('No Data Available'))+'</h1><button data-ss-action="retry" class="ss2-primary">'+esc(t('Retry'))+'</button></section>');bindActions(host);return;}
 const route=state.route;
 if(['dashboard','alerts'].includes(route)){const container=document.createElement('div');container.innerHTML=renderOverview({scenario:state.resultScenario||state.scenario,result:state.result,baseline:state.baseline,context,events:state.events,stale:state.stale,readiness:state.readiness,busy:state.busy});host.append(container);}
 else if(workRoutes.includes(route)){ensureWorkbench();host.append(wbHost);wb.update({route,baseline:state.scenario,scenarioId:context.scenario_id});}
 else if(['planning','decisions','decision-lab','data-import','data-quality','sample-data','master-data','before-after','objectives','analytics','solver-steps'].includes(route)){host.append(operations());}
 else if(route==='planning-studio'){host.append(renderPlanningStudio());}
 else if(['scenarios','approvals','reports','administration','readiness'].includes(route)){host.append(utilityHost);if(!utility)utility=mountUtilityWorkspace({root:utilityHost,call,getState:current,onContextChange:contextChange,onSelectPlan:async plan=>{state.result=plan.result;state.resultScenario=plan.scenario;state.stale=false;state.context.status='completed';state.context.last_execution=plan.created_at;},onEvent:event,onNavigate:navigate});utility.update(route);}
 else if(route==='ai'){host.append(legacy.ai);window.SolverWorkspaceBridge?.setSource(state.scenario);}
 else if(route==='network'){host.innerHTML+='<div class="ss2-page-heading"><h1>'+esc(t('Supply Chain Network'))+'</h1></div>';if(Array.isArray(state.result?.flows)){host.append(legacy.network);window.SolverWorkspaceBridge?.onScenario(state.resultScenario||state.scenario,state.baseline||state.result,state.result);}else host.insertAdjacentHTML('beforeend','<section class="panel"><p>'+esc(t('Shipment flow details are not included in the saved execution record.'))+'</p></section>');}
 bindActions(host);copilot.update();if(state.contextOpen)renderContext();if(state.profile||state.notifications||state.palette)renderModal();
}
async function renderContext(){
 state.contextOpen=true;drawer.hidden=false;const ctx=state.context,source=state.scenario;
 drawer.innerHTML='<div class="ss2-drawer-head"><h2>'+esc(t('Planning Context'))+'</h2><button data-ss-action="context-close" aria-label="'+esc(t('Close'))+'">'+icon('close')+'</button></div><form><label>'+esc(t('Company'))+'<input value="'+esc(ctx.company)+'" disabled></label><label>'+esc(t('Industry'))+'<input value="'+esc(ctx.industry)+'" disabled></label><label>'+esc(t('Dataset'))+'<select name="dataset">'+state.datasets.map(dataset=>'<option value="'+esc(dataset.id)+'" '+(ctx.dataset_id===dataset.id?'selected':'')+' '+(!dataset.solver_ready?'disabled':'')+'>'+esc(dataset.name)+(!dataset.solver_ready?' — '+esc(t('Reference Only')):'')+'</option>').join('')+'</select></label><label>'+esc(t('Planning Horizon'))+'<input name="horizon" type="number" min="1" max="'+(ctx.dataset_id==='master-data-test'?8:52)+'" value="'+ctx.horizon+'"></label><label>'+esc(t('Optimization Objective'))+'<select name="policy">'+['balanced','service_first','cost_first'].map(value=>'<option value="'+value+'" '+(ctx.policy===value?'selected':'')+'>'+esc(t(value.replaceAll('_',' ')))+'</option>').join('')+'</select></label><p class="ss2-muted">'+esc(t('Weekly planning only. Plant selection is a display filter.'))+'</p><fieldset><legend>'+esc(t('Selected Plants'))+'</legend>'+Object.keys(source.plants).map(id=>'<label class="ss2-check"><input name="plant" type="checkbox" value="'+esc(id)+'" '+(ctx.selected_plants?.includes(id)?'checked':'')+'>'+esc(id)+'</label>').join('')+'</fieldset><p>'+esc(t('Last Execution'))+': '+esc(formatDate(ctx.last_execution))+'</p><button class="ss2-primary" type="submit">'+esc(t('Apply Changes'))+'</button></form>';
 bindActions(drawer);drawer.querySelector('form').onsubmit=async e=>{e.preventDefault();const form=e.currentTarget,dataset=form.elements.namedItem('dataset').value,horizon=Number(form.elements.namedItem('horizon').value),policy=form.elements.namedItem('policy').value,selected_plants=[...form.querySelectorAll('[name=plant]:checked')].map(node=>node.value);if((dataset!==ctx.dataset_id||horizon!==ctx.horizon)&&!window.confirm(t('Change the planning context? Unsaved inputs remain in the previous session.')))return;try{if(dataset!==ctx.dataset_id)await loadDataset(dataset);await contextChange({horizon,policy,selected_plants});state.contextOpen=false;drawer.hidden=true;render();}catch(error){state.error=error.message;render();}};
 drawer.querySelector('input,button')?.focus();
}
function renderModal(){
 modal.innerHTML='<div class="ss2-modal-backdrop"><section class="ss2-modal" role="dialog" aria-modal="true" aria-label="'+esc(t(state.palette?'Search':state.profile?'Profile':'Notifications'))+'"><div class="ss2-drawer-head"><h2>'+esc(t(state.palette?'Search':state.profile?'Profile':'Notifications'))+'</h2><button data-ss-action="modal-close" aria-label="'+esc(t('Close'))+'">'+icon('close')+'</button></div><div class="ss2-modal-content"></div></section></div>';
 const content=modal.querySelector('.ss2-modal-content');if(state.profile){content.innerHTML='<p><strong>'+esc(state.user?.display_name)+'</strong><br>'+esc(state.user?.username)+'</p><label>'+esc(t('Language'))+'<select data-language><option value="en">English</option><option value="es">Español</option><option value="ca">Català</option></select></label><label>'+esc(t('Theme'))+'<select data-theme><option value="light">'+esc(t('Light'))+'</option><option value="dark">'+esc(t('Dark'))+'</option></select></label><button data-ss-action="settings" class="ss2-secondary">'+esc(t('Preferences'))+'</button><button data-ss-action="logout" class="ss2-danger">'+esc(t('Sign Out'))+'</button>';content.querySelector('[data-language]').value=getLanguage();content.querySelector('[data-language]').onchange=e=>{setLanguage(e.target.value);void contextChange({language:e.target.value});};content.querySelector('[data-theme]').value=state.theme;content.querySelector('[data-theme]').onchange=e=>{state.theme=e.target.value;storageSet('supplysolver-v2-theme',state.theme);render();};}
 else if(state.notifications)content.innerHTML=state.events.length?state.events.slice(0,20).map(event=>'<article class="ss2-activity"><div><strong>'+esc(event.message||event.type)+'</strong><small>'+esc(formatDate(event.created_at))+'</small></div></article>').join(''):'<p>'+esc(t('No Notifications'))+'</p>';
 else{content.innerHTML='<input data-command-search autofocus placeholder="'+esc(t('Search workspaces and planning records'))+'" aria-label="'+esc(t('Search'))+'"><div data-command-results>'+commandResults('')+'</div>';const input=content.querySelector('input');input.oninput=()=>{clearTimeout(searchTimer);searchTimer=setTimeout(async()=>{let server=[];try{server=(await call('/api/ui/search?q='+encodeURIComponent(input.value))).items||[];}catch{}content.querySelector('[data-command-results]').innerHTML=commandResults(input.value,server);bindActions(content);},180);};setTimeout(()=>input.focus(),0);}
 bindActions(modal);
}
function commandResults(query,records=[]){const filtered=ROUTES.filter(route=>t(route.label).toLowerCase().includes(query.toLowerCase()));return '<div class="ss2-command-list">'+filtered.map(route=>'<button data-ss-nav="'+route.id+'">'+icon(route.icon)+' '+esc(t(route.label))+'</button>').join('')+records.slice(0,15).map(row=>'<button data-ss-nav="'+getRoute(row.route||row.workspace||'master-data')+'"><strong>'+esc(row.title||row.label)+'</strong><small>'+esc(row.type||'')+'</small></button>').join('')+'</div>';}
function bindActions(container){container.querySelectorAll('[data-ss-nav]').forEach(node=>node.onclick=()=>{state.profile=state.notifications=state.palette=false;modal.replaceChildren();navigate(node.dataset.ssNav);});container.querySelectorAll('[data-ss-action]').forEach(node=>node.onclick=()=>{const action=node.dataset.ssAction;if(action==='help')navigate('help');if(action==='run')void execute();if(action==='retry')void bootstrap();if(action==='context')void renderContext();if(action==='context-close'){state.contextOpen=false;drawer.hidden=true;}if(action==='copilot')void copilot.open();if(action==='profile'||action==='search'||action==='notifications'){state.profile=action==='profile';state.palette=action==='search';state.notifications=action==='notifications';renderModal();}if(action==='modal-close'){state.profile=state.palette=state.notifications=false;modal.replaceChildren();}if(action==='collapse'){state.collapsed=!state.collapsed;storageSet('supplysolver-static-sidebar-collapsed',state.collapsed);renderNav();}if(action==='menu'){state.menuOpen=!state.menuOpen;renderNav();}if(action==='settings'){modal.replaceChildren();state.profile=false;navigate('administration');}if(action==='logout')document.getElementById('sa-session')?.querySelector('button')?.click();});}
window.addEventListener('hashchange',()=>{state.route=getRoute();state.menuOpen=false;const group=routeInfo(state.route).group;if(!state.groups.includes(group))state.groups.push(group);render();window.scrollTo({top:0,behavior:'instant'});});
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();state.palette=true;state.profile=state.notifications=false;renderModal();}if(e.key==='Escape'){state.profile=state.notifications=state.palette=state.contextOpen=state.menuOpen=false;modal.replaceChildren();drawer.hidden=true;renderNav();}if(e.key==='Tab'&&modal.querySelector('[role=dialog]')){const focusable=[...modal.querySelectorAll('button,input,select,a')].filter(el=>el.offsetParent);if(focusable.length){const first=focusable[0],last=focusable.at(-1);if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus();}else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}}}});
window.addEventListener('solver-workspace-ready',()=>void bootstrap());
window.addEventListener('supplysolver-result',e=>{if(state.busy)return;state.result=e.detail.result;state.resultScenario=e.detail.scenario;state.baseline=e.detail.before;state.stale=false;state.context.status='completed';renderHeader();});
subscribeLanguage(()=>render());translateDOM(document.body);
if(state.route==='help')render();
if(document.documentElement.dataset.authState==='authenticated'&&window.SolverWorkspaceBridge?.getBaseline())void bootstrap();
window.SupplySolverUI={navigate,execute,getState:current,openCopilot:text=>copilot.open(text),refresh:bootstrap};
