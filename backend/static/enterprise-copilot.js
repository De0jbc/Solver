import {t,esc,icon,formatNumber,subscribeLanguage,translateDOM} from './enterprise-core.js';
const RUN_COMMANDS=new Set(['run optimization','run the optimization','execute optimization','execute the optimization','start optimization','ejecutar optimizacion','iniciar optimizacion','inicia optimizacion','executa optimitzacio','executa l optimitzacio','inicia optimitzacio']);
function isRunCommand(value){return RUN_COMMANDS.has(String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim().replace(/[.!?¿¡]+$/,'').replace(/\s+/g,' '));}
export function mountCopilot({root,call,getContext,onNavigate,onProposal,onRun}){
 let opened=false,expanded=false,busy=false,error='',question='',intent='auto',provider='auto',providers=null,messages=[],last=null,disposed=false,returnFocus=null,serial=0,recognition=null,recognizing=false;
 const controller=new AbortController();let disconnect=()=>{};
 function context(){return getContext?.()||{};}
 function suggestions(){const workspace=context().workspace||'dashboard';return workspace==='decisions'?['Explain the available production and purchasing decisions.','Which decision modes are supported?']:workspace==='decision-lab'?['Explain the measured trade-offs in this sequence.','Which constraints should I review?']:['Explain the current fill rate.','Identify the main supply chain risks.','Where are the current capacity bottlenecks?'];}
 async function runCommand(input,channel){
  if(busy)return;busy=true;error='';question='';const request=++serial;
  messages.push({role:'user',content:input,workspace:context().workspace});render();
  try{
   if(!onRun)throw Error(t('Optimization commands are not available in this workspace.'));
   const outcome=await onRun({channel,instruction:input});
   if(disposed||request!==serial)return;
   const status=outcome?.status||outcome?.result?.status||'unknown';
   if(status==='failed')error=outcome.error||t('Optimization failed.');
   messages.push({role:'assistant',content:status==='completed'?t('Optimization completed. Actual solver results are displayed in the overview.'):t('Optimization ended with status:')+' '+status,workspace:context().workspace});
  }catch(e){if(!disposed)error=e.message;}
  finally{busy=false;if(!disposed)render();}
 }
 async function send(){
  if(busy||question.trim().length<3)return;const input=question.trim();if(isRunCommand(input)){await runCommand(input,'text');return;}const source=context();question='';busy=true;error='';const request=++serial;
  messages.push({role:'user',content:input,workspace:source.workspace});
  render();try{
   const body={question:input,workspace:source.workspace||'dashboard',provider,intent,history:messages.slice(-12).map(({role,content})=>({role,content})),...(source.scenario?{scenario:source.scenario}:{}),...(source.plan_id?{plan_id:source.plan_id}:{})};
   const result=await call('/api/ui/copilot',{method:'POST',body:JSON.stringify(body),signal:controller.signal});
   if(disposed||request!==serial)return;last=result;
   const content=result.response||result.explanation||result.clarifications?.join('\n')||t('Review Proposed Changes');
   messages.push({role:'assistant',content,workspace:source.workspace,provider:result.provider,model:result.model,duration_ms:result.duration_ms});
   if(result.errors?.length)error=result.errors.join('\n');
  }catch(e){if(!disposed)error=e.message;}finally{busy=false;if(!disposed)render();}
 }
 function startVoice(){
  if(recognizing)return;
  const SpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SpeechRecognition){error=t('Voice input is not supported by this browser.');render();return;}
  recognition=new SpeechRecognition();recognition.lang=({en:'en-US',es:'es-ES',ca:'ca-ES'})[context().language||context().context?.language||'en']||'en-US';recognition.interimResults=false;recognition.maxAlternatives=1;recognizing=true;error='';render();
  recognition.onresult=event=>{
   const transcript=event.results?.[0]?.[0]?.transcript?.trim()||'';
   question=transcript;
   if(isRunCommand(transcript)){void runCommand(transcript,'voice');return;}
   error=t('Only an exact “run optimization” voice command starts the solver. Review the transcript before sending.');
   render();root.querySelector('textarea')?.focus();
  };
  recognition.onerror=event=>{if(!disposed){error=event.error||t('Voice recognition failed.');recognizing=false;render();}};
  recognition.onend=()=>{recognizing=false;if(!disposed)render();};
  try{recognition.start();}catch(exception){recognizing=false;error=exception.message||t('Voice recognition failed.');render();}
 }
 function render(){
  if(disposed)return;disconnect();root.classList.add('ss-copilot-host');
  const current=context(),ctx=current.context||current,activeModel=last?.model||providers?.model||'';
  const voiceSupported=Boolean(window.SpeechRecognition||window.webkitSpeechRecognition);
  root.innerHTML='<div class="ss-copilot-overlay" '+(!opened||!expanded?'hidden':'')+'></div><aside class="ss-copilot-drawer '+(expanded?'is-fullscreen':'')+'" '+(!opened?'hidden':'')+' role="'+(expanded?'dialog':'complementary')+'" '+(expanded?'aria-modal="true"':'')+' aria-label="'+esc(t('AI Copilot'))+'"><header><div>'+icon('sparkles',22)+'<strong>'+esc(t('AI Copilot'))+'</strong><span class="ss-ai-indicator">AI</span></div><div><button data-cp="expand" title="'+esc(t(expanded?'Collapse':'Open Full Screen'))+'" aria-label="'+esc(t(expanded?'Collapse':'Open Full Screen'))+'">'+icon('layers',17)+'</button><button data-cp="close" title="'+esc(t('Close'))+'" aria-label="'+esc(t('Close'))+'">'+icon('close',18)+'</button></div></header><div class="ss-copilot-context"><strong>'+esc(ctx.company||'SupplySolver')+'</strong><span>'+esc(ctx.dataset_name||ctx.dataset_id||'')+' · '+esc(formatNumber(ctx.horizon||current.scenario?.periods||0))+' '+esc(t('Weeks'))+'</span><span>'+esc(t('No Changes Applied'))+'</span></div><div class="ss-copilot-scroll" aria-live="polite">'+(!messages.length?'<div class="ss-copilot-intro">'+icon('sparkles',30)+'<h2>'+esc(t('Ask a planning question'))+'</h2><p>'+esc(t('AI suggestions require review.'))+'</p></div><div class="ss-copilot-suggestions">'+suggestions().map((text,index)=>'<button data-cp="suggest" data-index="'+index+'">'+esc(t(text))+'</button>').join('')+'</div>':'')+messages.map(message=>'<article class="ss-chat-message is-'+message.role+'"><strong>'+esc(message.role==='user'?t('You'):t('AI Copilot'))+'</strong><p data-user-content>'+esc(message.content)+'</p>'+(message.model?'<small>'+esc(message.provider)+' · '+esc(message.model)+' · '+esc(formatNumber(message.duration_ms))+' ms</small>':'')+'</article>').join('')+(busy?'<p role="status">'+esc(t('Loading'))+'…</p>':'')+(last?.proposals?.length?'<section class="ss-copilot-proposals"><h3>'+esc(t('Review Proposed Changes'))+'</h3>'+last.proposals.map(proposal=>'<div><strong>'+esc(proposal.name||proposal.category)+'</strong><small>'+esc(proposal.entity_ids?.join(', '))+' · '+esc(proposal.operation)+' · '+esc(proposal.value??'')+'</small></div>').join('')+'<button class="ss-primary" data-cp="transfer">'+esc(t('Review in Constraint Workbench'))+'</button><p>'+esc(t('No Changes Applied'))+'</p></section>':'')+(error?'<p class="ss-copilot-error" role="alert" data-user-content>'+esc(error)+'</p>':'')+'</div><form class="ss-copilot-composer"><label class="sr-only" for="ss-copilot-question">'+esc(t('Ask a planning question'))+'</label><textarea id="ss-copilot-question" rows="3" maxlength="12000" placeholder="'+esc(t('Ask a planning question'))+'">'+esc(question)+'</textarea><div class="ss-copilot-controls"><select aria-label="'+esc(t('Provider'))+'" data-cp-provider><option value="auto">'+esc(t('Configured Provider'))+'</option>'+(providers?.providers||[{provider:'offline',selectable:true}]).filter(p=>p.selectable!==false&&p.configured!==false).map(p=>'<option value="'+esc(p.provider)+'" '+(provider===p.provider?'selected':'')+'>'+esc(p.provider)+'</option>').join('')+'</select><select aria-label="'+esc(t('Response Type'))+'" data-cp-intent><option value="auto">Auto</option><option value="text" '+(intent==='text'?'selected':'')+'>'+esc(t('Explain'))+'</option><option value="constraints" '+(intent==='constraints'?'selected':'')+'>'+esc(t('Propose Constraints'))+'</option></select><button type="button" data-cp="voice" aria-label="'+esc(t(recognizing?'Listening':'Voice command'))+'" title="'+esc(t(voiceSupported?'Speak an exact optimization command':'Voice input unavailable'))+'" '+(!voiceSupported||busy?'disabled':'')+'>'+icon('activity',16)+' '+esc(t(recognizing?'Listening…':'Voice'))+'</button><button class="ss-primary" type="submit" '+(busy?'disabled':'')+'>'+icon('sparkles',16)+esc(t('Send'))+'</button></div><small>'+esc(activeModel)+' · Ctrl+Enter</small></form></aside>';
  root.querySelector('[data-cp-provider]')?.addEventListener('change',e=>provider=e.target.value);
  root.querySelector('[data-cp-intent]')?.addEventListener('change',e=>intent=e.target.value);
  root.querySelector('textarea')?.addEventListener('input',e=>question=e.target.value);
  root.querySelector('textarea')?.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();void send();}});
  root.querySelector('form')?.addEventListener('submit',e=>{e.preventDefault();void send();});
  root.querySelectorAll('[data-cp]').forEach(button=>button.onclick=()=>{const action=button.dataset.cp;if(action==='close')close();if(action==='expand'){expanded=!expanded;render();}if(action==='suggest'){question=t(suggestions()[Number(button.dataset.index)]);render();root.querySelector('textarea')?.focus();}if(action==='transfer'){onProposal?.({proposals:last.proposals,explanation:last.explanation||last.response,scenario_id:last.scenario_id});onNavigate?.('constraint-assistant');close();}if(action==='voice')startVoice();});
  root.querySelector('.ss-copilot-overlay')?.addEventListener('click',close);
  const scroll=root.querySelector('.ss-copilot-scroll');if(messages.length&&scroll)scroll.scrollTop=scroll.scrollHeight;
  disconnect=translateDOM(root);
 }
 function close(){opened=false;render();returnFocus?.focus?.();}
 async function open(text){returnFocus=document.activeElement;opened=true;if(text)question=text;render();root.querySelector('textarea')?.focus();if(!providers)try{providers=await call('/api/ai/providers',{signal:controller.signal});if(!disposed)render();}catch(e){error=e.message;render();}}
 function keydown(event){if(!opened)return;if(event.key==='Escape'){event.preventDefault();close();}if(event.key==='Tab'&&(expanded||innerWidth<768)){const elements=[...root.querySelectorAll('button:not(:disabled),textarea,select')].filter(el=>el.offsetParent);if(!elements.length)return;const first=elements[0],last=elements.at(-1);if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus();}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus();}}}
 document.addEventListener('keydown',keydown);const unsub=subscribeLanguage(render);render();
 return {open,close,update(){if(opened)render();},destroy(){disposed=true;serial++;controller.abort();recognition?.abort?.();disconnect();unsub();document.removeEventListener('keydown',keydown);root.replaceChildren();}};
}
