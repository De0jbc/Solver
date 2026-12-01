import React,{useState} from 'react';

const meanings={
 'Validate inputs':'Check time horizon, network dimensions and required entities.',
 'Create decision variables':'Index production, lane movements, stock and shortage choices.',
 'Build business constraints':'Apply material balance, plant labor, BOM, capacity and demand rules.',
 'Assemble sparse matrices':'Translate business equations into matrices for the optimizer.',
 'Run HiGHS optimizer':'Solve the linear program and capture the termination code.',
 'Evaluate and publish results':'Reconcile flows and calculate service and cost KPIs. No ERP publication occurs.'
};
const math={
 'Validate inputs':{formula:'T = {1,…,H}; P = plants; D = DCs; S = SKUs; M = markets',details:'Check dimensional consistency, nonnegative quantities, valid lane endpoints and all weekly demand series.'},
 'Create decision variables':{formula:'x[p,s,t] ≥ 0; y[p,d,s,t] ≥ 0; z[d,m,s,t] ≥ 0; I[d,s,t] ≥ 0; u[m,s,t] ≥ 0',details:'Production x, inbound dispatch y, outbound shipments z, end-of-week DC inventory I and unmet demand u.'},
 'Build business constraints':{formula:'Σd y[p,d,s,t] ≤ x[p,s,t]; Σs labor[s]·x[p,s,t] ≤ availableHours[p,t]; Σs BOM[s,c]·x[p,s,t] ≤ component[p,c,t]',details:'DC mass balance: I[t] = I[t−1] + inbound arrivals adjusted for lead times − outbound. Service balance: outbound + shortage = demand. Lane capacities and final safety stocks also apply.'},
 'Assemble sparse matrices':{formula:'min cᵀv, subject to A_eq·v = b_eq, A_ub·v ≤ b_ub, v ≥ 0',details:'Convert all indexed business constraints to sparse SciPy matrices and bounded decision-variable arrays.'},
 'Run HiGHS optimizer':{formula:'min Σ productionCost·x + Σ freightCost·(y+z) + Σ holdingCost·I + Σ priority·shortagePenalty·u',details:'Solve a continuous linear program using HiGHS. Objective weights vary with balanced, service-first or cost-first profiles. No integer vehicles or changeovers.'},
 'Evaluate and publish results':{formula:'Fill rate = 100 × (total demand − unmet demand) / total demand; ΔKPI = candidate − baseline',details:'Reconcile optimized flows and report service, physical cost, shortage, utilization, and ending inventories. This stage does not publish to ERP.'}
};
export default function SolverSteps({result,loading}){
 const[expanded,setExpanded]=useState(-1);
 const stages=result?.execution_trace||[];
 return <section id="solver-steps" className="panel steps-panel"><div className="section-title"><div><h2>Solver Execution Details</h2><p>Real timings returned by Python after the synchronous solve. They are not a live streamed progress indicator.</p></div>{result&&<span className="tag">{result.runtime_ms} ms</span>}</div>
 {loading&&<div className="running">Optimizer request in progress. Stage diagnostics will appear when the solve finishes.</div>}
 {!result&&!loading&&<div className="empty">Run an optimization to inspect every modeling and solution stage.</div>}
 {!!stages.length&&<><div className="math-banner"><div><span>OPTIMIZATION MODEL</span><strong>Multi-period network flow LP</strong></div><div><span>ENGINE</span><strong>HiGHS / SciPy</strong></div><div><span>EXECUTION</span><strong>{result.runtime_ms} ms</strong></div><div><span>TERMINATION</span><strong>{result.status}</strong></div></div><div className="step-grid"><div className="step-timeline">{stages.map((s,i)=>{const previous=i?stages[i-1].elapsed_ms:0;return <button key={i} className={'step '+(expanded===i?'current':'')} onClick={()=>setExpanded(expanded===i?-1:i)}><span className="step-number">{s.step}</span><span className="step-content"><strong>{s.name}</strong><small>{s.detail}</small></span><span className="elapsed">+{(s.elapsed_ms-previous).toFixed(2)} ms</span></button>})}</div><div className="step-detail"><h3>{expanded>=0?stages[expanded].name:'Mathematical model & solver summary'}</h3><p>{expanded>=0?meanings[stages[expanded].name]:'Select any of the six measured execution stages to inspect its equations, constraints and computational output.'}</p><div className="math-equation"><span>MATHEMATICAL FORMULATION</span><code>{math[stages[Math.max(expanded,0)].name]?.formula}</code><p>{math[stages[Math.max(expanded,0)].name]?.details}</p></div><dl><div><dt>Variables</dt><dd>{result.model_stats?.variables?.toLocaleString()}</dd></div><div><dt>Equalities</dt><dd>{result.model_stats?.equalities?.toLocaleString()}</dd></div><div><dt>Inequalities</dt><dd>{result.model_stats?.inequalities?.toLocaleString()}</dd></div><div><dt>Sparse coefficients</dt><dd>{result.model_stats?.nonzero_coefficients?.toLocaleString()}</dd></div><div><dt>Objective value</dt><dd>{result.objective_with_penalties?.toLocaleString()}</dd></div><div><dt>Solution status</dt><dd>{result.status}</dd></div></dl></div></div><div className="trace-note">Elapsed times are measured on the backend, after the synchronous request completes. This is a continuous LP, not a full enterprise MILP: no integer truck scheduling, sequence-dependent changeovers or MILP gap telemetry.</div></>}
 </section>
}
