import React,{useEffect,useRef} from 'react';
import {mountPlanningWorkspace} from '../../backend/static/planning-workspaces.js';
import {downloadCsv} from './authClient.js';
import '../../backend/static/planning-workspaces.css';

// Park the controller's DOM between operational routes so unsaved drafts remain
// in the authenticated App instance. The user key prevents cross-account reuse.
const parked=new WeakMap();
export default function PlanningWorkspaces(props){
 const host=useRef(null),entry=useRef(null),latest=useRef(props);latest.current=props;
 const userKey=props.userId||props.context?.owner_user_id||props.context?.user_id||props.context?.username||'';
 useEffect(()=>{
  let users=parked.get(props.call);if(!users){users=new Map();parked.set(props.call,users);}
  let cached=userKey?users.get(userKey):null;
  if(!cached){
   const node=document.createElement('div');cached={node,controller:null,callbacks:latest};
   const forward=name=>(...args)=>cached.callbacks.current[name]?.(...args);
   cached.controller=mountPlanningWorkspace({...props,root:node,downloadCsv,onScenario:forward('onScenario'),onContextChange:forward('onContextChange'),onNavigate:forward('onNavigate'),onOpenAI:forward('onOpenAI'),onEvent:forward('onEvent')});
   if(userKey)users.set(userKey,cached);
  }
  cached.callbacks=latest;entry.current=cached;host.current.append(cached.node);
  cached.controller.update({...props,downloadCsv});
  return()=>{cached.node.remove();if(!userKey)cached.controller.destroy();entry.current=null;};
 },[props.call,userKey]);
 useEffect(()=>{entry.current?.controller.update({...props,downloadCsv});},[props.route,props.context,props.scenario,props.result,props.baseline,props.plans]);
 return <div ref={host} className="planning-workspaces-host"/>;
}
