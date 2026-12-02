import React,{useEffect,useId,useRef,useState,useSyncExternalStore} from 'react';
import {API_BASE} from './api.js';
import {downloadCsv,getAuthState,login,logout,restoreSession,subscribeAuth} from './authClient.js';
import './Auth.css';

const useSession=()=>useSyncExternalStore(subscribeAuth,getAuthState,getAuthState);
function LoginScreen({message}){
 const[username,setUsername]=useState(''),[password,setPassword]=useState(''),[show,setShow]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const usernameId=useId(),passwordId=useId(),errorId=useId(),mounted=useRef(true);
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 async function submit(event){event.preventDefault();if(busy)return;setBusy(true);setError('');try{await login(username,password);}catch(failure){if(mounted.current)setError(failure.status===401?'Usuario o contraseña incorrectos.':'No se ha podido iniciar sesión. Inténtalo de nuevo.');}finally{if(mounted.current)setBusy(false);}}
 return <main className="auth-shell"><div className="auth-stage"><div className="auth-story"><div className="auth-wordmark">EUROPE<span>SUPPLY CONTROL</span></div><span className="auth-kicker">Planificación conectada</span><h1>Tu red europea.<br/>Cada decisión, más clara.</h1><p>Explora escenarios, compara alternativas y convierte los resultados del solver en decisiones de suministro.</p><div className="auth-network" aria-hidden="true"><svg viewBox="0 0 450 175"><path d="M50 110 145 45 235 105 345 45 405 115M50 110 235 105 345 45M145 45 345 45M235 105 405 115"/><circle cx="50" cy="110" r="11"/><circle cx="145" cy="45" r="16"/><circle cx="235" cy="105" r="13"/><circle cx="345" cy="45" r="11"/><circle cx="405" cy="115" r="15"/></svg><span>Producción</span><span>Distribución</span><span>Servicio</span></div><small>European Supply Chain Solver</small></div><div className="auth-card"><span className="auth-card-eyebrow">BIENVENIDO</span><h2>Iniciar sesión</h2><p>Accede a tu espacio de planificación.</p><form onSubmit={submit} aria-busy={busy}><label htmlFor={usernameId}>Usuario</label><input id={usernameId} name="username" type="text" autoComplete="username" value={username} onChange={event=>setUsername(event.target.value)} required disabled={busy} autoFocus aria-describedby={error||message?errorId:undefined}/><label htmlFor={passwordId}>Contraseña</label><div className="auth-password"><input id={passwordId} name="password" type={show?'text':'password'} autoComplete="current-password" value={password} onChange={event=>setPassword(event.target.value)} required disabled={busy} aria-describedby={error||message?errorId:undefined}/><button type="button" className="auth-reveal" onClick={()=>setShow(value=>!value)} aria-label={show?'Ocultar contraseña':'Mostrar contraseña'} aria-pressed={show} disabled={busy}>{show?'Ocultar':'Mostrar'}</button></div>{(error||message)&&<p id={errorId} className={error?'auth-error':'auth-message'} role={error?'alert':'status'}>{error||message}</p>}<button type="submit" className="auth-submit" disabled={busy||!username.trim()||!password}>{busy?'Iniciando sesión…':'Iniciar sesión'}<span aria-hidden="true">→</span></button></form><div className="auth-card-footer"><span/>Acceso al entorno de planificación</div></div></div></main>;
}
export default function Auth({children}){
 const session=useSession();useEffect(()=>{restoreSession();},[]);
 if(session.status==='checking')return <main className="auth-shell auth-loading"><div className="auth-loading-card" role="status"><div className="auth-loading-mark">EU</div><h1>{session.message||'Verificando sesión…'}</h1><p>European Supply Chain Solver</p></div></main>;
 if(session.status!=='authenticated')return <LoginScreen message={session.message}/>;
 return <React.Fragment key={session.epoch}>{children}</React.Fragment>;
}
export function SessionControls(){
 const session=useSession();if(session.status!=='authenticated')return null;
 return <div className="session-controls"><div><small>Sesión iniciada</small><strong>{session.user.display_name||session.user.username}</strong></div><button className="outline" type="button" onClick={()=>logout()}>Cerrar sesión</button></div>;
}
export function ProtectedCsvLink({path,children,className=''}){
 const[busy,setBusy]=useState(false),[error,setError]=useState(''),mounted=useRef(true),errorId=useId();
 useEffect(()=>{mounted.current=true;return()=>{mounted.current=false;};},[]);
 async function download(event){event.preventDefault();if(busy)return;setBusy(true);setError('');try{await downloadCsv(path);}catch(failure){if(mounted.current&&failure.name!=='SessionChangedError')setError(failure.message||'No se ha podido descargar el archivo.');}finally{if(mounted.current)setBusy(false);}}
 return <span className="protected-download"><a href={API_BASE+path} download onClick={download} className={className} aria-disabled={busy} aria-busy={busy} aria-describedby={error?errorId:undefined}>{children}{busy&&<small role="status">Preparando descarga…</small>}</a>{error&&<small id={errorId} className="protected-download-error" role="alert">{error}</small>}</span>;
}
