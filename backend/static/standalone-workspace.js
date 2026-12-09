import {mountWorkspace,workRoutes} from '/ui/workspace.js';
const readinessStyles=document.createElement('link');readinessStyles.rel='stylesheet';readinessStyles.href='/ui/readiness.css';document.head.append(readinessStyles);
let mounted=null;
const panel=document.createElement('section');panel.id='intelligent-workspace-root';panel.hidden=true;
document.querySelector('.layout main').prepend(panel);
const readiness=document.createElement('section');readiness.id='readiness';readiness.className='panel intelligent-workspace standalone-readiness';readiness.hidden=true;readiness.setAttribute('aria-live','polite');
document.querySelector('.layout main').prepend(readiness);
const groups=[['Constraint Workbench',[['constraint-builder','Manual Constraint Builder'],['constraint-assistant','AI Constraint Assistant'],['constraints','Active Constraints'],['constraint-violations','Constraint Violations']]],['AI Workspace',[['ai','AI Supply Planner'],['prompt-catalogue','AI Prompt Catalogue'],['prompt-management','AI Prompt Management'],['prompt-playground','Prompt Playground']]]];
const nav=document.createElement('div');nav.className='standalone-workspace-nav';
groups.forEach(([title,items])=>{const heading=document.createElement('strong');heading.textContent=title;nav.append(heading);items.forEach(([id,label])=>{const a=document.createElement('a');a.href='#'+id;a.textContent=label;nav.append(a);});});
const readinessLink=document.createElement('a');readinessLink.href='#readiness';readinessLink.textContent='Implementation Readiness';
const readinessHeading=document.createElement('strong');readinessHeading.textContent='Delivery Management';
nav.append(readinessHeading,readinessLink);
document.querySelector('aside').append(nav);
let readinessLoaded=false;
async function loadReadiness(){
 readiness.replaceChildren();
 const heading=document.createElement('h2');heading.textContent='Implementation Readiness';readiness.append(heading);
 const loading=document.createElement('p');loading.textContent='Loading backlog and validation evidence…';readiness.append(loading);
 try{
  const data=await window.SupplyAuth.request('/implementation/readiness');
  readiness.replaceChildren();
  const title=document.createElement('h2');title.textContent='Implementation Readiness';readiness.append(title);
  const description=document.createElement('p');description.textContent='Live summary of the documented P0–P4 backlog. Technical evidence and business approval are tracked separately.';readiness.append(description);
  const metrics=document.createElement('div');metrics.className='wb-stats';
  [['Requirements',data.summary.total],['In progress',data.summary.in_progress],['Technically validated',data.summary.technically_validated],['Business validated',data.summary.business_validated],['Technical readiness',data.summary.technical_readiness_percent+'%'],['Business readiness',data.summary.business_readiness_percent+'%']].forEach(([label,value])=>{const card=document.createElement('div'),small=document.createElement('small'),strong=document.createElement('strong');small.textContent=label;strong.textContent=value;card.append(small,strong);metrics.append(card);});
  readiness.append(metrics);
  const gate=document.createElement('p');gate.className=data.food_safety_gate.ready?'wb-success':'wb-alert';gate.textContent='Mandatory food-safety gate: '+(data.food_safety_gate.ready?'READY':'BLOCKED')+' — '+data.food_safety_gate.blocking_requirements.length+' requirements remain open.';readiness.append(gate);
  const tableWrap=document.createElement('div');tableWrap.className='wb-table';const table=document.createElement('table'),thead=document.createElement('thead'),headRow=document.createElement('tr');
  ['ID','Priority','Requirement','Status','Math','Data model','Tests','Business validation'].forEach(label=>{const cell=document.createElement('th');cell.textContent=label;headRow.append(cell);});thead.append(headRow);table.append(thead);
  const tbody=document.createElement('tbody');
  data.requirements.forEach(row=>{const tr=document.createElement('tr');[row.requirement_id,row.priority,row.requirement_description,row.implementation_status.replaceAll('_',' '),row.mathematical_implementation_status.replaceAll('_',' '),row.data_model_status.replaceAll('_',' '),row.automated_test_status.replaceAll('_',' '),row.business_validation_status.replaceAll('_',' ')].forEach((value,index)=>{const td=document.createElement('td');td.textContent=value;if(index===2&&row.blockers){const note=document.createElement('small');note.textContent=row.blockers;td.append(note);}tr.append(td);});tbody.append(tr);});
  table.append(tbody);tableWrap.append(table);readiness.append(tableWrap);
  readinessLoaded=true;
 }catch(error){const message=document.createElement('p');message.className='wb-alert';message.setAttribute('role','alert');message.textContent='Could not load readiness data: '+error.message;const retry=document.createElement('button');retry.type='button';retry.textContent='Retry';retry.onclick=loadReadiness;readiness.append(message,retry);}
}
function sync(){
 const route=location.hash.slice(1),selected=workRoutes.includes(route),showReadiness=route==='readiness';panel.hidden=!selected;readiness.hidden=!showReadiness;document.body.dataset.readinessActive=String(showReadiness);document.body.dataset.workspaceActive=String(selected);
 const bridge=window.SolverWorkspaceBridge,baseline=bridge?.getBaseline?.();
 if(showReadiness){if(!readinessLoaded)loadReadiness();readiness.scrollIntoView({block:'start',behavior:'smooth'});}
 if(!baseline)return;
 if(!mounted)mounted=mountWorkspace({root:panel,call:window.SupplyAuth.request,baseline,route:selected?route:'constraint-builder',onNavigate:id=>{if(location.hash!=='#'+id)location.hash=id;},onScenario:(...args)=>bridge.onScenario(...args),onPrompt:text=>bridge.onPrompt(text)});
 else if(selected)mounted.update({route,baseline});
 if(selected)panel.scrollIntoView({block:'start',behavior:'smooth'});
}
window.addEventListener('hashchange',sync);window.addEventListener('solver-workspace-ready',sync);sync();
