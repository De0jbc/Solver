const TERMINAL_STATUSES = new Set(['completed', 'infeasible', 'failed']);

const delay = milliseconds => new Promise(resolve => setTimeout(resolve, milliseconds));

export async function waitForExecution(call, executionId, onUpdate, interval = 700) {
 if(!executionId)throw Error('The optimization service did not return an execution ID.');
 let execution;
 do{
  execution=await call('/api/ui/executions/'+encodeURIComponent(executionId));
  onUpdate?.(execution);
  if(!TERMINAL_STATUSES.has(execution.status))await delay(interval);
 }while(!TERMINAL_STATUSES.has(execution.status));
 return execution;
}

export async function startExecution(call, payload, onUpdate) {
 const queued=await call('/api/ui/executions/start',{method:'POST',body:JSON.stringify(payload)});
 onUpdate?.(queued);
 return waitForExecution(call,queued.execution_id,onUpdate);
}
