import React,{useEffect,useRef,useState} from 'react';
import {downloadPowerPoint} from './reportDownload.js';

const OPTIONS=[
 ['plant_capacity','Plant capacity multiplier','plant','factor','start_week','end_week'],
 ['plant_labor','Labor hours adjustment','plant','delta_hours','start_week','end_week'],
 ['component_supply','Component supply adjustment','plant','component','delta_quantity','start_week','end_week'],
 ['lane_capacity','Transport lane capacity','lane_type','source','target','factor'],
 ['lane_cost','Transport lane cost','lane_type','source','target','factor'],
 ['demand_change','Market demand multiplier','market','sku','factor','start_week','end_week'],
 ['market_priority','Customer market priority','market','priority'],
 ['safety_stock','DC safety stock target','dc','sku','quantity'],
 ['opening_inventory','DC opening inventory','dc','sku','quantity']
];
const labels=Object.fromEntries(OPTIONS.map(([id,name])=>[id,name]));

function defaultDecision(type,base){
 const plant=Object.keys(base.plants)[0],dc=Object.keys(base.dcs)[0],sku=Object.keys(base.skus)[0],market=Object.keys(base.markets)[0];
 const isInbound=type==='lane_capacity'||type==='lane_cost';
 const lane=isInbound?base.inbound_lanes[0]:null;
 return {type,plant,dc,sku,market,component:Object.keys(base.plants[plant].components)[0],
  factor:1,delta_hours:0,delta_quantity:0,priority:1,quantity:100,start_week:1,end_week:base.periods,
  lane_type:'inbound',source:lane?.from||plant,target:lane?.to||dc};
}

