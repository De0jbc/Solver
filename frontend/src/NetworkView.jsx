import React,{useMemo,useState} from 'react';
import EuropeanNetworkMap from './EuropeanNetworkMap.jsx';

function groupFlows(plan,market){
 const outbound=(plan?.flows||[]).filter(flow=>flow.kind==='out'&&flow.route[1]===market);
 const dcs=new Set(outbound.map(flow=>flow.route[0]));
 const inbound=(plan?.flows||[]).filter(flow=>flow.kind==='in'&&dcs.has(flow.route[1]));
 const aggregate=flows=>Object.values(flows.reduce((groups,flow)=>{
  const key=flow.route[0]+'|'+flow.route[1];
  if(!groups[key])groups[key]={source:flow.route[0],target:flow.route[1],quantity:0};
  groups[key].quantity+=flow.quantity;return groups;
 },{}));
 return {outbound:aggregate(outbound),inbound:aggregate(inbound)};
}

function Graph({plan,market,title}){
 const data=useMemo(()=>groupFlows(plan,market),[plan,market]);
 if(!plan)return <article className="network-board"><div className="network-heading"><strong>{title}</strong></div><p className="empty">No executed result is available for this plan.</p></article>;
 const plants=[...new Set(data.inbound.map(flow=>flow.source))].sort(),dcs=[...new Set(data.outbound.map(flow=>flow.source))].sort();
 const ypos=(index,total)=>total<=1?250:95+index*350/(total-1);
 const nodes=[...plants.map((id,index)=>({id,x:90,y:ypos(index,plants.length),type:'plant'})),...dcs.map((id,index)=>({id,x:300,y:ypos(index,dcs.length),type:'dc'})),{id:market,x:530,y:250,type:'market'}];
 const lookup=Object.fromEntries(nodes.map(node=>[node.id,node]));
 const lanes=[...data.inbound.map(flow=>({...flow,type:'in'})),...data.outbound.map(flow=>({...flow,type:'out'}))];
 return <article className="network-board"><div className="network-heading"><strong>{title}</strong><span>{lanes.length} active lane groups</span></div>
  <svg viewBox="0 0 650 515" role="img" aria-label={'Schematic supply network serving '+market}>
   <text x="60" y="30" className="node-heading" style={{fill:'currentColor'}}>Plants</text><text x="270" y="30" className="node-heading" style={{fill:'currentColor'}}>Distribution centers</text><text x="490" y="30" className="node-heading" style={{fill:'currentColor'}}>Market</text>
   {lanes.map((flow,index)=>{const a=lookup[flow.source],b=lookup[flow.target];if(!a||!b)return null;return <g key={index}><line x1={a.x+17} y1={a.y} x2={b.x-18} y2={b.y} stroke={flow.type==='in'?'#79adc4':'#2f9a88'} strokeWidth={Math.max(2,Math.min(10,2+Math.log10(flow.quantity+1)*1.8))} strokeOpacity=".72"/><title>{flow.source+' → '+flow.target+': '+flow.quantity.toFixed(1)+' cases'}</title></g>;})}
   {nodes.map(node=><g key={node.id}><circle cx={node.x} cy={node.y} r="18" fill={node.type==='plant'?'#245a92':node.type==='dc'?'#15937b':'#d37d2e'}/><text x={node.x} y={node.y+4} textAnchor="middle" fill="currentColor" fontSize="12" fontWeight="bold">{node.type==='plant'?'P':node.type==='dc'?'D':'M'}</text><text x={node.x} y={node.y+33} textAnchor="middle" fontSize="11" fill="currentColor">{node.id}</text></g>)}
  </svg>
  <p className="network-note">Schematic topology. Inbound DC receipts are shared across markets and are not allocated specifically to this market.</p>
 </article>;
}

const format=value=>typeof value==='number'&&Number.isFinite(value)?value.toLocaleString('en-GB',{maximumFractionDigits:2}):'—';

