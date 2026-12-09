/* Shared business workbench for React and the standalone FastAPI UI. */
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pretty = value => JSON.stringify(value,null,2);
const human = value => String(value??'').replaceAll('_',' ').toLowerCase().replace(/^./,c=>c.toUpperCase());
const clone = value => structuredClone(value);
const uid = () => crypto.randomUUID();
const fmt = value => Number.isFinite(Number(value)) ? Number(value).toLocaleString('en-GB',{maximumFractionDigits:2}) : String(value??'—');
const categories = [
 ['PRODUCTION_CAPACITY','Production Capacity','factory','Adjust how much a plant can produce.'],
 ['MATERIAL_AVAILABILITY','Material Availability','package','Manage available materials and components.'],
 ['INVENTORY','Inventory','boxes','Set inventory limits at distribution centres.'],
 ['SAFETY_STOCK','Safety Stock','shield','Protect stock for future demand.'],
 ['WAREHOUSE_CAPACITY','Warehouse Capacity','warehouse','Limit storage at distribution centres.'],
 ['TRANSPORTATION_CAPACITY','Transportation Capacity','truck','Adjust capacity on existing routes.'],
 ['TRANSPORTATION_LEAD_TIME','Transportation Lead Time','clock','Change how long shipments take.'],
 ['PRODUCTION_LEAD_TIME','Production Lead Time','clock','Control production timing.'],
 ['DEMAND','Demand','chart','Adjust forecast demand by market and SKU.'],
 ['SOURCING','Sourcing','route','Restrict supply on existing routes.'],
 ['SERVICE_LEVEL','Service Level','heart','Set a minimum customer fill rate.'],
 ['PRODUCTION_CALENDAR','Production Calendar','calendar','Manage plant availability by week.'],
 ['FROZEN_HORIZON','Frozen Horizon','lock','Keep decisions fixed during a period.'],
 ['BUDGET','Budget','euro','Limit total physical planning costs.'],
 ['SUSTAINABILITY','Sustainability','leaf','Set environmental targets.']
];
const symbol={factory:'⚙',package:'▣',boxes:'▦',shield:'◇',warehouse:'⌂',truck:'↗',clock:'◷',chart:'▥',route:'⇄',heart:'♡',calendar:'▦',lock:'▣',euro:'€',leaf:'♧'};
const operations={CLOSE:'Close or disable',INCREASE_PERCENT:'Increase by percentage',REDUCE_PERCENT:'Reduce by percentage',SET_MAXIMUM:'Set maximum value',SET_MINIMUM:'Set minimum value',SET_EXACT:'Set exact value',DISABLE:'Close or disable',RESTRICT_SOURCING:'Restrict sourcing',PRIORITIZE:'Prioritize',FREEZE:'Freeze',RESTORE_BASELINE:'Restore baseline'};
const paramTypes=['TEXT','NUMBER','PERCENTAGE','BOOLEAN','DATE','PLANNING_PERIOD','PLANT','MARKET','SKU','DISTRIBUTION_CENTRE','TRANSPORTATION_LANE','CUSTOMER'];
const workRoutes=['constraint-builder','constraint-assistant','constraints','constraint-violations','prompt-catalogue','prompt-management','prompt-playground'];
export {workRoutes};
export function mountWorkspace(options){
 const {root,call}=options;
 let route=options.route||workRoutes[0],baseline=options.baseline,disposed=false,sequence=0;
 const state={loading:true,busy:false,error:'',notice:'',capabilities:null,master:null,providers:null,health:null,users:[],constraints:[],scenarios:[],prompts:[],dashboard:{},promptOptions:{},scenarioId:options.scenarioId||options.context?.scenario_id||'',policy:options.context?.policy||'balanced',sourceScenarioId:'',scenarioName:'Constraint scenario',step:0,draft:null,preview:null,proposals:[],clarifications:[],conversation:[],question:'',provider:'auto',assistantResult:null,prompt:null,selectedPrompt:null,parameters:{},testResult:null,promptView:'all',search:'',category:'',sort:'updated',selectedPrompts:new Set(),dialog:null,importData:null,versions:[],shares:[],run:null};
 const scenarioDrafts=new Map();
 const post=(path,body={})=>call(path,{method:'POST',body:JSON.stringify(body)});
 const put=(path,body)=>call(path,{method:'PUT',body:JSON.stringify(body)});
 const del=path=>call(path,{method:'DELETE'});
 const act=(name,label,extra='',kind='')=>'<button type="button" class="'+kind+'" data-action="'+name+'" '+extra+'>'+label+'</button>';
 const option=(value,label,current)=>'<option value="'+esc(value)+'" '+(String(current)===String(value)?'selected':'')+'>'+esc(label)+'</option>';
 const select=(name,values,current,attrs='')=>'<select name="'+name+'" '+attrs+'>'+values.map(v=>Array.isArray(v)?option(v[0],v[1],current):option(v,human(v),current)).join('')+'</select>';
 const field=(label,input)=>'<label class="wb-field"><span>'+esc(label)+'</span>'+input+'</label>';
 const input=(name,value,type='text',attrs='')=>'<input name="'+name+'" type="'+type+'" value="'+esc(value)+'" '+attrs+'>';
 const textarea=(name,value,rows=4)=>'<textarea name="'+name+'" rows="'+rows+'">'+esc(value)+'</textarea>';
 function navigate(next){route=next;options.onNavigate?.(next);render();void refresh();}
 function catInfo(id){const c=state.capabilities?.categories;return Array.isArray(c)?c.find(x=>(typeof x==='string'?x:x.category||x.id).toUpperCase()===id):c?.[id]||c?.[id.toLowerCase()];}
 function supported(id){const c=catInfo(id);return !!c&&(typeof c==='string'||c.supported!==false);}
 function entityMap(){return state.capabilities?.entities||state.master?.entities||state.master||{};}
 function valuesFor(type){
  const key={PLANT:'plants',MARKET:'markets',SKU:'skus',DISTRIBUTION_CENTRE:'dcs',DISTRIBUTION_CENTER:'dcs',DC:'dcs',TRANSPORTATION_LANE:'lanes',LANE:'lanes',COMPONENT:'components',COUNTRY:'countries',PRODUCT_CATEGORY:'product_categories',CUSTOMER:'customers'}[type]||type.toLowerCase();
  const singular={plants:'plant',markets:'market',skus:'sku',dcs:'dc',components:'component'}[key]||key;let vals=entityMap()[key]||entityMap()[singular]||state.promptOptions?.master_data?.[key]||state.promptOptions?.master_data?.[singular];if(!vals&&key==='lanes')vals=[...(entityMap().inbound_lane||[]),...(entityMap().outbound_lane||[])];
  if(!vals&&baseline){if(key==='lanes')vals=[...(baseline.inbound_lanes||[]).map(l=>({...l,id:'inbound:'+l.from+':'+l.to,label:l.from+' → '+l.to})),...(baseline.outbound_lanes||[]).map(l=>({...l,id:'outbound:'+l.from+':'+l.to,label:l.from+' → '+l.to}))];else if(key==='components')vals=[...new Set(Object.values(baseline.plants||{}).flatMap(p=>Object.keys(p.components||{})))];else vals=baseline[key];}
  if(vals&&!Array.isArray(vals))return Object.entries(vals).map(([id,v])=>({id,label:v?.name||v?.label||id}));
  return (vals||[]).map(v=>typeof v==='string'?{id:v,label:v}:{...v,id:v.id||v.entity_id||v.value||v.plant_id||v.sku_id||v.market_id||v.dc_id||v.component_id,label:v.label||v.name||v.id||v.entity_id||v.value});
 }
 function newConstraint(category){
  const id=category||categories.find(c=>supported(c[0]))?.[0]||'PRODUCTION_CAPACITY',meta=catInfo(id)||{};
  const type=meta.entity_type||meta.entity_types?.[0]?.toUpperCase()||(id==='DEMAND'||id==='SERVICE_LEVEL'?'MARKET':['INVENTORY','SAFETY_STOCK','WAREHOUSE_CAPACITY'].includes(id)?'DC':['TRANSPORTATION_CAPACITY','TRANSPORTATION_LEAD_TIME','SOURCING'].includes(id)?'LANE':id==='BUDGET'?'NETWORK':'PLANT');
  return {category:id,entity_type:type,entity_ids:[],sku_ids:[],component_ids:[],operation:(meta.operations||['SET_MAXIMUM'])[0].toUpperCase(),value:0,unit:meta.unit||meta.units?.[0]||'units',start_week:1,end_week:id==='INVENTORY'?1:(baseline?.periods||8),classification:'HARD',scope:'SCENARIO',origin:'MANUAL',active:true,description:'',penalty:1000};
 }
 function normalizedDraft(){const d=clone(state.draft||newConstraint());d.entity_id=d.entity_ids?.length===1?d.entity_ids[0]:d.entity_id;return d;}
 function summarize(c){return (operations[c.operation]||human(c.operation))+' '+human(c.category)+' '+(c.entity_ids||[c.entity_id]).filter(Boolean).join(', ')+(c.value!=null?' · '+fmt(c.value)+' '+human(c.unit):'')+' · weeks '+c.start_week+'–'+c.end_week+' · '+({HARD:'Mandatory',SOFT:'Flexible',PREFERRED:'Preferred'}[c.classification]||c.classification);}
 const errorText=e=>e?.message||String(e);
 function message(data){if(!data)return '';return '<pre class="wb-json">'+esc(typeof data==='string'?data:pretty(data))+'</pre>';}
 async function task(fn){if(state.busy)return;state.busy=true;state.error='';state.notice='';render();try{await fn();}catch(e){state.error=errorText(e);}finally{state.busy=false;if(!disposed)render();}}
 async function refresh(){
  const my=++sequence;state.loading=true;render();
  const requests=[['capabilities',()=>call('/api/constraints/capabilities'+(state.scenarioId?'?scenario_id='+encodeURIComponent(state.scenarioId):''))],['providers',()=>call('/api/ai/providers')],['users',()=>call('/api/workspace/users')],['promptOptions',()=>call('/api/prompts/options'+(state.scenarioId?'?scenario_id='+encodeURIComponent(state.scenarioId):''))],['scenarios',()=>call('/api/constraints/scenarios')]];
  if(route.startsWith('prompt-'))requests.push(['catalogue',()=>call('/api/prompts?view='+state.promptView+'&search='+encodeURIComponent(state.search)+'&category='+encodeURIComponent(state.category)+'&sort='+state.sort)]);
  else requests.push(['constraintList',()=>call('/api/constraints'+(state.scenarioId?'?scenario_id='+encodeURIComponent(state.scenarioId):''))]);
  const results=await Promise.allSettled(requests.map(async([key,fn])=>({key,data:await fn()})));
  if(disposed||my!==sequence)return;
  capture();
  for(let i=0;i<results.length;i++){const result=results[i];if(result.status==='fulfilled'){const {key,data}=result.value;if(key==='catalogue'){state.prompts=data.prompts||data;state.dashboard=data.dashboard||{};}else if(key==='constraintList'){const records=data.constraints||data;state.constraints=records.map(fromCanonical);options.onConstraintsChanged?.(records);}else if(key==='scenarios')state.scenarios=data.scenarios||data;else state[key]=data;}else if(requests[i][0]==='catalogue'||requests[i][0]==='constraintList'||requests[i][0]==='capabilities')state.error=errorText(result.reason);}
  state.users=state.users?.users||state.users||[];
  if(!state.draft)state.draft=newConstraint();
  state.loading=false;render();
 }
 function providerPanel(){
  const p=state.providers||{},items=p.providers||p.available_providers||[];
  const available=Array.isArray(items)?items:Object.entries(items).map(([id,v])=>({id,...v}));
  const current=p.active_provider||p.active||p.provider||'auto',model=p.model||available.find(v=>(v.id||v.name||v.provider)===current)?.model;
  return '<div class="wb-provider"><div><strong>AI provider: '+esc(current)+'</strong><span>'+esc(model||'Configured on the server')+'</span></div>'+field('Provider',select('provider',[['auto','Use configured provider'],...available.filter(v=>typeof v==='string'||v.selectable!==false).map(v=>[typeof v==='string'?v:v.id||v.name||v.provider,typeof v==='string'?human(v):human(v.id||v.name||v.provider)+' · '+(v.model||'')]),['offline','Offline structured assistant']],state.provider)) +act('health','Check connection','','outline')+(p.can_select_provider||p.can_manage||p.is_admin?act('provider-select','Set active provider','','outline'):'')+(state.health?'<span class="wb-badge">'+esc(state.health.status||state.health.message||'Checked')+'</span>'+message(state.health):'')+'</div>';
 }
 function heading(title,description,tools=''){return '<div class="wb-heading"><div><span class="wb-eyebrow">'+(route.startsWith('prompt-')?'AI WORKSPACE':'CONSTRAINT WORKBENCH')+'</span><h1>'+esc(title)+'</h1><p>'+esc(description)+'</p></div><div class="wb-actions">'+tools+'</div></div>';}
 function multi(type,name,chosen=[]){
  const vals=valuesFor(type),set=new Set(chosen);
  return '<fieldset class="wb-multi" data-multi="'+name+'"><legend>'+esc(human(type))+'</legend><input type="search" data-entity-search="'+name+'" aria-label="Search '+esc(human(type))+'" placeholder="Search…"><label class="wb-check"><input type="checkbox" data-all="'+name+'" '+(vals.length&&vals.every(v=>set.has(v.id))?'checked':'')+'> All '+esc(human(type))+'</label><div class="wb-choices">'+vals.map(v=>'<label class="wb-check" data-search-label="'+esc((v.label+' '+v.id).toLowerCase())+'"><input type="checkbox" data-choice="'+name+'" value="'+esc(v.id)+'" '+(set.has(v.id)?'checked':'')+'> '+esc(v.label)+(v.label!==v.id?'<small>'+esc(v.id)+'</small>':'')+'</label>').join('')+'</div>'+(vals.length?'':'<p>No supported entities in this planning snapshot.</p>')+'</fieldset>';
 }
 function builder(){
  const d=state.draft||newConstraint(),meta=catInfo(d.category)||{},steps=['What','Where','Change','When','Importance','Review'];
  let content='';
  if(state.step===0)content='<h2>What do you want to constrain?</h2><p>Select a business area. Availability reflects the mathematical solver.</p><div class="wb-category-grid">'+categories.map(([id,label,icon,desc])=>'<button type="button" data-action="category" data-id="'+id+'" class="wb-category '+(d.category===id?'is-selected':'')+'" '+(!supported(id)?'disabled':'')+'><span aria-hidden="true">'+symbol[icon]+'</span><strong>'+label+'</strong><small>'+desc+'</small><em>'+(!supported(id)?'Not implemented':human(catInfo(id)?.semantics||'Available'))+'</em></button>').join('')+'</div>';
  if(state.step===1){
   content=(meta.entity_types?.length>1?field('Route direction',select('entity_type',meta.entity_types.map(t=>[t.toUpperCase(),human(t)]),d.entity_type)):'')+'<h2>Where does it apply?</h2><p>Choose entities from the active solver snapshot. CSV-only entities are excluded until they are connected to the optimizer.</p><div class="wb-grid">'+multi(d.entity_type,'entity_ids',d.entity_ids);
   if(['INVENTORY','SAFETY_STOCK','DEMAND','SERVICE_LEVEL'].includes(d.category))content+=multi('SKU','sku_ids',d.sku_ids);
   if(d.category==='MATERIAL_AVAILABILITY')content+=multi('COMPONENT','component_ids',d.component_ids);
   content+='</div>';
  }
  if(state.step===2){
   const ops=(meta.operations||['SET_MAXIMUM']).map(o=>typeof o==='string'?o.toUpperCase():o),unit=d.unit||meta.unit||'CASES';
   content='<h2>What change do you want to make?</h2><div class="wb-grid">'+field('Business action',select('operation',ops.map(x=>[typeof x==='string'?x:x.id,operations[typeof x==='string'?x:x.id]||human(x)]),d.operation));
   if(!['CLOSE','DISABLE','RESTORE_BASELINE','RESTRICT_SOURCING'].includes(d.operation))content+=field('Proposed value ('+human(unit)+')',input('value',d.value,'number','step="any" min="0"'));
   if(d.operation.includes('PERCENT'))content+=field('Adjustment',input('percent-slider',d.value,'range','min="0" max="'+(d.operation==='REDUCE_PERCENT'?100:200)+'" step="1"'));
   content+=field('Unit',select('unit',[...new Set([unit,...(meta.units||[unit])])].map(x=>[x,human(x)]),unit))+'</div>'+act('preview','Calculate baseline and proposed values','','outline')+previewPanel()+'<p class="wb-note">Percentage adjustments use the fixed baseline snapshot captured when this scenario is created.</p>';
  }
  if(state.step===3){
   const weeks=baseline?.periods||8,opening=d.category==='INVENTORY';
   content='<h2>When does it apply?</h2><div class="wb-actions">'+[['current','Current week'],['next','Next week'],['two','Next two weeks'],['all','Entire planning horizon']].map(([id,label])=>act('period',label,'data-id="'+id+'" '+(opening&&id!=='current'?'disabled':''),'outline')).join('')+'</div><div class="wb-timeline">'+Array.from({length:weeks},(_,i)=>'<button type="button" data-action="week" data-id="'+(i+1)+'" '+(opening&&i>0?'disabled':'')+' class="'+(i+1>=d.start_week&&i+1<=d.end_week?'is-selected':'')+'" aria-pressed="'+(i+1>=d.start_week&&i+1<=d.end_week)+'">Week '+(i+1)+'</button>').join('')+'</div><div class="wb-grid">'+field('Start week',input('start_week',d.start_week,'number','min="1" max="'+(opening?1:weeks)+'"'))+field('End week',input('end_week',d.end_week,'number','min="1" max="'+(opening?1:weeks)+'"'))+'</div>';
  }
  if(state.step===4){
   const classes=meta.classifications|| (meta.allow_soft?['HARD','SOFT','PREFERRED']:['HARD']);
   content='<h2>How important is it?</h2><div class="wb-category-grid">'+[['HARD','Mandatory','Must always be respected.'],['SOFT','Flexible','Allow measured violations with a penalty.'],['PREFERRED','Preferred','A lower-priority business preference.']].map(([id,label,desc])=>'<button type="button" data-action="classification" data-id="'+id+'" class="wb-category '+(d.classification===id?'is-selected':'')+'" '+(!classes.includes(id)?'disabled':'')+'><strong>'+label+'</strong><small>'+desc+'</small></button>').join('')+'</div><p class="wb-note">Physical restrictions and mathematical invariants always remain enforced.</p>'+(d.classification!=='HARD'?'<details><summary>Advanced penalty settings</summary>'+field('Penalty per violated unit',input('penalty',d.penalty,'number','min="0.001" step="any"'))+'</details>':'');
  }
  if(state.step===5)content='<h2>Review and confirm</h2><div class="wb-summary">'+esc(summarize(d))+'</div>'+field('Business description',textarea('description',d.description||'',2))+field('Scope',select('scope',[['SCENARIO','This scenario'],['GLOBAL','Global business constraint (administrator)']],d.scope))+previewPanel()+'<div class="wb-actions">'+act('preview','Validate and review conflicts','','outline')+act('constraint-save',d.constraint_id?'Save constraint changes':'Add constraint')+'</div>';
  return heading('Manual Constraint Builder','Build planning restrictions in six guided steps.')+scenarioBar()+'<section class="panel wb-panel"><ol class="wb-steps">'+steps.map((s,i)=>'<li><button type="button" data-action="step" data-id="'+i+'" class="'+(state.step===i?'is-selected':'')+'" aria-current="'+(state.step===i?'step':'false')+'"><b>'+(i+1)+'</b>'+s+'</button></li>').join('')+'</ol>'+content+'<div class="wb-wizard-footer">'+act('back','Back',state.step===0?'disabled':'','outline')+'<span>Step '+(state.step+1)+' of 6</span>'+act('next','Continue',state.step===5?'disabled':'')+'</div></section>'+constraintList(false);
 }
 function scenarioBar(){return '<section class="wb-context">'+field('Saved constraint scenario',select('saved-scenario',[['','New from current reference baseline'],...state.scenarios.map(s=>[s.id||s.scenario_id,s.name+' · v'+s.version])],state.scenarioId))+field('Scenario name',input('scenarioName',state.scenarioName))+field('Solver objective',select('policy',[['balanced','Balanced'],['service_first','Service first'],['cost_first','Cost first']],state.policy||'balanced'))+'<div class="wb-actions">'+act('scenario-new','New isolated scenario','','outline')+act('scenario-save','Save scenario','','outline')+act('save-scenario-prompt','Save scenario as prompt','','outline')+act('optimize',state.busy?'Running…':options.onRun?'Validate & Run Solver':'Run Optimization',!baseline?'disabled':'')+'</div><span class="wb-note">'+(state.scenarioId?'Scenario '+esc(state.scenarioId):'A versioned scenario is created when you add a constraint.')+'</span></section>';}
 function previewPanel(){const p=state.preview;if(!p)return '';const rows=p.preview||p.baseline_values||p.values;return '<div class="wb-preview"><strong>'+((p.valid===false)?'Review required':'Constraint preview')+'</strong>'+(Array.isArray(rows)?'<div class="wb-table"><table><thead><tr><th>Entity / period</th><th>Baseline</th><th>Proposed</th></tr></thead><tbody>'+rows.map(v=>'<tr><td>'+esc(v.entity_id||v.entity||v.path||'')+' '+esc(v.sku_id||v.component_id||'')+' '+esc(v.week?'week '+v.week:'')+'</td><td>'+fmt(v.baseline??v.baseline_value)+'</td><td>'+fmt(v.proposed??v.proposed_value??v.value)+'</td></tr>').join('')+'</tbody></table></div>':message(rows||p))+(p.conflicts?.length?message(p.conflicts):'')+(p.errors?.length?message(p.errors):'')+'</div>';}
 function constraintList(full=true){
  return (full?heading('Active Constraints','Review configurable constraints, preserve mandatory invariants and run a scenario.')+scenarioBar():'')+'<section class="panel wb-panel"><div class="wb-row"><h2>Scenario constraints</h2>'+act('new-constraint','Add constraint','','outline')+'</div><p class="wb-note">Mandatory model invariants are separate and cannot be disabled.</p>'+(!state.constraints.length?'<p>No configurable constraints in this scenario yet.</p>':'<div class="wb-stack">'+state.constraints.map(c=>'<article class="wb-item"><div><span class="wb-badge">'+esc(c.active?'Active':'Inactive')+' · '+esc(c.origin)+'</span><h3>'+esc(c.description||human(c.category))+'</h3><p>'+esc(summarize(c))+'</p><small>Version '+esc(c.version||1)+' · '+esc(c.scope)+'</small></div><div class="wb-actions">'+(c.scope==='GLOBAL'&&(c.classification!=='HARD'||state.providers?.can_select_provider)?act('constraint-override','Override in scenario','data-id="'+esc(c.constraint_id)+'"','outline'):'')+act('constraint-edit','Edit','data-id="'+esc(c.constraint_id)+'"','outline')+act('constraint-duplicate','Duplicate','data-id="'+esc(c.constraint_id)+'"','outline')+act('constraint-toggle',c.active?'Deactivate':'Activate','data-id="'+esc(c.constraint_id)+'"','outline')+act('constraint-delete','Remove','data-id="'+esc(c.constraint_id)+'"','outline')+'</div></article>').join('')+'</div>')+'</section>'+runPanel();
 }
 function runPanel(){
  const r=state.run;if(!r)return '';
  const result=r.result||r.candidate||r.plan||r,closing=result.closing_inventory?Object.values(result.closing_inventory).reduce((sum,skus)=>sum+Object.values(skus).reduce((a,b)=>a+Number(b),0),0):undefined,metrics=[['Fill rate',result.fill_rate,'%'],['Shortages',result.shortage,''],['Physical cost',result.physical_cost_eur,'EUR'],['Inventory',closing??result.total_inventory??result.inventory_total,''],['OTIF',result.otif??result.otif_rate,'%']];
  return '<section class="panel wb-panel"><h2>Optimization: '+esc(result.status||r.status||'Completed')+'</h2><div class="wb-stats">'+metrics.map(([label,value,unit])=>'<div><small>'+label+'</small><strong>'+esc(value==null?'Not measured':fmt(value)+' '+unit)+'</strong></div>').join('')+'</div>'+message(r.diagnostics||r.error||'')+'<details><summary>Calculated scenario evidence and violations</summary>'+message(r)+'</details></section>';
 }
 function assistant(){
  const proposals=state.proposals;
  return heading('AI Constraint Assistant','Describe a change, review structured proposals and explicitly confirm each one.')+scenarioBar()+providerPanel()+'<section class="panel wb-panel">'+state.conversation.map(m=>'<article class="wb-preview"><strong>'+esc(m.role==='user'?'You':'Assistant')+'</strong><p>'+esc(m.text)+'</p></article>').join('')+field('Your planning request',textarea('question',state.question||'',4))+'<div class="wb-actions">'+act('propose','Generate constraint proposals')+act('save-conversation','Save as prompt','','outline')+'</div>'+(state.clarifications.length?'<div class="wb-preview"><h3>Clarification needed</h3>'+state.clarifications.map(c=>'<p>'+esc(typeof c==='string'?c:c.question||pretty(c))+'</p>').join('')+'<p>Add the missing details to your request and generate again.</p></div>':'')+(state.assistantResult?'<p>'+esc(state.assistantResult.explanation||state.assistantResult.business_implications||state.assistantResult.message||'Review every proposal before confirming.')+'</p>':'')+'<div class="wb-stack">'+proposals.map((p,i)=>'<article class="wb-item"><div><span class="wb-badge">AI proposal · pending approval</span><h3>'+esc(p.description||human(p.category))+'</h3><p>'+esc(summarize(fromCanonical(p)))+'</p></div><div class="wb-actions">'+act('proposal-edit','Edit in builder','data-index="'+i+'"','outline')+act('proposal-reject','Reject','data-index="'+i+'"','outline')+act('proposal-confirm','Confirm constraint','data-index="'+i+'"')+'</div></article>').join('')+'</div></section>'+constraintList(false);
 }
 function violationTable(){
  const raw=state.violations,rows=Array.isArray(raw)?raw:raw?.violations;
  if(!rows)return '<p>Run an optimization to calculate constraint violations.</p>';
  if(!rows.length)return '<p>No configurable-constraint violations were recorded for this scenario.</p>';
  const failed=rows.filter(v=>v.satisfied===false||Number(v.violation)>1e-6).length;
  return '<p>'+failed+' unmet targets across '+rows.length+' calculated checks. Physical model invariants remain mandatory.</p><div class="wb-table"><table><thead><tr><th>Business constraint</th><th>Entity / SKU</th><th>Week</th><th>Target</th><th>Actual</th><th>Violation</th><th>Penalty cost</th><th>Status</th></tr></thead><tbody>'+rows.map(v=>'<tr><td>'+esc(human(v.category))+'<small>'+esc(v.constraint_id||'')+'</small></td><td>'+esc(v.entity_id)+'<small>'+esc(v.sku_id||'')+'</small></td><td>'+esc(v.week)+'</td><td>'+fmt(v.target)+' '+esc(v.unit)+'</td><td>'+fmt(v.actual)+'</td><td>'+fmt(v.violation)+'</td><td>'+fmt(v.penalty_cost||0)+'</td><td>'+esc(v.satisfied?'Respected':'Unmet target')+'</td></tr>').join('')+'</tbody></table></div>';
 }
 function violations(){
  return heading('Constraint Violations','Inspect actual solver diagnostics and measured slack values.')+scenarioBar()+runPanel()+'<section class="panel wb-panel"><h2>Recorded violations</h2>'+act('violations-refresh','Refresh violations','','outline')+violationTable()+'</section>';
 }

 function canEditPrompt(p){return !p.prompt_id||(p.can_edit??p.permission==='EDIT');}
 function canExecutePrompt(p){return p.supported!==false&&p.status!=='ARCHIVED'&&(!p.prompt_id||(p.can_execute??['EXECUTE','EDIT'].includes(p.permission)));}
 function canManagePrompt(p){return !p.prompt_id||p.can_manage===true;}
 function canSharePrompt(p){return !!p.prompt_id&&(p.can_manage_shares??p.can_manage===true);}
 function promptCard(p,management=false){
  const pid=esc(p.prompt_id),writable=canEditPrompt(p);
  return '<article class="wb-prompt-card"><div class="wb-row"><span class="wb-badge">'+esc(p.category)+'</span><label class="wb-check"><input type="checkbox" data-select-prompt="'+pid+'" '+(state.selectedPrompts.has(p.prompt_id)?'checked':'')+'> Select</label></div><h2>'+esc(p.title)+'</h2><p>'+esc(p.description)+'</p><div class="wb-tags">'+(p.tags||[]).map(t=>'<span>'+esc(t)+'</span>').join('')+'</div><p class="wb-meta">'+esc(p.owner_user_id||p.author)+' · '+esc(p.visibility)+' · '+esc(p.status)+' · v'+esc(p.version)+'</p><p class="wb-meta">'+fmt(p.usage_count||0)+' uses · ★ '+fmt(p.rating||0)+' · '+esc((p.updated_at||'').slice(0,10))+'</p>'+(!p.supported?'<p class="wb-warning">'+esc(p.unsupported_reason||'Requires an unsupported solver capability. Execution disabled.')+'</p>':'')+'<div class="wb-actions">'+act('prompt-use','Use Prompt','data-id="'+pid+'" '+(!canExecutePrompt(p)?'disabled':''))+act('prompt-preview','Preview','data-id="'+pid+'"','outline')+act('prompt-copy','Copy','data-id="'+pid+'"','outline')+act('prompt-duplicate','Duplicate','data-id="'+pid+'"','outline')+act('prompt-favorite',p.favorite?'★ Favorite':'☆ Favorite','data-id="'+pid+'"','outline')+act('prompt-rate','Rate','data-id="'+pid+'"','outline')+ (canSharePrompt(p)?act('prompt-share','Share','data-id="'+pid+'"','outline'):'')+(writable?act('prompt-edit','Edit','data-id="'+pid+'"','outline'):'')+'</div></article>';
 }
 function catalogue(){
  return heading('AI Prompt Catalogue','Discover, adapt and share planning prompts across the authenticated workspace.',act('prompt-new','Create prompt'))+promptFilters()+'<div class="wb-actions wb-export-actions">'+act('export-selected','Export selected','','outline')+act('export-all','Export authorized catalogue','','outline')+act('template','CSV template','','outline')+'</div><div class="wb-prompt-grid">'+state.prompts.map(p=>promptCard(p)).join('')+'</div>'+(!state.prompts.length?'<section class="panel wb-panel"><p>No prompts match this view.</p></section>':'');
 }
 function promptFilters(){
  const cats=[...new Set(state.prompts.map(p=>p.category))].sort();
  return '<section class="panel wb-panel"><div class="wb-tabs">'+[['all','All Prompts'],['mine','My Prompts'],['shared','Shared with Me'],['favorites','Favorites'],['recent','Recently Used']].map(([id,label])=>act('prompt-view',label,'data-id="'+id+'" aria-pressed="'+(state.promptView===id)+'"',state.promptView===id?'':'outline')).join('')+'</div><form data-form="filters" class="wb-grid">'+field('Search',input('search',state.search,'search','placeholder="Title, description or tags"'))+field('Category',select('category-filter',[['','All categories'],...cats.map(c=>[c,c])],state.category))+field('Sort',select('sort',[['updated','Recently updated'],['title','Title'],['usage','Most used'],['rating','Highest rated']],state.sort))+act('filter','Apply filters','','outline')+'</form></section>';
 }
 function management(){
  const d=state.dashboard;
  return heading('AI Prompt Management','Maintain ownership, sharing, versions and the prompt lifecycle.',act('prompt-new','Create prompt')+act('import-dialog','Import CSV','','outline'))+'<div class="wb-stats">'+[['total','Total prompts'],['active','Active'],['private','Private'],['shared','Shared'],['draft','Drafts'],['archived','Archived'],['total_executions','Executions']].map(([k,label])=>'<div><small>'+label+'</small><strong>'+fmt(d[k]||0)+'</strong></div>').join('')+'</div>'+promptFilters()+'<section class="panel wb-panel"><div class="wb-actions">'+act('export-selected','Export selected','','outline')+act('export-all','Export authorized catalogue','','outline')+act('template','Example CSV','','outline')+'</div><div class="wb-table"><table><thead><tr><th></th><th>Prompt / ID</th><th>Category</th><th>Owner</th><th>Visibility</th><th>Status</th><th>Version</th><th>Uses</th><th>Modified</th><th>Actions</th></tr></thead><tbody>'+state.prompts.map(p=>'<tr><td><input aria-label="Select '+esc(p.title)+'" type="checkbox" data-select-prompt="'+esc(p.prompt_id)+'" '+(state.selectedPrompts.has(p.prompt_id)?'checked':'')+'></td><td><strong>'+esc(p.title)+'</strong><small>'+esc(p.prompt_id)+'</small></td><td>'+esc(p.category)+'</td><td>'+esc(p.owner_user_id)+'</td><td>'+esc(p.visibility)+'</td><td>'+esc(p.status)+'</td><td>'+esc(p.version)+'</td><td>'+fmt(p.usage_count||0)+'</td><td>'+esc((p.updated_at||'').slice(0,10))+'</td><td><div class="wb-actions">'+act(canEditPrompt(p)?'prompt-edit':'prompt-preview',canEditPrompt(p)?'Edit':'Preview','data-id="'+esc(p.prompt_id)+'"','outline')+act('prompt-use','Test','data-id="'+esc(p.prompt_id)+'" '+(!canExecutePrompt(p)?'disabled':''),'outline')+act('prompt-versions','Versions','data-id="'+esc(p.prompt_id)+'"','outline')+'</div></td></tr>').join('')+'</tbody></table></div></section>'+(state.prompt?editor(): '');
 }
 function defaultPrompt(){return {title:'',description:'',category:'Production',tags:[],prompt_text:'',expected_output:'Validated constraint proposals',use_case:'',visibility:'PRIVATE',status:'DRAFT',output_type:'constraints',parameters:[]};}
 function detectParams(p){
  const names=[...new Set([...p.prompt_text.matchAll(/\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g)].map(m=>m[1]))],existing=p.parameters||[];
  p.parameters=names.map((name,i)=>existing.find(v=>v.parameter_name===name)||{parameter_name:name,display_label:human(name),data_type:/percentage|percent|rate/.test(name)?'percentage':/week/.test(name)?'planning_period':['plant','market','sku','dc','lane','customer'].includes(name)?name:'text',required:true,default_value:'',min_value:null,max_value:null,display_order:i});
 }
 function parameterRows(p){return (p.parameters||[]).map((v,i)=>'<tr><td>'+esc(v.parameter_name)+'</td><td><input data-param-index="'+i+'" data-param-field="display_label" value="'+esc(v.display_label)+'"></td><td><select data-param-index="'+i+'" data-param-field="data_type">'+['text','number','percentage','boolean','date','planning_period','plant','market','sku','dc','lane','customer'].map(t=>option(t,human(t),v.data_type)).join('')+'</select></td><td><input type="checkbox" data-param-index="'+i+'" data-param-field="required" '+(v.required?'checked':'')+' aria-label="'+esc(v.parameter_name)+' required"></td><td><input data-param-index="'+i+'" data-param-field="default_value" value="'+esc(v.default_value)+'"></td><td><input type="number" step="any" data-param-index="'+i+'" data-param-field="min_value" value="'+esc(v.min_value)+'"></td><td><input type="number" step="any" data-param-index="'+i+'" data-param-field="max_value" value="'+esc(v.max_value)+'"></td></tr>').join('');}
 function bindParameters(){root.querySelectorAll('[data-param-index]').forEach(el=>el.addEventListener('change',()=>{capture();const p=state.prompt.parameters[Number(el.dataset.paramIndex)],key=el.dataset.paramField;p[key]=el.type==='checkbox'?el.checked:['min_value','max_value'].includes(key)?(el.value===''?null:Number(el.value)):el.value;}));}
 function editor(){
  const p=state.prompt;if(!p)return '';const manageable=canManagePrompt(p);
  return '<section class="panel wb-panel" id="wb-prompt-editor"><div class="wb-row"><h2>'+(p.prompt_id?'Edit prompt · v'+p.version:'Create prompt')+'</h2>'+act('editor-close','Close','','outline')+'</div><form data-form="editor"><div class="wb-grid">'+field('Prompt name',input('p-title',p.title,'text','required maxlength="160"'))+field('Category',input('p-category',p.category))+field('Tags (comma separated)',input('p-tags',(p.tags||[]).join(', ')))+field('Visibility',select('p-visibility',['PRIVATE','SHARED','PUBLIC'],p.visibility,manageable?'':'disabled'))+field('Status',select('p-status',['DRAFT','ACTIVE','ARCHIVED'],p.status,manageable?'':'disabled'))+field('Expected output type',select('p-output_type',[['constraints','Structured constraint proposals'],['text','Planning explanation']],p.output_type||'constraints'))+'</div>'+field('Business description',textarea('p-description',p.description,2))+field('Prompt template',textarea('p-prompt_text',p.prompt_text,8))+field('Expected output',textarea('p-expected_output',p.expected_output,2))+field('Business use case',textarea('p-use_case',p.use_case,2))+'<div class="wb-row"><h3>Dynamic parameters</h3>'+act('detect-parameters','Detect parameters','','outline')+'</div><p class="wb-note">Double curly brackets create typed inputs, for example {{plant}} or {{percentage}}.</p><p id="wb-detected-params" class="wb-note">Detected parameters: '+esc((p.parameters||[]).map(v=>v.parameter_name).join(', ')||'none')+'</p><div class="wb-table"><table><thead><tr><th>Parameter</th><th>Label</th><th>Type</th><th>Required</th><th>Default</th><th>Min</th><th>Max</th></tr></thead><tbody data-param-body>'+parameterRows(p)+'</tbody></table></div><div class="wb-actions">'+(canEditPrompt(p)?act('prompt-save','Save changes'):'')+(manageable?act('prompt-draft','Save Draft','','outline'):'')+(canExecutePrompt(p)?act('editor-test','Test in Playground','','outline'):'')+(p.prompt_id?act('prompt-duplicate','Duplicate','data-id="'+esc(p.prompt_id)+'"','outline')+act('editor-versions','Version history','','outline')+act('export-one','Export CSV','','outline')+(manageable?act('prompt-publish','Publish to Catalogue','','outline')+act('editor-share','Share','','outline')+act('prompt-archive',p.status==='ARCHIVED'?'Restore':'Archive','','outline')+act('prompt-delete','Delete','','outline'):''):'')+'</div></form></section>';
 }
 function paramForm(p){
  const definitions=p.parameters||[];
  return '<div class="wb-grid">'+definitions.map(v=>{
   const name=v.parameter_name,value=state.parameters[name]??v.default_value??'',type=v.data_type.toLowerCase(),attrs='data-play-param="'+esc(name)+'" '+(v.required?'required ':'')+(v.min_value!=null?'min="'+esc(v.min_value)+'" ':'')+(v.max_value!=null?'max="'+esc(v.max_value)+'" ':'');
   let control;
   if(['plant','market','sku','dc','lane','customer'].includes(type))control='<select '+attrs+'><option value="">Select…</option>'+valuesFor(type.toUpperCase()).map(x=>option(x.id,x.label,value)).join('')+'</select>';
   else if(type==='boolean')control='<select '+attrs+'>'+[['','Choose…'],['true','Yes'],['false','No']].map(([id,label])=>option(id,label,String(value))).join('')+'</select>';
   else control='<input type="'+(['number','percentage','planning_period'].includes(type)?'number':type==='date'?'date':'text')+'" step="'+(type==='planning_period'?'1':'any')+'" value="'+esc(value)+'" '+attrs+'>';
   return field(v.display_label||human(name),control);
  }).join('')+'</div>';
 }
 function resolvedPrompt(p){return p.prompt_text.replace(/\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}/g,(m,name)=>state.parameters[name]??p.parameters?.find(v=>v.parameter_name===name)?.default_value??m);}
 function playground(){
  if(!state.selectedPrompt&&!state.prompt)state.selectedPrompt=defaultPrompt();const p=state.selectedPrompt||state.prompt,r=state.testResult;
  return heading('Prompt Playground','Resolve template inputs and test a prompt without changing data or plans.',act('playground-save','Save as prompt','','outline'))+providerPanel()+'<section class="panel wb-panel"><h2>'+esc(p.title||'Untitled prompt')+'</h2>'+field('Prompt editor',textarea('play-prompt',p.prompt_text||'',6).replace('<textarea','<textarea '+(canEditPrompt(p)?'':'readonly')))+(p.prompt_id&&!canEditPrompt(p)?'<p class="wb-note">Duplicate this prompt to edit your own copy.</p>'+act('prompt-duplicate','Duplicate','data-id="'+esc(p.prompt_id)+'"','outline'):'')+'<div class="wb-actions">'+act('play-detect','Refresh dynamic inputs','','outline')+'</div><h3>Parameters</h3>'+paramForm(p)+'<h3>Resolved prompt preview</h3><pre class="wb-resolved" id="wb-resolved">'+esc(resolvedPrompt(p))+'</pre><div class="wb-actions">'+act('prompt-execute','Execute Prompt',!canExecutePrompt(p)?'disabled':'')+(p.prompt_id&&canExecutePrompt(p)?act('send-planner','Open AI Supply Planner','','outline'):'')+'</div>'+(p.supported===false?'<p class="wb-warning">'+esc(p.unsupported_reason||'Unsupported solver capability')+'</p>':'')+'</section>'+(r?'<section class="panel wb-panel"><h2>AI response</h2><p>'+esc(r.provider||'')+' · '+esc(r.model||'')+' · '+fmt(r.duration_ms)+' ms</p>'+message(r.response||r.answer||r.explanation||r)+'<h3>Validation results</h3>'+message(r.validation||r.errors||{})+'<details><summary>Structured JSON</summary>'+message(r)+'</details><div class="wb-actions">'+act('transfer-proposals','Transfer validated proposals to Workbench',!(r.proposals?.length&&r.validation?.valid!==false)?'disabled':'')+act('playground-save','Save prompt','','outline')+'</div><p class="wb-note">Transfer opens a review screen. Each proposal still requires explicit confirmation.</p></section>':'');
 }
 function dialog(){
  const d=state.dialog;if(!d)return '';
  let body='';
  if(d.type==='preview')body='<h2>'+esc(d.prompt.title)+'</h2><p>'+esc(d.prompt.description)+'</p><pre class="wb-resolved">'+esc(d.prompt.prompt_text)+'</pre>'+message(d.prompt.parameters||[])+act('dialog-use','Use in Playground',canExecutePrompt(d.prompt)?'':'disabled')+act('prompt-duplicate','Duplicate','data-id="'+esc(d.prompt.prompt_id)+'"','outline');
  if(d.type==='rate')body='<h2>Rate '+esc(d.prompt.title)+'</h2>'+field('Rating',select('rating',[[1,'1 star'],[2,'2 stars'],[3,'3 stars'],[4,'4 stars'],[5,'5 stars']],d.rating||5))+act('rating-save','Save rating');
  if(d.type==='share')body='<h2>Share '+esc(d.prompt.title)+'</h2><p>Sharing is limited to registered application users. Visibility must be Shared for selected-user access.</p><input type="search" data-user-search placeholder="Search registered users" aria-label="Search registered users">'+field('Registered user','<select name="share-user">'+state.users.map(u=>option(u.user_id||u.username,u.display_name||u.username,d.user_id)).join('')+'</select>')+field('Permission',select('share-permission',[['VIEW','View'],['EXECUTE','Execute'],['EDIT','Edit']],d.permission||'VIEW'))+act('share-save','Grant / update access')+'<div class="wb-stack">'+state.shares.map(s=>'<article class="wb-item"><span>'+esc(s.shared_with_user_id||s.user_id)+' · '+esc(s.permission)+'</span>'+act('share-revoke','Revoke','data-id="'+esc(s.share_id)+'"','outline')+'</article>').join('')+'</div>';
  if(d.type==='versions')body='<h2>Version history: '+esc(d.prompt.title)+'</h2><div class="wb-stack">'+state.versions.map(v=>'<article class="wb-item"><div><strong>Version '+esc(v.version)+'</strong><p>'+esc(v.change_description||'Saved revision')+'</p><small>'+esc(v.modified_by)+' · '+esc(v.created_at)+'</small><details><summary>Prompt text</summary><pre>'+esc(v.prompt_text)+'</pre></details></div>'+ (canManagePrompt(d.prompt)?act('version-restore','Restore version','data-version="'+esc(v.version)+'"','outline'):'')+'</article>').join('')+'</div>';
  if(d.type==='import')body='<h2>Import prompts from CSV</h2><p>Preview validates every row before anything is saved.</p><input type="file" accept=".csv,text/csv" data-import-file aria-label="Select prompt CSV">'+field('CSV content',textarea('import-content',state.importContent||'',8))+act('import-preview','Validate import','','outline')+(state.importData?message(state.importData)+act('import-confirm','Confirm import',state.importData.valid===false||state.importData.errors?.length?'disabled':''):'');
  if(d.type==='delete')body='<h2>'+esc(d.title)+'</h2><p>'+esc(d.description)+'</p>'+act('delete-confirm','Confirm removal');
  return '<div class="wb-modal-backdrop"><section class="wb-modal panel" role="dialog" aria-modal="true" aria-label="'+esc(human(d.type))+'"><div class="wb-row"><span></span>'+act('dialog-close','Close','','outline')+'</div>'+body+'</section></div>';
 }
 function render(){
  if(disposed)return;
  const screens={'constraint-builder':builder,'constraints':constraintList,'constraint-assistant':assistant,'constraint-violations':violations,'prompt-catalogue':catalogue,'prompt-management':management,'prompt-playground':playground};
  root.classList.add('intelligent-workspace');
  root.setAttribute('aria-busy',String(state.busy||state.loading));
  root.innerHTML=(state.error?'<div role="alert" class="wb-alert">'+esc(state.error)+'</div>':'')+(state.notice?'<div role="status" class="wb-success">'+esc(state.notice)+'</div>':'')+(state.loading?'<div class="wb-loading" role="status">Loading workspace…</div>':'')+(screens[route]||builder)()+dialog();
  bind();
 }

 function capture(){
  const q=name=>root.querySelector('[name="'+name+'"]');
  for(const name of ['scenarioName','question','provider','policy'])if(q(name))state[name]=q(name).value;
  const d=state.draft;
  if(d)for(const name of ['operation','unit','description','classification','scope','entity_type','start_week','end_week','value','penalty'])if(q(name))d[name]=['start_week','end_week','value','penalty'].includes(name)?Number(q(name).value):q(name).value;
  if(state.prompt)for(const name of ['title','category','description','prompt_text','expected_output','use_case','visibility','status','output_type'])if(q('p-'+name))state.prompt[name]=q('p-'+name).value;
  if(state.prompt&&q('p-tags'))state.prompt.tags=q('p-tags').value.split(',').map(t=>t.trim()).filter(Boolean);
  if(state.prompt)root.querySelectorAll('[data-param-index]').forEach(el=>{const p=state.prompt.parameters?.[Number(el.dataset.paramIndex)],key=el.dataset.paramField;if(p)p[key]=el.type==='checkbox'?el.checked:['min_value','max_value'].includes(key)?(el.value===''?null:Number(el.value)):el.value;});
  if(q('play-prompt')){const p=state.selectedPrompt||state.prompt;if(p)p.prompt_text=q('play-prompt').value;}
 }
 async function ensureScenario(){
  if(state.scenarioId)return state.scenarioId;
  if(!baseline)throw Error('Load a planning snapshot first.');
  const result=await post('/api/constraints/scenarios',{name:state.scenarioName,...(state.sourceScenarioId?{scenario_id:state.sourceScenarioId,constraint_ids:[]}:{baseline:clone(baseline)})});
  state.scenarioId=result.scenario_id||result.id;await options.onContextChange?.({scenario_id:state.scenarioId,results_stale:true});state.scenarios.push({id:state.scenarioId,name:state.scenarioName,version:result.version||1});
  if(!state.scenarioId)throw Error('The server did not return a scenario identifier.');
  return state.scenarioId;
 }
 async function loadConstraints(){const r=await call('/api/constraints?scenario_id='+encodeURIComponent(state.scenarioId)),records=r.constraints||r;state.constraints=records.map(fromCanonical);options.onConstraintsChanged?.(records);state.run=null;state.violations=null;await options.onContextChange?.({scenario_id:state.scenarioId,results_stale:true});}
 async function loadPrompt(id){return call('/api/prompts/'+encodeURIComponent(id));}
 function promptPath(p,suffix=''){return '/api/prompts/'+encodeURIComponent(p.prompt_id)+suffix;}
 async function openPlay(p){state.selectedPrompt={...clone(p),_stored:true};state.parameters={};state.testResult=null;detectParams(state.selectedPrompt);navigate('prompt-playground');}
 function downloadText(content,name,type='text/csv;charset=utf-8'){
  const url=URL.createObjectURL(new Blob([content],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
 }
 async function exportCsv(ids,template=false){
  const response=await call(template?'/api/prompts/template':'/api/prompts/export'+(ids?.length?'?ids='+encodeURIComponent(ids.join(',')):''),{headers:{'Accept':'application/json'}});
  downloadText(typeof response==='string'?response:response.content||response.csv||'',template?'prompt-template.csv':'supply-chain-prompts.csv');
 }
 async function previewDraft(){const sid=await ensureScenario();state.preview=await post('/api/constraints/validate',{constraint:toCanonical(normalizedDraft()),scenario_id:sid});}
 function fromCanonical(c){
  const d=clone(c),catMap={production_capacity:'PRODUCTION_CAPACITY',material_availability:'MATERIAL_AVAILABILITY',inventory:'INVENTORY',safety_stock:'SAFETY_STOCK',warehouse_capacity:'WAREHOUSE_CAPACITY',transportation_capacity:'TRANSPORTATION_CAPACITY',transportation_lead_time:'TRANSPORTATION_LEAD_TIME',production_lead_time:'PRODUCTION_LEAD_TIME',demand:'DEMAND',sourcing:'SOURCING',service_level:'SERVICE_LEVEL',production_calendar:'PRODUCTION_CALENDAR',frozen_horizon:'FROZEN_HORIZON',budget:'BUDGET',sustainability:'SUSTAINABILITY'};
  d.category=catMap[d.category]||d.category.toUpperCase();d.entity_type=d.entity_type?.toUpperCase()||'PLANT';d.operation=d.operation?.toUpperCase();d.classification=({hard:'HARD',soft:'SOFT',preference:'PREFERRED'})[d.classification]||d.classification;d.scope=d.scope?.toUpperCase()||'SCENARIO';d.origin=d.origin?.toUpperCase()||'MANUAL';
  d.constraint_id=d.constraint_id||d.id;d.start_week=d.start_week||Math.min(...(d.weeks||[1]));d.end_week=d.end_week||Math.max(...(d.weeks||[baseline?.periods||8]));d.entity_ids=d.entity_ids||[d.entity_id].filter(Boolean);if(d.entity_ids.includes('*'))d.entity_ids=valuesFor(d.entity_type).map(v=>v.id);return d;
 }
 function toCanonical(d){
  const c={...clone(d),category:d.category.toLowerCase(),entity_type:d.entity_type.toLowerCase(),operation:d.operation.toLowerCase(),classification:({HARD:'hard',SOFT:'soft',PREFERRED:'preference'})[d.classification]||d.classification.toLowerCase(),scope:d.scope.toLowerCase(),origin:d.origin.toLowerCase(),weeks:Array.from({length:Math.max(0,d.end_week-d.start_week+1)},(_,i)=>d.start_week+i)};
  c.operation=c.operation==='disable'?'close':c.operation;c.entity_ids=d.entity_ids?.length?d.entity_ids:['*'];c.sku_ids=d.sku_ids?.length?d.sku_ids:['*'];c.component_ids=d.component_ids?.length?d.component_ids:['*'];delete c.entity_id;const allowed=['id','name','category','entity_type','entity_ids','sku_ids','component_ids','operation','value','unit','weeks','classification','penalty','scope','origin','active','description','override_of'];c.id=d.id||d.constraint_id;c.name=d.name||d.description?.slice(0,160)||human(d.category);return Object.fromEntries(allowed.filter(k=>c[k]!==undefined).map(k=>[k,c[k]]));
 }
 function promptData(p){const keys=['title','description','category','prompt_text','tags','visibility','status','parameters','expected_output','use_case','output_type'];return Object.fromEntries(keys.filter(k=>p[k]!==undefined).map(k=>[k,p[k]]));}
 async function savePrompt(status){
  const p=clone(state.prompt||defaultPrompt());if(status)p.status=status;detectParams(p);
  const r=p.prompt_id?await put(promptPath(p),{...promptData(p),expected_version:p.version}):await post('/api/prompts',promptData(p));
  state.prompt=r;state.notice='Prompt saved · version '+r.version;await refresh();
 }
 async function dispatch(action,el){
  capture();
  const id=el.dataset.id,index=Number(el.dataset.index);
  if(action==='step'){state.step=Number(id);render();return;}
  if(action==='back'||action==='next'){state.step=Math.max(0,Math.min(5,state.step+(action==='next'?1:-1)));render();return;}
  if(action==='category'){state.draft=newConstraint(id);state.preview=null;state.step=1;render();return;}
  if(action==='classification'){state.draft.classification=id;render();return;}
  if(action==='period'){const d=state.draft,n=baseline?.periods||8;[d.start_week,d.end_week]=id==='current'?[1,1]:id==='next'?[Math.min(2,n),Math.min(2,n)]:id==='two'?[Math.min(2,n),Math.min(3,n)]:[1,n];render();return;}
  if(action==='week'){const d=state.draft,w=Number(id);if(d.start_week===d.end_week){d.start_week=Math.min(d.start_week,w);d.end_week=Math.max(d.end_week,w);}else d.start_week=d.end_week=w;render();return;}
  if(action==='new-constraint'){state.draft=newConstraint();state.step=0;state.preview=null;navigate('constraint-builder');return;}
  if(action==='constraint-override'){state.draft=fromCanonical(state.constraints.find(c=>c.constraint_id===id));delete state.draft.constraint_id;delete state.draft.id;state.draft.scope='SCENARIO';state.draft.override_of=id;state.step=5;state.preview=null;navigate('constraint-builder');return;}
  if(action==='constraint-edit'||action==='constraint-duplicate'){const c=state.constraints.find(c=>c.constraint_id===id);state.draft=fromCanonical(c);if(action==='constraint-duplicate'){delete state.draft.constraint_id;delete state.draft.id;}delete state.draft.id;state.step=5;state.preview=null;navigate('constraint-builder');return;}
  if(action==='proposal-edit'){state.draft=fromCanonical(state.proposals[index]);state.draft.origin='AI';delete state.draft.constraint_id;delete state.draft.id;state.step=5;navigate('constraint-builder');return;}
  if(action==='proposal-reject'){state.proposals.splice(index,1);render();return;}
  if(action==='prompt-view'){state.promptView=id;await refresh();return;}
  if(action==='filter'){state.search=root.querySelector('[name="search"]').value;state.category=root.querySelector('[name="category-filter"]').value;state.sort=root.querySelector('[name="sort"]').value;await refresh();return;}
  if(action==='prompt-new'){state.prompt=defaultPrompt();navigate('prompt-management');return;}
  if(action==='editor-close'){state.prompt=null;render();return;}
  if(action==='detect-parameters'){detectParams(state.prompt);render();return;}
  if(action==='play-detect'){const p=state.selectedPrompt||state.prompt;if(p)detectParams(p);render();return;}
  if(action==='dialog-close'){state.dialog=null;render();return;}
  if(action==='prompt-delete'||action==='constraint-delete'){
   state.dialog={type:'delete',title:action==='prompt-delete'?'Delete this prompt?':'Remove this constraint?',description:'Confirm removal of this item. Stored execution history remains attributable.',target:action==='prompt-delete'?promptPath(state.prompt):'/api/constraints/'+encodeURIComponent(id),kind:action==='prompt-delete'?'prompt':'constraint'};render();return;
  }
  if(action==='save-scenario-prompt'){state.prompt={...defaultPrompt(),title:state.scenarioName,prompt_text:'Review this executed planning scenario and explain its measured service, cost and constraint violations. '+state.constraints.map(summarize).join('\n'),output_type:'text'};navigate('prompt-management');return;}
  if(action==='save-conversation'||action==='playground-save'){state.prompt={...defaultPrompt(),title:'Planning conversation',prompt_text:action==='save-conversation'?state.question:state.selectedPrompt?.prompt_text||''};detectParams(state.prompt);navigate('prompt-management');return;}
  if(action==='send-planner'){const p=state.selectedPrompt;options.onPrompt?.(resolvedPrompt(p));return;}
  if(action==='import-dialog'){state.dialog={type:'import'};state.importData=null;render();return;}
  if(action==='dialog-use'){const p=state.dialog.prompt;state.dialog=null;await openPlay(p);return;}
  await task(async()=>{
   if(action==='preview'){await previewDraft();return;}
   if(action==='scenario-new'){state.sourceScenarioId=state.scenarioId||state.sourceScenarioId;state.scenarioId='';state.constraints=[];state.preview=null;state.run=null;await ensureScenario();await loadConstraints();return;}
   if(action==='scenario-save'){if(!state.scenarioId)await ensureScenario();else {const saved=await post('/api/constraints/scenarios',{name:state.scenarioName,scenario_id:state.scenarioId});state.scenarioId=saved.scenario_id||saved.id;await options.onContextChange?.({scenario_id:state.scenarioId,results_stale:true});state.scenarios.push({id:state.scenarioId,name:state.scenarioName,version:saved.version||1});await loadConstraints();state.draft=newConstraint();state.step=0;state.preview=null;}state.notice='Scenario snapshot saved: '+state.scenarioId;return;}
   if(action==='constraint-save'){
    await previewDraft();if(!state.preview.valid)throw Error('Resolve constraint validation errors before adding it.');
    const c=toCanonical(normalizedDraft()),body={constraint:c,scenario_id:state.scenarioId};
    if(c.origin==='ai'&&!c.id)await post('/api/constraints/ai/confirm',{proposals:[c],scenario_id:state.scenarioId,confirmed:true});
    else if(c.id)await put('/api/constraints/'+encodeURIComponent(c.id),body);
    else await post('/api/constraints',body);
    await loadConstraints();state.notice='Constraint saved. Run Optimization to calculate its effect.';state.draft=newConstraint();state.step=0;state.preview=null;return;
   }
   if(action==='constraint-toggle'){const c=state.constraints.find(c=>c.constraint_id===id);await put('/api/constraints/'+encodeURIComponent(id),{constraint:{...toCanonical(c),active:!c.active},scenario_id:state.scenarioId});await loadConstraints();return;}
   if(action==='optimize'){
    if(options.onRun){await options.onRun();return;}
    await ensureScenario();const r=await post('/api/constraints/run',{scenario_id:state.scenarioId,policy:state.policy||'balanced',...(state.promptSource||{})});state.run=r;state.violations=r.violations;
    if(r.result?.status==='optimal'&&(r.scenario||r.effective_scenario))options.onScenario?.(r.scenario||r.effective_scenario,r.baseline,r.result,{title:state.scenarioName,executionId:r.execution_id});return;
   }
   if(action==='violations-refresh'){state.violations=await call('/api/constraints/violations'+(state.scenarioId?'?scenario_id='+encodeURIComponent(state.scenarioId):''));return;}
   if(action==='health'){state.health=await call('/api/ai/health?provider='+encodeURIComponent(state.provider));return;}
   if(action==='provider-select'){await put('/api/ai/providers',{provider:state.provider});state.providers=await call('/api/ai/providers');return;}
   if(action==='propose'){
    await ensureScenario();const r=await post('/api/constraints/ai/propose',{question:state.question,provider:state.provider,scenario_id:state.scenarioId});state.assistantResult=r;state.proposals=r.proposals||[];state.clarifications=r.clarifications||[];state.conversation.push({role:'user',text:state.question},{role:'assistant',text:r.explanation||r.message||state.clarifications.map(c=>typeof c==='string'?c:c.question).join(' ')||'Review the structured proposals below.'});return;
   }
   if(action==='proposal-confirm'){await ensureScenario();await post('/api/constraints/ai/confirm',{proposals:[state.proposals[index]],scenario_id:state.scenarioId,confirmed:true});state.proposals.splice(index,1);await loadConstraints();state.notice='Proposal confirmed and added to this scenario.';return;}
   if(action==='prompt-edit'){const p=await loadPrompt(id);if(!canEditPrompt(p)){state.dialog={type:'preview',prompt:p};return;}state.prompt=p;navigate('prompt-management');return;}
   if(action==='prompt-preview'){state.dialog={type:'preview',prompt:await loadPrompt(id)};return;}
   if(action==='prompt-use'){await openPlay(await loadPrompt(id));return;}
   if(action==='prompt-copy'){const p=await loadPrompt(id);if(navigator.clipboard)await navigator.clipboard.writeText(p.prompt_text);else {state.dialog={type:'preview',prompt:p};state.notice='Select and copy the prompt text.';}return;}
   if(action==='prompt-duplicate'){state.prompt=await post('/api/prompts/'+encodeURIComponent(id)+'/duplicate');state.dialog=null;navigate('prompt-management');return;}
   if(action==='prompt-favorite'){const p=state.prompts.find(p=>p.prompt_id===id);await post('/api/prompts/'+encodeURIComponent(id)+'/favorite',{favorite:!p.favorite});await refresh();return;}
   if(action==='prompt-rate'){state.dialog={type:'rate',prompt:await loadPrompt(id),rating:5};return;}
   if(action==='rating-save'){await post(promptPath(state.dialog.prompt,'/rating'),{rating:Number(root.querySelector('[name="rating"]').value)});state.dialog=null;await refresh();return;}
   if(action==='prompt-save'||action==='prompt-draft'){await savePrompt(action==='prompt-draft'?'DRAFT':null);return;}
   if(action==='editor-test'){state.selectedPrompt={...clone(state.prompt),_stored:false};detectParams(state.selectedPrompt);state.parameters={};state.testResult=null;navigate('prompt-playground');return;}
   if(action==='prompt-publish'){if(!state.prompt.prompt_id)await savePrompt();state.prompt=await post(promptPath(state.prompt,'/publish'));await refresh();return;}
   if(action==='prompt-archive'){state.prompt=await post(promptPath(state.prompt,state.prompt.status==='ARCHIVED'?'/restore':'/archive'));await refresh();return;}
   if(action==='prompt-share'||action==='editor-share'){
    const p=action==='editor-share'?state.prompt:await loadPrompt(id);const r=await call(promptPath(p,'/shares'));state.shares=r.shares||r;state.dialog={type:'share',prompt:p};return;
   }
   if(action==='share-save'){
    const p=state.dialog.prompt,user_id=root.querySelector('[name="share-user"]').value,permission=root.querySelector('[name="share-permission"]').value;
    if(p.visibility!=='SHARED'){state.dialog.prompt=await put(promptPath(p),{...promptData(p),visibility:'SHARED',expected_version:p.version});}
    await post(promptPath(p,'/shares'),{user_id,permission});const r=await call(promptPath(p,'/shares'));state.shares=r.shares||r;return;
   }
   if(action==='share-revoke'){await del(promptPath(state.dialog.prompt,'/shares/'+encodeURIComponent(id)));const r=await call(promptPath(state.dialog.prompt,'/shares'));state.shares=r.shares||r;return;}
   if(action==='prompt-versions'||action==='editor-versions'){const p=action==='editor-versions'?state.prompt:await loadPrompt(id),r=await call(promptPath(p,'/versions'));state.versions=r.versions||r;state.dialog={type:'versions',prompt:p};return;}
   if(action==='version-restore'){state.prompt=await post(promptPath(state.dialog.prompt,'/restore'),{version:Number(el.dataset.version)});state.dialog=null;navigate('prompt-management');return;}
   if(action==='prompt-execute'){
    const p=state.selectedPrompt||state.prompt;if(!p)throw Error('Write or select a prompt first.');
    const body={parameters:state.parameters,provider:state.provider,scenario_id:state.scenarioId||undefined};
    state.testResult=p.prompt_id&&p._stored&&p.prompt_text===state.prompts.find(x=>x.prompt_id===p.prompt_id)?.prompt_text?await post(promptPath(p,'/test'),body):await post('/api/prompts/playground',{...body,prompt_text:p.prompt_text,parameter_definitions:p.parameters,output_type:p.output_type||'constraints'});
    return;
   }
   if(action==='transfer-proposals'){state.proposals=clone(state.testResult.proposals||[]);state.assistantResult=state.testResult;state.clarifications=[];state.question=state.testResult.resolved_prompt||'';state.promptSource={prompt_id:state.testResult.prompt_id||undefined,prompt_version:state.testResult.prompt_id?state.testResult.prompt_version:undefined};navigate('constraint-assistant');return;}
   if(action==='export-selected'){if(!state.selectedPrompts.size)throw Error('Select one or more prompts to export.');await exportCsv([...state.selectedPrompts]);return;}
   if(action==='export-all'){await exportCsv();return;}
   if(action==='export-one'){await exportCsv([state.prompt.prompt_id]);return;}
   if(action==='template'){await exportCsv(null,true);return;}
   if(action==='import-preview'){state.importContent=root.querySelector('[name="import-content"]').value;state.importData=await post('/api/prompts/import',{content:state.importContent,confirmed:false});return;}
   if(action==='import-confirm'){await post('/api/prompts/import',{content:state.importContent,confirmed:true});state.dialog=null;state.importData=null;state.notice='Prompt import completed.';await refresh();return;}
   if(action==='delete-confirm'){const d=state.dialog;await del(d.target);state.dialog=null;if(d.kind==='prompt'){state.prompt=null;await refresh();}else await loadConstraints();return;}
  });
 }
 function bind(){
  root.querySelectorAll('input[name],select[name],textarea[name]').forEach(el=>{el.addEventListener('input',capture);el.addEventListener('change',capture);});
  if(state.busy)root.querySelectorAll('button,input,select,textarea').forEach(el=>{el.disabled=true;});
  root.querySelectorAll('[name="saved-scenario"]').forEach(el=>el.addEventListener('change',()=>{void task(async()=>{capture();state.sourceScenarioId=el.value?'':state.scenarioId;state.scenarioId=el.value;state.parameters={};state.preview=null;state.run=null;if(state.scenarioId){const s=await call('/api/constraints/scenarios/'+encodeURIComponent(state.scenarioId));state.scenarioName=s.name;baseline=s.baseline;state.constraints=(s.constraints||[]).map(fromCanonical);state.capabilities=await call('/api/constraints/capabilities?scenario_id='+encodeURIComponent(state.scenarioId));}else {state.constraints=[];}state.draft=newConstraint();if(state.scenarioId)await options.onContextChange?.({scenario_id:state.scenarioId,results_stale:true});});}));
  root.querySelectorAll('[name="entity_type"]').forEach(el=>el.addEventListener('change',()=>{capture();state.draft.entity_ids=[];render();}));
  root.querySelectorAll('[data-action]').forEach(el=>el.addEventListener('click',()=>{void dispatch(el.dataset.action,el).catch(e=>{state.error=errorText(e);render();});}));
  root.querySelectorAll('form').forEach(el=>el.addEventListener('submit',e=>e.preventDefault()));
  root.querySelectorAll('[data-entity-search]').forEach(el=>el.addEventListener('input',()=>{const parent=el.closest('[data-multi]');parent.querySelectorAll('[data-search-label]').forEach(v=>v.hidden=!v.dataset.searchLabel.includes(el.value.toLowerCase()));}));
  root.querySelectorAll('[data-choice]').forEach(el=>el.addEventListener('change',()=>{capture();const key=el.dataset.choice,set=new Set(state.draft[key]||[]);el.checked?set.add(el.value):set.delete(el.value);state.draft[key]=[...set];state.preview=null;}));
  root.querySelectorAll('[data-all]').forEach(el=>el.addEventListener('change',()=>{const parent=el.closest('[data-multi]'),values=[...parent.querySelectorAll('[data-choice]')];values.forEach(v=>v.checked=el.checked);state.draft[el.dataset.all]=el.checked?values.map(v=>v.value):[];state.preview=null;}));
  root.querySelectorAll('[name="operation"]').forEach(el=>el.addEventListener('change',()=>{capture();state.draft.unit=el.value.includes('PERCENT')?'percent':(catInfo(state.draft.category)?.units||['units']).find(u=>u!=='percent')||'percent';state.preview=null;render();}));
  root.querySelectorAll('[name="percent-slider"]').forEach(el=>el.addEventListener('input',()=>{state.draft.value=Number(el.value);const numeric=root.querySelector('[name="value"]');if(numeric)numeric.value=el.value;state.preview=null;}));
  bindParameters();
  root.querySelectorAll('[name="p-prompt_text"]').forEach(el=>el.addEventListener('input',()=>{const previous=state.prompt.parameters.map(p=>p.parameter_name).join(',');state.prompt.prompt_text=el.value;detectParams(state.prompt);if(previous!==state.prompt.parameters.map(p=>p.parameter_name).join(',')){const rows=root.querySelector('[data-param-body]');if(rows){rows.innerHTML=parameterRows(state.prompt);bindParameters();}}const note=root.querySelector('#wb-detected-params');if(note)note.textContent='Detected parameters: '+(state.prompt.parameters.map(p=>p.parameter_name).join(', ')||'none')+'.';}));
  root.querySelectorAll('[name="play-prompt"]').forEach(el=>el.addEventListener('input',()=>{const p=state.selectedPrompt||state.prompt;p.prompt_text=el.value;p._stored=false;root.querySelector('#wb-resolved').textContent=resolvedPrompt(p);}));
  root.querySelectorAll('[data-play-param]').forEach(el=>el.addEventListener('input',()=>{state.parameters[el.dataset.playParam]=el.type==='number'?(el.value===''?'':Number(el.value)):el.value;const p=state.selectedPrompt||state.prompt;root.querySelector('#wb-resolved').textContent=resolvedPrompt(p);}));
  root.querySelectorAll('[data-select-prompt]').forEach(el=>el.addEventListener('change',()=>{el.checked?state.selectedPrompts.add(el.dataset.selectPrompt):state.selectedPrompts.delete(el.dataset.selectPrompt);}));
  root.querySelectorAll('[data-import-file]').forEach(el=>el.addEventListener('change',async()=>{const file=el.files?.[0];if(!file)return;if(file.size>5*1024*1024){state.error='CSV import is limited to 5 MB.';render();return;}state.importContent=await file.text();state.importData=null;render();}));
  root.querySelectorAll('[data-user-search]').forEach(el=>el.addEventListener('input',()=>{const select=root.querySelector('[name="share-user"]');for(const opt of select.options)opt.hidden=!opt.text.toLowerCase().includes(el.value.toLowerCase());}));
  root.querySelectorAll('[name="provider"]').forEach(el=>el.addEventListener('change',()=>{state.provider=el.value;state.health=null;}));
  root.querySelectorAll('[name="policy"]').forEach(el=>el.addEventListener('change',()=>{capture();void options.onContextChange?.({policy:state.policy}).catch(error=>{state.error=errorText(error);render();});}));
 }
 const keyboard=e=>{if(e.key==='Escape'&&state.dialog){state.dialog=null;render();}};document.addEventListener('keydown',keyboard);
 void refresh();
 return {update(next){
 if(disposed)return;capture();
 const changed=next.route&&route!==next.route,changedScenario=next.scenarioId!==undefined&&next.scenarioId!==state.scenarioId;route=next.route||route;
 if(changedScenario){
  scenarioDrafts.set(state.scenarioId,{draft:clone(state.draft),step:state.step,proposals:clone(state.proposals),question:state.question});
  state.scenarioId=next.scenarioId;state.sourceScenarioId='';state.constraints=[];state.preview=null;state.run=null;state.violations=null;
  const saved=scenarioDrafts.get(state.scenarioId);state.draft=saved?.draft||newConstraint();state.step=saved?.step||0;state.proposals=saved?.proposals||[];state.question=saved?.question||'';
 }
 if((changedScenario||!state.scenarioId&&!state.sourceScenarioId)&&next.baseline&&!next.baseline.workspace_constraints)baseline=clone(next.baseline);
 if(next.context?.policy)state.policy=next.context.policy;
 if(next.prompt){state.selectedPrompt=clone(next.prompt);detectParams(state.selectedPrompt);}
 if(next.proposals){state.proposals=clone(next.proposals);state.assistantResult={explanation:next.explanation||''};state.clarifications=[];if(next.promptSource)state.promptSource=clone(next.promptSource);}
 if(changed||changedScenario)void refresh();else render();
},destroy(){disposed=true;sequence++;document.removeEventListener('keydown',keyboard);root.replaceChildren();}};
}
