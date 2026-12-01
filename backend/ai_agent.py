"""Guarded OpenAI Supply Planner (read-only simulations, no publish tool).

The optional live path uses OpenAI Responses API function calls. The offline
path retains deterministic, local scenario interpretation without API costs.
"""
from __future__ import annotations
import json
import os
from copy import deepcopy
from typing import Any

from generate_data import generate
from solver import optimize

SYSTEM = """You are a supply chain planning copilot for a SYNTHETIC European FMCG
network. Explain results using exact values from supplied tools. You may read
network data and run deterministic what-if simulations. You may not approve,
publish, or change an operational plan. Demand, plants, costs and inventory are
fictional. Never claim that an optimization was executed unless a tool returned
its actual result. Ask for clarification for unsupported entities or periods.
Separate physical cost from shortage penalties and fill rate from OTIF."""

TOOL_SPECS = [
    {"type":"function","name":"get_network_overview","description":"Read synthetic model dimensions and available markets and plants.",
     "parameters":{"type":"object","properties":{},"additionalProperties":False},"strict":True},
    {"type":"function","name":"get_market_service","description":"Run the balanced baseline and obtain service for one recognized market.",
     "parameters":{"type":"object","properties":{"market":{"type":"string"}},"required":["market"],"additionalProperties":False},"strict":True},
    {"type":"function","name":"simulate_plant_outage","description":"Compare balanced baseline with full outage of an existing plant.",
     "parameters":{"type":"object","properties":{"plant":{"type":"string"},"policy":{"type":"string","enum":["balanced","service_first","cost_first"]}},
                   "required":["plant","policy"],"additionalProperties":False},"strict":True},
]


def compact_plan(result: dict) -> dict:
    return {k:result[k] for k in ('status','policy','demand','fulfilled','shortage','fill_rate','physical_cost_eur','freight_cost_eur','objective_with_penalties','service_by_market','runtime_ms')}


def invoke_tool(name: str, args: dict[str,Any], base: dict) -> dict:
    if name == 'get_network_overview':
        return {'markets':list(base['markets']),'plants':list(base['plants']),'dcs':list(base['dcs']),
                'skus':list(base['skus']),'periods':base['periods'],'synthetic':True}
    if name == 'get_market_service':
        market=args.get('market')
        if market not in base['markets']:return {'error':'Unknown market','allowed_markets':list(base['markets'])}
        result=optimize(base,'balanced')
        return {'market':market,'service':result['service_by_market'][market],
                'baseline_total_fill_rate':result['fill_rate'],'synthetic':True}
    if name == 'simulate_plant_outage':
        plant=args.get('plant');policy=args.get('policy')
        if plant not in base['plants']:return {'error':'Unknown plant','allowed_plants':list(base['plants'])}
        if policy not in ('balanced','service_first','cost_first'):return {'error':'Unsupported policy'}
        candidate=deepcopy(base)
        candidate['plants'][plant]['capacity']=[0]*base['periods']
        candidate['plants'][plant]['labor_hours']=[0]*base['periods']
        before=optimize(base,policy);after=optimize(candidate,policy)
        return {'plant':plant,'baseline':compact_plan(before),'candidate':compact_plan(after),
                'delta_fill_rate_pp':round(after['fill_rate']-before['fill_rate'],2),
                'delta_physical_cost_eur':round(after['physical_cost_eur']-before['physical_cost_eur'],2),
                'saved':False,'published':False,'synthetic':True}
    return {'error':'Tool not allowed'}


def offline(question: str, base: dict) -> dict:
    q=question.lower()
    matches={'spain':'PLANT_ES','spanish':'PLANT_ES','france':'PLANT_FR',
             'germany':'PLANT_DE','poland':'PLANT_PL','italy':'PLANT_IT',
             'uk':'PLANT_UK','britain':'PLANT_UK'}
    plant=next((value for token,value in matches.items() if token in q),None)
    outage=any(token in q for token in ('outage','closed','close','shutdown','unavailable','stops'))
    if plant and outage:
        payload=invoke_tool('simulate_plant_outage',{'plant':plant,'policy':'balanced'},base)
        a,b=payload['baseline'],payload['candidate']
        return {'mode':'offline','answer':f"Simulated full outage of {plant} across {base['periods']} weeks. Fill rate changes from {a['fill_rate']}% to {b['fill_rate']}% ({payload['delta_fill_rate_pp']:+.2f} percentage points). Physical cost changes by EUR {payload['delta_physical_cost_eur']:+,.2f}. This is a synthetic what-if result; no plan was approved or published.",
                'tools':[{'name':'simulate_plant_outage','arguments':{'plant':plant,'policy':'balanced'},'result':payload}],
                'note':'Offline deterministic parser, not a large language model.'}
    return {'mode':'offline','answer':'I can simulate plant closures. Try: What happens if the Spanish plant is closed? Add an OPENAI_API_KEY to enable a broader AI conversation.',
            'tools':[],'note':'Offline deterministic parser.'}


def reply(question: str, base: dict|None=None, use_llm: bool=True, provider:str='auto') -> dict:
    base=base or generate()
    if not use_llm:return offline(question,base)
    if provider=='ollama':
        from ollama_agent import reply as local_reply
        return local_reply(question,base)
    if provider=='offline':return offline(question,base)
    if provider not in ('auto','openai'):
        return {'mode':'error','answer':'Unknown AI provider','tools':[]}
    if not use_llm or not os.getenv('OPENAI_API_KEY'):
        if provider=='openai':return {'mode':'error','answer':'OPENAI_API_KEY not configured','tools':[]}
        return offline(question,base)
    try:
        from openai import OpenAI
    except ImportError:
        return {'mode':'error','answer':'OpenAI SDK is not installed. Run: python -m pip install openai', 'tools':[]}
    client=OpenAI(api_key=os.getenv('OPENAI_API_KEY'),timeout=25,max_retries=1)
    model=os.getenv('OPENAI_MODEL','gpt-5-mini')
    messages=[{'role':'user','content':question}]
    trace=[]
    try:
        for _ in range(4):
            response=client.responses.create(model=model,instructions=SYSTEM,input=messages,tools=TOOL_SPECS,
                                             max_output_tokens=900,store=False)
            calls=[item for item in response.output if getattr(item,'type',None)=='function_call']
            if not calls:
                return {'mode':'openai','answer':response.output_text or 'No answer generated.', 'tools':trace,'model':model}
            messages.extend([item.model_dump(exclude_none=True) for item in response.output])
            for call in calls[:4]:
                try:args=json.loads(call.arguments)
                except json.JSONDecodeError:args={}
                result=invoke_tool(call.name,args,base)
                trace.append({'name':call.name,'arguments':args,'result':result})
                messages.append({'type':'function_call_output','call_id':call.call_id,'output':json.dumps(result)})
        return {'mode':'openai','answer':'Maximum tool-call turns reached. Please narrow the question.', 'tools':trace,'model':model}
    except Exception as exc:
        return {'mode':'error','answer':f'OpenAI request failed ({type(exc).__name__}). Check API configuration and network access.','tools':trace}
