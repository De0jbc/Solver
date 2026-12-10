import React,{useEffect,useRef,useState} from 'react';
import {prepareHelpAssets} from './helpAssets.js';
import '../../backend/static/help-center.css';

/** Parked with the other workspaces; opening Help never changes planning data. */
export default function HelpCenter({call,onNavigate}){
 const host=useRef(null),controller=useRef(null),callbacks=useRef({call,onNavigate});
 const [attempt,setAttempt]=useState(0),[error,setError]=useState('');
 callbacks.current={call,onNavigate};
 useEffect(()=>{
  let alive=true;setError('');
  const assetBase=prepareHelpAssets();
  import('../../backend/static/help-center.js').then(module=>{
   if(!alive)return;
   controller.current=module.mountHelpCenter({root:host.current,assetBase,onNavigate:value=>callbacks.current.onNavigate(value),call:(...args)=>callbacks.current.call?.(...args)});
  }).catch(failure=>{if(alive)setError(failure.message||'Help could not be loaded.');});
  return()=>{alive=false;controller.current?.destroy();controller.current=null;};
 },[attempt]);
 useEffect(()=>{const update=()=>controller.current?.update();window.addEventListener('hashchange',update);return()=>window.removeEventListener('hashchange',update);},[]);
 return <section className="help-center-workspace" data-no-translate="true" data-user-content="true" lang="en">
  {error&&<div className="panel" role="alert"><h1>Help Center</h1><p>The local manual could not be loaded.</p><p>{error}</p><button onClick={()=>setAttempt(value=>value+1)}>Retry</button></div>}
  <div ref={host} aria-label="Supply Solver Help Center"/>
 </section>;
}
