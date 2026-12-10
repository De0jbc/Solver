/* Local, data-driven planner documentation. No AI or business API is needed to read it. */
const DEFAULT_BASE=globalThis.SUPPLY_SOLVER_HELP_BASE||new URL(/* @vite-ignore */ './help/',import.meta.url).href;
const cache=new Map();
export const escapeHTML=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const e=escapeHTML,words=value=>String(value||'').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'').match(/[a-z0-9]+/g)||[];
export function searchDocumentation(index,query,limit=20){
 const tokens=words(query).slice(0,12);if(!tokens.length)return [];
 return index.map(row=>{const title=words(row.title+' '+row.chapterTitle).join(' '),body=words(row.text).join(' ');return {row,score:tokens.every(w=>(title+' '+body).includes(w))?tokens.reduce((n,w)=>n+(title.includes(w)?8:1),0):0};}).filter(r=>r.score).sort((a,b)=>b.score-a.score||a.row.order-b.row.order).slice(0,limit).map(r=>r.row);
}
export function helpLink(chapter='quick-start',section=''){return '#help?chapter='+encodeURIComponent(chapter)+(section?'&section='+encodeURIComponent(section):'');}
export function readHelpLocation(hash=globalThis.location?.hash||''){
 const query=String(hash).split('?')[1]||'',p=new URLSearchParams(query);
 return {chapter:p.get('chapter')||'quick-start',section:p.get('section')||''};
}
function localAsset(base,path){
 const url=new URL(String(path).replace(/^\/ui\/help\//,''),base),root=new URL(base);
 if(url.origin!==root.origin||!url.pathname.startsWith(root.pathname))throw Error('Documentation asset outside the Help directory');
 return url.href;
}
async function json(base,path){
 const key=localAsset(base,path);
 if(!cache.has(key))cache.set(key,fetch(key,{credentials:'same-origin'}).then(r=>{if(!r.ok)throw Error('Help content could not be loaded ('+r.status+').');return r.json();}).catch(error=>{cache.delete(key);throw error;}));
 return cache.get(key);
}
const readProgress=()=>{try{return JSON.parse(localStorage.getItem('supplysolver-help-progress-v1')||'{}');}catch{return {};}};
function saveProgress(id,value){try{localStorage.setItem('supplysolver-help-progress-v1',JSON.stringify({...readProgress(),[id]:value}));}catch{/* Reading remains available without storage. */}}
const text=value=>Array.isArray(value)?value.join(' '):typeof value==='object'&&value!==null?Object.entries(value).map(([k,v])=>k+': '+String(v)).join('; '):String(value??'');
const para=value=>'<p>'+e(text(value))+'</p>';
const list=items=>'<ul>'+items.map(x=>'<li>'+e(text(x))+'</li>').join('')+'</ul>';
function calculator(kind){
 const fields=kind==='inventory'?[['stock','Opening stock',20000],['demand','Weekly demand',5000],['safety','Safety stock',7500]]:kind==='capacity'?[['demand','Weekly demand',12000],['capacity','Weekly capacity',10000]]:[['baseline','Baseline demand',10000],['change','Change (%)',30]];
 return '<form class="hc-calculator" data-calculator="'+e(kind)+'"><h3>Try the business example</h3><p>Illustration only. These values never change planning inputs.</p><div>'+fields.map(([id,label,value])=>'<label>'+e(label)+'<input name="'+id+'" type="number" min="'+(id==='change'?'-100':'0')+'" max="1000000000" step="any" value="'+value+'" required></label>').join('')+'</div><output aria-live="polite"></output></form>';
}
function renderSection(section,chapter,base,print=false){
 let html='<section class="hc-section" id="'+e(chapter.id+'--'+section.id)+'" data-section="'+e(section.id)+'"><h2 tabindex="-1">'+e(section.title)+' <a class="hc-permalink" aria-label="Link to '+e(section.title)+'" href="'+helpLink(chapter.id,section.id)+'">#</a></h2>';
 for(const [key,label]of [['what','What is it?'],['why','Why is it important?'],['when','When should I use it?']])if(section[key])html+='<h3>'+label+'</h3>'+para(section[key]);
 if(section.steps?.length)html+='<h3>How do I use it?</h3><ol>'+section.steps.map(s=>'<li>'+e(text(s))+'</li>').join('')+'</ol>';
 if(section.example)html+='<div class="hc-example"><h3>Practical example</h3>'+para(section.example)+'</div>';
 for(const table of section.tables||[])html+='<div class="hc-table-scroll" tabindex="0" role="region" aria-label="'+e(table.caption||section.title+' data')+'"><table>'+(table.caption?'<caption>'+e(table.caption)+'</caption>':'')+'<thead><tr>'+table.headers.map(h=>'<th scope="col">'+e(h)+'</th>').join('')+'</tr></thead><tbody>'+table.rows.map(row=>'<tr>'+row.map(cell=>'<td>'+e(text(cell))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
 for(const image of section.images||[])html+='<figure><img loading="'+(print?'eager':'lazy')+'" src="'+e(localAsset(base,image.src))+'" alt="'+e(image.alt)+'"><figcaption>'+e(image.caption||image.alt)+'</figcaption></figure>';
 for(const [key,label]of [['interpretation','How do I interpret the results?'],['decision','What decision should I consider?']])if(section[key])html+='<h3>'+label+'</h3>'+para(section[key]);
 if(section.mistakes?.length)html+='<details class="hc-mistakes" '+(print?'open':'')+'><summary>Common mistakes</summary>'+list(section.mistakes)+'</details>';
 for(const prompt of section.prompts||[]){const value=typeof prompt==='string'?prompt:prompt.text||prompt.prompt;html+='<div class="hc-prompt"><blockquote>'+e(value)+'</blockquote><button type="button" data-copy="'+e(value)+'">Copy prompt</button><span class="hc-copy-status" role="status"></span></div>';}
 if(section.calculator)html+=calculator(section.calculator);
 if(section.quiz){const quiz=section.quiz;html+='<form class="hc-quiz" data-answer="'+e(quiz.answer)+'"><fieldset><legend>Knowledge check: '+e(quiz.question)+'</legend>'+quiz.options.map((o,i)=>'<label><input type="radio" name="'+e(chapter.id+'-'+section.id)+'" value="'+i+'" required> '+e(o)+'</label>').join('')+'<button type="submit">Check answer</button><output aria-live="polite" data-explanation="'+e(quiz.explanation)+'"></output></fieldset></form>';}
 for(const faq of section.faqs||[])html+='<details class="hc-faq" '+(print?'open':'')+'><summary>'+e(faq.question)+' <small>'+e(faq.level||'All planners')+'</small></summary>'+para(faq.answer)+'</details>';
 if(section.terms?.length)html+='<dl class="hc-glossary">'+section.terms.map(term=>'<dt>'+e(term.term)+'</dt><dd>'+para(term.definition)+para(term.relevance)+(term.example?para('Example: '+term.example):'')+'</dd>').join('')+'</dl>';
 if(section.related?.length)html+='<nav class="hc-related" aria-label="Related documentation"><strong>Related documentation</strong>'+section.related.map(link=>'<a href="'+helpLink(link.chapter,link.section)+'">'+e(link.label||link.chapter)+'</a>').join('')+'</nav>';
 return html+'</section>';
}
export function mountHelpCenter({root,onNavigate,call,assetBase=DEFAULT_BASE,chapter,section='',embedded=false,print=false}={}){
 if(!root)throw Error('A Help root is required');
 root.classList.add('hc-root');root.dataset.userContent='';root.lang='en';
 const state={manifest:null,index:[],chapter:chapter||readHelpLocation().chapter,section:section||(!chapter?readHelpLocation().section:''),query:'',epoch:0,disposed:false};
 let searchTimer=null,scrollTimer=null;
 function link(chapterId,sectionId=''){return helpLink(chapterId,sectionId);}
 function errorView(error){if(!state.disposed)root.innerHTML='<div class="hc-error" role="alert"><h1>Help is temporarily unavailable</h1><p>'+e(error.message)+'</p><button type="button" data-retry>Retry loading Help</button><p>The local documentation server must be reachable. No AI connection is required.</p></div>';root.querySelector('[data-retry]')?.addEventListener('click',()=>void initialize());}
 function nav(){return '<nav class="hc-chapters" aria-label="Manual chapters">'+state.manifest.chapters.map((c,i)=>'<details '+(c.id===state.chapter?'open':'')+'><summary>'+e(String(i+1).padStart(2,'0')+' '+c.title)+'</summary><a href="'+link(c.id)+'" '+(c.id===state.chapter?'aria-current="page"':'')+'>Chapter overview</a>'+(c.sections||[]).map(s=>'<a href="'+link(c.id,s.id)+'">'+e(s.title)+'</a>').join('')+'</details>').join('')+'</nav>';}
 function chrome(){
  root.innerHTML='<a class="hc-skip" href="#hc-reading-content">Skip to manual content</a><header class="hc-header"><div><p class="hc-eyebrow">SupplySolver Academy · English manual</p><h1>Help Center</h1><p>Learn to prepare, optimize and review a supply plan.</p></div><div class="hc-tools"><a href="'+e(localAsset(assetBase,'manual.html'))+'" target="_blank" rel="noopener">Print manual</a><a href="'+e(localAsset(assetBase,'SupplySolver_Planner_Manual.pdf'))+'" download>Download PDF</a></div></header><label class="hc-search-label">Search the complete manual<input class="hc-search" type="search" placeholder="Try safety stock, capacity or infeasible" maxlength="160" autocomplete="off"></label><div class="hc-search-status" role="status" aria-live="polite"></div><div class="hc-search-results" hidden></div><div class="hc-layout"><aside class="hc-sidebar"><details class="hc-chapter-toggle" open><summary>18 chapters · Planner learning path</summary>'+nav()+'</details><label class="hc-progress-label">Chapter reading progress<progress max="100" value="0"></progress><span data-reading-progress>0%</span></label></aside><div class="hc-reading" id="hc-reading-content" tabindex="-1"><div class="hc-loading" role="status">Loading chapter…</div></div></div><div class="hc-action-status" role="status" aria-live="polite"></div>';
  root.querySelector('.hc-search').addEventListener('input',event=>{state.query=event.target.value;clearTimeout(searchTimer);searchTimer=setTimeout(search,120);});
 }
 function search(){
  const target=root.querySelector('.hc-search-results'),status=root.querySelector('.hc-search-status');if(!target)return;
  const results=searchDocumentation(state.index,state.query);target.hidden=!state.query.trim();status.textContent=state.query.trim()?results.length+' matching sections'+(results.length===20?' (first 20 shown)':''):'';
  target.innerHTML=results.length?'<ol>'+results.map(row=>'<li><a href="'+link(row.chapter,row.section)+'"><strong>'+e(row.title)+'</strong><span>'+e(row.chapterTitle)+'</span><p>'+e(row.text.slice(0,240))+'…</p></a></li>').join('')+'</ol>':'<p>No matching sections. Try fewer words or open the glossary.</p>';
 }
 function learningPaths(){
  const paths=[['Beginner · First successful plan',['quick-start','master-data','data-validation','running-solver','results']],['Intermediate · Business trade-offs',['demand-planning','production-capacity','inventory','scenarios']],['Advanced · Reproducible decisions',['objectives-constraints','case-study','ai-assistant','planning-routines']]];
  return '<section class="hc-paths" aria-label="Learning paths">'+paths.map(([title,ids])=>'<details><summary>'+e(title)+'</summary><ol>'+ids.map(id=>'<li><a href="'+link(id)+'">'+e(state.manifest.chapters.find(c=>c.id===id)?.title||id)+'</a></li>').join('')+'</ol></details>').join('')+'</section>';
 }
 function training(){return '<section class="hc-training"><h2>Practice in a separate training scenario</h2><p>The downloads contain synthetic data only. Creating a training scenario adds a new scenario owned by your account. Your active context, input draft and saved plans remain unchanged. You can later select the new scenario through Planning Context.</p><div class="hc-tools"><a download href="'+e(localAsset(assetBase,'samples/training-baseline.json'))+'">Download baseline JSON</a><a download href="'+e(localAsset(assetBase,'samples/training-alternative.json'))+'">Download alternative JSON</a><a download href="'+e(localAsset(assetBase,'samples/training-results.json'))+'">Download measured results</a></div><label><input type="checkbox" data-training-confirm> Create a separate synthetic training scenario in my account.</label><button type="button" data-training-create="baseline" '+(!call?'disabled':'')+'>Create isolated training baseline</button> <button type="button" data-training-create="alternative" '+(!call?'disabled':'')+'>Create isolated training alternative</button><p><a href="#scenarios" data-module="scenarios">Open Active Scenarios to select a training scenario</a></p><output role="status" class="hc-training-status"></output>'+(!call?'<p>Sign in to the application to create a training scenario. Downloads and learning examples remain available without signing in.</p>':'')+'</section>';}
 async function show(id,anchor='',focus=false){
  const epoch=++state.epoch;if(!state.manifest)return;
  const meta=state.manifest.chapters.find(c=>c.id===id);if(!meta){state.chapter='quick-start';return show('quick-start','',focus);}
  state.chapter=id;state.section=anchor;
  const reading=root.querySelector('.hc-reading');if(!reading)return;
  reading.setAttribute('aria-busy','true');
  try{
   const data=await json(assetBase,meta.file);if(state.disposed||epoch!==state.epoch)return;
   const index=state.manifest.chapters.findIndex(c=>c.id===id);
   root.querySelector('.hc-chapters')?.replaceWith(Object.assign(document.createElement('div'),{innerHTML:nav()}).firstElementChild);
   reading.innerHTML='<nav class="hc-breadcrumb" aria-label="Documentation breadcrumb"><a href="'+link('introduction')+'">Help Center</a><span aria-hidden="true">/</span><span>'+e(data.title)+'</span></nav><article><header><p class="hc-eyebrow">Chapter '+(index+1)+' · '+e(data.level)+' · '+e(data.minutes)+' minutes</p><h1>'+e(data.title)+'</h1><p class="hc-lead">'+e(data.summary)+'</p><p class="hc-version">Documentation '+e(state.manifest.version)+' · App '+e(state.manifest.applicationVersion)+' · Updated '+e(state.manifest.updated)+'</p></header>'+(id==='introduction'||id==='quick-start'?learningPaths():'')+(meta.modules?.length?'<nav class="hc-module-links" aria-label="Open application workspaces"><strong>Practice in the application</strong>'+meta.modules.map(m=>'<a href="#'+e(m.route)+'" data-module="'+e(m.route)+'">'+e(m.label)+'</a>').join('')+'</nav>':'')+'<nav class="hc-toc" aria-label="On this page"><strong>On this page</strong><ul>'+data.sections.map(s=>'<li><a href="'+link(id,s.id)+'">'+e(s.title)+'</a></li>').join('')+'</ul></nav>'+data.sections.map(s=>renderSection(s,data,assetBase)).join('')+(id==='case-study'?training():'')+'</article><nav class="hc-prev-next" aria-label="Chapter navigation">'+(index?'<a rel="prev" href="'+link(state.manifest.chapters[index-1].id)+'">← Previous: '+e(state.manifest.chapters[index-1].title)+'</a>':'<span></span>')+(index<state.manifest.chapters.length-1?'<a rel="next" href="'+link(state.manifest.chapters[index+1].id)+'">Next: '+e(state.manifest.chapters[index+1].title)+' →</a>':'<a href="'+link('quick-start')+'">Return to Quick Start</a>')+'</nav>';
   reading.removeAttribute('aria-busy');bindInteractive(reading);
   const target=anchor?reading.querySelector('[data-section="'+CSS.escape(anchor)+'"] h2'):focus?reading.querySelector('article h1'):null;
   if(target){target.setAttribute('tabindex','-1');target.focus({preventScroll:true});target.scrollIntoView({block:'start',behavior:'instant'});}
   progress();
  }catch(error){errorView(error);}
 }
 function progress(){
  if(!root.isConnected||state.disposed)return;
  const reading=root.querySelector('.hc-reading'),bar=root.querySelector('progress');if(!reading||!bar)return;
  const rect=reading.getBoundingClientRect(),scrollable=Math.max(1,rect.height-innerHeight*.65),pct=Math.min(100,Math.max(0,Math.round((innerHeight*.25-rect.top)/scrollable*100)));
  bar.value=pct;root.querySelector('[data-reading-progress]').textContent=pct+'%';
  saveProgress(state.chapter,Math.max(readProgress()[state.chapter]||0,pct));
 }
 function bindInteractive(scope){
  scope.querySelectorAll('[data-calculator]').forEach(form=>{
   const calculate=()=>{const v=Object.fromEntries([...new FormData(form)].map(([k,val])=>[k,Number(val)]));const output=form.querySelector('output');if(!form.checkValidity()||Object.values(v).some(x=>!Number.isFinite(x))){output.textContent='Enter valid non-negative business values (percentage may be negative).';return;}
    const kind=form.dataset.calculator;
    output.textContent=kind==='inventory'?(v.demand>0?'Gross coverage: '+(v.stock/v.demand).toFixed(2)+' weeks. Coverage above safety stock: '+(Math.max(0,v.stock-v.safety)/v.demand).toFixed(2)+' weeks.':'Coverage is undefined when weekly demand is zero.'):kind==='capacity'?'Uncovered demand before inventory or alternatives: '+Math.max(0,v.demand-v.capacity).toLocaleString('en-GB')+' units.': 'Proposed demand: '+(v.baseline*(1+v.change/100)).toLocaleString('en-GB',{maximumFractionDigits:2})+' units. Each adjustment uses the original baseline.';
   };form.addEventListener('input',calculate);form.addEventListener('submit',ev=>ev.preventDefault());calculate();
  });
  scope.querySelectorAll('.hc-quiz').forEach(form=>form.onsubmit=event=>{event.preventDefault();const chosen=form.querySelector('input:checked');if(!chosen)return;form.querySelector('output').textContent=(Number(chosen.value)===Number(form.dataset.answer)?'Correct. ':'Review this answer. ')+form.querySelector('output').dataset.explanation;});
  scope.querySelectorAll('[data-copy]').forEach(button=>button.onclick=async()=>{const status=button.parentElement.querySelector('[role=status]');try{await navigator.clipboard.writeText(button.dataset.copy);status.textContent='Copied.';}catch{status.textContent='Clipboard unavailable. Select and copy the prompt text.';}});
  scope.querySelectorAll('[data-training-create]').forEach(create=>create.onclick=async()=>{
   const status=scope.querySelector('.hc-training-status');if(!scope.querySelector('[data-training-confirm]').checked){status.textContent='Select the confirmation checkbox to create separate synthetic data.';return;}
   if(!call)return;create.disabled=true;
   try{const kind=create.dataset.trainingCreate;const source=await json(assetBase,'samples/training-'+kind+'.json');const saved=await call('/api/constraints/scenarios',{method:'POST',body:JSON.stringify({name:'Academy '+kind+' · '+new Date().toISOString(),baseline:source,constraint_ids:[]})});globalThis.dispatchEvent(new CustomEvent('supplysolver-training-created',{detail:{scenario_id:saved.scenario_id||saved.id}}));status.textContent='Created '+(saved.name||'training scenario')+' ('+(saved.scenario_id||saved.id)+'). Open Active Scenarios and select it when ready. Your active context is unchanged.';}
   catch(error){status.textContent='Training scenario could not be created: '+error.message;}finally{create.disabled=false;}
  });
 }
 function click(event){
  const anchor=event.target.closest('a');if(!anchor||!root.contains(anchor))return;
  if(anchor.getAttribute('href')==='#hc-reading-content'){event.preventDefault();root.querySelector('.hc-reading')?.focus();return;}
  if(anchor.getAttribute('href')?.startsWith('#help?')){
   if(embedded){event.preventDefault();const value=readHelpLocation(anchor.getAttribute('href'));void show(value.chapter,value.section,true);}
   else if(anchor.getAttribute('href')===location.hash){event.preventDefault();const value=readHelpLocation();void show(value.chapter,value.section,true);}
  }
  if(anchor.dataset.module){event.preventDefault();onNavigate?.(anchor.dataset.module);}
 }
 function hash(){if(embedded||!location.hash.startsWith('#help'))return;const value=readHelpLocation();void show(value.chapter,value.section,true);}
 function scroll(){clearTimeout(scrollTimer);scrollTimer=setTimeout(progress,70);}
 async function initialize(){try{const [manifest,index]=await Promise.all([json(assetBase,'content/manifest.json'),json(assetBase,'content/search-index.json')]);if(state.disposed)return;state.manifest=manifest;state.index=index;chrome();await show(state.chapter,state.section);}catch(error){errorView(error);}}
 root.addEventListener('click',click);if(!embedded)window.addEventListener('hashchange',hash);window.addEventListener('scroll',scroll,{passive:true,capture:true});void initialize();
 return {update(next={}){if(next.chapter)void show(next.chapter,next.section||'',true);else if(!embedded)hash();},destroy(){state.disposed=true;state.epoch++;clearTimeout(searchTimer);clearTimeout(scrollTimer);root.removeEventListener('click',click);window.removeEventListener('hashchange',hash);window.removeEventListener('scroll',scroll,true);root.replaceChildren();}};
}
export async function renderPrintableManual({root,assetBase=DEFAULT_BASE}){
 root.classList.add('hc-root','hc-print-manual');root.dataset.userContent='';root.lang='en';
 const manifest=await json(assetBase,'content/manifest.json'),chapters=await Promise.all(manifest.chapters.map(c=>json(assetBase,c.file)));
 root.innerHTML='<header><h1>SupplySolver Planner Manual</h1><p>18 chapters · Documentation '+e(manifest.version)+' · Application '+e(manifest.applicationVersion)+' · Updated '+e(manifest.updated)+'</p><p>English edition. This manual describes implemented capabilities and clearly identifies current limitations.</p><button type="button" data-print>Print / Save as PDF</button><nav aria-label="Complete manual contents"><ol>'+chapters.map(c=>'<li><a href="#'+e(c.id)+'">'+e(c.title)+'</a></li>').join('')+'</ol></nav></header>'+chapters.map((c,i)=>'<article id="'+e(c.id)+'"><h1>Chapter '+(i+1)+': '+e(c.title)+'</h1><p>'+e(c.summary)+'</p>'+c.sections.map(s=>renderSection(s,c,assetBase,true)).join('')+'</article>').join('');
 root.querySelector('[data-print]').onclick=()=>window.print();
 root.querySelectorAll('a[href^="#help?"]').forEach(a=>{const link=readHelpLocation(a.getAttribute('href'));a.href='#'+link.chapter+(link.section?'--'+link.section:'');});
 root.dataset.ready='true';
}

export function mountContextualHelp({root=document.body,workspace='dashboard',onNavigate,assetBase=globalThis.SUPPLY_SOLVER_HELP_BASE||DEFAULT_BASE}={}){
 const layer=document.createElement('div');layer.className='hc-context-layer';layer.dataset.userContent='';layer.lang='en';root.append(layer);
 let coverage={routes:[],fields:[]},topic=null,reader=null,previous=null,disposed=false,scanTimer=null;
 const launcher=document.createElement('button');launcher.type='button';launcher.className='hc-context-launcher';launcher.textContent='? Help';launcher.setAttribute('aria-label','Help for this workspace');layer.append(launcher);
 const overlay=document.createElement('div');overlay.className='hc-context-overlay';overlay.hidden=true;layer.append(overlay);
 const current=()=>coverage.routes.find(r=>r.route===workspace)||{chapter:'quick-start',title:'Planning workflow',explanation:'Prepare a solver-ready dataset, review constraints, run the optimizer and assess measured results before approving an operational decision.'};
 function close(){reader?.destroy();reader=null;overlay.hidden=true;overlay.replaceChildren();if(previous?.isConnected)previous.focus();else launcher.focus();}
 function open(item=current()){
  layer.dataset.theme=document.querySelector('.workspace-app[data-theme]')?.dataset.theme||document.body.dataset.theme||'light';
  topic=item;previous=document.activeElement;reader?.destroy();reader=null;
  overlay.hidden=false;overlay.innerHTML='<div class="hc-context-backdrop"></div><section class="hc-context-dialog" role="dialog" aria-modal="true" aria-labelledby="hc-context-title"><header><h2 id="hc-context-title">'+e(item.title||'Planner help')+'</h2><button type="button" class="hc-context-close" aria-label="Close contextual help">×</button></header><div class="hc-context-intro"><p>'+e(item.explanation)+'</p><p>Your current planning form stays open underneath this guide.</p><button type="button" data-read-guide>Read the guide here</button><a href="'+helpLink(item.chapter,item.section)+'" data-open-workspace>Open Help workspace</a></div><div class="hc-context-reader"></div></section>';
  overlay.querySelector('.hc-context-close').onclick=close;overlay.querySelector('.hc-context-backdrop').onclick=close;
  overlay.querySelector('[data-open-workspace]').onclick=event=>{event.preventDefault();const destination=helpLink(item.chapter,item.section);close();if(onNavigate)onNavigate(destination.slice(1));else location.hash=destination;};
  overlay.querySelector('[data-read-guide]').onclick=()=>{overlay.querySelector('.hc-context-intro').hidden=true;reader=mountHelpCenter({root:overlay.querySelector('.hc-context-reader'),assetBase,chapter:item.chapter,section:item.section||'',embedded:true,onNavigate:value=>{close();if(onNavigate)onNavigate(value);else location.hash=value;}});};
  overlay.querySelector('.hc-context-close').focus();
 }
 function key(event){
  if(overlay.hidden)return;
  if(event.key==='Escape'){event.preventDefault();event.stopImmediatePropagation();close();return;}
  if(event.key==='Tab'){const elements=[...overlay.querySelectorAll('a[href],button:not(:disabled),input,select,textarea,[tabindex="0"]')].filter(el=>el.getClientRects().length),first=elements[0],last=elements.at(-1);if(event.shiftKey&&document.activeElement===first){event.preventDefault();last?.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first?.focus();}}
 }
 function scan(){
  if(disposed||workspace==='help')return;
  for(const node of document.querySelectorAll('main label,main dt,main h1,main h2,main h3,main .ss2-kpi>div,main .ss-kpi-label,main [data-help-topic]')){
   if(node.closest('.hc-root,.hc-context-layer,[hidden]')||!node.getClientRects().length||node.querySelector('.hc-inline-help'))continue;
   const label=(node.dataset.helpTopic||node.textContent).trim().replace(/\s+/g,' ').toLowerCase();
   if(label.length>150||!label)continue;
   const match=node.matches('h1')?current():coverage.fields.find(f=>(f.labels||[]).some(term=>label===term.toLowerCase()||label.startsWith(term.toLowerCase()+':')));
   if(!match)continue;
   const button=document.createElement('button');button.type='button';button.className='hc-inline-help';button.textContent='?';button.title=match.title;button.setAttribute('aria-label','Help: '+match.title);button.dataset.hcTopic=match.key||'workspace';button.dataset.canonical='';node.append(button);
  }
 }
 function schedule(records){if(records?.length&&records.every(record=>record.target.closest?.('.hc-root,.hc-context-layer')||[...record.addedNodes].every(n=>n.nodeType===3||n.classList?.contains('hc-inline-help'))))return;clearTimeout(scanTimer);scanTimer=setTimeout(scan,120);}
 function click(event){const button=event.target.closest('.hc-inline-help');if(!button)return;event.preventDefault();event.stopPropagation();open(coverage.fields.find(f=>f.key===button.dataset.hcTopic)||current());}
 launcher.onclick=()=>open();document.addEventListener('keydown',key,true);document.addEventListener('click',click,true);
 const observer=new MutationObserver(schedule);observer.observe(document.body,{childList:true,subtree:true});
 json(assetBase,'content/coverage.json').then(data=>{coverage=data;scan();}).catch(()=>{/* The main local manual remains available if hints fail to load. */});
 return {update(next){workspace=typeof next==='string'?next:next?.workspace||workspace;launcher.hidden=workspace==='help';document.querySelectorAll('.hc-inline-help').forEach(button=>button.remove());schedule();},open,close,destroy(){disposed=true;clearTimeout(scanTimer);observer.disconnect();document.removeEventListener('keydown',key,true);document.removeEventListener('click',click,true);reader?.destroy();document.querySelectorAll('.hc-inline-help').forEach(button=>button.remove());layer.remove();}};
}
