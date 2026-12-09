import React,{useEffect,useRef} from 'react';
import {mountWorkspace} from '../../backend/static/workspace.js';
import '../../backend/static/workspace.css';
export default function AIWorkspace({route,baseline,call,context,proposalsRequest,onContextChange,onScenario,onPrompt,onNavigate}){
 const host=useRef(null),instance=useRef(null),callbacks=useRef({});
 callbacks.current={onScenario,onPrompt,onNavigate,onContextChange};
 useEffect(()=>{instance.current=mountWorkspace({root:host.current,call,baseline,route,context,scenarioId:context?.scenario_id,onContextChange:(...args)=>callbacks.current.onContextChange?.(...args),onScenario:(...args)=>callbacks.current.onScenario?.(...args),onPrompt:(...args)=>callbacks.current.onPrompt?.(...args),onNavigate:(...args)=>callbacks.current.onNavigate?.(...args)});return()=>{instance.current?.destroy();instance.current=null;};},[call]);
 useEffect(()=>{instance.current?.update({route,baseline,scenarioId:context?.scenario_id,context});},[route,baseline,context?.scenario_id,context?.policy]);
 useEffect(()=>{if(proposalsRequest)instance.current?.update({route:'constraint-assistant',proposals:proposalsRequest.proposals,explanation:proposalsRequest.explanation,promptSource:proposalsRequest.promptSource});},[proposalsRequest?.id]);
 return <div ref={host}/>;
}
