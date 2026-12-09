/* Actual-result metrics shared by the standalone and React control towers. */
const finite=value=>typeof value==='number'&&Number.isFinite(value);
const sum=values=>values.reduce((total,value)=>total+(finite(value)?value:0),0);
export function deriveDashboardMetrics(scenario,plan){
 if(!scenario||plan?.status!=='optimal')return null;
 const hasFlows=Array.isArray(plan.flows),flows=hasFlows?plan.flows:[],periods=Number(scenario.periods)||0;
 let weekly=Array.isArray(plan.weekly_summary)?plan.weekly_summary:null;
 if(!weekly&&hasFlows)weekly=Array.from({length:periods},(_,index)=>({week:index+1,demand:sum(Object.values(scenario.demand||{}).flatMap(bySku=>Object.values(bySku).map(values=>values[index]))),fulfilled:sum(flows.filter(flow=>flow.kind==='out'&&flow.route[3]===index).map(flow=>flow.quantity)),shortage:sum(flows.filter(flow=>flow.kind==='short'&&flow.route[2]===index).map(flow=>flow.quantity)),production:sum(flows.filter(flow=>flow.kind==='prod'&&flow.route[2]===index).map(flow=>flow.quantity))}));
 let labor=plan.labor_utilization||null;
 if(!labor&&hasFlows)labor=Object.fromEntries(Object.entries(scenario.plants||{}).map(([id,plant])=>{const used=sum(flows.filter(flow=>flow.kind==='prod'&&flow.route[0]===id).map(flow=>flow.quantity*(scenario.skus?.[flow.route[1]]?.labor_hours||0))),available=sum(plant.labor_hours||[]);return [id,{used_hours:used,available_hours:available,utilization_percent:available>0?100*used/available:null}];}));
 let inventory=plan.inventory_by_dc||null;
 if(!inventory&&hasFlows&&plan.closing_inventory)inventory=Object.fromEntries(Object.entries(scenario.dcs||{}).map(([id,dc])=>{const closing=sum(Object.values(plan.closing_inventory[id]||{})),safety=sum(Object.values(dc.safety_stock||{}));return [id,{opening:sum(Object.values(dc.opening_inventory||{})),shipped:sum(flows.filter(flow=>flow.kind==='out'&&flow.route[0]===id).map(flow=>flow.quantity)),closing,safety_target:safety,buffer:closing-safety}];}));
 let lanes=Array.isArray(plan.lane_utilization)?plan.lane_utilization:null;
 if(!lanes&&hasFlows)lanes=[['inbound','in',scenario.inbound_lanes||[]],['outbound','out',scenario.outbound_lanes||[]]].flatMap(([kind,flowKind,rows])=>rows.map(lane=>{const relevant=flows.filter(flow=>flow.kind===flowKind&&flow.route[0]===lane.from&&flow.route[1]===lane.to),peak=relevant.reduce((current,flow)=>!current||flow.quantity>current.quantity?flow:current,null);return {kind,source:lane.from,target:lane.to,capacity:lane.capacity,peak_quantity:peak?.quantity||0,peak_week:peak?peak.route[3]+1:null,peak_sku:peak?.route[2]||null,utilization_percent:lane.capacity>0?100*(peak?.quantity||0)/lane.capacity:null,capacity_basis:'per_sku_per_week'};}));
 const laborRows=Object.entries(labor||{}).map(([id,value])=>({id,...value})),inventoryRows=Object.entries(inventory||{}).map(([id,value])=>({id,...value}));
 const laborHours=sum(laborRows.map(row=>row.used_hours)),availableLaborHours=sum(laborRows.map(row=>row.available_hours));
 const bindingLabor=laborRows.filter(row=>finite(row.utilization_percent)&&row.utilization_percent>=99.5),bindingLanes=(lanes||[]).filter(row=>finite(row.utilization_percent)&&row.utilization_percent>=99.5);
 const markets=Object.entries(plan.service_by_market||{}).map(([id,value])=>({id,...value})).filter(row=>finite(row.fill_rate)).sort((a,b)=>a.fill_rate-b.fill_rate||a.id.localeCompare(b.id));
 const production=weekly?sum(weekly.map(week=>week.production)):plan.production_utilization?sum(Object.values(plan.production_utilization).map(plant=>plant.produced)):null;
 const closing=inventory?sum(inventoryRows.map(row=>row.closing)):plan.closing_inventory?sum(Object.values(plan.closing_inventory).flatMap(bySku=>Object.values(bySku))):null;
 return {weekly:weekly||[],labor:laborRows,inventory:inventoryRows,lanes:lanes||[],laborAvailable:Boolean(labor),lanesAvailable:Boolean(lanes),laborUtilization:availableLaborHours>0?100*laborHours/availableLaborHours:null,bindingLabor,bindingLanes,markets,production,closing,shortMarkets:markets.filter(row=>row.shortage>0).length};
}
