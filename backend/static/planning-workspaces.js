/* Shared operational workspaces. Presentation and validated API orchestration only. */
import {t,translateDOM,formatNumber,formatDate,subscribeLanguage} from './enterprise-core.js';
import {startExecution} from './execution-client.js';
import './report-download.js';

const clone=value=>value==null?value:structuredClone(value);
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const human=value=>String(value??'').replaceAll('_',' ').replace(/^./,s=>s.toUpperCase());
const compact=value=>JSON.stringify(value);
const number=(value,options={})=>value==null?t('Unavailable'):formatNumber(Number(value),options);
const money=value=>number(value,{style:'currency',currency:'EUR',maximumFractionDigits:0});
const badge=(label,type='neutral')=>'<span class="pw-badge pw-'+type+'">'+esc(t(label))+'</span>';
const button=(action,label,attrs='',kind='secondary')=>'<button type="button" class="pw-button pw-'+kind+'" data-pw-action="'+action+'" '+attrs+'>'+esc(t(label))+'</button>';
const input=(name,value,type='text',attrs='')=>'<input name="'+esc(name)+'" type="'+type+'" value="'+esc(value??'')+'" '+attrs+'>';
const select=(name,values,current,attrs='')=>'<select name="'+name+'" '+attrs+'>'+values.map(v=>{const [key,label]=Array.isArray(v)?v:[v,v];return '<option value="'+esc(key)+'" '+(String(current)===String(key)?'selected':'')+'>'+esc(t(label))+'</option>';}).join('')+'</select>';
const field=(label,control)=>'<label class="pw-field"><span>'+esc(t(label))+'</span>'+control+'</label>';
const notice=(text,type='info')=>'<div class="pw-notice pw-'+type+'" role="'+(type==='error'?'alert':'status')+'">'+esc(t(text))+'</div>';
const panel=(title,body,tools='')=>'<section class="pw-panel"><div class="pw-panel-heading"><h2>'+esc(t(title))+'</h2>'+tools+'</div>'+body+'</section>';
const STEPS=['Select and validate data','Define planning scope','Configure decisions','Configure constraints','Define objectives','Run optimization','Analyze results','Approve and export'];
const IMPORT_STEPS=['Select dataset','Select interface','Upload files','Map columns','Preview records','Validate','Confirm staging','Integration status'];
const POLICIES=[['balanced','Balanced'],['service_first','Service first'],['cost_first','Cost first']];
const ACTIONS={
 plant_capacity:{label:'Plant capacity',fields:['plant','factor','start_week','end_week']},
 plant_labor:{label:'Labor availability',fields:['plant','delta_hours','start_week','end_week']},
 component_supply:{label:'Material availability',fields:['plant','component','delta_quantity','start_week','end_week']},
 lane_capacity:{label:'Transportation capacity',fields:['lane_type','source','target','factor']},
 lane_cost:{label:'Transportation cost',fields:['lane_type','source','target','factor']},
 demand_change:{label:'Demand adjustment',fields:['market','sku','factor','start_week','end_week']},
 market_priority:{label:'Market priority',fields:['market','priority']},
 safety_stock:{label:'Safety stock',fields:['dc','sku','quantity']},
 opening_inventory:{label:'Opening inventory',fields:['dc','sku','quantity']}
};
const ROUTES={sampleData:'sample-data',comparison:'before-after',editor:'master-data'};
export const planningRoutes=['planning','decisions','decision-lab','data-import','data-quality','sample-data','datasets','before-after','comparison','objectives','analytics','diagnostics','production','purchasing','inventory','calendar','master-data','data-edit','solver-steps'];

