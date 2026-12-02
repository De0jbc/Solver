export const POWERPOINT_MIME='application/vnd.openxmlformats-officedocument.presentationml.presentation';

export function getPowerPointArtifact(response){
 const artifact=response?.presentation;
 if(!artifact||typeof artifact.content_base64!=='string'||!artifact.content_base64.trim())throw new Error('The server did not return a PowerPoint file. Generate the report again.');
 if(artifact.mime_type!==POWERPOINT_MIME)throw new Error('The report returned an unsupported file format. Generate the PowerPoint again.');
 if(typeof artifact.filename!=='string'||!artifact.filename.toLowerCase().endsWith('.pptx'))throw new Error('The PowerPoint response has no valid .pptx filename. Generate the report again.');
 if(!Number.isInteger(artifact.slide_count)||artifact.slide_count<1)throw new Error('The PowerPoint response is missing its slide information. Generate the report again.');
 let decoded;
 try{decoded=atob(artifact.content_base64.replace(/\s/g,''));}catch{throw new Error('The PowerPoint file could not be decoded. Generate the report again.');}
 const bytes=Uint8Array.from(decoded,character=>character.charCodeAt(0));
 if(bytes.length<4||bytes[0]!==80||bytes[1]!==75||bytes[2]!==3||bytes[3]!==4)throw new Error('The report did not contain a valid PowerPoint package. Generate the report again.');
 const filename=artifact.filename.split(/[\\/]/).pop().replace(/[<>:"|?*\x00-\x1f]/g,'_');
 return {filename,mimeType:POWERPOINT_MIME,slideCount:artifact.slide_count,bytes};
}

export function downloadPowerPoint(response){
 const artifact=getPowerPointArtifact(response);
 const url=URL.createObjectURL(new Blob([artifact.bytes],{type:artifact.mimeType}));
 const anchor=document.createElement('a');
 anchor.href=url;anchor.download=artifact.filename;
 try{document.body.appendChild(anchor);anchor.click();}
 finally{anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);}
 return {filename:artifact.filename,slideCount:artifact.slideCount};
}
