import React,{useMemo,useState} from 'react';
import EuropeMap from './EuropeMap.jsx';

function groupFlows(plan,market){
 const out=(plan?.flows||[]).filter(f=>f.kind==='out'&&f.route[1]===market);
 const dcNames=[...new Set(out.map(f=>f.route[0]))];
 const inbound=(plan?.flows||[]).filter(f=>f.kind==='in'&&dcNames.includes(f.route[1]));
 const aggregate=arr=>Object.values(arr.reduce((acc,f)=>{const id=f.route[0]+'|'+f.route[1];if(!acc[id])acc[id]={source:f.route[0],target:f.route[1],quantity:0};acc[id].quantity+=f.quantity;return acc},{}));
 return {outbound:aggregate(out),inbound:aggregate(inbound)};
}

function Graph({plan,market,title}){
 const data=useMemo(()=>groupFlows(plan,market),[plan,market]);
 const plants=[...new Set(data.inbound.map(f=>f.source))].sort(),dcs=[...new Set(data.outbound.map(f=>f.source))].sort();
 const ypos=(index,total)=>95+index*(350/Math.max(1,total-1));
 const nodes=[...plants.map((id,i)=>({id,x:90,y:ypos(i,plants.length),type:'plant'})),...dcs.map((id,i)=>({id,x:300,y:ypos(i,dcs.length),type:'dc'})),{id:market,x:530,y:250,type:'market'}];
 const byId=Object.fromEntries(nodes.map(n=>[n.id,n]));
 const lanes=[...data.inbound.map(f=>({...f,type:'in'})),...data.outbound.map(f=>({...f,type:'out'}))];
 return <div className="network-board"><div className="network-heading"><strong>{title}</strong><span>{lanes.length} active lane groups</span></div><svg viewBox="0 0 650 515" role="img" aria-label={`Schematic supply network serving ${market}`}>
   <text x="60" y="30" className="node-heading">Plants</text><text x="270" y="30" className="node-heading">Distribution centers</text><text x="490" y="30" className="node-heading">Market</text>
   {lanes.map((f,i)=>{const a=byId[f.source],b=byId[f.target];if(!a||!b)return null;return <g key={i}><line x1={a.x+17} y1={a.y} x2={b.x-18} y2={b.y} stroke={f.type==='in'?'#79adc4':'#2f9a88'} strokeWidth={Math.max(2,Math.min(10,2+Math.log10(f.quantity+1)*1.8))} strokeOpacity=".72"/><title>{f.source} → {f.target}: {f.quantity.toFixed(1)} cases</title></g>})}
   {nodes.map(n=><g key={n.id}><circle cx={n.x} cy={n.y} r="18" fill={n.type==='plant'?'#245a92':n.type==='dc'?'#15937b':'#d37d2e'}/><text x={n.x} y={n.y+4} textAnchor="middle" fill="white" fontSize="12" fontWeight="bold">{n.type==='plant'?'P':n.type==='dc'?'D':'M'}</text><text x={n.x} y={n.y+33} textAnchor="middle" fontSize="11" fill="#14283f">{n.id}</text></g>)}
 </svg><div className="network-note">Schematic topology, not a geographic route map. Inbound volumes are DC receipts shared across markets; they are not traced specifically to this market.</div></div>
}

export default function NetworkView({baseline,candidate,market,onMarketChange,marketList=[]}){
 const[view,setView]=useState('side');
 const[mode,setMode]=useState('map');
 const a=baseline?.service_by_market?.[market],b=candidate?.service_by_market?.[market];
 return <section id="network" className="panel"><div className="section-title"><div><h2>European Market Supply Network</h2><p>Inspect the distribution and production flow network supporting an individual market, before and after optimization.</p></div><label>Market<select value={market} onChange={e=>onMarketChange(e.target.value)}>{marketList.map(x=><option key={x}>{x}</option>)}</select></label></div>
 <div className="network-actions"><button className={mode==='map'?'':'outline'} onClick={()=>setMode('map')}>Geographic map</button><button className={mode==='topology'?'':'outline'} onClick={()=>setMode('topology')}>Flow topology</button><span className="network-action-divider"/><button className={view==='side'?'':'outline'} onClick={()=>setView('side')}>Side by side</button><button className={view==='before'?'':'outline'} onClick={()=>setView('before')}>Baseline</button><button className={view==='after'?'':'outline'} onClick={()=>setView('after')}>Optimized</button></div>
 <div className={'network-columns '+(view==='side'?'':'single')}>
 {(view==='side'||view==='before')&&(mode==='map'?<EuropeMap plan={baseline} market={market} title="Before solver"/>:<Graph plan={baseline} market={market} title="Before solver"/>)}
 {(view==='side'||view==='after')&&(mode==='map'?<EuropeMap plan={candidate} market={market} title="After solver"/>:<Graph plan={candidate} market={market} title="After solver"/>)}
 </div>
 {a&&b&&<div className="network-metrics"><span>Market fill rate: <b>{a.fill_rate}%</b> → <b>{b.fill_rate}%</b></span><span>Delta <b>{(b.fill_rate-a.fill_rate).toFixed(2)} pp</b></span><span>Unmet demand: <b>{a.shortage.toLocaleString()}</b> → <b>{b.shortage.toLocaleString()}</b></span></div>}
 {!candidate&&<p className="muted">Run a scenario to visualize live solver output.</p>}
 </section>
}
