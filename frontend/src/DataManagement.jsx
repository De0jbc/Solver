import React,{useState,useEffect} from 'react';

export default function DataManagement({scenario,onChange,call}){
 const[tab,setTab]=useState('demand'),[market,setMarket]=useState('Spain'),[sku,setSku]=useState('COLA_330');
 const[plant,setPlant]=useState('PLANT_ES'),[dc,setDc]=useState('DC_ES'),[week,setWeek]=useState(0);
 const[name,setName]=useState('European working scenario'),[saved,setSaved]=useState([]),[status,setStatus]=useState('');
 useEffect(()=>{call('/scenarios').then(setSaved).catch(()=>{})},[call]);
 if(!scenario)return <section id="manage" className="panel">Loading planning data…</section>;
 const keys=Object.keys(scenario.skus);
 const currentMarket=scenario.demand[market]?market:Object.keys(scenario.markets)[0];
 const currentSku=scenario.skus[sku]?sku:keys[0];
 const currentPlant=scenario.plants[plant]?plant:Object.keys(scenario.plants)[0];
 const currentDc=scenario.dcs[dc]?dc:Object.keys(scenario.dcs)[0];
 const update=(fn)=>{const next=structuredClone(scenario);fn(next);onChange(next);setStatus('Unsaved local changes');};
 const numeric=(value,doUpdate)=>{const n=Number(value);if(Number.isFinite(n)&&n>=0)doUpdate(n)};
 async function validate(){try{const x=await call('/scenarios/validate',{method:'POST',body:JSON.stringify(scenario)});setStatus(`Validated: ${x.periods} weeks, ${x.market_count} markets, ${x.sku_count} SKUs.`)}catch(e){setStatus('Validation error: '+e.message)}}
 async function save(){try{const x=await call('/scenarios',{method:'POST',body:JSON.stringify({name,scenario})});setStatus('Saved scenario: '+x.id.slice(0,8));setSaved(await call('/scenarios'))}catch(e){setStatus('Save error: '+e.message)}}
 async function restore(id){try{const x=await call('/scenarios/'+id);onChange(x.scenario);setName(x.name);setStatus('Loaded: '+x.name)}catch(e){setStatus(e.message)}}
 function exportJson(){const blob=new Blob([JSON.stringify(scenario,null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download='working_scenario.json';link.click();URL.revokeObjectURL(url)}
 async function importJson(file){if(!file)return;try{const next=JSON.parse(await file.text());await call('/scenarios/validate',{method:'POST',body:JSON.stringify(next)});onChange(next);setStatus('Imported validated JSON scenario')}catch(e){setStatus('Import rejected: '+e.message)}}
 return <section id="manage" className="panel data-manager"><div className="section-title"><div><h2>Master Data & Scenario Maintenance</h2><p>Manage the compact solver working copy. Large enterprise CSV inputs remain available separately.</p></div><span className="tag">Draft data</span></div>
  <div className="tabs">{[['demand','Demand'],['capacity','Production capacity'],['inventory','Inventory']].map(([key,label])=><button key={key} className={tab===key?'active':''} onClick={()=>setTab(key)}>{label}</button>)}</div>
  <div className="editor">
   {tab==='demand'&&<><div className="editor-select"><label>Market<select value={currentMarket} onChange={e=>setMarket(e.target.value)}>{Object.keys(scenario.markets).map(x=><option key={x}>{x}</option>)}</select></label><label>SKU<select value={currentSku} onChange={e=>setSku(e.target.value)}>{keys.map(x=><option key={x}>{x}</option>)}</select></label></div><table><thead><tr><th>Week</th><th>Forecast demand (cases)</th></tr></thead><tbody>{scenario.demand[currentMarket][currentSku].map((value,i)=><tr key={i}><td>{i+1}</td><td><input aria-label={`Demand week ${i+1}`} type="number" min="0" value={value} onChange={e=>numeric(e.target.value,n=>update(x=>{x.demand[currentMarket][currentSku][i]=n}))}/></td></tr>)}</tbody></table></>}
   {tab==='capacity'&&<><label>Plant<select value={currentPlant} onChange={e=>setPlant(e.target.value)}>{Object.keys(scenario.plants).map(x=><option key={x}>{x}</option>)}</select></label><table><thead><tr><th>Week</th><th>Production capacity (cases)</th><th>Labor hours</th></tr></thead><tbody>{scenario.plants[currentPlant].capacity.map((v,i)=><tr key={i}><td>{i+1}</td><td><input aria-label={`Capacity week ${i+1}`} type="number" min="0" value={v} onChange={e=>numeric(e.target.value,n=>update(x=>{x.plants[currentPlant].capacity[i]=n}))}/></td><td><input aria-label={`Labor week ${i+1}`} type="number" min="0" value={scenario.plants[currentPlant].labor_hours[i]} onChange={e=>numeric(e.target.value,n=>update(x=>{x.plants[currentPlant].labor_hours[i]=n}))}/></td></tr>)}</tbody></table></>}
   {tab==='inventory'&&<><div className="editor-select"><label>Distribution center<select value={currentDc} onChange={e=>setDc(e.target.value)}>{Object.keys(scenario.dcs).map(x=><option key={x}>{x}</option>)}</select></label><label>SKU<select value={currentSku} onChange={e=>setSku(e.target.value)}>{keys.map(x=><option key={x}>{x}</option>)}</select></label></div><label>Opening inventory (cases)<input type="number" min="0" value={scenario.dcs[currentDc].opening_inventory[currentSku]} onChange={e=>numeric(e.target.value,n=>update(x=>{x.dcs[currentDc].opening_inventory[currentSku]=n}))}/></label><label>Safety stock (cases)<input type="number" min="0" value={scenario.dcs[currentDc].safety_stock[currentSku]} onChange={e=>numeric(e.target.value,n=>update(x=>{x.dcs[currentDc].safety_stock[currentSku]=n}))}/></label></>}
  </div>
  <div className="manage-actions"><input aria-label="Scenario name" value={name} onChange={e=>setName(e.target.value)}/><button onClick={validate}>Validate</button><button onClick={save}>Save version</button><button className="outline" onClick={exportJson}>Export JSON</button><label className="import-btn">Import JSON<input type="file" accept=".json,application/json" onChange={e=>importJson(e.target.files?.[0])}/></label></div>
  <p className="feedback" role="status">{status||'Editing changes the scenario used by the next optimization run.'}</p>
  {saved.length>0&&<><h3>Saved scenario versions</h3><div className="saved-list">{saved.slice(0,6).map(x=><button key={x.id} className="outline" onClick={()=>restore(x.id)}>{x.name} <small>{x.id.slice(0,8)}</small></button>)}</div></>}
 </section>
}
