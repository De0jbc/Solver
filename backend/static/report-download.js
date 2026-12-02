/* Download editable PowerPoint reports returned by the planning API. */
(function(){
'use strict';
window.downloadPowerPointReport=function(report){
 const file=report?.presentation,mime='application/vnd.openxmlformats-officedocument.presentationml.presentation';
 if(report?.format!=='pptx'||!file||file.mime_type!==mime||typeof file.content_base64!=='string'||!file.content_base64||typeof file.filename!=='string'||!file.filename.toLowerCase().endsWith('.pptx'))throw Error('The server did not return a valid PowerPoint report.');
 let binary;try{binary=atob(file.content_base64);}catch{throw Error('The PowerPoint file could not be decoded.');}
 const bytes=Uint8Array.from(binary,c=>c.charCodeAt(0));
 if(bytes.length<4||bytes[0]!==80||bytes[1]!==75||bytes[2]!==3||bytes[3]!==4)throw Error('The PowerPoint file is incomplete.');
 const filename=file.filename.replace(/[\\/:*?"<>|\x00-\x1f]/g,'_'),url=URL.createObjectURL(new Blob([bytes],{type:mime})),anchor=document.createElement('a');
 anchor.href=url;anchor.download=filename;document.body.appendChild(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
 return file;
};
})();