export function* parseCSVRows(text){
 let row=[],value='',quoted=false,afterQuote=false;
 text=String(text).replace(/^\uFEFF/,'');
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(quoted){if(c==='"'&&text[i+1]==='"'){value+='"';i++;}else if(c==='"'){quoted=false;afterQuote=true;}else value+=c;continue;}
  if(c==='"'){if(value||afterQuote)throw Error('Unexpected quote in CSV field');quoted=true;continue;}
  if(c===','){row.push(value);value='';afterQuote=false;continue;}
  if(c==='\r'||c==='\n'){if(c==='\r'&&text[i+1]==='\n')i++;row.push(value);if(row.some(v=>v!==''))yield row;row=[];value='';afterQuote=false;continue;}
  if(afterQuote&&c!==' '&&c!=='\t')throw Error('Unexpected text after quoted CSV field');
  if(!afterQuote)value+=c;
 }
 if(quoted)throw Error('Unclosed quote in CSV file');
 row.push(value);if(row.some(v=>v!==''))yield row;
}
export function parseCSV(text){return Array.from(parseCSVRows(text));}
export function encodeCSV(rows,{spreadsheet=false}={}){
 return rows.map(row=>row.map(value=>{let s=String(value??'');if(spreadsheet&&/^[\s]*[=+@-]/.test(s))s="'"+s;return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s;}).join(',')).join('\r\n');
}
function download(content,filename,type='text/csv;charset=utf-8'){
 const url=URL.createObjectURL(new Blob([content],{type})),a=document.createElement('a');a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function defaultAction(type,base){
 const plant=Object.keys(base?.plants||{})[0],dc=Object.keys(base?.dcs||{})[0],market=Object.keys(base?.markets||{})[0],sku=Object.keys(base?.skus||{})[0],lane=base?.inbound_lanes?.[0];
 return {type,plant,dc,market,sku,component:Object.keys(base?.plants?.[plant]?.components||{})[0],factor:1,delta_hours:0,delta_quantity:0,start_week:1,end_week:base?.periods||1,lane_type:'inbound',source:lane?.from,target:lane?.to,priority:1,quantity:0};
}
function canonicalAction(action){return {type:action.type,...Object.fromEntries((ACTIONS[action.type]?.fields||[]).map(k=>[k,action[k]]))};}
function sameScope(a,b){return !!a&&!!b&&a.periods===b.periods&&['markets','skus'].every(k=>Object.keys(a[k]||{}).sort().join('|')===Object.keys(b[k]||{}).sort().join('|'));}
function costs(result){return [['Production','production_cost_eur'],['Purchasing','procurement_cost_eur'],['Transportation','freight_cost_eur'],['Inventory holding','inventory_holding_cost_eur'],['Raw-material holding','raw_material_holding_cost_eur']].filter(([,key])=>result?.[key]!=null).map(([label,key])=>({label,value:result[key]}));}
function bars(rows,{value='value',label='label',unit=''}={}){
 if(!rows.length)return '<p class="pw-empty">'+esc(t('No data available'))+'</p>';
 const max=Math.max(...rows.map(r=>Math.abs(Number(r[value])||0)),1);
 return '<div class="pw-bars">'+rows.slice(0,40).map(r=>'<div><span title="'+esc(r[label])+'">'+esc(r[label])+'</span><div class="pw-bar-track"><i style="width:'+Math.min(100,100*Math.abs(Number(r[value])||0)/max)+'%"></i></div><strong>'+esc(number(r[value]))+' '+esc(unit)+'</strong></div>').join('')+'</div>';
}

export function mountPlanningWorkspace(initial){
 let options={...initial},route=initial.route||'planning',destroyed=false,request=0,translationCleanup=null;
 const root=initial.root;
 const state={busy:false,loading:false,error:'',message:'',catalogue:null,datasets:null,schemas:null,sequences:null,sessions:null,plans:null,readiness:null,
  policy:initial.context?.policy||initial.result?.policy||'balanced',domain:'Production',drawer:null,
  guide:{step:0,mode:'standard',name:'Planning session',id:null,version:null,validation:null,executed:null},
  lab:{name:'Decision sequence',items:[],selected:0,assessment:null,baseline:null,id:null,version:null,provider:'offline',use_llm:false,report:null},
  imports:{step:0,dataset:'enterprise',interface:'',files:[],validation:null,stage:null},
  tables:{},tableData:{},comparison:{reference:'',candidate:'current',loaded:{},evidence:null},
  master:{section:'demand'},pendingContext:false};
 const call=(path,body,method='POST')=>options.call(path,body===undefined?{}:{method,body:JSON.stringify(body)});
 const read=path=>options.call(path);
 const current=()=>options.scenario||options.context?.draft_scenario;
 const context=()=>options.context||{};
 const emit=(type,message,extra={})=>options.onEvent?.({type,message,workspace:route,reference_id:String(extra.execution_id||extra.plan_id||extra.sequence_id||extra.session_id||extra.batch_id||extra.filename||extra.dataset_id||'').slice(0,100)});
 const navigate=target=>options.onNavigate?.(target);
 function header(title,description,tools=''){return '<header class="pw-heading"><div><p class="pw-eyebrow">'+esc(t('Planning workspace'))+'</p><h1>'+esc(t(title))+'</h1><p>'+esc(t(description))+'</p></div><div class="pw-actions">'+tools+'</div></header>';}
 function empty(text='No optimization results available',action='planning',label='Start Planning'){return '<div class="pw-empty"><strong>'+esc(t(text))+'</strong><p>'+esc(t('Select a validated dataset and run optimization to calculate results.'))+'</p>'+button('navigate',label,'data-target="'+action+'"')+'</div>';}
 function sourceLine(){const base=current();return '<div class="pw-source">'+badge(base?'Dataset selected':'No dataset selected',base?'success':'warning')+'<span>'+esc(context().dataset_name||base?.metadata?.name||t('No dataset selected'))+'</span><span>'+esc(base?.periods||0)+' '+esc(t('weeks'))+'</span>'+badge('Weekly planning')+(context().results_stale?badge('Results outdated','warning'):'')+'</div>';}
 function metric(label,value,unit='',description=''){return '<article class="pw-metric"><span>'+esc(t(label))+'</span><strong>'+esc(value==null?t('Unavailable'):unit==='EUR'?money(value):number(value))+(value!=null&&unit&&unit!=='EUR'?'<small>'+esc(unit)+'</small>':'')+'</strong><p>'+esc(t(description))+'</p></article>';}
 function resultMetrics(result){return '<div class="pw-metrics">'+metric('Total supply chain cost',result?.physical_cost_eur,'EUR','Modeled physical costs; penalties excluded')+metric('Customer fill rate',result?.fill_rate,'%','Quantity fulfilled / demand')+metric('Unmet demand',result?.shortage,'units')+metric('Closing inventory',result?Object.values(result.closing_inventory||{}).reduce((a,r)=>a+Object.values(r).reduce((n,v)=>n+v,0),0):null,'units')+'</div>';}
 function table(key,rows,columns,{editable=false,groupable=false}={}){
  const cfg=state.tables[key]||(state.tables[key]={query:'',sort:columns[0]?.key,desc:false,page:0,size:20,hidden:[],selected:[],filterKey:'',filterValue:'',group:''});
  state.tableData[key]={rows,columns,editable,groupable};
  let filtered=rows.filter(row=>!cfg.query||columns.some(c=>String(row[c.key]??'').toLocaleLowerCase().includes(cfg.query.toLocaleLowerCase())));
  if(cfg.filterKey&&cfg.filterValue)filtered=filtered.filter(row=>String(row[cfg.filterKey])===cfg.filterValue);
  filtered=[...filtered].sort((a,b)=>{const x=a[cfg.sort],y=b[cfg.sort],sort=typeof x==='number'&&typeof y==='number'?x-y:String(x??'').localeCompare(String(y??''));return cfg.desc?-sort:sort;});
  if(cfg.group)filtered.sort((a,b)=>String(a[cfg.group]??'').localeCompare(String(b[cfg.group]??'')));
  cfg.page=Math.max(0,Math.min(cfg.page,Math.ceil(filtered.length/cfg.size)-1));
  const shown=filtered.slice(cfg.page*cfg.size,(cfg.page+1)*cfg.size),visible=columns.filter(c=>!cfg.hidden.includes(c.key));
  const unique=cfg.filterKey?[...new Set(rows.map(r=>String(r[cfg.filterKey]??'')))].sort().slice(0,200):[];
  let previousGroup=null,body='';
  for(const row of shown){
   const id=String(row.id??rows.indexOf(row));
   if(cfg.group&&previousGroup!==row[cfg.group]){previousGroup=row[cfg.group];body+='<tr class="pw-group"><th colspan="'+(visible.length+2)+'">'+esc(previousGroup||t('Other'))+'</th></tr>';}
   body+='<tr><td class="pw-select-cell"><input type="checkbox" aria-label="'+esc(t('Select row'))+' '+esc(id)+'" data-pw-row-select="'+key+'" data-id="'+esc(id)+'" '+(cfg.selected.includes(id)?'checked':'')+'></td>'+visible.map((c,i)=>'<td class="'+(i===0?'pw-frozen':'')+'">'+(c.render?c.render(row[c.key],row):esc(row[c.key]==null?t('Unavailable'):typeof row[c.key]==='number'?number(row[c.key]):row[c.key]))+'</td>').join('')+(editable?'<td>'+button('edit-row','Edit input','data-table="'+key+'" data-id="'+esc(id)+'"','tertiary')+'</td>':'')+'</tr>';
  }
  return '<div class="pw-table-component" data-pw-table="'+key+'"><div class="pw-table-tools">'+input('table-search-'+key,cfg.query,'search','data-pw-table-search="'+key+'" placeholder="'+esc(t('Search rows'))+'" aria-label="'+esc(t('Search rows'))+'"')+
   '<details class="pw-menu"><summary>'+esc(t('Columns'))+'</summary>'+columns.map(c=>'<label class="pw-check"><input type="checkbox" data-pw-column="'+key+'" value="'+c.key+'" '+(!cfg.hidden.includes(c.key)?'checked':'')+'>'+esc(t(c.label))+'</label>').join('')+'</details>'+
   select('filterkey-'+key,[['','Filter column'],...columns.map(c=>[c.key,c.label])],cfg.filterKey,'data-pw-filter-key="'+key+'" aria-label="'+esc(t('Filter column'))+'"')+
   (cfg.filterKey?select('filtervalue-'+key,[['','All values'],...unique.map(v=>[v,v])],cfg.filterValue,'data-pw-filter-value="'+key+'" aria-label="'+esc(t('Filter value'))+'"'):'')+
   (groupable?select('group-'+key,[['','No grouping'],...columns.filter(c=>c.key!=='quantity').map(c=>[c.key,c.label])],cfg.group,'data-pw-group="'+key+'" aria-label="'+esc(t('Group rows'))+'"'):'')+
   button('export-table','Export CSV','data-table="'+key+'"','tertiary')+'</div><div class="pw-table-scroll"><table><thead><tr><th class="pw-select-cell"><span class="pw-sr-only">'+esc(t('Selection'))+'</span></th>'+visible.map((c,i)=>'<th class="'+(i===0?'pw-frozen':'')+'"><button type="button" data-pw-sort="'+key+'" data-key="'+c.key+'" aria-label="'+esc(t('Sort by'))+' '+esc(t(c.label))+'">'+esc(t(c.label))+(cfg.sort===c.key?(cfg.desc?' ↓':' ↑'):'')+'</button></th>').join('')+(editable?'<th>'+esc(t('Actions'))+'</th>':'')+'</tr></thead><tbody>'+body+(shown.length?'':'<tr><td colspan="'+(visible.length+2)+'" class="pw-empty">'+esc(t('No matching records'))+'</td></tr>')+'</tbody></table></div><div class="pw-pagination"><span>'+number(filtered.length)+' '+esc(t('records'))+' · '+number(cfg.selected.length)+' '+esc(t('selected'))+'</span>'+field('Rows per page',select('size-'+key,[[10,'10'],[20,'20'],[50,'50'],[100,'100']],cfg.size,'data-pw-page-size="'+key+'"'))+button('table-prev','Previous','data-table="'+key+'" '+(!cfg.page?'disabled':''),'tertiary')+'<span>'+number(cfg.page+1)+' / '+number(Math.max(1,Math.ceil(filtered.length/cfg.size)))+'</span>'+button('table-next','Next','data-table="'+key+'" '+((cfg.page+1)*cfg.size>=filtered.length?'disabled':''),'tertiary')+'</div></div>';
 }
 function stepper(labels,selected,action){return '<ol class="pw-stepper">'+labels.map((label,i)=>'<li><button type="button" data-pw-action="'+action+'" data-step="'+i+'" '+(i===selected?'aria-current="step"':'')+'><span>'+ (i+1)+'</span>'+esc(t(label))+'</button></li>').join('')+'</ol>';}
 function datasetCards(){
  const data=state.datasets?.datasets||[];
  return '<div class="pw-dataset-grid">'+data.map(d=>'<article class="pw-dataset"><div class="pw-panel-heading"><h3>'+esc(d.name)+'</h3>'+badge(d.solver_ready?'Optimization ready':'Reference only',d.solver_ready?'success':'warning')+'</div><p>'+esc(d.description||'')+'</p><dl>'+[['Products',d.counts?.products],['Plants',d.counts?.plants],['Warehouses',d.counts?.warehouses],['Markets',d.counts?.markets],['Suppliers',d.counts?.suppliers],['Planning horizon',d.periods]].filter(([,v])=>v!=null).map(([label,value])=>'<div><dt>'+esc(t(label))+'</dt><dd>'+number(value)+'</dd></div>').join('')+'</dl>'+badge(d.synthetic?'Synthetic data':'Data classification unavailable')+'<p>'+esc(d.industry||'')+'</p><div class="pw-actions">'+(d.solver_ready?button('load-dataset','Load dataset','data-id="'+esc(d.id)+'"','primary'):button('reference-details','View reference files','data-id="'+esc(d.id)+'"','tertiary'))+'</div></article>').join('')+'</div>';
 }
 function guide(){
  const g=state.guide,base=current();let body='';
  if(g.step===0)body=datasetCards()+panel('Data validation',sourceLine()+button('validate-data','Validate data','', 'primary')+(g.validation?notice('Selected solver snapshot passed the existing scenario validation.','success'):'')+notice('Uploaded CSV batches remain staged until a supported integration is available.'));
  if(g.step===1)body=panel('Define planning scope',sourceLine()+'<div class="pw-form-grid">'+field('Planning horizon',input('guide-periods',base?.periods||1,'number','min="1" max="'+(context().dataset_id==='master-data-test'?8:52)+'"'))+field('Planning granularity',select('granularity',[['weekly','Weekly']], 'weekly','disabled'))+field('Selected plants',select('scope-plant',[['*','All plants'],...Object.keys(base?.plants||{}).map(p=>[p,p])],context().selected_plants?.[0]||'*'))+'</div>'+notice('Plant selection filters the planning view. Resource restrictions are configured as explicit business constraints.')+button('apply-scope','Apply planning scope'));
  if(g.step===2)body=panel('Configure decisions','<p>'+esc(t('Review the five decision domains and the actual mathematical support before execution.'))+'</p>'+button('navigate','Decision configuration','data-target="decisions"','primary')+(g.mode==='ai'?button('ask-ai','Ask AI Copilot','data-question="Review supported planning decisions for the active scenario."'):''));
  if(g.step===3)body=panel('Configure constraints','<p>'+esc(t('Manual and confirmed AI constraints use the same validated scenario and solver.'))+'</p>'+button('navigate','Constraint builder','data-target="constraint-builder"','primary')+button('navigate','Active constraints','data-target="constraints"'));
  if(g.step===4)body=panel('Define objectives',field('Optimization objective',select('policy',POLICIES,state.policy))+notice('All policies use the existing weighted objective. Unsupported multi-objective and waste objectives are unavailable.')+button('navigate','Objectives and KPIs','data-target="objectives"'));
  if(g.step===5)body=panel('Run optimization',sourceLine()+'<p>'+esc(t('Optimization runs only after this explicit action. Mandatory restrictions remain enforced.'))+'</p>'+button('run-optimization',state.busy?'Running optimization':'Run optimization','', 'primary')+(g.executed?notice('Optimization completed. Review the calculated results.','success'):''));
  if(g.step===6)body=(g.executed?.result||options.result?resultMetrics(g.executed?.result||options.result)+panel('Demand versus supply',bars((g.executed?.result||options.result).weekly_summary||[],{label:'week',value:'fulfilled',unit:t('units')}))+button('navigate','Operational analytics','data-target="analytics"'):empty());
  if(g.step===7)body=panel('Approve and export','<p>'+esc(t('Review the calculated plan in the approvals workspace. Current publication is a controlled mock integration.'))+'</p>'+button('navigate','Planning approvals','data-target="approvals"','primary')+button('navigate','Report Center','data-target="reports"'));
  return header('Guided planning','Follow one validated planning workflow from data selection to approval.')+sourceLine()+'<div class="pw-guided-toolbar">'+field('Planning mode',select('guide-mode',[['standard','Standard planning'],['ai','AI-assisted planning']],g.mode))+field('Session name',input('guide-name',g.name))+(state.sessions?.sessions?.length?field('Resume session',select('guide-session',[['','Select a session'],...state.sessions.sessions.map(s=>[s.id,s.name||s.id])],g.id||'')):'')+button('save-session','Save and exit')+'</div>'+stepper(STEPS,g.step,'guide-step')+body+'<footer class="pw-workflow-footer">'+button('guide-prev','Previous',g.step===0?'disabled':'')+'<span>'+esc(t(STEPS[g.step]))+'</span>'+button('guide-next','Next',g.step===7?'disabled':'','primary')+'</footer>';
 }

 function decisions(){
  const data=state.catalogue,domains=data?.domains||['Production','Location','Calendar','Purchasing','Inventory'];
  const rows=(data?.decisions||[]).filter(d=>d.domain===state.domain);
  return header('Decision configuration','Inspect supported decisions and configure their existing planning inputs.',button('navigate','Start Planning','data-target="planning"','primary'))+sourceLine()+'<nav class="pw-tabs" aria-label="'+esc(t('Decision domains'))+'">'+domains.map(domain=>button('decision-domain',domain,'data-domain="'+esc(domain)+'" aria-pressed="'+(domain===state.domain)+'"',domain===state.domain?'primary':'tertiary')).join('')+'</nav>'+
   notice('Decision modes are descriptive catalogue metadata. FIXED, BOUNDED and DISABLED have no decision configuration compiler and cannot be applied here.')+
   table('decisions',rows.map(d=>({...d,id:d.id,support:human(d.implementation_status),mode:d.implemented_configuration_modes?.includes('OPTIMIZE')?'OPTIMIZE':'Unavailable',scope:d.planning_granularity})),[
    {key:'id',label:'Decision ID'},{key:'name',label:'Decision name',render:(v,r)=>'<button type="button" class="pw-text-button" data-pw-action="decision-details" data-id="'+esc(r.id)+'">'+esc(v)+'</button>'},
    {key:'mode',label:'Current execution mode'},{key:'scope',label:'Applicable scope'},{key:'support',label:'Mathematical support'}
   ])+panel('Current solver inputs','<p>'+esc(t('OPTIMIZE describes the native solver decisions. BASELINE means retaining the input snapshot; it does not fix a decision variable to its previously calculated value.'))+'</p><div class="pw-actions">'+button('navigate',({Production:'Production planning',Location:'Supply chain network',Calendar:'Calendar and scheduling',Purchasing:'Purchasing planning',Inventory:'Inventory planning'})[state.domain],'data-target="'+({Production:'production',Location:'network',Calendar:'calendar',Purchasing:'purchasing',Inventory:'inventory'})[state.domain]+'"')+button('navigate','Edit planning inputs','data-target="master-data"')+button('navigate','Decision workbench','data-target="decision-lab"')+button('navigate','Constraint builder','data-target="constraint-builder"')+button('ask-ai','Ask AI Copilot','data-question="Explain the supported '+esc(state.domain)+' decisions in the active scenario."')+'</div>');
 }
 function actionFields(action,index){
  const base=state.lab.baseline||current();
  return '<div class="pw-form-grid">'+(ACTIONS[action.type]?.fields||[]).map(key=>{
   let values=null;
   if(key==='plant')values=Object.keys(base?.plants||{});
   if(key==='dc')values=Object.keys(base?.dcs||{});
   if(key==='market')values=Object.keys(base?.markets||{});
   if(key==='sku')values=Object.keys(base?.skus||{});
   if(key==='component')values=Object.keys(base?.plants?.[action.plant]?.components||{});
   if(key==='lane_type')values=['inbound','outbound'];
   if(key==='source')values=[...new Set((base?.[action.lane_type+'_lanes']||[]).map(l=>l.from))];
   if(key==='target')values=[...new Set((base?.[action.lane_type+'_lanes']||[]).filter(l=>l.from===action.source).map(l=>l.to))];
   const attrs='data-pw-lab-field="'+key+'" data-index="'+index+'"';
   return field(human(key),values?select('lab-'+key,values,action[key],attrs):input('lab-'+key,action[key],'number','step="any" '+attrs+(key.endsWith('week')?' min="1" max="'+base.periods+'"':'')));
  }).join('')+'</div>';
 }
 function lab(){
  const l=state.lab,a=l.assessment,last=a?.steps?.at(-1)?.result,selected=l.items[l.selected];
  const sequence='<div class="pw-sequence-heading">'+field('Sequence name',input('lab-name',l.name))+field('Optimization objective',select('policy',POLICIES,state.policy))+'</div><ol class="pw-sequence"><li>'+button('lab-baseline','Baseline','aria-pressed="'+(l.selected===-1)+'"','tertiary')+'</li>'+l.items.map((item,i)=>'<li class="'+(l.selected===i?'is-selected':'')+'"><button type="button" class="pw-sequence-item" data-pw-action="lab-select" data-index="'+i+'"><span>'+esc(t('Step'))+' '+(i+1)+'</span><strong>'+esc(t(ACTIONS[item.action.type].label))+'</strong>'+badge(item.enabled?'Enabled':'Disabled',item.enabled?'success':'neutral')+'</button></li>').join('')+'</ol>'+button('lab-add','Add intervention',l.items.length>=8?'disabled':'')+'<p class="pw-note">'+esc(t('Up to eight interventions. Disabled interventions remain in the saved sequence and are excluded from evaluation.'))+'</p>';
  const central=last?resultMetrics(last)+'<div class="pw-two-col">'+panel('Service evolution',bars(a.steps.map(s=>({label:s.index? t('Step')+' '+s.index:t('Baseline'),value:s.result.fill_rate})),{unit:'%'}))+panel('Cost evolution',bars(a.steps.map(s=>({label:s.index?t('Step')+' '+s.index:t('Baseline'),value:s.result.physical_cost_eur})),{unit:'EUR'}))+'</div>'+panel('Incremental impact',table('lab-results',a.steps.map(s=>({id:s.index,label:s.label,fill_rate:s.result.fill_rate,cost:s.result.physical_cost_eur,shortage:s.result.shortage,delta:s.delta_from_previous?.fill_rate??0,cumulative:s.result.fill_rate-a.steps[0].result.fill_rate})),[{key:'id',label:'Step'},{key:'label',label:'Decision'},{key:'fill_rate',label:'Fill rate (%)'},{key:'cost',label:'Physical cost (EUR)'},{key:'shortage',label:'Unmet demand'},{key:'delta',label:'Incremental service (pp)'},{key:'cumulative',label:'Cumulative service (pp)'}]))+panel('Cumulative impact','<div class="pw-summary-grid">'+Object.entries(a.total_delta||{}).map(([k,v])=>'<div><span>'+esc(human(k))+'</span><strong>'+esc(number(v))+(k==='fill_rate'?' pp':'')+'</strong></div>').join('')+'</div>')+notice(a.warning):empty('Evaluate the sequence to calculate its actual impact.','decision-lab','Add intervention');
  const details=selected?'<div class="pw-panel-heading"><h2>'+esc(t('Decision details'))+'</h2>'+badge('Step '+(l.selected+1))+'</div>'+field('Decision',select('lab-type',Object.entries(ACTIONS).map(([id,v])=>[id,v.label]),selected.action.type))+'<label class="pw-check"><input type="checkbox" name="lab-enabled" '+(selected.enabled?'checked':'')+'>'+esc(t('Enabled'))+'</label>'+actionFields(selected.action,l.selected)+'<div class="pw-actions">'+button('lab-duplicate','Duplicate','data-index="'+l.selected+'" '+(l.items.length>=8?'disabled':''),'tertiary')+button('lab-up','Move up','data-index="'+l.selected+'" '+(l.selected===0?'disabled':''),'tertiary')+button('lab-down','Move down','data-index="'+l.selected+'" '+(l.selected===l.items.length-1?'disabled':''),'tertiary')+button('lab-remove','Remove','data-index="'+l.selected+'"','danger')+'</div><p class="pw-note">'+esc(t('This intervention edits a hypothetical scenario input before the same existing solver is executed.'))+'</p>':(l.selected===-1?'<h2>'+esc(t('Baseline'))+'</h2><p>'+esc(t('The baseline is the unmodified snapshot captured for this sequence.'))+'</p>':'<h2>'+esc(t('Decision details'))+'</h2><p>'+esc(t('Select an intervention to edit its scope and parameters.'))+'</p>');
  return header('Decision workbench','Evaluate ordered interventions and inspect their measured incremental impact.',button('lab-evaluate',state.busy?'Evaluating sequence':'Evaluate sequence','', 'primary'))+sourceLine()+
   '<div class="pw-command-bar">'+button('lab-save','Save sequence')+(state.sequences?.sequences?.length?field('Load sequence',select('lab-load',[['','Select a sequence'],...state.sequences.sequences.map(s=>[s.id,s.name])],l.id||'')):'')+
   '<details class="pw-menu pw-report-menu"><summary>'+esc(t('Export report'))+'</summary>'+field('Report provider',select('lab-provider',[['offline','Offline'],['auto','Use configured provider'],['ollama','Ollama'],['openai','OpenAI']],l.provider))+'<label class="pw-check"><input type="checkbox" name="lab-use-llm" '+(l.use_llm?'checked':'')+'>'+esc(t('Enable AI narrative'))+'</label>'+button('lab-report','Generate PowerPoint')+button('lab-export','Export sequence JSON','', 'tertiary')+'</details>'+button('lab-active-context','Use active planning context','', 'tertiary')+'</div>'+
   (state.pendingContext?notice('The active scenario changed. This sequence retains its original baseline until you choose Use active planning context.','warning'):'')+
   '<div class="pw-lab-layout"><section class="pw-panel pw-lab-sequence">'+sequence+'</section><section class="pw-lab-impact">'+central+'</section><section class="pw-panel pw-lab-details">'+details+'</section></div>';
 }
 function importFileCard(file){
  const spec=state.schemas?.files?.find(s=>s.name===file.name),required=spec?.required_columns||[];
  return '<article class="pw-import-file"><div class="pw-panel-heading"><h3>'+esc(file.name)+'</h3>'+badge(file.error?'Rejected':'Uploaded',file.error?'error':'success')+'</div><p>'+number(file.rows?.length||0)+' '+esc(t('records'))+'</p>'+(file.error?notice(file.error,'error'):'')+
   (state.imports.step===3&&!file.error?'<div class="pw-column-mapping">'+required.map(target=>field(target,select('map-'+target,[['','Select source column'],...file.headers.map(h=>[h,h])],file.mapping[target]||'','data-pw-mapping="'+esc(file.name)+'" data-target="'+esc(target)+'"'))).join('')+'</div>':'')+
   (state.imports.step===4&&!file.error?table('import-'+file.name.replace(/\W/g,'_'),file.rows.slice(0,25).map((r,i)=>({id:i+1,...Object.fromEntries(required.map(key=>[key,r[file.headers.indexOf(file.mapping[key])]]))})),[{key:'id',label:'Row'},...required.map(key=>({key,label:key}))]):'')+'</article>';
 }
 function importer(){
  const imp=state.imports,schemas=state.schemas?.files||[];let body='';
  if(imp.step===0)body=panel('Select dataset',field('Reference schema',select('import-dataset',[['enterprise','Enterprise CSV schema'],['fmcg1000','1,000-SKU reference schema']],imp.dataset))+notice('This wizard stages CSV files using the existing interface schema. It does not replace the active optimization dataset.'));
  if(imp.step===1)body=panel('Select interface',field('CSV interface',select('import-interface',[['','All available interfaces'],...schemas.map(f=>[f.name,f.name])],imp.interface))+table('interfaces',schemas.filter(s=>!imp.interface||s.name===imp.interface).map(s=>({id:s.name,name:s.name,description:s.description,columns:s.required_columns.join(', '),status:'Staging only'})),[{key:'id',label:'Interface'},{key:'description',label:'Business entity'},{key:'columns',label:'Expected schema'},{key:'status',label:'Solver integration'}]));
  if(imp.step===2)body=panel('Upload files','<label class="pw-file-drop"><strong>'+esc(t('Select CSV files'))+'</strong><span>'+esc(t('Choose one or more files matching the interface filenames.'))+'</span><input type="file" accept=".csv,text/csv" multiple data-pw-upload></label>'+imp.files.map(importFileCard).join(''));
  if(imp.step===3)body=panel('Map columns',notice('Map every expected column to one source column. The client only reorders columns; it does not invent or transform business values.')+imp.files.map(importFileCard).join(''));
  if(imp.step===4)body=panel('Preview records','<p>'+esc(t('Preview shows up to 25 source rows per file. All rows are checked before staging.'))+'</p>'+imp.files.map(importFileCard).join(''));
  if(imp.step===5)body=panel('Validate',button('import-validate','Validate','', 'primary')+(imp.validation?notice(imp.validation.valid?'The selected files passed client structural validation.':'Review the structural validation errors.',imp.validation.valid?'success':'error')+(imp.validation.errors||[]).map(e=>notice(e,'error')).join(''):'')+notice('Business validation not performed')+notice('Referential integrity, food-safety compliance and operational integration are not verified by CSV staging.'));
  if(imp.step===6)body=panel('Confirm staging','<p>'+esc(t('The server validates the exact template headers and row shape, then writes an isolated staged batch. Existing datasets remain unchanged.'))+'</p>'+button('import-confirm','Confirm staging',imp.validation?.valid?'':'disabled','primary'));
  if(imp.step===7)body=panel('Integration status',imp.stage?badge('Staged','warning')+'<dl class="pw-detail-list"><div><dt>'+esc(t('Batch ID'))+'</dt><dd>'+esc(imp.stage.batch_id)+'</dd></div><div><dt>'+esc(t('Server status'))+'</dt><dd>'+esc(imp.stage.status)+'</dd></div><div><dt>'+esc(t('Files received'))+'</dt><dd>'+number(imp.stage.files?.length||0)+'</dd></div></dl>'+notice(imp.stage.notice||'Staged CSV data is not connected to the optimizer.','warning')+table('staged-files',(imp.stage.files||[]).map(f=>({...f,id:f.name})),[{key:'id',label:'File'},{key:'rows',label:'Records'},{key:'columns',label:'Columns'},{key:'bytes',label:'Bytes'}]):empty('No batch has been staged.','data-import','Import Data'));
  return header('Data import','Validate and stage CSV interfaces with explicit integration status.')+stepper(IMPORT_STEPS,imp.step,'import-step')+body+'<footer class="pw-workflow-footer">'+button('import-prev','Previous',imp.step===0?'disabled':'')+'<span>'+esc(t(IMPORT_STEPS[imp.step]))+'</span>'+button('import-next','Next',imp.step===7?'disabled':'','primary')+'</footer>';
 }
 function samples(){return header('Sample datasets','Load a supported solver sample or inspect clearly identified reference data.')+sourceLine()+datasetCards()+panel('Reference downloads','<p>'+esc(t('Large reference datasets are available for inspection and CSV staging. They are not automatically loaded into the optimizer.'))+'</p>'+button('navigate','CSV Input Gateway','data-target="data-import"')+button('navigate','Implementation readiness','data-target="readiness"'));}
 function quality(){
  const readiness=state.readiness,staged=state.imports.stage;
  return header('Data quality','Review observed validation and integration evidence without synthetic quality scores.')+sourceLine()+
   '<div class="pw-metrics">'+metric('Uploaded files',state.imports.files.length,'')+metric('Staged files',staged?.files?.length??null,'','Current browser session')+metric('Business validation',null,'','Not performed by CSV staging')+metric('Operational readiness',null,'','Requires business approval and integration evidence')+'</div>'+
   panel('Current integration evidence',notice(staged?.notice||'No CSV batch has been staged in this planning session.')+button('navigate','Data import','data-target="data-import"','primary'))+
   panel('Dataset readiness',table('dataset-quality',(state.datasets?.datasets||[]).map(d=>({id:d.id,name:d.name,integration:d.status,synthetic:d.synthetic?'Synthetic':'Unclassified',ready:d.solver_ready?'Ready for supported sample optimization':'Reference only'})),[{key:'id',label:'Dataset'},{key:'name',label:'Name'},{key:'integration',label:'Integration status'},{key:'synthetic',label:'Classification'},{key:'ready',label:'Optimization readiness'}]))+
   (readiness?panel('Business validation gate',notice(readiness.food_safety_gate?.ready?'The recorded food-safety gate is ready.':'Food-safety requirements are not operationally validated.','warning')+button('navigate','Implementation readiness','data-target="readiness"')):'');
 }

 function masterRows(section){
  const base=current(),rows=[];let columns=[{key:'id',label:'Identifier'},{key:'entity',label:'Entity'},{key:'measure',label:'Measure'}];
  if(!base)return {rows,columns};
  if(['plants','demand','components','calendar'].includes(section)){
   columns.push(...Array.from({length:base.periods},(_,i)=>({key:'w'+i,label:t('Week')+' '+(i+1)})));
   const series=(id,entity,measure,values,path)=>rows.push({id,entity,measure,...Object.fromEntries(values.map((v,i)=>['w'+i,v])),_path:path,_values:values});
   if(section==='plants'||section==='calendar')for(const [p,data]of Object.entries(base.plants)){
    if(section==='plants')series(p+':capacity',p,'Per-SKU production bound',data.capacity,['plants',p,'capacity']);
    series(p+':labor',p,'Shared labor hours',data.labor_hours,['plants',p,'labor_hours']);
   }
   if(section==='demand')for(const [m,skus]of Object.entries(base.demand))for(const [s,values]of Object.entries(skus))series(m+':'+s,m,s,values,['demand',m,s]);
   if(section==='components')for(const [p,data]of Object.entries(base.plants))for(const [c,values]of Object.entries(data.components))series(p+':'+c,p,c,values,['plants',p,'components',c]);
  }else if(section==='inventory'){
   columns.push({key:'quantity',label:'Quantity'});
   for(const [dc,data]of Object.entries(base.dcs))for(const [s,value]of Object.entries(data.opening_inventory||{}))rows.push({id:dc+':'+s+':opening',entity:dc,measure:s+' · opening stock',quantity:value,_path:['dcs',dc,'opening_inventory',s],_values:[value],_scalar:true});
   for(const [dc,data]of Object.entries(base.dcs))for(const [s,value]of Object.entries(data.safety_stock||{}))rows.push({id:dc+':'+s+':safety',entity:dc,measure:s+' · terminal safety stock',quantity:value,_path:['dcs',dc,'safety_stock',s],_values:[value],_scalar:true});
  }else if(section==='products'){
   columns=[{key:'id',label:'SKU'},{key:'labor',label:'Labor hours per unit'},{key:'bom',label:'Bill of materials'}];
   for(const [id,s]of Object.entries(base.skus))rows.push({id,labor:s.labor_hours,bom:JSON.stringify(s.bom)});
  }else if(section==='lanes'){
   columns=[{key:'id',label:'Lane'},{key:'kind',label:'Direction'},{key:'source',label:'Source'},{key:'target',label:'Destination'},{key:'capacity',label:'Per-SKU weekly capacity'},{key:'cost',label:'Unit freight cost'},{key:'lead',label:'Inbound lead time (weeks)'}];
   for(const kind of ['inbound','outbound'])for(const lane of base[kind+'_lanes'])rows.push({id:kind+':'+lane.from+'::'+lane.to,kind,source:lane.from,target:lane.to,capacity:lane.capacity,cost:lane.cost,lead:kind==='inbound'?lane.lead_periods:null});
  }
  return {rows,columns};
 }
 function master(){
  const sections=[['products','Products'],['plants','Plants'],['demand','Demand'],['components','Materials'],['inventory','Inventory'],['lanes','Transportation lanes']];
  const data=masterRows(state.master.section),editable=['plants','demand','components','inventory'].includes(state.master.section);
  return header('Master data','Inspect the active solver snapshot and validate permitted input changes.')+sourceLine()+'<nav class="pw-tabs">'+sections.map(([key,label])=>button('master-section',label,'data-section="'+key+'" aria-pressed="'+(state.master.section===key)+'"',state.master.section===key?'primary':'tertiary')).join('')+'</nav>'+
   notice('Changes affect the working scenario only. Existing optimization results become outdated until you run again.')+table('master',data.rows,data.columns,{editable,groupable:true});
 }
 function operational(){
  const result=options.result,base=current();
  if(route==='calendar'){
   const data=masterRows('calendar');
   return header('Calendar and scheduling','Weekly labor availability from the active scenario.')+sourceLine()+table('calendar',data.rows,data.columns)+notice('Daily scheduling, shift selection, detailed sequencing and calendar decision modes are not implemented. Weekly labor input adjustments remain available in Master data.')+button('navigate','Edit planning inputs','data-target="master-data"');
  }
  if(route==='production'){
   const rows=result?.production_by_line?.length?result.production_by_line.map((r,i)=>({...r,id:i+1})):result?.flows?.filter(f=>f.kind==='prod').map((f,i)=>({id:i+1,plant:f.route[0],sku:f.route[1],week:f.route[2]+1,quantity:f.quantity}))||[];
   return header('Production planning','Inspect actual optimized production and supported resource decisions.')+sourceLine()+(result?resultMetrics(result)+table('production',rows,[{key:'id',label:'Record'},{key:'plant',label:'Plant'},{key:'sku',label:'SKU'},{key:'line_id',label:'Production line'},{key:'week',label:'Week'},{key:'quantity',label:'Production quantity'}],{groupable:true}):empty())+
    panel('Planning capabilities',notice(base?.line_capabilities?'The selected sample includes line selection and aggregate weekly batch limits.':'Line-level output requires a dataset with line capabilities. This snapshot uses plant-level production.')+'<div class="pw-actions">'+button('navigate','Decision configuration','data-target="decisions"')+button('navigate','Decision workbench','data-target="decision-lab"')+button('ask-ai','Ask AI Copilot','data-question="Explain the measured production bottlenecks in this scenario."')+'</div><p class="pw-note">'+esc(t('Packaging is not modeled as a separate resource. Cleaning, allergen sequencing and detailed production schedules are not operationally implemented.'))+'</p>');
  }
  if(route==='purchasing'){
   return header('Purchasing planning','Inspect calculated supplier allocation and purchase quantities.')+sourceLine()+(result&&base?.supplier_sources?.length?'<div class="pw-metrics">'+metric('Purchasing cost',result.procurement_cost_eur,'EUR')+metric('Raw-material holding cost',result.raw_material_holding_cost_eur,'EUR')+'</div>'+table('purchasing',(result.sourcing_decisions||[]).map((r,i)=>({...r,id:i+1})),[{key:'id',label:'Record'},{key:'supplier_id',label:'Supplier'},{key:'plant',label:'Plant'},{key:'component',label:'Material'},{key:'week',label:'Week'},{key:'quantity',label:'Purchase quantity'},{key:'unit_cost_eur',label:'Unit price (EUR)'}],{groupable:true}):empty('Supplier purchasing requires the supported master-data sample.','sample-data','Load dataset'))+
    notice('Supplier lead-time scheduling, contract validity and purchase-order date decisions are not fully represented. Supplier availability is not proof of operational delivery readiness.');
  }
  const inventory=result?Object.entries(result.closing_inventory||{}).flatMap(([dc,skus])=>Object.entries(skus).map(([sku,quantity])=>({id:dc+':'+sku,dc,sku,quantity}))):[];
  return header('Inventory planning','Inspect calculated closing stock, safety buffers and material inventory.')+sourceLine()+(result?resultMetrics(result)+table('inventory',inventory,[{key:'id',label:'Record'},{key:'dc',label:'Distribution centre'},{key:'sku',label:'SKU'},{key:'quantity',label:'Closing quantity'}],{groupable:true})+panel('Inventory by distribution centre',bars(Object.entries(result.inventory_by_dc||{}).map(([label,r])=>({label,value:r.closing})),{unit:t('units')})):empty())+
   notice('Inventory value, expiry exposure, FEFO and batch traceability are unavailable. Holding cost is not inventory value.')+button('navigate','Configure inventory inputs','data-target="master-data"');
 }
 function objectiveView(){
  const objectives=state.catalogue?.objectives||[],kpis=state.catalogue?.kpis||[];
  return header('Objectives and KPIs','Use the supported weighted policies and inspect canonical KPI definitions.')+sourceLine()+panel('Optimization objective',field('Solver policy',select('policy',POLICIES,state.policy))+notice('This selects an existing solver policy. It does not create independent objective weights or a Pareto optimization mode.'))+
   table('objectives',objectives.map(o=>({...o})),[{key:'id',label:'Objective ID'},{key:'name',label:'Objective'},{key:'formula',label:'Formula'},{key:'status',label:'Support status'}])+
   panel('KPI definitions',table('kpis',kpis.map(k=>({...k})),[{key:'id',label:'KPI ID'},{key:'name',label:'KPI'},{key:'formula',label:'Formula'},{key:'unit',label:'Unit'},{key:'status',label:'Support status'}]));
 }
 function analytics(){
  const r=options.result;
  if(['diagnostics','solver-steps'].includes(route))return header('Solver diagnostics','Inspect recorded mathematical execution evidence.')+(r?panel('Execution summary','<dl class="pw-detail-list">'+[['Solver engine',r.solver_engine],['Solver status',r.status],['Runtime (ms)',r.runtime_ms],['Variables',r.model_stats?.variables],['Integer variables',r.model_stats?.integer_variables],['Equality rows',r.model_stats?.equalities],['Inequality rows',r.model_stats?.inequalities],['Nonzero coefficients',r.model_stats?.nonzero_coefficients]].map(([k,v])=>'<div><dt>'+esc(t(k))+'</dt><dd>'+esc(v??t('Unavailable'))+'</dd></div>').join('')+'</dl>')+panel('Execution trace',table('trace',(r.execution_trace||[]).map(e=>({...e,id:e.step})),[{key:'id',label:'Step'},{key:'name',label:'Stage'},{key:'detail',label:'Detail'},{key:'elapsed_ms',label:'Elapsed (ms)'}])):empty());
  return header('Operational analytics','Analyze calculated service, modeled costs and resource utilization.')+sourceLine()+(r?resultMetrics(r)+'<div class="pw-two-col">'+panel('Demand versus supply',table('weekly',r.weekly_summary.map(w=>({...w,id:w.week})),[{key:'id',label:'Week'},{key:'demand',label:'Demand'},{key:'fulfilled',label:'Fulfilled'},{key:'shortage',label:'Unmet demand'},{key:'production',label:'Production'}]))+panel('Cost breakdown',bars(costs(r),{unit:'EUR'}))+panel('Shared labor utilization',bars(Object.entries(r.labor_utilization||{}).map(([label,v])=>({label,value:v.utilization_percent})),{unit:'%'}))+panel('Closing inventory',bars(Object.entries(r.inventory_by_dc||{}).map(([label,v])=>({label,value:v.closing})),{unit:t('units')}))+'</div>'+panel('Transportation utilization',table('lanes',(r.lane_utilization||[]).map((l,i)=>({...l,id:i+1})),[{key:'id',label:'Lane'},{key:'source',label:'Source'},{key:'target',label:'Destination'},{key:'peak_week',label:'Peak week'},{key:'peak_sku',label:'Peak SKU'},{key:'utilization_percent',label:'Peak utilization (%)'}]))+notice('OTIF, inventory valuation, packaging utilization and waste are not calculated. Production bounds and lane bounds are per SKU; shared labor is reported separately.'):empty());
 }
 function comparisonChoice(key){
  if(key==='current')return {id:'current',scenario:current(),result:context().results_stale?null:options.result,title:t('Current planning snapshot')};
  return state.comparison.loaded[key];
 }
 function comparable(a,b){return sameScope(a?.scenario,b?.scenario);}
 function comparison(){
  const c=state.comparison,list=state.plans||options.plans||[],a=comparisonChoice(c.reference),b=comparisonChoice(c.candidate),evidence=c.evidence;
  let content='';
  if(a?.result&&b?.result&&comparable(a,b)||evidence){
   const before=evidence?.baseline||a.result,after=evidence?.candidate||b.result;
   const metrics=[['Total supply chain cost','physical_cost_eur','EUR'],['Customer fill rate','fill_rate','%'],['Unmet demand','shortage','units'],['Fulfilled demand','fulfilled','units'],['Production volume','production','units'],['Closing inventory','inventory','units']];
   const measure=(r,key)=>key==='production'?(r.weekly_summary||[]).reduce((s,w)=>s+w.production,0):key==='inventory'?Object.values(r.closing_inventory||{}).reduce((s,skus)=>s+Object.values(skus).reduce((n,v)=>n+v,0),0):r[key];
   content=table('comparison',metrics.map(([label,key,unit])=>{const left=measure(before,key),right=measure(after,key),delta=right-left;return {id:key,metric:t(label),baseline:left,candidate:right,delta,relative:left?100*delta/Math.abs(left):null,unit:key==='fill_rate'?'percentage points':unit};}),[{key:'metric',label:'Metric'},{key:'baseline',label:'Baseline'},{key:'candidate',label:'Alternative'},{key:'delta',label:'Absolute variation'},{key:'relative',label:'Relative variation (%)'},{key:'unit',label:'Unit'}])+
    '<div class="pw-two-col">'+panel('Baseline assumptions','<p>'+esc(a?.scenario?.metadata?.name||t('Stored baseline'))+'</p>'+badge(before.status||'optimal','success'))+panel('Alternative assumptions','<p>'+esc(b?.scenario?.metadata?.name||t('Stored alternative'))+'</p>'+badge(after.status||'optimal','success'))+'</div>'+
    notice('Fill-rate absolute variation is measured in percentage points. Inventory value, OTIF and waste remain unavailable.');
  }else content=empty('Select comparable executed scenarios or explicitly calculate a comparison.','scenarios','Scenario management');
  const planOptions=[['','Select a plan'],['current','Current planning snapshot'],...list.map(p=>[p.id,p.name||p.title||p.policy+' · '+p.id.slice(0,8)])];
  return header('Scenario comparison','Compare actual results with matching horizons, SKU sets and market sets.',button('compare','Compare scenarios',!a?.scenario||!b?.scenario||!comparable(a,b)?'disabled':'','primary'))+
   '<div class="pw-compare-select">'+field('Baseline',select('compare-reference',planOptions,c.reference))+field('Alternative',select('compare-candidate',planOptions,c.candidate))+'</div>'+
   (a?.scenario&&b?.scenario&&!comparable(a,b)?notice('These scenarios are not directly comparable: planning horizons, SKU sets or market sets differ.','warning'):'')+content;
 }
 function drawer(){
  const d=state.drawer;if(!d)return '';
  let body='',title=d.title||'Details';
  if(d.type==='decision'){
   const item=d.item;title=item.name;
   body='<dl class="pw-detail-list">'+[['Decision ID',item.id],['Business domain',item.domain],['Mathematical support',item.implementation_status],['Mathematical mapping',item.model_variable_mapping],['Applicable scope',item.planning_granularity]].map(([k,v])=>'<div><dt>'+esc(t(k))+'</dt><dd>'+esc(v)+'</dd></div>').join('')+'</dl><h3>'+esc(t('Data requirements'))+'</h3><ul>'+(item.data_requirements||[]).map(v=>'<li>'+esc(v)+'</li>').join('')+'</ul><h3>'+esc(t('Configuration modes'))+'</h3>'+['OPTIMIZE','BASELINE','FIXED','BOUNDED','DISABLED'].map(mode=>'<p>'+badge(mode,(item.implemented_configuration_modes||[]).includes(mode)?'neutral':'warning')+' '+esc(t((item.implemented_configuration_modes||[]).includes(mode)?'Catalogue descriptor; current native solver behavior':'Not implemented'))+'</p>').join('')+button('navigate','Edit planning inputs','data-target="master-data"')+button('navigate','Constraint builder','data-target="constraint-builder"');
  }
  if(d.type==='edit'){
   title='Edit input';body='<p>'+esc(d.row.entity)+' · '+esc(d.row.measure)+'</p><div class="pw-form-grid">'+d.row._values.map((v,i)=>field(d.row._scalar?'Quantity':t('Week')+' '+(i+1),input('edit-'+i,v,'number','min="0" step="any" data-pw-edit-value="'+i+'"'))).join('')+'</div>'+notice('Apply validates the working snapshot. Optimization must be run again to refresh calculated results.')+button('apply-edit','Apply changes','', 'primary');
  }
  if(d.type==='reference'){body=table('reference-files',(d.data.files||[]).map(f=>({...f,id:f.name})),[{key:'id',label:'File',render:(v)=>'<button type="button" class="pw-text-button" data-pw-action="download-reference" data-file="'+esc(v)+'">'+esc(v)+'</button>'},{key:'size_bytes',label:'Bytes'}])+notice('Reference files are not automatically integrated with optimization.');}
  if(d.type==='infeasible'){title='Optimization infeasible';body=notice(d.message||'Mandatory restrictions prevented a feasible solution.','error')+'<dl class="pw-detail-list">'+Object.entries(d.diagnostics||{}).map(([key,v])=>'<div><dt>'+esc(human(key))+'</dt><dd>'+esc(typeof v==='object'?JSON.stringify(v):v)+'</dd></div>').join('')+'</dl>'+button('navigate','Constraint violations','data-target="constraint-violations"');}
  return '<div class="pw-drawer-backdrop" data-pw-action="close-drawer"></div><aside class="pw-drawer" role="dialog" aria-modal="true" aria-labelledby="pw-drawer-title" tabindex="-1"><div class="pw-panel-heading"><h2 id="pw-drawer-title">'+esc(t(title))+'</h2>'+button('close-drawer','Close','aria-label="'+esc(t('Close'))+'"','tertiary')+'</div>'+body+'</aside>';
 }

 function capture(){
  const q=name=>root.querySelector('[name="'+name+'"]');
  if(q('policy'))state.policy=q('policy').value;
  if(q('guide-mode'))state.guide.mode=q('guide-mode').value;
  if(q('guide-name'))state.guide.name=q('guide-name').value;
  if(q('lab-name'))state.lab.name=q('lab-name').value;
  if(q('lab-provider'))state.lab.provider=q('lab-provider').value;
  if(q('lab-use-llm'))state.lab.use_llm=q('lab-use-llm').checked;
  if(q('import-dataset'))state.imports.dataset=q('import-dataset').value;
  if(q('import-interface'))state.imports.interface=q('import-interface').value;
 }
 function render(){
  if(destroyed)return;
  const active=root.contains(document.activeElement)?document.activeElement:null,focusName=active?.name;
  let selection=null;try{if(active&&typeof active.selectionStart==='number')selection=[active.selectionStart,active.selectionEnd];}catch{}
  translationCleanup?.();root.classList.add('planning-workspaces');
  let content=route==='planning'?guide():route==='decisions'?decisions():route==='decision-lab'?lab():route==='data-import'?importer():route==='data-quality'?quality():['sample-data','datasets'].includes(route)?samples():['before-after','comparison'].includes(route)?comparison():route==='objectives'?objectiveView():['analytics','diagnostics','solver-steps'].includes(route)?analytics():['production','purchasing','inventory','calendar'].includes(route)?operational():master();
  root.innerHTML=(state.error?notice(state.error,'error'):'')+(state.message?notice(state.message,'success'):'')+(state.loading?'<div class="pw-loading" role="status">'+esc(t('Loading workspace'))+'…</div>':'')+content+drawer();
  if(state.busy)root.querySelectorAll('button,input,select,textarea').forEach(el=>{el.disabled=true;});
  translationCleanup=translateDOM(root);
  if(focusName){const el=root.querySelector('[name="'+CSS.escape(focusName)+'"]');if(el){el.focus({preventScroll:true});if(selection)try{el.setSelectionRange(...selection);}catch{}}}
 }
 async function refresh(){
  const id=++request,tasks=[];
  const need=(key,path)=>{if(!state[key])tasks.push([key,path]);};
  if(['planning','sample-data','datasets','data-quality'].includes(route))need('datasets','/api/ui/datasets');
  if(['decisions','objectives'].includes(route))need('catalogue','/planning/catalogues');
  if(route==='planning')need('sessions','/api/ui/sessions');
  if(route==='decision-lab'){
   need('sequences','/api/ui/sequences');
   if(!state.lab.baseline)state.lab.baseline=clone(current());
  }
  if(route==='data-import')need('schemas','/datasets/schema');
  if(route==='data-quality')need('readiness','/implementation/readiness');
  if(['before-after','comparison'].includes(route))need('plans','/plans');
  if(!tasks.length){render();return;}
  state.loading=true;render();
  const results=await Promise.allSettled(tasks.map(async([key,path])=>[key,await read(path)]));
  if(destroyed||id!==request)return;
  results.forEach((result,i)=>{if(result.status==='fulfilled'){const [key,data]=result.value;state[key]=key==='plans'?(data.plans||data):data;}else state.error=result.reason?.message||String(result.reason);});
  state.loading=false;render();
 }
 async function task(fn){
  if(state.busy)return;capture();state.busy=true;state.error='';state.message='';render();
  try{await fn();}catch(error){state.error=error.message||String(error);emit('operation_failed',state.error,{workspace:route});}
  finally{state.busy=false;if(!destroyed)render();}
 }
 function resetLabResult(){state.lab.assessment=null;state.lab.report=null;}
 async function loadedDataset(id,parameters={}){
  const data=await call('/api/ui/datasets/'+encodeURIComponent(id)+'/load',parameters);
  options.scenario=data.scenario;options.result=null;options.context={...context(),...data.context,results_stale:true};
  state.guide.validation=data.validation;state.guide.executed=null;
  if(state.lab.items.length)state.pendingContext=true;else state.lab.baseline=clone(data.scenario);
  await options.onContextChange?.({...data.context,draft_scenario:data.scenario,results_stale:true});
  state.message='Dataset loaded. Run optimization to calculate its results.';
  emit('dataset_loaded',state.message,{dataset_id:id});
 }
 async function readFiles(files){
  if(files.length>16)throw Error('Select at most 16 CSV interfaces.');
  if(files.reduce((sum,f)=>sum+f.size,0)>200000000)throw Error('CSV batch exceeds the server limit of 200 MB.');
  const result=[];
  for(const file of files){
   if(file.size>180000000)throw Error(file.name+': maximum supported size is 180 MB.');
   const spec=state.schemas?.files?.find(f=>f.name===file.name);
   if(!spec){result.push({name:file.name,error:'Filename does not match an available interface.',rows:[],headers:[],mapping:{}});continue;}
   try{
    const text=await file.text(),all=[];let count=0;
    for(const row of parseCSVRows(text)){all.push(row);if(++count%500===0)await new Promise(resolve=>setTimeout(resolve,0));}
    const headers=all.shift()||[];
    if(!headers.length||new Set(headers).size!==headers.length)throw Error('CSV headers are missing or duplicated.');
    result.push({name:file.name,headers,rows:all,mapping:Object.fromEntries(spec.required_columns.map(key=>[key,headers.includes(key)?key:'']))});
   }catch(error){result.push({name:file.name,error:error.message,rows:[],headers:[],mapping:{}});}
  }
  state.imports.files=result;state.imports.validation=null;state.imports.stage=null;
  if(result.some(f=>!f.error))state.imports.step=3;
 }
 function validateImport(){
  const errors=[],files=state.imports.files;
  if(!files.length)errors.push('Select CSV files before validation.');
  if(new Set(files.map(f=>f.name)).size!==files.length)errors.push('Duplicate interface filenames are not permitted.');
  for(const file of files){
   if(file.error){errors.push(file.name+': '+file.error);continue;}
   const columns=state.schemas.files.find(s=>s.name===file.name)?.required_columns||[];
   if(!file.rows.length)errors.push(file.name+': No data rows.');
   if(columns.some(c=>!file.headers.includes(file.mapping[c])))errors.push(file.name+': Map every expected column.');
   const mapped=columns.map(c=>file.mapping[c]);if(new Set(mapped).size!==mapped.length)errors.push(file.name+': Source columns must map uniquely.');
   const malformed=file.rows.findIndex(row=>row.length!==file.headers.length);
   if(malformed>=0)errors.push(file.name+': Malformed column count at data row '+(malformed+1));
  }
  state.imports.validation={valid:!errors.length,errors};return !errors.length;
 }
 async function dispatch(action,el){
  capture();
  const actionInputs={horizon:root.querySelector('[name="guide-periods"]')?.value,plant:root.querySelector('[name="scope-plant"]')?.value,editValues:Array.from(root.querySelectorAll('[data-pw-edit-value]')).map(el=>el.value)};
  const index=Number(el.dataset.index),key=el.dataset.table;
  if(action==='navigate'){navigate(el.dataset.target);return;}
  if(action==='ask-ai'){options.onOpenAI?.({question:el.dataset.question,workspace:route,context:clone(context()),scenario:current(),result:options.result});return;}
  if(action==='close-drawer'){state.drawer=null;render();return;}
  if(action==='guide-step'){state.guide.step=Number(el.dataset.step);render();return;}
  if(action==='guide-next'||action==='guide-prev'){state.guide.step=Math.max(0,Math.min(7,state.guide.step+(action==='guide-next'?1:-1)));render();return;}
  if(action==='decision-domain'){state.domain=el.dataset.domain;render();return;}
  if(action==='decision-details'){state.drawer={type:'decision',item:state.catalogue.decisions.find(d=>d.id===el.dataset.id)};render();root.querySelector('.pw-drawer')?.focus();return;}
  if(action==='master-section'){state.master.section=el.dataset.section;render();return;}
  if(action==='lab-select'){state.lab.selected=index;render();return;}
  if(action==='lab-baseline'){state.lab.selected=-1;render();return;}
  if(action==='lab-add'){
   if(!state.lab.baseline)state.lab.baseline=clone(current());if(!state.lab.baseline)throw Error('Load a dataset first.');
   if(state.lab.items.length>=8)return;
   state.lab.items.push({action:defaultAction('plant_capacity',state.lab.baseline),enabled:true});state.lab.selected=state.lab.items.length-1;resetLabResult();render();return;
  }
  if(action==='lab-duplicate'){if(state.lab.items.length>=8)return;state.lab.items.splice(index+1,0,clone(state.lab.items[index]));state.lab.selected=index+1;resetLabResult();render();return;}
  if(action==='lab-remove'){state.lab.items.splice(index,1);state.lab.selected=Math.min(index,state.lab.items.length-1);resetLabResult();render();return;}
  if(action==='lab-up'||action==='lab-down'){
   const next=index+(action==='lab-up'?-1:1);if(next<0||next>=state.lab.items.length)return;
   [state.lab.items[index],state.lab.items[next]]=[state.lab.items[next],state.lab.items[index]];state.lab.selected=next;resetLabResult();render();return;
  }
  if(action==='import-step'){state.imports.step=Number(el.dataset.step);render();return;}
  if(action==='import-next'||action==='import-prev'){state.imports.step=Math.max(0,Math.min(7,state.imports.step+(action==='import-next'?1:-1)));render();return;}
  if(action==='import-validate'){validateImport();render();return;}
  if(action==='table-prev'||action==='table-next'){state.tables[key].page+=action==='table-next'?1:-1;render();return;}
  if(action==='export-table'){
   const cfg=state.tables[key],data=state.tableData[key],columns=data.columns.filter(c=>!cfg.hidden.includes(c.key));
   const rows=data.rows.filter((r,i)=>(!cfg.selected.length||cfg.selected.includes(String(r.id??i)))&&(!cfg.query||data.columns.some(c=>String(r[c.key]??'').toLocaleLowerCase().includes(cfg.query.toLocaleLowerCase())))&&(!cfg.filterKey||!cfg.filterValue||String(r[cfg.filterKey])===cfg.filterValue));
   download('\uFEFF'+encodeCSV([columns.map(c=>t(c.label)),...rows.map(r=>columns.map(c=>r[c.key]))],{spreadsheet:true}),key+'.csv');return;
  }
  if(action==='edit-row'){
   const data=state.tableData[key],row=data.rows.find((r,i)=>String(r.id??i)===el.dataset.id);if(!row?._path)return;
   state.drawer={type:'edit',row:clone(row)};render();root.querySelector('.pw-drawer')?.focus();return;
  }
  if(action==='lab-export'){download(JSON.stringify({name:state.lab.name,baseline:state.lab.baseline,policy:state.policy,decisions:state.lab.items.map(i=>canonicalAction(i.action)),enabled:state.lab.items.map(i=>i.enabled)},null,2),'decision-sequence.json','application/json');return;}
  await task(async()=>{
   if(action==='load-dataset'){
    if(current()&&!window.confirm(t('Loading a dataset creates a new planning context. Continue?')))return;
    await loadedDataset(el.dataset.id);return;
   }
   if(action==='validate-data'){
    if(!current())throw Error('Select a dataset first.');
    state.guide.validation=await call('/scenarios/validate',current());state.message='The solver snapshot passed scenario shape validation.';emit('data_validated',state.message);return;
   }
   if(action==='apply-scope'){
    const horizon=Number(actionInputs.horizon),plant=actionInputs.plant;
    if(!Number.isInteger(horizon)||horizon<1||horizon>52)throw Error('Planning horizon must be an integer from 1 to 52 weeks.');
    if(horizon!==current()?.periods){
     const id=context().dataset_id||'compact';
     if(!['compact','master-data-test'].includes(id))throw Error('Change the horizon through a supported optimization-ready dataset.');
     if(!window.confirm(t('Changing the horizon creates a new planning context. Continue?')))return;
     await loadedDataset(id,{horizon});
    }
    await options.onContextChange?.({selected_plants:plant==='*'?Object.keys(current()?.plants||{}):[plant],policy:state.policy});
    state.message='Planning scope updated.';return;
   }
   if(action==='save-session'){
    const g=state.guide,body={...(g.id?{id:g.id,expected_version:g.version}:{}),name:g.name,workspace:'planning',step:g.step,mode:g.mode,policy:state.policy,scenario_id:context().scenario_id||null,scenario:current(),configuration:{selected_plants:context().selected_plants||[],decisions:state.lab.items,sequence_name:state.lab.name,context:clone(context())}};
    const saved=await call('/api/ui/sessions',body);g.id=saved.id;g.version=saved.version;state.sessions=await read('/api/ui/sessions');state.message='Planning session saved.';emit('planning_session_saved',state.message,{session_id:saved.id});return;
   }
   if(action==='run-optimization'){
    if(!current())throw Error('Select a dataset first.');
    const inputSnapshot=clone(current()),data=await startExecution(call,{scenario:inputSnapshot,policy:state.policy,context:context(),channel:'template',instruction:'Run optimization from Guided Planning'});
    const result=data.result||data;
    if(data.context)options.context={...context(),...data.context};
    if(result.status!=='optimal'){
     if(data.context)await options.onContextChange?.({...data.context,draft_scenario:data.baseline||inputSnapshot,results_stale:false});
     state.drawer={type:'infeasible',message:result.message||data.message,diagnostics:result.diagnostics};
     emit(result.status==='infeasible'?'optimization_infeasible':'optimization_failed',result.message||'Optimization did not produce a feasible plan.',{execution_id:data.execution_id});return;
    }
    state.guide.executed=data;state.guide.step=6;options.scenario=data.scenario||current();options.result=result;
    const measuredBefore=data.baseline?.status==='optimal'?data.baseline:options.baseline?.status==='optimal'?options.baseline:null;
    options.onScenario?.(data.scenario||current(),measuredBefore,result,{title:state.guide.name,executionId:data.execution_id,source:'Guided Planning',context:data.context,baselineInput:data.baseline?.plants?data.baseline:inputSnapshot,baselineScenario:inputSnapshot});
    state.message='Optimization completed.';emit('optimization_completed',state.message,{execution_id:data.execution_id,plan_id:data.plan_id});return;
   }
   if(action==='lab-active-context'){
    if(state.lab.items.length&&!window.confirm(t('Use the active planning snapshot and clear this unsaved sequence?')))return;
    Object.assign(state.lab,{baseline:clone(current()),items:[],assessment:null,id:null,version:null,selected:0});state.pendingContext=false;return;
   }
   if(action==='lab-save'){
    const l=state.lab;if(!l.baseline)throw Error('Load a dataset first.');
    const saved=await call('/api/ui/sequences',{...(l.id?{id:l.id,expected_version:l.version}:{}),name:l.name,decisions:l.items.map(i=>canonicalAction(i.action)),enabled:l.items.map(i=>i.enabled),policy:state.policy,baseline:l.baseline,baseline_id:context().baseline_id||''});
    l.id=saved.id;l.version=saved.version;state.sequences=await read('/api/ui/sequences');state.message='Decision sequence saved.';emit('decision_sequence_saved',state.message,{sequence_id:saved.id});return;
   }
   if(action==='lab-evaluate'){
    const l=state.lab;if(!l.baseline)l.baseline=clone(current());if(!l.baseline)throw Error('Load a dataset first.');
    const decisions=l.items.filter(i=>i.enabled).map(i=>canonicalAction(i.action));
    const data=await call('/decision-lab',{baseline:l.baseline,decisions,policy:state.policy});l.assessment=data;
    options.onScenario?.(data.scenario,data.steps[0].result,data.steps.at(-1).result,{title:l.name,decisions,source:'Decision Lab',baselineScenario:l.baseline});
    state.message='Decision sequence evaluated.';emit('decision_sequence_evaluated',state.message,{steps:decisions.length});return;
   }
   if(action==='lab-report'){
    const l=state.lab;if(!l.baseline)throw Error('Load a dataset first.');
    const data=await call('/reports/scenario',{baseline:l.baseline,decisions:l.items.filter(i=>i.enabled).map(i=>canonicalAction(i.action)),policy:state.policy,use_llm:l.use_llm,provider:l.provider,format:'pptx'});
    window.downloadPowerPointReport(data);l.report=data;state.message='PowerPoint report generated.';emit('report_generated',state.message,{filename:data.presentation?.filename,format:'pptx'});return;
   }
   if(action==='import-confirm'){
    if(!validateImport())throw Error('Resolve structural validation errors before staging.');
    const files=state.imports.files.map(file=>{const columns=state.schemas.files.find(f=>f.name===file.name).required_columns;return {name:file.name,content:encodeCSV([columns,...file.rows.map(row=>columns.map(c=>row[file.headers.indexOf(file.mapping[c])]))])};});
    state.imports.stage=await call('/datasets/stage',{files});state.imports.step=7;emit('data_import_staged','CSV batch staged.',{batch_id:state.imports.stage.batch_id,status:state.imports.stage.status});return;
   }
   if(action==='apply-edit'){
    const d=state.drawer,row=d.row,candidate=clone(current()),values=actionInputs.editValues.map(value=>Number(value));
    if(values.some(v=>!Number.isFinite(v)||v<0))throw Error('Values must be finite nonnegative numbers.');
    let target=candidate;for(const p of row._path.slice(0,-1))target=target[p];target[row._path.at(-1)]=row._scalar?values[0]:values;
    await call('/scenarios/validate',candidate);options.scenario=candidate;options.context={...context(),results_stale:true};state.drawer=null;
    await options.onContextChange?.({draft_scenario:candidate,results_stale:true});state.message='Working inputs updated. Results are outdated until optimization runs again.';return;
   }
   if(action==='compare'){
    const a=comparisonChoice(state.comparison.reference),b=comparisonChoice(state.comparison.candidate);if(!comparable(a,b))throw Error('Select scenarios with matching horizons, markets and SKUs.');
    if(a.result&&b.result){state.comparison.evidence={baseline:a.result,candidate:b.result};return;}
    state.comparison.evidence=await call('/compare',{baseline:a.scenario,scenario:b.scenario,policy:state.policy});emit('scenario_comparison_completed','Scenario comparison completed.');return;
   }
   if(action==='reference-details'){
    const id=el.dataset.id==='fmcg1000'?'fmcg1000':'enterprise';const data=await read('/datasets/'+id);
    state.drawer={type:'reference',title:'Reference dataset',data,id};return;
   }
   if(action==='download-reference'){
    const downloader=options.downloadCsv||window.SupplyAuth?.downloadDataset;if(!downloader)throw Error('Authenticated dataset download is unavailable.');
    await downloader('/datasets/'+state.drawer.id+'/'+el.dataset.file);return;
   }
  });
 }

 function onClick(event){
  const element=event.target.closest('[data-pw-action]');if(!element||!root.contains(element)||element.disabled)return;
  void dispatch(element.dataset.pwAction,element).catch(error=>{state.error=error.message||String(error);render();});
 }
 function onInput(event){
  const el=event.target;
  if(el.dataset.pwTableSearch){const cfg=state.tables[el.dataset.pwTableSearch];cfg.query=el.value;cfg.page=0;render();}
 }
 function onChange(event){
  const el=event.target;
  if(el.matches('[data-pw-upload]')){const files=Array.from(el.files||[]);void task(()=>readFiles(files));return;}
  if(el.dataset.pwLabField){
   const item=state.lab.items[Number(el.dataset.index)],key=el.dataset.pwLabField;if(!item)return;
   item.action[key]=el.type==='number'?Number(el.value):el.value;
   if(key==='plant')item.action.component=Object.keys(state.lab.baseline.plants[item.action.plant]?.components||{})[0];
   if(key==='lane_type'||key==='source'){
    const lanes=state.lab.baseline[item.action.lane_type+'_lanes']||[];
    if(key==='lane_type')item.action.source=lanes[0]?.from;
    const valid=lanes.filter(l=>l.from===item.action.source);
    if(!valid.some(l=>l.to===item.action.target))item.action.target=valid[0]?.to;
   }
   resetLabResult();render();return;
  }
  if(el.name==='lab-type'){state.lab.items[state.lab.selected].action=defaultAction(el.value,state.lab.baseline);resetLabResult();render();return;}
  if(el.name==='lab-enabled'){state.lab.items[state.lab.selected].enabled=el.checked;resetLabResult();render();return;}
  if(el.name==='policy'){state.policy=el.value;resetLabResult();void options.onContextChange?.({policy:el.value});render();return;}
  if(el.name==='guide-mode'){state.guide.mode=el.value;return;}
  if(el.name==='import-dataset'){state.imports.dataset=el.value;return;}
  if(el.name==='import-interface'){state.imports.interface=el.value;render();return;}
  if(el.dataset.pwMapping){const file=state.imports.files.find(f=>f.name===el.dataset.pwMapping);if(file){file.mapping[el.dataset.target]=el.value;state.imports.validation=null;state.imports.stage=null;}return;}
  if(el.dataset.pwColumn){const cfg=state.tables[el.dataset.pwColumn];cfg.hidden=el.checked?cfg.hidden.filter(k=>k!==el.value):[...cfg.hidden,el.value];render();return;}
  if(el.dataset.pwRowSelect){const cfg=state.tables[el.dataset.pwRowSelect];cfg.selected=el.checked?[...new Set([...cfg.selected,el.dataset.id])]:cfg.selected.filter(k=>k!==el.dataset.id);return;}
  if(el.dataset.pwFilterKey){const cfg=state.tables[el.dataset.pwFilterKey];cfg.filterKey=el.value;cfg.filterValue='';cfg.page=0;render();return;}
  if(el.dataset.pwFilterValue){const cfg=state.tables[el.dataset.pwFilterValue];cfg.filterValue=el.value;cfg.page=0;render();return;}
  if(el.dataset.pwGroup){state.tables[el.dataset.pwGroup].group=el.value;render();return;}
  if(el.dataset.pwPageSize){state.tables[el.dataset.pwPageSize].size=Number(el.value);state.tables[el.dataset.pwPageSize].page=0;render();return;}
  if(el.name==='lab-load'&&el.value){
   const id=el.value;void task(async()=>{if(state.lab.items.length&&!window.confirm(t('Load this saved sequence and replace the current unsaved edits?')))return;
    const saved=await read('/api/ui/sequences/'+encodeURIComponent(id));
    Object.assign(state.lab,{id:saved.id,version:saved.version,name:saved.name,baseline:clone(saved.scenario||saved.baseline||current()),items:(saved.decisions||[]).map((a,i)=>({action:clone(a),enabled:saved.enabled?.[i]!==false})),selected:0,assessment:null});
    state.policy=saved.policy;state.pendingContext=false;
   });return;
  }
  if(el.name==='guide-session'&&el.value){
   const id=el.value;void task(async()=>{const saved=await read('/api/ui/sessions/'+encodeURIComponent(id)),cfg=saved.configuration||{};
    Object.assign(state.guide,{id:saved.id,version:saved.version,name:saved.name,step:saved.step||0,mode:saved.mode||'standard',executed:null,validation:null});
    state.policy=saved.policy||'balanced';if(cfg.decisions)state.lab.items=clone(cfg.decisions);
    if(saved.scenario){options.scenario=clone(saved.scenario);options.result=null;state.lab.baseline=clone(saved.scenario);}
    const restored={...Object.fromEntries(['company','industry','dataset_id','horizon','granularity','selected_plants','language'].filter(k=>cfg.context?.[k]!==undefined).map(k=>[k,cfg.context[k]])),scenario_id:saved.scenario_id,draft_scenario:saved.scenario,policy:state.policy,results_stale:true};
    options.context={...context(),...restored};
    await options.onContextChange?.(restored);state.message='Planning session resumed.';
   });return;
  }
  if(['compare-reference','compare-candidate'].includes(el.name)){
   const side=el.name==='compare-reference'?'reference':'candidate',id=el.value;state.comparison[side]=id;state.comparison.evidence=null;
   if(!id||id==='current'){render();return;}
   void task(async()=>{state.comparison.loaded[id]=await read('/plans/'+encodeURIComponent(id));});return;
  }
 }
 function onSort(event){
  const el=event.target.closest('[data-pw-sort]');if(!el)return;
  const cfg=state.tables[el.dataset.pwSort];cfg.desc=cfg.sort===el.dataset.key?!cfg.desc:false;cfg.sort=el.dataset.key;render();
 }
 function onKey(event){
  if(!root.isConnected||!state.drawer)return;
  if(event.key==='Escape'){state.drawer=null;render();event.preventDefault();}
  if(event.key==='Tab'){
   const drawer=root.querySelector('.pw-drawer'),focusable=Array.from(drawer?.querySelectorAll('button:not(:disabled),a,input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex="0"]')||[]);
   if(!focusable.length)return;const first=focusable[0],last=focusable.at(-1);
   if(event.shiftKey&&document.activeElement===first){last.focus();event.preventDefault();}
   else if(!event.shiftKey&&document.activeElement===last){first.focus();event.preventDefault();}
  }
 }
 root.addEventListener('click',onClick);root.addEventListener('click',onSort);root.addEventListener('input',onInput);root.addEventListener('change',onChange);document.addEventListener('keydown',onKey);
 const unsubscribe=subscribeLanguage(()=>{if(root.isConnected)render();});
 void refresh();
 return {
  update(next){
   if(destroyed)return;capture();const previousContext=String(context().dataset_id||'')+':'+String(context().scenario_id||''),previousRoute=route;
   options={...options,...next};route=next.route||route;
   const nextContext=String(context().dataset_id||'')+':'+String(context().scenario_id||'');
   if(previousContext!==nextContext&&state.lab.items.length)state.pendingContext=true;
   if(next.context?.policy&&state.policy!==next.context.policy)state.policy=next.context.policy;
   if(previousRoute!==route)void refresh();else render();
  },
  destroy(){destroyed=true;request++;translationCleanup?.();unsubscribe?.();root.removeEventListener('click',onClick);root.removeEventListener('click',onSort);root.removeEventListener('input',onInput);root.removeEventListener('change',onChange);document.removeEventListener('keydown',onKey);root.replaceChildren();}
 };
}
