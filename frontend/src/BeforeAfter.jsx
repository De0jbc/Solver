import React from 'react';

const METRICS=[
 ['Demand','demand','cases',0],
 ['Fulfilled','fulfilled','cases',1],
 ['Unmet demand','shortage','cases',-1],
 ['Fill rate','fill_rate','%',1],
 ['Physical cost','physical_cost_eur','EUR',-1],
 ['Freight cost','freight_cost_eur','EUR',-1],
 ['Objective with penalties','objective_with_penalties','weighted cost',-1]
];
const numeric=value=>typeof value==='number'&&Number.isFinite(value);
const number=value=>value.toLocaleString('en-GB',{maximumFractionDigits:2});
function amount(value,unit){
 if(!numeric(value))return '—';
 return unit==='%'?number(value)+'%':unit==='EUR'?'EUR '+number(value):number(value)+' '+unit;
}

export default function BeforeAfter({baseline,candidate}){
 if(!candidate)return <section id="before-after" className="panel"><h2>Before vs After</h2><p>Run a scenario against a reference baseline to compare measured results.</p></section>;
 if(!baseline)return <section id="before-after" className="panel"><h2>Before vs After</h2><p>No comparable baseline solver result is available. Evaluate a reference baseline before comparing it with the current plan.</p></section>;
 return <section id="before-after" className="panel"><h2>Before vs After Optimization</h2><p>Compare executed solver results. Use the same horizon, markets and SKUs for a like-for-like assessment; scenario demand assumptions and objective weights can differ.</p>
  <div className="comparison-table-wrap" role="region" aria-label="Baseline and current plan KPI comparison" tabIndex={0} style={{overflowX:'auto'}}><table style={{minWidth:620}}><thead><tr><th scope="col">Measure</th><th scope="col">Reference baseline</th><th scope="col">Current plan</th><th scope="col">Change</th></tr></thead><tbody>{METRICS.map(([label,key,unit,direction])=>{
   const a=baseline[key],b=candidate[key],available=numeric(a)&&numeric(b);
   const rounded=available?Math.round((b-a)*100)/100:null,delta=rounded===0?0:rounded;
   const deltaClass=delta===null||delta===0||direction===0?'delta-neutral':delta*direction>0?'delta-good':'delta-bad';
   const changeUnit=unit==='%'?'pp':unit;
   const hint=direction===0?'Demand is an input assumption; its change is neutral.':key==='objective_with_penalties'?'The weighted objective depends on policy and market-priority weights.':direction>0?'Higher is favorable for this metric.':'Lower is favorable for this metric.';
   return <tr key={key}><th scope="row">{label}</th><td>{amount(a,unit)}</td><td>{amount(b,unit)}</td><td className={deltaClass} title={hint}>{delta===null?'—':(delta>0?'+':'')+amount(delta,changeUnit)}</td></tr>;
  })}</tbody></table></div>
  <p className="footnote">Physical cost excludes shortage penalty weights. A cost reduction with worse service requires review. Weighted objective values depend on the selected policy and market priorities.</p>
 </section>;
}
