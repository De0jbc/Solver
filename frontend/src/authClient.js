import {API_BASE} from './api.js';

export const SESSION_STORAGE_KEY='europe-supply-session-v1';
let session={status:'checking',user:null,expires_at:null,message:'',epoch:0};
let token=null,epoch=0,expiryTimer=null,restorePromise=null;
const listeners=new Set(),pending=new Set();
export const getAuthState=()=>session;
export const subscribeAuth=listener=>{listeners.add(listener);return()=>listeners.delete(listener);};
function publish(next){session={...next,epoch};for(const listener of listeners)listener();}
function forget(){try{sessionStorage.removeItem(SESSION_STORAGE_KEY);}catch{}}
function advance(){epoch++;clearTimeout(expiryTimer);expiryTimer=null;for(const controller of pending)controller.abort();pending.clear();}
function clearSession(message='',status='anonymous'){advance();token=null;forget();publish({status,user:null,expires_at:null,message});}
class SessionChangedError extends Error{constructor(){super('La sesi\u00f3n ha terminado. Inicia sesi\u00f3n de nuevo.');this.name='SessionChangedError';this.status=401;}}
function assertEpoch(value){if(value!==epoch)throw new SessionChangedError();}
function validExpiry(value){return typeof value==='string'&&Number.isFinite(Date.parse(value))&&Date.parse(value)>Date.now();}
function validUser(value){return value&&typeof value.username==='string'&&value.username.trim()&&typeof value.display_name==='string';}
function validToken(value){return typeof value==='string'&&value.length>=16&&value.length<=4096&&!/\s/.test(value);}
function scheduleExpiry(){const expected=epoch,remaining=Date.parse(session.expires_at)-Date.now();expiryTimer=setTimeout(()=>{if(expected!==epoch)return;if(Date.parse(session.expires_at)<=Date.now())clearSession('Tu sesi\u00f3n ha caducado. Inicia sesi\u00f3n de nuevo.');else scheduleExpiry();},Math.min(Math.max(remaining,1),2147483647));}
function activate(accessToken,details){
 if(!validToken(accessToken)||!validUser(details.user)||!validExpiry(details.expires_at))throw new Error('Respuesta de autenticaci\u00f3n no v\u00e1lida.');
 advance();token=accessToken;
 try{sessionStorage.setItem(SESSION_STORAGE_KEY,JSON.stringify({version:1,access_token:token,expires_at:details.expires_at}));}catch{}
 publish({status:'authenticated',user:details.user,expires_at:details.expires_at,message:''});scheduleExpiry();
}
function readStored(){try{const raw=sessionStorage.getItem(SESSION_STORAGE_KEY);if(!raw)return null;const stored=JSON.parse(raw);if(stored?.version!==1||!validToken(stored.access_token)||!validExpiry(stored.expires_at)){forget();return null;}return stored;}catch{forget();return null;}}
function route(path){if(typeof path!=='string'||!path.startsWith('/')||path.startsWith('//'))throw new Error('Ruta de API no v\u00e1lida.');return API_BASE+path;}
async function send(path,options={},accessToken=null,atEpoch=epoch,timeout=0){
 const controller=new AbortController(),external=options.signal;
 const cancel=()=>controller.abort();if(external?.aborted)controller.abort();else external?.addEventListener('abort',cancel,{once:true});
 const timer=timeout?setTimeout(cancel,timeout):null;pending.add(controller);
 const headers=new Headers(options.headers||{});if(!headers.has('Content-Type'))headers.set('Content-Type','application/json');if(accessToken)headers.set('Authorization','Bearer '+accessToken);
 try{
  const response=await fetch(route(path),{...options,headers,signal:controller.signal,cache:'no-store'});assertEpoch(atEpoch);
  const raw=response.status===204?'':await response.text();assertEpoch(atEpoch);
  let data=null;if(raw){try{data=JSON.parse(raw);}catch{throw new Error('El servidor devolvi\u00f3 una respuesta no v\u00e1lida.');}}
  return {response,data};
 }catch(error){assertEpoch(atEpoch);throw error;}
 finally{pending.delete(controller);if(timer)clearTimeout(timer);external?.removeEventListener('abort',cancel);}
}
function httpError(response,data){const detail=typeof data?.detail==='string'?data.detail:data?.detail?JSON.stringify(data.detail):response.statusText;const error=new Error(detail||'No se pudo completar la solicitud.');error.status=response.status;return error;}
export async function request(path,options={}){
 if(session.status!=='authenticated'||!token)throw new SessionChangedError();
 if(!validExpiry(session.expires_at)){clearSession('Tu sesi\u00f3n ha caducado. Inicia sesi\u00f3n de nuevo.');throw new SessionChangedError();}
 const expected=epoch,accessToken=token;
 const {response,data}=await send(path,options,accessToken,expected);assertEpoch(expected);
 if(response.status===401){clearSession('Tu sesi\u00f3n ha caducado. Inicia sesi\u00f3n de nuevo.');throw new SessionChangedError();}
 if(!response.ok)throw httpError(response,data);return data;
}
export function restoreSession(){
 if(restorePromise)return restorePromise;
 restorePromise=(async()=>{
  const stored=readStored();if(!stored){clearSession();return;}
  const expected=epoch;
  try{const {response,data}=await send('/auth/me',{},stored.access_token,expected,15000);if(!response.ok)throw httpError(response,data);activate(stored.access_token,data);}
  catch(error){if(expected===epoch)clearSession(error.status===401?'Tu sesi\u00f3n ha caducado. Inicia sesi\u00f3n de nuevo.':'No se pudo verificar la sesi\u00f3n. Inicia sesi\u00f3n de nuevo.');}
 })();return restorePromise;
}
export async function login(username,password){
 clearSession();const expected=epoch;
 const {response,data}=await send('/auth/login',{method:'POST',body:JSON.stringify({username:username.trim(),password})},null,expected,15000);
 if(!response.ok)throw httpError(response,data);
 if(String(data?.token_type).toLowerCase()!=='bearer')throw new Error('Respuesta de autenticaci\u00f3n no v\u00e1lida.');activate(data.access_token,data);
}
export async function logout(){
 const accessToken=token;clearSession('Cerrando sesi\u00f3n\u2026','checking');const expected=epoch;
 try{if(accessToken)await send('/auth/logout',{method:'POST'},accessToken,expected,15000);}catch{}
 finally{if(expected===epoch)publish({status:'anonymous',user:null,expires_at:null,message:'Has cerrado la sesi\u00f3n.'});}
}
export async function downloadCsv(path){
 if(typeof path!=='string'||!/^\/datasets\/(enterprise|fmcg1000)\/[^/?#\\]+\.csv$/.test(path))throw new Error('La descarga CSV solicitada no es v\u00e1lida.');
 const expected=epoch,ticket=await request('/auth/download-ticket',{method:'POST',body:JSON.stringify({path})});assertEpoch(expected);
 if(typeof ticket?.url!=='string'||ticket.url.split('?')[0]!==path||ticket.url.includes('#'))throw new Error('El servidor no devolvi\u00f3 una descarga CSV v\u00e1lida.');
 const target=new URL(API_BASE+ticket.url,window.location.origin),origin=new URL(API_BASE,window.location.origin).origin;
 if(target.origin!==origin||!target.searchParams.get('download_ticket'))throw new Error('El enlace de descarga no es v\u00e1lido.');assertEpoch(expected);
 const anchor=document.createElement('a');anchor.href=target.href;anchor.download=path.split('/').pop();
 try{document.body.appendChild(anchor);anchor.click();}finally{anchor.remove();}
}
