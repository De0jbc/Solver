import React,{useEffect,useId,useRef,useState} from 'react';
import './GuidedDemo.css';

const STEPS=[
 {label:'Executive dashboard',title:'A clearer view of your supply plan',description:'Explore customer service, costs and network capacity from actual optimization results. This short tour connects the planning tools in one workflow.'},
 {label:'Scenario management',title:'Test a change in demand',description:'The optional demo increases demand by 30% in Italy and France for the modeled SKUs over the planning horizon. Compare the resulting plan with the original baseline.'},
 {label:'European network',title:'Explore the plan across Europe',description:'Inspect production sites, distribution centers and shipment routes. Use market filters to explore the flows supporting the executed plan.'},
 {label:'Before / after',title:'Review service and cost together',description:'Compare fill rate, shortage, freight and physical cost with the same baseline. Review changed demand alongside fulfilled volume when assessing the trade-off.'},
 {label:'AI Supply Planner',title:'Turn a question into planning options',description:'Ask for recommendations, inspect the rationale and edit the supported parameters. Validate your selection and confirm execution to measure the impact.'},
 {label:'Decision Lab',title:'Evaluate interventions step by step',description:'Compose up to eight underlying solver actions and inspect the measured outcome after each step. Use the sequence to explore coordinated planning decisions.'},
 {label:'Math Solver',title:'Inspect how the plan was calculated',description:'Follow the mathematical solver phases, constraints and measured runtime. The execution trace explains the optimization behind the current plan.'},
 {label:'Reports',title:'Share the measured evidence',description:'Generate an editable PowerPoint from an executed scenario. Review its KPIs, intervention parameters, market effects and model assumptions before sharing.'}
];

export default function GuidedDemo({open=false,step=0,onStepChange,onClose,onApplyDemo,applying=false,applied=false,error=''}){
 const panelRef=useRef(null),closeRef=useRef(onClose),pendingRef=useRef(false);
 const[requestPending,setRequestPending]=useState(false),[localError,setLocalError]=useState('');
 const descriptionId=useId(),titleId=useId();
 closeRef.current=onClose;
 const index=Math.max(0,Math.min(STEPS.length-1,Number.isInteger(step)?step:0));
 const current=STEPS[index],working=applying||requestPending;
 const errorMessage=typeof error==='string'?error:error?.message||String(error||'');
 const shownError=localError||errorMessage;
 useEffect(()=>{
  if(!open)return;
  setLocalError('');
  const previous=document.activeElement;
  panelRef.current?.focus({preventScroll:true});
  const handleKey=event=>{
   if(event.key==='Escape'&&!event.defaultPrevented){
    event.preventDefault();
    closeRef.current?.();
   }
  };
  document.addEventListener('keydown',handleKey);
  return()=>{
   document.removeEventListener('keydown',handleKey);
   if(previous instanceof HTMLElement&&previous.isConnected)previous.focus({preventScroll:true});
  };
 },[open]);
 async function applyDemo(){
  if(working||applied||pendingRef.current||typeof onApplyDemo!=='function')return;
  pendingRef.current=true;setRequestPending(true);setLocalError('');
  try{await onApplyDemo();}
  catch(exc){setLocalError(exc?.message||'The demo simulation could not be completed. Try again.');}
  finally{pendingRef.current=false;setRequestPending(false);}
 }
 if(!open)return null;
 return <section className="guided-demo" ref={panelRef} role="region" tabIndex={-1} aria-label="Guided product demo" aria-describedby={descriptionId}>
  <div className="guided-demo__top"><span className="guided-demo__eyebrow"><span aria-hidden="true">✦</span> Guided workflow</span><button type="button" className="guided-demo__close" aria-label="Close guided product demo" onClick={()=>onClose?.()}><span aria-hidden="true">×</span></button></div>
  <div className="guided-demo__copy" aria-live="polite" aria-atomic="true"><div className="guided-demo__step-label">{current.label}<span>Step {index+1} of {STEPS.length}</span></div><h2 id={titleId}>{current.title}</h2><p id={descriptionId}>{current.description}</p></div>
  <ol className="guided-demo__progress" aria-label="Tour progress">{STEPS.map((item,itemIndex)=><li key={item.label}><button type="button" className={itemIndex===index?'is-current':itemIndex<index?'is-complete':''} aria-label={'Go to step '+(itemIndex+1)+': '+item.label} aria-current={itemIndex===index?'step':undefined} onClick={()=>onStepChange?.(itemIndex)}><span aria-hidden="true"/></button></li>)}</ol>
  {index===1&&<div className="guided-demo__simulation"><p>Run a real simulation to populate the demo comparison. You can also continue the tour without applying this scenario.</p><button type="button" className="guided-demo__apply" onClick={applyDemo} disabled={working||applied||typeof onApplyDemo!=='function'}>{working?<><span className="guided-demo__spinner" aria-hidden="true"/> Simulating…</>:applied?<><span aria-hidden="true">✓</span> Simulation complete</>:'Simulate +30% demand'}</button><small>The original baseline remains available for comparison.</small></div>}
  {working&&<p className="guided-demo__status" role="status"><span className="guided-demo__spinner" aria-hidden="true"/> Mathematical simulation running…</p>}
  {applied&&!working&&<p className="guided-demo__status guided-demo__status--ready" role="status"><span aria-hidden="true">✓</span> Demo results are ready to inspect.</p>}
  {shownError&&<p className="guided-demo__error" role="alert">{shownError}</p>}
  <div className="guided-demo__actions"><button type="button" className="guided-demo__back" disabled={index===0} onClick={()=>onStepChange?.(index-1)}>Back</button><button type="button" className="guided-demo__next" onClick={()=>index===STEPS.length-1?onClose?.():onStepChange?.(index+1)}>{index===STEPS.length-1?'Finish tour':'Next'}{index!==STEPS.length-1&&<span aria-hidden="true">→</span>}</button></div>
 </section>;
}
