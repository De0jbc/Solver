import React,{useMemo,useState} from 'react';

// Representative country centroids only. No real facility or routing coordinates.
const COUNTRY={Spain:[-3.7,40.3],Portugal:[-8,39.6],France:[2.3,46.6],Germany:[10.4,51.1],Italy:[12.6,42.8],Belgium:[4.7,50.6],Netherlands:[5.4,52.2],Luxembourg:[6.1,49.8],Austria:[14.6,47.6],Switzerland:[8.2,46.8],Poland:[19.1,52.1],Czechia:[15.5,49.8],'Czech Republic':[15.5,49.8],Slovakia:[19.7,48.7],Hungary:[19.4,47.2],Romania:[24.9,45.9],Bulgaria:[25.5,42.7],Greece:[23.8,39],Croatia:[16.4,45.1],Slovenia:[14.9,46.1],Serbia:[20.8,44],Bosnia:[17.7,44.2],Montenegro:[19.3,42.7],Albania:[20,41.1],'North Macedonia':[21.7,41.6],Denmark:[9.6,56],Sweden:[15,62],Norway:[9.3,61],Finland:[25.7,64],Estonia:[25.4,58.8],Latvia:[24.5,56.9],Lithuania:[24,55.2],Ireland:[-8,53.4],'United Kingdom':[-2.9,54.2],UK:[-2.9,54.2],Turkey:[32.5,39],Cyprus:[33,35.1],Malta:[14.4,35.9],Ukraine:[31.2,49],Moldova:[28.5,47],Iceland:[-18.5,65]};
const idCountry=id=>({ES:'Spain',PT:'Portugal',FR:'France',DE:'Germany',IT:'Italy',BE:'Belgium',NL:'Netherlands',PL:'Poland',CZ:'Czechia',UK:'United Kingdom',GB:'United Kingdom',SE:'Sweden',NO:'Norway',FI:'Finland',DK:'Denmark',AT:'Austria',CH:'Switzerland',RO:'Romania',GR:'Greece',HU:'Hungary'}[String(id).split('_').at(-1)]||id);
const position=id=>COUNTRY[idCountry(id)]||COUNTRY[id];
const project=([lon,lat])=>({x:32+(lon+22)*10.8,y:455-(lat-32)*11.9});
const grouping=(plan,market)=>{
 const out=(plan?.flows||[]).filter(f=>f.kind==='out'&&f.route[1]===market);
 const dcs=new Set(out.map(f=>f.route[0]));
 const inbound=(plan?.flows||[]).filter(f=>f.kind==='in'&&dcs.has(f.route[1]));
 const agg=new Map();for(const f of [...out,...inbound]){const k=f.route[0]+'|'+f.route[1];agg.set(k,{source:f.route[0],target:f.route[1],quantity:(agg.get(k)?.quantity||0)+f.quantity,kind:f.kind})}
 return [...agg.values()].filter(x=>position(x.source)&&position(x.target));
};
export default function EuropeMap({plan,market,title}){
 const[hover,setHover]=useState(null);
 const routes=useMemo(()=>grouping(plan,market),[plan,market]);
 const nodes=useMemo(()=>[...new Set(routes.flatMap(r=>[r.source,r.target]))].map(id=>({id,point:project(position(id)),type:id===market?'market':id.startsWith('DC_')?'dc':'plant'})),[routes,market]);
 const largest=Math.max(1,...routes.map(r=>r.quantity));
 return <div className="geo-frame"><div className="geo-head"><div><strong>{title}</strong><small>{routes.length} active flows · {nodes.length} map nodes</small></div><span className="geo-live">EUROPE VIEW</span></div>
 <svg viewBox="0 0 650 500" role="img" aria-label={`Representative geographic network of ${market}; facility positions approximate`}>
 <defs><linearGradient id="ocean" x1="0" y1="0" x2="1" y2="1"><stop stopColor="#0a1a37"/><stop offset="1" stopColor="#16446a"/></linearGradient><pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse"><path d="M 40 0 L 0 0 0 40" fill="none" stroke="#73b0cf" strokeOpacity=".12" strokeWidth="1"/></pattern></defs>
 <rect width="650" height="500" rx="16" fill="url(#ocean)"/><rect width="650" height="500" fill="url(#grid)"/>
 <path d="M130 85 L185 49 235 64 246 121 294 147 330 139 365 169 419 153 485 173 496 214 523 230 492 260 506 297 465 315 425 297 407 343 357 320 328 350 290 319 259 286 213 295 181 279 151 312 132 297 169 253 145 222 173 183 141 153Z" fill="#2b6583" fillOpacity=".32" stroke="#7db5c9" strokeOpacity=".42" strokeWidth="1.5"/>
 <path d="M141 312 L155 347 210 360 235 326 216 296 M300 334 L326 365 317 398 345 433 M195 198 L174 153 153 116 138 84 M410 150 L435 110 456 78 471 40" fill="none" stroke="#7db5c9" strokeOpacity=".25" strokeWidth="17" strokeLinecap="round"/>
 {routes.map((r,i)=>{const a=project(position(r.source)),b=project(position(r.target)),w=1.4+5*Math.sqrt(r.quantity/largest);const cx=(a.x+b.x)/2,cy=(a.y+b.y)/2-22;return <path key={i} d={`M${a.x} ${a.y} Q${cx} ${cy} ${b.x} ${b.y}`} fill="none" stroke={r.kind==='out'?'#4cf1c1':'#79baff'} strokeWidth={w} strokeOpacity={hover!==null&&hover!==i?0.16:0.74} strokeLinecap="round" onMouseEnter={()=>setHover(i)} onMouseLeave={()=>setHover(null)}><title>{r.source} → {r.target}: {Math.round(r.quantity).toLocaleString()} units</title></path>})}
 {nodes.map(n=><g key={n.id} transform={`translate(${n.point.x} ${n.point.y})`}><circle r={n.type==='market'?10:7} fill={n.type==='market'?'#ffbd75':n.type==='dc'?'#4cf1c1':'#79baff'} stroke="#0d2d49" strokeWidth="3"/><text x="11" y="-10" fontSize="11" fontWeight="700" fill="white" paintOrder="stroke" stroke="#0c2744" strokeWidth="3">{n.id}</text></g>)}
 <text x="22" y="478" fontSize="11" fill="#a9c3d8">Illustrative positions · not actual logistics sites</text></svg>
 <div className="geo-legend"><span><i className="legend-plant"/> Plant</span><span><i className="legend-dc"/> Distribution center</span><span><i className="legend-market"/> Selected market</span><span>Stroke width ∝ flow</span></div>
 <p className="network-note">Markers use approximate country centroids. Connections are solver flows, not verified roads, distances, or individual delivery routes. Inbound receipts may serve several markets.</p></div>
}
