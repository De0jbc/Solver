/* Shared route registry. Canonical identifiers never depend on language. */
export {t,setLanguage,getLanguage,subscribeLanguage,translateDOM,formatNumber,formatDate} from './enterprise-i18n.js';
export function storageGet(key,fallback){try{const raw=localStorage.getItem(key);return raw===null?fallback:JSON.parse(raw);}catch{return fallback;}}
export function storageSet(key,value){try{localStorage.setItem(key,JSON.stringify(value));}catch{}}
const definitions=[
 ['Control Tower','Plan & Optimize',[['dashboard','Executive Overview','dashboard'],['alerts','Planning Alerts','alert'],['network','Supply Chain Network','map']]],
 ['Planning Workspace','Plan & Optimize',[['planning','Guided Planning','compass'],['planning-studio','Planning Studio','layers'],['decisions','Decision Configuration','sliders']]],
 ['Decision Lab','Plan & Optimize',[['decision-lab','Decision Workbench','flask']]],
 ['Scenarios','Plan & Optimize',[['scenarios','Active Scenarios','layers'],['before-after','Scenario Comparison','compare']]],
 ['AI Copilot','Plan & Optimize',[['ai','AI Supply Planner','bot'],['constraint-assistant','AI Constraint Assistant','bot'],['prompt-catalogue','Prompt Catalogue','file'],['prompt-playground','Prompt Playground','flask']]],
 ['Business Rules','Manage & Monitor',[['constraints','Constraint Catalogue','shield'],['constraint-builder','Constraint Builder','gauge'],['constraint-violations','Constraint Violations','alert'],['objectives','Objectives and KPIs','target']]],
 ['Data Management','Manage & Monitor',[['master-data','Master Data','database'],['data-import','CSV Input Gateway','upload'],['data-quality','Data Quality','activity'],['sample-data','Sample Datasets','layers']]],
 ['Analytics','Manage & Monitor',[['analytics','Operational Analytics','chart'],['solver-steps','Solver Diagnostics','cpu'],['reports','Report Center','file']]],
 ['Approvals','Manage & Monitor',[['approvals','Plan Approvals','check']]],
 ['Administration','Manage & Monitor',[['administration','Workspace Settings','settings'],['prompt-management','AI Prompt Management','file'],['readiness','Implementation Readiness','activity']]],
 ['Help','Manage & Monitor',[['help','Help','help']]]
];
export const ROUTES=definitions.flatMap(([group,section,rows])=>rows.map(([id,label,icon])=>({id,label,labelKey:label,group,section,icon})));
export const NAV_GROUPS=definitions.map(([group])=>[group,ROUTES.filter(route=>route.group===group)]);
export const ALIASES={
 overview:'dashboard','':'dashboard',markets:'dashboard',market:'analytics',manage:'master-data',dataset:'sample-data',
 'csv-upload':'data-import',enterprise:'sample-data',fmcg1000:'sample-data',simulate:'scenarios',plans:'approvals',
 events:'approvals',steps:'solver-steps','solver-diagnostics':'solver-steps',approvals:'approvals',
 '/overview':'dashboard','/planning':'planning','planning/decisions':'decisions','planning/production':'decisions',
 'planning/purchasing':'decisions','planning/inventory':'decisions','planning/calendar':'decisions',
 'scenarios/compare':'before-after','ai/copilot':'ai','ai/prompts':'prompt-catalogue','rules/constraints':'constraints',
 'rules/objectives':'objectives','data/master-data':'master-data','data/import':'data-import','data/quality':'data-quality'
};
export function getRoute(value=globalThis.location?.hash||'dashboard'){
 const raw=String(value||'').replace(/^#/,'').replace(/^\/+/,'').split('?')[0];
 return ROUTES.some(r=>r.id===raw)?raw:ALIASES[raw]||'dashboard';
}
// Preserve stable documentation deep links while other routes stay canonical.
export function navigationTarget(value=globalThis.location?.hash||'dashboard'){
 const raw=String(value||'').replace(/^#/,'').replace(/^\/+/,''),route=getRoute(raw);
 if(route!=='help')return route;
 const search=raw.includes('?')?raw.slice(raw.indexOf('?')+1):'',params=new URLSearchParams(search),clean=new URLSearchParams();
 for(const key of ['chapter','section']){const part=params.get(key);if(part&&/^[a-z0-9][a-z0-9_-]{0,119}$/i.test(part))clean.set(key,part);}
 return clean.size?'help?'+clean.toString():'help';
}
export const routeInfo=id=>ROUTES.find(r=>r.id===getRoute(id))||ROUTES[0];
export const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function icon(name,size=19){
 const paths={help:'M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18 M9.5 9a2.5 2.5 0 0 1 5 .5c0 1.5-2.5 1.8-2.5 3.5 M12 16.5h.01',dashboard:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 map:'M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z M9 3v16 M15 5v16',
 layers:'M12 3L2 8l10 5 10-5z M2 12l10 5 10-5 M2 16l10 5 10-5',
 bot:'M7 6h10a3 3 0 013 3v8H4V9a3 3 0 013-3z M12 2v4 M8 11h.01 M16 11h.01 M8 15h8',
 sliders:'M4 3v18 M12 3v18 M20 3v18 M1 8h6 M9 16h6 M17 6h6',
 shield:'M12 2l8 3v6c0 6-8 11-8 11S4 17 4 11V5z M8 12l3 3 5-6',
 alert:'M12 3L2 21h20z M12 9v5 M12 18h.01',
 file:'M6 2h9l5 5v15H6z M14 2v6h6 M9 12h8 M9 16h8',
 database:'M20 5c0 2-4 3-8 3S4 7 4 5s4-3 8-3 8 1 8 3z M4 5v14c0 4 16 4 16 0V5 M4 12c0 4 16 4 16 0',
 chart:'M3 3v18h18 M6 16l5-6 4 3 6-8',cpu:'M7 7h10v10H7z M3 9h4 M3 15h4 M17 9h4 M17 15h4 M9 3v4 M15 3v4 M9 17v4 M15 17v4',
 settings:'M12 8a4 4 0 100 8 4 4 0 000-8z M12 2v3 M12 19v3 M2 12h3 M19 12h3 M5 5l2 2 M17 17l2 2 M5 19l2-2 M17 7l2-2',
 compass:'M12 2a10 10 0 100 20 10 10 0 000-20z M16 8l-3 5-5 3 3-5z',
 compare:'M4 3h6v18H4z M14 3h6v18h-6z M7 8v8 M17 8v8',
 flask:'M8 2h8 M9 2v7l-6 11a1 1 0 001 2h16a1 1 0 001-2L15 9V2 M7 14h10',
 check:'M5 12l4 4L20 5',target:'M12 2a10 10 0 100 20 10 10 0 000-20z M12 7a5 5 0 100 10 5 5 0 000-10z M12 11v2',
 gauge:'M3 17a9 9 0 1118 0 M12 15l5-6 M5 19h14',activity:'M2 12h5l3-9 4 18 3-9h5',upload:'M12 16V3 M7 8l5-5 5 5 M4 16v5h16v-5',
 search:'M10 3a7 7 0 100 14 7 7 0 000-14z M16 16l6 6',sparkles:'M12 2l3 7 7 3-7 3-3 7-3-7-7-3 7-3z',
 menu:'M3 6h18 M3 12h18 M3 18h18',close:'M5 5l14 14 M19 5L5 19',bell:'M5 17h14l-2-4V8a5 5 0 00-10 0v5z M10 21h4',
 sun:'M12 7a5 5 0 100 10 5 5 0 000-10z M12 1v3 M12 20v3 M1 12h3 M20 12h3 M4 4l2 2 M18 18l2 2',
};
 return '<svg width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+(paths[name]||paths.layers)+'"/></svg>';
}
