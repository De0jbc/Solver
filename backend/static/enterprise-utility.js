import {t,esc,icon,formatNumber as n,formatDate,translateDOM} from './enterprise-core.js';
export function mountUtilityWorkspace({root,call,getState,onContextChange,onSelectPlan,onEvent,onNavigate}){
 let route='',busy=false,error='',data=null,provider='offline',reports=[],disposed=false,revision=0,disconnect=()=>{};
 const post=(path,body={})=>call(path,{method:'POST',body:JSON.stringify(body)});
 async function load(next){route=next;const current=++revision;busy=true;error='';render();try{
  if(route==='approvals')data={plans:await call('/plans'),events:await call('/events')};
  else if(route==='scenarios')data={plans:await call('/plans'),scenarios:(await call('/api/constraints/scenarios')).scenarios};
  else if(route==='administration')data={settings:await call('/api/ui/settings'),providers:await call('/api/ai/providers'),context:getState().context};
  else if(route==='readiness')data=await call('/implementation/readiness');
  else if(route==='reports')data={events:(await call('/api/ui/events')).events.filter(row=>row.type==='report_generated')};
 }catch(e){if(current===revision)error=e.message;}finally{if(!disposed&&current===revision){busy=false;render();}}}
 function button(action,label,id='',kind='secondary'){return '<button class="ss2-'+kind+'" data-util="'+action+'" data-id="'+esc(id)+'">'+esc(t(label))+'</button>';}
 function table(headers,rows){return '<div class="ss2-table-scroll"><table><thead><tr>'+headers.map(label=>'<th>'+esc(t(label))+'</th>').join('')+'</tr></thead><tbody>'+rows.map(cells=>'<tr>'+cells.map(cell=>'<td>'+cell+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';}
 function render(){
  if(disposed)return;disconnect();const state=getState(),ctx=state.context||{};let content='';
  const labels={approvals:'Plan Approvals',scenarios:'Active Scenarios',administration:'Workspace Settings',readiness:'Implementation Readiness',reports:'Report Center'};
  content='<div class="ss2-page-heading"><div><span class="ss2-eyebrow">'+esc(t(route==='administration'||route==='readiness'?'Administration':'Workspace'))+'</span><h1>'+esc(t(labels[route]||route))+'</h1></div>'+button('reload','Refresh')+'</div>';
  if(error)content+='<div role="alert" class="ss2-error">'+esc(error)+'</div>';
  if(busy)content+='<p role="status">'+esc(t('Loading'))+'…</p>';
  if(route==='approvals'&&data){
   content+='<p class="ss2-notice">'+esc(t('Demo workflow: publication is simulated.'))+'</p><section class="panel ss2-panel">'+table(['Plan','Status','Objective','Last Execution','Actions'],(data.plans||[]).map(plan=>[esc(plan.id.slice(0,8)),esc(t(plan.status)),esc(t(plan.policy.replaceAll('_',' '))),esc(formatDate(plan.created_at)),button('view-plan','View',plan.id)+(plan.status==='DRAFT'?button('approve','Approve',plan.id,'primary'):plan.status==='APPROVED'?button('publish','Mock Publication',plan.id):'')]))+'</section><section class="panel ss2-panel"><h2>'+esc(t('Approval History'))+'</h2>'+table(['Event','Plan','Date'],(data.events||[]).filter(event=>event.type!=='SOLVED').slice(0,30).map(event=>[esc(t(event.type)),esc(event.plan_id.slice(0,8)),esc(formatDate(event.created_at))]))+'</section>';
  }
  if(route==='scenarios'&&data){
   content+='<div class="ss2-actions">'+button('planning','Start Planning','','primary')+button('compare','Compare Scenarios')+button('new-scenario','Create Scenario')+'</div><section class="panel ss2-panel"><h2>'+esc(t('Saved Planning Scenarios'))+'</h2>'+table(['Scenario','Version','Actions'],(data.scenarios||[]).map(row=>[esc(row.name),esc(row.version),button('scenario','Select',row.id)]))+'</section><section class="panel ss2-panel"><h2>'+esc(t('Executed Plans'))+'</h2>'+table(['Plan','Status','Objective','Date','Actions'],(data.plans||[]).map(plan=>[esc(plan.id.slice(0,8)),esc(t(plan.status)),esc(t(plan.policy.replaceAll('_',' '))),esc(formatDate(plan.created_at)),button('view-plan','View',plan.id)]))+'</section>';
  }
  if(route==='reports'){
   const available=state.result?.status==='optimal'&&!state.stale;
   content+='<section class="panel ss2-panel"><h2>'+esc(t('Generate Report'))+'</h2><p>'+esc(t(available?'Generate a report from the executed input snapshot.':'Run optimization before generating a report.'))+'</p><label>'+esc(t('Provider'))+'<select data-report-provider><option value="offline" '+(provider==='offline'?'selected':'')+'>Offline</option><option value="auto" '+(provider==='auto'?'selected':'')+'>'+esc(t('Configured Provider'))+'</option></select></label><button class="ss2-primary" data-util="report" '+(!available||busy?'disabled':'')+'>'+esc(t('Generate PowerPoint'))+'</button></section><section class="panel ss2-panel"><h2>'+esc(t('Generated Reports'))+'</h2>'+(reports.length?table(['File','Date','Actions'],reports.map((report,i)=>[esc(report.presentation.filename),esc(formatDate(report.created_at)),button('download','Download',String(i))])):'<p>'+esc(t('No reports generated in this session.'))+'</p>')+'</section>';
   if(data?.events?.length)content+='<section class="panel ss2-panel"><h2>'+esc(t('Recent Activity'))+'</h2>'+data.events.slice(0,10).map(event=>'<p>'+esc(event.message)+' · '+esc(formatDate(event.created_at))+'</p>').join('')+'</section>';
  }
  if(route==='readiness'&&data){
   const sum=data.summary;content+='<div class="ss2-kpis">'+[['Requirements',sum.total],['Technical Readiness',sum.technical_readiness_percent+'%'],['Business Readiness',sum.business_readiness_percent+'%']].map(([label,value])=>'<article class="ss2-kpi"><span>'+esc(t(label))+'</span><strong>'+esc(value)+'</strong></article>').join('')+'</div><p class="ss2-notice">'+esc(t('Food safety rules are not validated for operational publication.'))+'</p><section class="panel ss2-panel">'+table(['ID','Priority','Requirement','Status','Mathematical Support','Business Validation'],data.requirements.map(row=>[esc(row.requirement_id),esc(row.priority),esc(row.requirement_description),esc(t(row.implementation_status.replaceAll('_',' '))),esc(t(row.mathematical_implementation_status.replaceAll('_',' '))),esc(t(row.business_validation_status.replaceAll('_',' ')))]))+'</section>';
  }
  if(route==='administration'&&data){
   const config=data.settings,admin=config.can_edit;
   content+='<section class="panel ss2-panel"><h2>'+esc(t('Company Configuration'))+'</h2><form data-settings><fieldset '+(!admin?'disabled':'')+'><div class="ss2-form-grid"><label>'+esc(t('Company'))+'<input name="company" maxlength="120" value="'+esc(config.company)+'"></label><label>'+esc(t('Industry'))+'<input name="industry" maxlength="100" value="'+esc(config.industry)+'"></label></div><button class="ss2-primary" type="submit">'+esc(t('Save Changes'))+'</button></fieldset></form>'+(!admin?'<p>'+esc(t('Administrator permission required.'))+'</p>':'')+'</section><section class="panel ss2-panel"><h2>'+esc(t('AI Provider Settings'))+'</h2><p>'+esc(data.providers.active_provider)+' · '+esc(data.providers.model)+'</p><div class="ss2-actions">'+(data.providers.providers||[]).map(item=>'<button class="ss2-secondary" data-util="provider" data-id="'+esc(item.provider)+'" '+(!data.providers.can_select_provider||!item.configured?'disabled':'')+'>'+esc(item.provider)+' · '+esc(t(item.connection_status.replaceAll('_',' ')))+'</button>').join('')+button('health','Check Connection')+'</div></section><section class="panel ss2-panel"><h2>'+esc(t('User Management'))+'</h2><p>'+esc(t('Accounts are maintained with the existing server administrator utility.'))+'</p><code>python backend/manage_users.py</code><p>'+esc(t('No browser role editor is implemented.'))+'</p></section><section class="panel ss2-panel"><h2>'+esc(t('Solver Settings'))+'</h2><p>'+esc(t('Weekly planning; existing LP/MILP engine; no cancellation or fabricated progress.'))+'</p>'+button('readiness','Implementation Readiness')+button('diagnostics','Solver Diagnostics')+'</section>';
  }
  root.innerHTML=content;disconnect=translateDOM(root);bind();
 }
 async function action(name,id){
  if(name==='planning')return onNavigate('planning');if(name==='compare')return onNavigate('before-after');if(name==='readiness')return onNavigate('readiness');if(name==='diagnostics')return onNavigate('solver-steps');
  if(name==='reload')return load(route);if(name==='download')return download(reports[Number(id)]);
  if(busy)return;busy=true;error='';render();try{
   if(name==='scenario'){await onContextChange({scenario_id:id});onNavigate('dashboard');}
   if(name==='view-plan'){const saved=await call('/plans/'+encodeURIComponent(id));await onSelectPlan(saved);onNavigate('dashboard');}
   if(name==='new-scenario'){const result=await post('/api/constraints/scenarios',{name:'Planning scenario',baseline:getState().scenario,constraint_ids:[]});await onContextChange({scenario_id:result.id});onNavigate('planning');}
   if(name==='approve'||name==='publish'){await call('/plans/'+encodeURIComponent(id)+'/'+name,{method:'POST',headers:{'x-demo-role':name==='approve'?'approver':'publisher'}});await onEvent?.({type:'approval_requested',message:name==='approve'?'Demo plan approval completed':'Mock publication completed',workspace:'approvals',reference_id:id});await load('approvals');}
   if(name==='provider'){await call('/api/ai/providers',{method:'PUT',body:JSON.stringify({provider:id})});await load('administration');}
   if(name==='health'){const result=await call('/api/ai/health');data.providers=result;render();}
   if(name==='report'){const state=getState(),body={baseline:state.resultScenario||state.scenario,decisions:[],policy:state.result.policy||state.context.policy,format:'pptx',provider,use_llm:provider!=='offline'};const generated=await post('/reports/scenario',body);generated.created_at=new Date().toISOString();reports.unshift(generated);download(generated);await onEvent?.({type:'report_generated',message:generated.presentation.filename,workspace:'reports'});}
  }catch(e){error=e.message;}finally{busy=false;if(!disposed)render();}
 }
 function download(report){const file=report?.presentation;if(!file)return;const bytes=Uint8Array.from(atob(file.content_base64),c=>c.charCodeAt(0)),url=URL.createObjectURL(new Blob([bytes],{type:file.mime_type})),a=document.createElement('a');a.href=url;a.download=file.filename;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);}
 function bind(){
  root.querySelectorAll('[data-util]').forEach(button=>button.onclick=()=>void action(button.dataset.util,button.dataset.id));
  root.querySelector('[data-report-provider]')?.addEventListener('change',e=>provider=e.target.value);
  root.querySelector('[data-settings]')?.addEventListener('submit',async e=>{e.preventDefault();const form=e.currentTarget,body={company:form.elements.company.value,industry:form.elements.industry.value,expected_version:data.settings.version};try{await call('/api/ui/settings',{method:'PUT',body:JSON.stringify(body)});await load('administration');}catch(error){root.querySelector('[data-settings]').insertAdjacentHTML('beforeend','<p role="alert">'+esc(error.message)+'</p>');}});
 }
 return {update(next){if(route!==next)void load(next);else render();},destroy(){disposed=true;revision++;disconnect();root.replaceChildren();}};
}
