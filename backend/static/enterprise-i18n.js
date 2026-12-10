/* Central UI translations; canonical IDs and user content are never translated. */
const rows=[
['Help','Ayuda','Ajuda'],['Help Center','Centro de ayuda','Centre d’ajuda'],
['Executive Overview','Resumen ejecutivo','Resum executiu'],['Supply Chain Overview','Resumen de la cadena de suministro','Resum de la cadena de subministrament'],
['Control Tower','Torre de control','Torre de control'],['Planning Alerts','Alertas de planificación','Alertes de planificació'],['Supply Chain Network','Red de suministro','Xarxa de subministrament'],
['Planning Workspace','Espacio de planificación','Espai de planificació'],['Guided Planning','Planificación guiada','Planificació guiada'],['Planning Studio','Estudio de planificación','Estudi de planificació'],['Decision Configuration','Configuración de decisiones','Configuració de decisions'],
['Decision Lab','Laboratorio de decisiones','Laboratori de decisions'],['Decision Workbench','Banco de decisiones','Banc de decisions'],['Scenarios','Escenarios','Escenaris'],['Active Scenarios','Escenarios activos','Escenaris actius'],
['Scenario Comparison','Comparación de escenarios','Comparació d’escenaris'],['AI Copilot','Copiloto IA','Copilot IA'],['AI Supply Planner','Planificador de suministro IA','Planificador de subministrament IA'],
['AI Constraint Assistant','Asistente de restricciones IA','Assistent de restriccions IA'],['Prompt Catalogue','Catálogo de prompts','Catàleg de prompts'],['Prompt Playground','Pruebas de prompts','Proves de prompts'],
['Business Rules','Reglas de negocio','Regles de negoci'],['Constraint Catalogue','Catálogo de restricciones','Catàleg de restriccions'],['Constraint Builder','Constructor de restricciones','Constructor de restriccions'],
['Active Constraints','Restricciones activas','Restriccions actives'],['Constraint Violations','Incumplimientos de restricciones','Incompliments de restriccions'],['Objectives and KPIs','Objetivos e indicadores','Objectius i indicadors'],
['Data Management','Gestión de datos','Gestió de dades'],['Master Data','Datos maestros','Dades mestres'],['CSV Input Gateway','Importación de CSV','Importació de CSV'],['Data Quality','Calidad de datos','Qualitat de dades'],
['Sample Datasets','Conjuntos de ejemplo','Conjunts de mostra'],['Analytics','Analítica','Analítica'],['Operational Analytics','Analítica operativa','Analítica operativa'],['Solver Diagnostics','Diagnóstico del optimizador','Diagnòstic de l’optimitzador'],
['Report Center','Centro de informes','Centre d’informes'],['Approvals','Aprobaciones','Aprovacions'],['Plan Approvals','Aprobaciones de planes','Aprovacions de plans'],['Administration','Administración','Administració'],
['Workspace Settings','Configuración del espacio','Configuració de l’espai'],['AI Prompt Management','Gestión de prompts IA','Gestió de prompts IA'],['Implementation Readiness','Estado de implementación','Estat d’implementació'],
['Plan & Optimize','Planificar y optimizar','Planificar i optimitzar'],['Manage & Monitor','Gestionar y supervisar','Gestionar i supervisar'],['Start Planning','Iniciar planificación','Iniciar planificació'],
['Run Optimization','Ejecutar optimización','Executar optimització'],['Standard Planning','Planificación estándar','Planificació estàndard'],['AI-Assisted Planning','Planificación asistida por IA','Planificació assistida per IA'],
['Select and Validate Data','Seleccionar y validar datos','Seleccionar i validar dades'],['Define Planning Scope','Definir alcance','Definir abast'],['Configure Decisions','Configurar decisiones','Configurar decisions'],
['Configure Constraints','Configurar restricciones','Configurar restriccions'],['Define Objectives','Definir objetivos','Definir objectius'],['Analyze Results','Analizar resultados','Analitzar resultats'],
['Approve and Export','Aprobar y exportar','Aprovar i exportar'],['Save and Exit','Guardar y salir','Desar i sortir'],['Resume Session','Reanudar sesión','Reprendre sessió'],
['Previous','Anterior','Anterior'],['Next','Siguiente','Següent'],['Continue','Continuar','Continuar'],['Back','Atrás','Enrere'],['Validate Data','Validar datos','Validar dades'],
['Production','Producción','Producció'],['Location','Ubicación','Ubicació'],['Calendar','Calendario','Calendari'],['Purchasing','Compras','Compres'],['Inventory','Inventario','Inventari'],
['Decision Details','Detalles de la decisión','Detalls de la decisió'],['Mathematical Support','Soporte matemático','Suport matemàtic'],['Not Implemented','No implementado','No implementat'],
['Current Solver Inputs','Entradas actuales del optimizador','Entrades actuals de l’optimitzador'],['Evaluate Sequence','Evaluar secuencia','Avaluar seqüència'],
['Add Intervention','Añadir intervención','Afegir intervenció'],['Duplicate','Duplicar','Duplicar'],['Move Up','Subir','Pujar'],['Move Down','Bajar','Baixar'],['Enable','Activar','Activar'],['Disable','Desactivar','Desactivar'],
['Save Sequence','Guardar secuencia','Desar seqüència'],['Load Sequence','Cargar secuencia','Carregar seqüència'],['Baseline','Línea base','Línia base'],
['Incremental Impact','Impacto incremental','Impacte incremental'],['Cumulative Impact','Impacto acumulado','Impacte acumulat'],['Export Report','Exportar informe','Exportar informe'],
['Data Import','Importación de datos','Importació de dades'],['Select Dataset','Seleccionar datos','Seleccionar dades'],['Select Interface','Seleccionar interfaz','Seleccionar interfície'],
['Upload Files','Subir archivos','Pujar fitxers'],['Map Columns','Relacionar columnas','Relacionar columnes'],['Preview Records','Vista previa de registros','Vista prèvia de registres'],
['Validate','Validar','Validar'],['Confirm Staging','Confirmar preparación','Confirmar preparació'],['Integration Status','Estado de integración','Estat d’integració'],
['Load Dataset','Cargar datos','Carregar dades'],['Reference Only','Solo referencia','Només referència'],['Optimization Ready','Listo para optimizar','Preparat per optimitzar'],
['Structurally Validated','Estructura validada','Estructura validada'],['Staged','Preparado, sin integrar','Preparat, sense integrar'],['Business Validation Not Performed','Sin validación de negocio','Sense validació de negoci'],
['Compare Scenarios','Comparar escenarios','Comparar escenaris'],['Select a Plan','Seleccionar plan','Seleccionar pla'],['Search Rows','Buscar filas','Cercar files'],['Columns','Columnas','Columnes'],
['Rows per Page','Filas por página','Files per pàgina'],['Export CSV','Exportar CSV','Exportar CSV'],['Edit Input','Editar entrada','Editar entrada'],['Apply Changes','Aplicar cambios','Aplicar canvis'],
['Results Outdated','Resultados desactualizados','Resultats desactualitzats'],['No Optimization Results Available','No hay resultados de optimización','No hi ha resultats d’optimització'],
['No Data Available','No hay datos disponibles','No hi ha dades disponibles'],['Unavailable','No disponible','No disponible'],['Close','Cerrar','Tancar'],['Cancel','Cancelar','Cancel·lar'],
['Retry','Reintentar','Tornar-ho a provar'],['Save','Guardar','Desar'],['Edit','Editar','Editar'],['Remove','Eliminar','Eliminar'],['Delete','Eliminar','Eliminar'],['Search','Buscar','Cercar'],
['Company','Empresa','Empresa'],['Industry','Sector','Sector'],['Workspace','Espacio de trabajo','Espai de treball'],['Dataset','Conjunto de datos','Conjunt de dades'],
['Scenario','Escenario','Escenari'],['Planning Horizon','Horizonte de planificación','Horitzó de planificació'],['Granularity','Granularidad','Granularitat'],
['Weekly','Semanal','Setmanal'],['Selected Plants','Plantas seleccionadas','Plantes seleccionades'],['Optimization Objective','Objetivo de optimización','Objectiu d’optimització'],
['Last Execution','Última ejecución','Última execució'],['Planning Status','Estado de planificación','Estat de planificació'],['Planning Context','Contexto de planificación','Context de planificació'],
['All Plants','Todas las plantas','Totes les plantes'],['All','Todos','Tots'],['Balanced','Equilibrado','Equilibrat'],['Service First','Priorizar servicio','Prioritzar servei'],['Cost First','Priorizar coste','Prioritzar cost'],
['Notifications','Notificaciones','Notificacions'],['No Notifications','No hay notificaciones','No hi ha notificacions'],['Recent Activity','Actividad reciente','Activitat recent'],
['Profile','Perfil','Perfil'],['Preferences','Preferencias','Preferències'],['Language','Idioma','Idioma'],['Theme','Tema','Tema'],['Light','Claro','Clar'],['Dark','Oscuro','Fosc'],
['Sign Out','Cerrar sesión','Tancar sessió'],['Sign In','Iniciar sesión','Iniciar sessió'],['Username','Usuario','Usuari'],['Password','Contraseña','Contrasenya'],
['Show','Mostrar','Mostrar'],['Hide','Ocultar','Amagar'],['Your Planning Workspace','Tu espacio de planificación','El teu espai de planificació'],
['Enter your username and password to continue.','Introduce tu usuario y contraseña para continuar.','Introdueix el teu usuari i contrasenya per continuar.'],
['Ask AI Copilot','Preguntar al copiloto IA','Preguntar al copilot IA'],['Ask a planning question','Escribe una pregunta de planificación','Escriu una pregunta de planificació'],
['Send','Enviar','Enviar'],['Expand','Ampliar','Ampliar'],['Collapse','Contraer','Contreure'],['Open Full Screen','Abrir a pantalla completa','Obrir a pantalla completa'],
['Suggested Questions','Preguntas sugeridas','Preguntes suggerides'],['Review Proposed Changes','Revisar cambios propuestos','Revisar canvis proposats'],
['No Changes Applied','No se han aplicado cambios','No s’han aplicat canvis'],['Review in Constraint Workbench','Revisar en restricciones','Revisar en restriccions'],
['AI suggestions require review.','Las sugerencias de IA requieren revisión.','Els suggeriments d’IA requereixen revisió.'],
['Total Supply Chain Cost','Coste total de suministro','Cost total de subministrament'],['Customer Fill Rate','Tasa de servicio al cliente','Taxa de servei al client'],
['Unmet Demand','Demanda no servida','Demanda no servida'],['Inventory Value','Valor del inventario','Valor de l’inventari'],['Closing Inventory','Inventario final','Inventari final'],
['Capacity Utilization','Utilización de capacidad','Utilització de capacitat'],['Labor Utilization','Utilización de mano de obra','Utilització de mà d’obra'],
['Packaging Utilization','Utilización de envasado','Utilització d’envasament'],['Waste and Expiration','Mermas y caducidad','Mermes i caducitat'],
['Demand vs. Supply','Demanda y suministro','Demanda i subministrament'],['Demand','Demanda','Demanda'],['Supply','Suministro','Subministrament'],
['Cost Breakdown','Desglose de costes','Desglossament de costos'],['Inventory Evolution','Evolución del inventario','Evolució de l’inventari'],
['Customer Service','Servicio al cliente','Servei al client'],['Planning Exceptions','Excepciones de planificación','Excepcions de planificació'],
['No Critical Exceptions','Sin excepciones críticas','Sense excepcions crítiques'],['No Recorded Activity','Sin actividad registrada','Sense activitat registrada'],
['Review','Revisar','Revisar'],['High','Alta','Alta'],['Medium','Media','Mitjana'],['Low','Baja','Baixa'],['Severity','Gravedad','Gravetat'],
['Entity','Entidad','Entitat'],['Impact','Impacto','Impacte'],['Next Action','Siguiente acción','Acció següent'],['Status','Estado','Estat'],
['Loading','Cargando','Carregant'],['Running','En ejecución','En execució'],['Completed','Completado','Completat'],['Failed','Fallido','Fallit'],
['Infeasible','Inviable','Inviable'],['Outdated','Desactualizado','Desactualitzat'],['Not Run','Sin ejecutar','Sense executar'],
['Synthetic Data','Datos sintéticos','Dades sintètiques'],['Demo Environment','Entorno de demostración','Entorn de demostració'],['Food Manufacturing','Fabricación de alimentos','Fabricació d’aliments'],
['Readiness','Estado de preparación','Estat de preparació'],['Technical Readiness','Preparación técnica','Preparació tècnica'],['Business Readiness','Preparación de negocio','Preparació de negoci'],
['Mandatory','Obligatoria','Obligatòria'],['Flexible','Flexible','Flexible'],['Preferred','Preferida','Preferida'],['Active','Activo','Actiu'],['Draft','Borrador','Esborrany'],['Archived','Archivado','Arxivat'],
['Private','Privado','Privat'],['Shared','Compartido','Compartit'],['Public','Público','Públic'],['Prompt','Prompt','Prompt'],['Prompts','Prompts','Prompts'],
['Create Prompt','Crear prompt','Crear prompt'],['Preview','Vista previa','Vista prèvia'],['Copy','Copiar','Copiar'],['Favorite','Favorito','Preferit'],['Rate','Valorar','Valorar'],['Share','Compartir','Compartir'],
['All Prompts','Todos los prompts','Tots els prompts'],['My Prompts','Mis prompts','Els meus prompts'],['Shared with Me','Compartidos conmigo','Compartits amb mi'],['Favorites','Favoritos','Preferits'],
['Recently Used','Usados recientemente','Utilitzats recentment'],['Use Prompt','Usar prompt','Utilitzar prompt'],['Category','Categoría','Categoria'],['Sort','Ordenar','Ordenar'],
['Apply Filters','Aplicar filtros','Aplicar filtres'],['Parameters','Parámetros','Paràmetres'],['Dynamic Parameters','Parámetros dinámicos','Paràmetres dinàmics'],
['Prompt Template','Plantilla del prompt','Plantilla del prompt'],['Expected Output','Salida esperada','Sortida esperada'],['Business Use Case','Caso de negocio','Cas de negoci'],
['Save Draft','Guardar borrador','Desar esborrany'],['Publish to Catalogue','Publicar en catálogo','Publicar al catàleg'],['Test in Playground','Probar en Playground','Provar al Playground'],
['Version History','Historial de versiones','Historial de versions'],['Archive','Archivar','Arxivar'],['Restore','Restaurar','Restaurar'],['Save Changes','Guardar cambios','Desar canvis'],
['Manual Constraint Builder','Constructor manual de restricciones','Constructor manual de restriccions'],['Add Constraint','Añadir restricción','Afegir restricció'],['Save Constraint','Guardar restricción','Desar restricció'],
['Production Capacity','Capacidad de producción','Capacitat de producció'],['Material Availability','Disponibilidad de materiales','Disponibilitat de materials'],['Safety Stock','Stock de seguridad','Estoc de seguretat'],
['Transportation Capacity','Capacidad de transporte','Capacitat de transport'],['Transportation Lead Time','Plazo de transporte','Termini de transport'],['Service Level','Nivel de servicio','Nivell de servei'],
['Production Calendar','Calendario de producción','Calendari de producció'],['Sourcing','Aprovisionamiento','Aprovisionament'],['Budget','Presupuesto','Pressupost'],['Sustainability','Sostenibilidad','Sostenibilitat'],
['What do you want to constrain?','¿Qué quieres restringir?','Què vols restringir?'],['Where does it apply?','¿Dónde se aplica?','On s’aplica?'],
['What change do you want to make?','¿Qué cambio quieres realizar?','Quin canvi vols fer?'],['When does it apply?','¿Cuándo se aplica?','Quan s’aplica?'],
['How important is the constraint?','¿Qué importancia tiene?','Quina importància té?'],['Review and Confirm','Revisar y confirmar','Revisar i confirmar'],
['Current Week','Semana actual','Setmana actual'],['Next Week','Próxima semana','Setmana vinent'],['Next Two Weeks','Próximas dos semanas','Pròximes dues setmanes'],
['Entire Planning Horizon','Todo el horizonte','Tot l’horitzó'],['Custom Period','Período personalizado','Període personalitzat'],['Weeks','Semanas','Setmanes'],['Week','Semana','Setmana'],
['Plant','Planta','Planta'],['Market','Mercado','Mercat'],['SKU','SKU','SKU'],['Distribution Centre','Centro de distribución','Centre de distribució'],
['Confirm','Confirmar','Confirmar'],['Reject','Rechazar','Rebutjar'],['Generate Proposals','Generar propuestas','Generar propostes'],['Validate Selection','Validar selección','Validar selecció'],
['No optimization results available.','No hay resultados de optimización.','No hi ha resultats d’optimització.'],
['Select a dataset and run your first optimization.','Selecciona datos y ejecuta la primera optimización.','Selecciona dades i executa la primera optimització.'],
['This KPI is not calculated by the current model.','El modelo actual no calcula este indicador.','El model actual no calcula aquest indicador.'],
['Unsupported capability','Capacidad no implementada','Capacitat no implementada'],['Fixed','Fijo','Fix'],['Bounded','Acotado','Acotat'],['Disabled','Desactivado','Desactivat'],
['Required','Obligatorio','Obligatori'],['Optional','Opcional','Opcional'],['Validation','Validación','Validació'],['Errors','Errores','Errors'],
['No results found','No se encontraron resultados','No s’han trobat resultats'],['Search workspaces and planning records','Buscar espacios y registros','Cercar espais i registres'],
['Quick Actions','Acciones rápidas','Accions ràpides'],['User Management','Gestión de usuarios','Gestió d’usuaris'],['AI Provider Settings','Configuración de proveedores IA','Configuració de proveïdors IA']
];
const dictionary=new Map(rows.map(([en,es,ca])=>[en.toLowerCase(),{en,es,ca}]));
const aliases={'iniciar sesión':'sign in','usuario':'username','contraseña':'password','mostrar':'show','ocultar':'hide','cerrar sesión':'sign out','iniciar sesion':'sign in','tu espacio de':'your planning workspace','planificación.':'planning workspace','introduce tu usuario y contraseña para continuar.':'enter your username and password to continue.'};
let language='en';try{const saved=localStorage.getItem('supplysolver-language');if(['en','es','ca'].includes(saved))language=saved;}catch{}
const subscribers=new Set();
export const getLanguage=()=>language;
export function subscribeLanguage(fn){subscribers.add(fn);return()=>subscribers.delete(fn);}
export function setLanguage(next){if(!['en','es','ca'].includes(next))return;language=next;try{localStorage.setItem('supplysolver-language',next);}catch{}if(globalThis.document)document.documentElement.lang=next;subscribers.forEach(fn=>fn(next));globalThis.dispatchEvent?.(new CustomEvent('supplysolver-language',{detail:next}));}
export function t(text,params={}){
 const raw=String(text??''),key=raw.trim().toLowerCase().replaceAll('_',' '),entry=dictionary.get(aliases[key]||key);
 let result=entry?entry[language]:raw;
 if(!entry){let match=raw.match(/^Step (\d+) of (\d+)$/i);if(match)result=({en:'Step',es:'Paso',ca:'Pas'}[language])+' '+match[1]+({en:' of ',es:' de ',ca:' de '}[language])+match[2];
 match=raw.match(/^(\d+) (weeks?|rows?|prompts?|records?)$/i);if(match)result=match[1]+' '+t(match[2]);}
 for(const [key,value]of Object.entries(params))result=result.replaceAll('{'+key+'}',String(value));
 return result;
}
export function formatNumber(value,options={}){if(value===null||value===undefined||value===''||!Number.isFinite(Number(value)))return t('Unavailable');return new Intl.NumberFormat({en:'en-GB',es:'es-ES',ca:'ca-ES'}[language],{maximumFractionDigits:2,...options}).format(Number(value));}
export function formatDate(value,options={}){if(!value||!Number.isFinite(Date.parse(value)))return t('Not Run');return new Intl.DateTimeFormat({en:'en-GB',es:'es-ES',ca:'ca-ES'}[language],{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Madrid',...options}).format(new Date(value));}
export function translateDOM(root){
 if(!root||!globalThis.MutationObserver)return()=>{};
 const original=new WeakMap(),last=new WeakMap(),attrOriginal=new WeakMap();
 let disconnected=false,queued=false;const pending=new Set();
 function text(node){if(!node.parentElement||node.parentElement.closest('script,style,pre,code,textarea,[data-user-content],[data-canonical]'))return;
 const value=node.nodeValue||'',prior=last.get(node);if(!original.has(node)||value!==prior)original.set(node,value);
 const source=original.get(node),trimmed=source.trim();if(!trimmed)return;
 const translated=t(trimmed),next=source.replace(trimmed,translated);last.set(node,next);if(value!==next)node.nodeValue=next;
 }
 function walk(el){if(!el)return;if(el.nodeType===3){text(el);return;}if(el.nodeType!==1&&el.nodeType!==9&&el.nodeType!==11)return;
 if(el.nodeType===1){const saved=attrOriginal.get(el)||{};for(const attr of ['aria-label','title','placeholder']){const value=el.getAttribute(attr);if(value!==null){if(!saved[attr]||value!==saved[attr].last)saved[attr]={source:value,last:null};const next=t(saved[attr].source);saved[attr].last=next;if(value!==next)el.setAttribute(attr,next);}}attrOriginal.set(el,saved);}
 const walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);while(walker.nextNode())text(walker.currentNode);
 if(el.querySelectorAll)el.querySelectorAll('[aria-label],[title],[placeholder]').forEach(node=>{const saved=attrOriginal.get(node)||{};for(const attr of ['aria-label','title','placeholder']){const value=node.getAttribute(attr);if(value!==null){if(!saved[attr]||value!==saved[attr].last)saved[attr]={source:value,last:null};const next=t(saved[attr].source);saved[attr].last=next;if(value!==next)node.setAttribute(attr,next);}}attrOriginal.set(node,saved);});
 }
 const update=()=>walk(root),unsub=subscribeLanguage(update);
 const observer=new MutationObserver(records=>{records.forEach(record=>pending.add(record.type==='characterData'?record.target:record.target));if(!queued){queued=true;queueMicrotask(()=>{queued=false;if(disconnected)return;const nodes=[...pending];pending.clear();nodes.forEach(walk);});}});
 update();observer.observe(root,{childList:true,subtree:true,characterData:true});
 return()=>{disconnected=true;observer.disconnect();unsub();};
}
if(globalThis.document)document.documentElement.lang=language;
