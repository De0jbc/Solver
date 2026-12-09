import {mountWorkspace,workRoutes} from '/ui/workspace.js';
let mounted=null;
const panel=document.createElement('section');panel.id='intelligent-workspace-root';panel.hidden=true;
document.querySelector('.layout main').prepend(panel);
const groups=[['Constraint Workbench',[['constraint-builder','Manual Constraint Builder'],['constraint-assistant','AI Constraint Assistant'],['constraints','Active Constraints'],['constraint-violations','Constraint Violations']]],['AI Workspace',[['ai','AI Supply Planner'],['prompt-catalogue','AI Prompt Catalogue'],['prompt-management','AI Prompt Management'],['prompt-playground','Prompt Playground']]]];
const nav=document.createElement('div');nav.className='standalone-workspace-nav';
groups.forEach(([title,items])=>{const heading=document.createElement('strong');heading.textContent=title;nav.append(heading);items.forEach(([id,label])=>{const a=document.createElement('a');a.href='#'+id;a.textContent=label;nav.append(a);});});
document.querySelector('aside').append(nav);
function sync(){
 const route=location.hash.slice(1),selected=workRoutes.includes(route);panel.hidden=!selected;document.body.dataset.workspaceActive=String(selected);
 const bridge=window.SolverWorkspaceBridge,baseline=bridge?.getBaseline?.();
 if(!baseline)return;
 if(!mounted)mounted=mountWorkspace({root:panel,call:window.SupplyAuth.request,baseline,route:selected?route:'constraint-builder',onNavigate:id=>{if(location.hash!=='#'+id)location.hash=id;},onScenario:(...args)=>bridge.onScenario(...args),onPrompt:text=>bridge.onPrompt(text)});
 else if(selected)mounted.update({route,baseline});
 if(selected)panel.scrollIntoView({block:'start',behavior:'smooth'});
}
window.addEventListener('hashchange',sync);window.addEventListener('solver-workspace-ready',sync);sync();
