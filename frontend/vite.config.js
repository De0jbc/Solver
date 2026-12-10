import {defineConfig} from 'vite';
import {createReadStream} from 'node:fs';
import {cp,mkdir,stat} from 'node:fs/promises';
import {dirname,extname,resolve,sep} from 'node:path';
import {fileURLToPath} from 'node:url';

const frontendRoot=dirname(fileURLToPath(import.meta.url));
const workspaceRoot=resolve(frontendRoot,'..');
const sourceRoot=resolve(workspaceRoot,'backend/static/help');
const standaloneAssets=['help-center.js','help-center.css'];
const mime={'.json':'application/json; charset=utf-8','.html':'text/html; charset=utf-8','.css':'text/css; charset=utf-8','.js':'text/javascript; charset=utf-8','.svg':'image/svg+xml','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.webp':'image/webp','.pdf':'application/pdf','.csv':'text/csv; charset=utf-8','.txt':'text/plain; charset=utf-8'};

/** Local first-party manual assets; no runtime package or backend API is needed. */
function helpAssets(){
 let config;
 return {
  name:'supplysolver-local-help-assets',
  configResolved(value){config=value;},
  configureServer(server){
   const applicationBase=server.config.base.endsWith('/')?server.config.base:server.config.base+'/';
   const prefix=applicationBase+'help/';
   server.middlewares.use((request,response,next)=>{
    const pathname=(request.url||'').split('?')[0];
    const named=standaloneAssets.find(name=>pathname===applicationBase+name);
    if(!named&&!pathname.startsWith(prefix))return next();
    let relative;
    try{relative=named||decodeURIComponent(pathname.slice(prefix.length));}catch{response.statusCode=400;response.end('Invalid asset path');return;}
    const target=named?resolve(sourceRoot,'..',named):resolve(sourceRoot,relative);
    if(!named&&(!relative||relative.includes('\0')||target!==sourceRoot&&!target.startsWith(sourceRoot+sep))){response.statusCode=404;response.end('Not found');return;}
    void stat(target).then(info=>{
     if(!info.isFile()){response.statusCode=404;response.end('Not found');return;}
     response.setHeader('Content-Type',mime[extname(target).toLowerCase()]||'application/octet-stream');
     response.setHeader('X-Content-Type-Options','nosniff');
     const stream=createReadStream(target);stream.on('error',()=>{if(!response.headersSent)response.statusCode=404;response.end('Not found');});stream.pipe(response);
    }).catch(()=>{response.statusCode=404;response.end('Not found');});
   });
  },
  async closeBundle(){
   const output=resolve(config.root,config.build.outDir);
   if(output!==workspaceRoot&&!output.startsWith(workspaceRoot+sep))throw Error('Help output must remain inside the Solver workspace');
   await mkdir(output,{recursive:true});
   await cp(sourceRoot,resolve(output,'help'),{recursive:true,force:true});
   for(const name of standaloneAssets)await cp(resolve(sourceRoot,'..',name),resolve(output,name),{force:true});
  }
 };
}
export default defineConfig({plugins:[helpAssets()]});
