import React,{useEffect,useRef} from 'react';
import {mountWorkspace} from '../../backend/static/workspace.js';
import '../../backend/static/workspace.css';
export default function AIWorkspace({route,baseline,call,onScenario,onPrompt,onNavigate}){
 const host=useRef(null),instance=useRef(null),callbacks=useRef({onScenario,onPrompt,onNavigate});
 callbacks.current={onScenario,onPrompt,onNavigate};
 useEffect(()=>{instance.current=mountWorkspace({root:host.current,call,baseline,route,onScenario:(...args)=>callbacks.current.onScenario?.(...args),onPrompt:(...args)=>callbacks.current.onPrompt?.(...args),onNavigate:(...args)=>callbacks.current.onNavigate?.(...args)});return()=>{instance.current?.destroy();instance.current=null;};},[call]);
 useEffect(()=>{instance.current?.update({route,baseline});},[route,baseline]);
 return <div ref={host}/>;
}