export default function DecisionLab({base,call,onScenarioReady,onReportGenerated}){
 const[decisions,setDecisions]=useState([]),[policy,setPolicy]=useState('balanced');
 const[assessment,setAssessment]=useState(null),[report,setReport]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const[useLLM,setUseLLM]=useState(true);
 const[provider,setProvider]=useState('auto');
 const reportContextKey=JSON.stringify({baseline:base,decisions,policy,useLLM,provider});
 const reportContextRef=useRef(reportContextKey);reportContextRef.current=reportContextKey;
 useEffect(()=>setReport(null),[reportContextKey]);
 useEffect(()=>setAssessment(null),[base,decisions,policy]);
 useEffect(()=>{setDecisions([]);setAssessment(null);setReport(null);setError('');},[base]);
 const visibleReport=report?._inputKey===reportContextKey?report:null;
 if(!base)return null;
 const set=(index,key,value)=>setDecisions(all=>all.map((item,i)=>i===index?{...item,[key]:value}:item));
 function add(){if(decisions.length>=8)return;setDecisions([...decisions,defaultDecision('plant_capacity',base)]);setAssessment(null)}
 function field(index,decision,key){
  let values;
  if(key==='plant')values=Object.keys(base.plants);
  else if(key==='dc')values=Object.keys(base.dcs);
  else if(key==='sku')values=Object.keys(base.skus);
  else if(key==='market')values=Object.keys(base.markets);
  else if(key==='component')values=Object.keys(base.plants[decision.plant]?.components||{});
  else if(key==='lane_type')values=['inbound','outbound'];
  else if(key==='source')values=decision.lane_type==='inbound'?Object.keys(base.plants):Object.keys(base.dcs);
  else if(key==='target')values=decision.lane_type==='inbound'?Object.keys(base.dcs):Object.keys(base.markets);
  const current=decision[key];
  return <label key={key} className="decision-field"><span>{key.replaceAll('_',' ')}</span>{values?<select value={values.includes(current)?current:values[0]} onChange={e=>{if(key==='lane_type'){const lane=e.target.value==='inbound'?base.inbound_lanes[0]:base.outbound_lanes[0];setDecisions(all=>all.map((item,i)=>i===index?{...item,lane_type:e.target.value,source:lane.from,target:lane.to}:item))}else set(index,key,e.target.value)}}>{values.map(v=><option key={v}>{v}</option>)}</select>:<input type="number" step="any" value={current} onChange={e=>set(index,key,Number(e.target.value))}/>}</label>
 }
 const sanitized=decisions.map(({type,...fields})=>{const keys=OPTIONS.find(x=>x[0]===type).slice(2);return {type,...Object.fromEntries(keys.map(key=>[key,fields[key]]))}});
 async function run(){const context=reportContextKey;setBusy(true);setError('');setReport(null);try{const x=await call('/decision-lab',{method:'POST',body:JSON.stringify({baseline:base,decisions:sanitized,policy})});if(reportContextRef.current!==context)return;setAssessment(x);onScenarioReady?.(x.scenario,x.steps[0].result,x.steps.at(-1).result,{decisions:sanitized,title:'Decision Lab - '+sanitized.length+' interventions'})}catch(e){setError(e.message)}finally{setBusy(false)}}
 async function generateReport(){
  const context=reportContextKey;setBusy(true);setError('');setReport(null);
  try{
   const response=await call('/reports/scenario',{method:'POST',body:JSON.stringify({baseline:base,decisions:sanitized,policy,use_llm:useLLM,provider,format:'pptx'})});
   if(reportContextRef.current!==context)return;
   downloadPowerPoint(response);setReport({...response,_inputKey:context});onReportGenerated?.(response);
  }catch(e){setError(e.message);}finally{setBusy(false);}
 }
 function download(){if(!visibleReport)return;setError('');try{downloadPowerPoint(visibleReport);}catch(e){setError(e.message);}}
 return <section id="decision-lab" className="panel decision-lab"><div className="section-title"><div><h2>Decision Lab — Stepwise Planning</h2><p>Add intermediate interventions, evaluate each in sequence and compare how the supply network evolves.</p></div><span className="tag">9 supported decisions</span></div>
 <fieldset disabled={busy} style={{border:0,padding:0,margin:0,minWidth:0}}>
 <div className="lab-toolbar"><label>Objective<select value={policy} onChange={e=>setPolicy(e.target.value)}><option value="balanced">Balanced</option><option value="service_first">Service first</option><option value="cost_first">Cost first</option></select></label><button onClick={add} disabled={decisions.length>=8}>Add intervention</button><button onClick={run} disabled={busy}>{busy?'Calculating…':'Evaluate all steps'}</button></div>
 {decisions.length===0&&<div className="empty">Add an intermediate planning decision to begin. The unmodified baseline is always step 0.</div>}
 <div className="decision-list">{decisions.map((d,index)=>{const selected=OPTIONS.find(o=>o[0]===d.type);return <div className="decision-card" key={index}><div className="decision-header"><strong>Step {index+1}</strong><select value={d.type} onChange={e=>setDecisions(all=>all.map((item,i)=>i===index?defaultDecision(e.target.value,base):item))}>{OPTIONS.map(([id,label])=><option key={id} value={id}>{label}</option>)}</select><button className="outline tiny" onClick={()=>setDecisions(all=>all.filter((_,i)=>i!==index))}>Remove</button></div><div className="decision-fields">{selected.slice(2).map(key=>field(index,d,key))}</div></div>})}</div>
 {error&&<p className="alert">{error}</p>}
 {assessment&&<><h3>Incremental plan evaluation</h3><div className="lab-results">{assessment.steps.map(step=><article key={step.index} className="lab-step"><span>STEP {step.index}</span><strong>{step.label}</strong><div>Fill rate <b>{step.result.fill_rate}%</b></div><div>Shortage <b>{step.result.shortage.toLocaleString()}</b></div><div>Physical cost <b>€{step.result.physical_cost_eur.toLocaleString()}</b></div>{step.delta_from_previous&&<small>Service delta: {step.delta_from_previous.fill_rate>=0?'+':''}{step.delta_from_previous.fill_rate} pp</small>}</article>)}</div><p className="footnote">{assessment.warning}</p></>}
 <div className="report-tools"><label>Report writer<select value={provider} onChange={e=>setProvider(e.target.value)}><option value="auto">Automatic · OpenAI on Render, Ollama locally</option><option value="ollama">Local Ollama</option><option value="openai">OpenAI cloud</option><option value="offline">Deterministic offline</option></select></label><label className="check"><input type="checkbox" checked={useLLM} onChange={e=>setUseLLM(e.target.checked)}/> Enable LLM writing</label><button onClick={generateReport} disabled={busy}>Generate AI PowerPoint</button>{visibleReport&&<button className="outline" onClick={download}>Download PowerPoint (.pptx)</button>}</div>
 {visibleReport&&<div className="report-preview"><div className="report-meta">PowerPoint ready · {visibleReport.presentation.slide_count} slides · {visibleReport.mode}</div><div style={{padding:18}}><strong>{visibleReport.presentation.filename}</strong><p>{visibleReport.notice}</p><p>Your editable PowerPoint was downloaded. Use Download PowerPoint (.pptx) to save another copy.</p></div>{visibleReport.report&&<details><summary>View report narrative</summary><pre>{visibleReport.report}</pre></details>}</div>}
 </fieldset></section>
}