export default function NetworkView({scenario,baselineScenario,baseline,candidate,market='All',onMarketChange,marketList=[]}){
 const[view,setView]=useState('side'),[mode,setMode]=useState('map');
 const selectedMarket=market&&market!=='All'?market:null;
 const markets=[...new Set([...marketList,...Object.keys(scenario?.markets||baselineScenario?.markets||{})])].filter(value=>value!=='All');
 const before=selectedMarket?baseline?.service_by_market?.[selectedMarket]:baseline;
 const after=selectedMarket?candidate?.service_by_market?.[selectedMarket]:candidate;
 const fillDelta=Number.isFinite(before?.fill_rate)&&Number.isFinite(after?.fill_rate)?Math.round((after.fill_rate-before.fill_rate)*100)/100:null;
 function mapPanel(plan,source,title){
  return <article className="network-board network-map-board"><div className="network-heading"><strong>{title}</strong><span>{plan?'Executed solver result':'Network structure'}</span></div>
   {source?<EuropeanNetworkMap scenario={source} plan={plan} market={selectedMarket} compact={false} onMarketSelect={onMarketChange}/>:<p className="empty">Load a scenario to inspect the European network.</p>}
   {!plan&&<p className="network-note">No solver result is available for this plan. A simulation is required to display its shipment flows.</p>}
   {plan&&!Array.isArray(plan.flows)&&<p className="network-note">Shipment flow details are not included in the saved execution record.</p>}
  </article>;
 }
 return <section id="network" className="panel"><div className="section-title"><div><h2>European Supply Network</h2><p>Inspect plant-to-DC and DC-to-market flows over the planning horizon. Choose all markets for the full network or focus on an individual market.</p></div><label>Market<select aria-label="Network market" value={selectedMarket||'All'} onChange={event=>onMarketChange?.(event.target.value)}><option value="All">All European markets</option>{markets.map(value=><option key={value} value={value}>{value}</option>)}</select></label></div>
  <div className="network-actions"><button type="button" className={mode==='map'?'':'outline'} aria-pressed={mode==='map'} onClick={()=>setMode('map')}>Geographic map</button><button type="button" className={mode==='topology'?'':'outline'} aria-pressed={mode==='topology'} onClick={()=>setMode('topology')}>Flow topology</button><span className="network-action-divider" aria-hidden="true"/><button type="button" className={view==='side'?'':'outline'} aria-pressed={view==='side'} onClick={()=>setView('side')}>Side by side</button><button type="button" className={view==='before'?'':'outline'} aria-pressed={view==='before'} onClick={()=>setView('before')}>Reference baseline</button><button type="button" className={view==='after'?'':'outline'} aria-pressed={view==='after'} onClick={()=>setView('after')}>Current plan</button></div>
  {mode==='topology'&&!selectedMarket?<p className="empty">Choose an individual market to inspect its flow topology.</p>:<div className={'network-columns '+(view==='side'?'':'single')}>
   {(view==='side'||view==='before')&&(mode==='map'?mapPanel(baseline,baselineScenario||scenario,'Reference baseline'):<Graph plan={baseline} market={selectedMarket} title="Reference baseline"/>)}
   {(view==='side'||view==='after')&&(mode==='map'?mapPanel(candidate,scenario||baselineScenario,'Current plan'):<Graph plan={candidate} market={selectedMarket} title="Current plan"/>)}
  </div>}
  {before&&after&&<div className="network-metrics"><span>{selectedMarket?'Market':'Network'} fill rate: <b>{format(before.fill_rate)}%</b> → <b>{format(after.fill_rate)}%</b></span><span>Change <b className={fillDelta===null||fillDelta===0?'delta-neutral':fillDelta>0?'delta-good':'delta-bad'}>{fillDelta!==null&&fillDelta>0?'+':''}{format(fillDelta)} pp</b></span><span>Unmet demand: <b>{format(before.shortage)}</b> → <b>{format(after.shortage)}</b></span></div>}
  {!baseline&&<p className="network-note">A reference baseline result is required for a measured before-and-after comparison.</p>}
  {!candidate&&<p className="network-note">Run a scenario to inspect its measured supply flows.</p>}
 </section>;
}
