"""Scenario reports grounded in measured solver results, with optional LLM prose."""
from __future__ import annotations
from datetime import datetime,timezone
import json,os


def _evidence(evaluation:dict)->dict:
    steps=[]
    for s in evaluation['steps']:
        r=s['result']
        steps.append({'step':s['index'],'label':s['label'],'decision':s['decision'],
                      'fill_rate_pct':r['fill_rate'],'shortage_cases':r['shortage'],
                      'physical_cost_eur':r['physical_cost_eur'],'freight_cost_eur':r['freight_cost_eur'],
                      'production_utilization':r.get('production_utilization'),
                      'service_by_market':r['service_by_market']})
    return {'scenario_type':'synthetic European FMCG','policy':evaluation['policy'],
            'steps':steps,'total_delta':evaluation['total_delta'],'warning':evaluation['warning']}


def offline_report(evaluation:dict)->str:
    evidence=_evidence(evaluation)
    rows=['# European Supply Planning Scenario Report','',
          f"Generated: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",'',
          '**Scope:** Synthetic model. Findings are not PepsiCo operational results.','',
          '## Executive summary','',
          f"Evaluated {len(evidence['steps'])-1} sequential intermediate decisions under the **{evidence['policy']}** objective profile. "
          f"Final fill-rate change: **{evidence['total_delta']['fill_rate']:+.2f} percentage points**. "
          f"Final modeled physical-cost change: **EUR {evidence['total_delta']['physical_cost_eur']:+,.2f}**.",'',
          '## Scenario progression','',
          '| Step | Decision | Fill rate | Shortage (cases) | Physical cost (EUR) | Freight cost (EUR) |',
          '|---|---|---:|---:|---:|---:|']
    for step in evidence['steps']:
        rows.append(f"| {step['step']} | {step['label']} | {step['fill_rate_pct']:.2f}% | {step['shortage_cases']:,.1f} | {step['physical_cost_eur']:,.2f} | {step['freight_cost_eur']:,.2f} |")
    rows.extend(['','## Market effects','','| Market | Baseline fill rate | Final fill rate | Delta (pp) |',
                 '|---|---:|---:|---:|'])
    a=evidence['steps'][0]['service_by_market'];b=evidence['steps'][-1]['service_by_market']
    for market in sorted(a,key=lambda m:abs(b[m]['fill_rate']-a[m]['fill_rate']),reverse=True)[:15]:
        rows.append(f"| {market} | {a[market]['fill_rate']:.2f}% | {b[market]['fill_rate']:.2f}% | {b[market]['fill_rate']-a[market]['fill_rate']:+.2f} |")
    rows.extend(['','## Interpretation and controls','',
                 '- A higher fill rate may require higher production or transportation costs.',
                 '- Physical cost excludes penalty weights. Do not interpret model penalties as cash spend.',
                 '- Fill rate is not OTIF. No actual customer order delivery timestamps are included.',
                 '- Scenario modifications represent assumptions, not commitments. Publication requires human approval.',
                 '',f"**Model boundary:** {evidence['warning']}"])
    return '\n'.join(rows)


def create_report(evaluation:dict,use_llm:bool=True,provider:str='auto')->dict:
    fallback=offline_report(evaluation)
    if provider=='ollama' and use_llm:
        try:
            from ollama_agent import chat,model_name
            message=chat([{'role':'system','content':('You are a local supply-chain scenario report writer. '
               'Write a concise professional Markdown report grounded ONLY in the JSON metrics provided. '
               'No invented savings, real-world operations or OTIF. Separate simulation from actual decisions. '
               'Include executive summary, steps, market impact, trade-offs, risks, and recommendations.')},
               {'role':'user','content':json.dumps(_evidence(evaluation))}])
            report=(message.get('content') or '').strip()
            if not report:raise ValueError('Empty Ollama response')
            return {'mode':'ollama','format':'markdown','report':report,
                    'evidence':_evidence(evaluation),'notice':f'Local {model_name()} model narrative; validate before use.'}
        except (OSError,ValueError,TypeError) as exc:
            return {'mode':'offline_fallback','format':'markdown','report':fallback,
                    'evidence':_evidence(evaluation),'notice':f'Ollama unavailable ({type(exc).__name__}); deterministic report returned.'}
    if provider=='offline':use_llm=False
    if not use_llm or not os.getenv('OPENAI_API_KEY'):
        return {'mode':'offline','format':'markdown','report':fallback,'evidence':_evidence(evaluation),
                'notice':'Deterministic report; no OpenAI API call was made.'}
    try:
        from openai import OpenAI
        client=OpenAI(timeout=35,max_retries=1)
        response=client.responses.create(model=os.getenv('OPENAI_MODEL','gpt-5-mini'),
            instructions=('Write a concise professional Markdown supply-chain scenario report with sections: '
                          'Executive summary, Stepwise decisions, Market impact, Trade-offs, Risks, Recommended next review. '
                          'Only use numeric values present in the JSON evidence. Do not invent root causes, savings, '
                          'statistics, actual operations or order-level OTIF. Explicitly mention synthetic data and '
                          'that optimization does not publish or approve operational plans.'),
            input=json.dumps(_evidence(evaluation)),max_output_tokens=1800,store=False)
        report=response.output_text.strip()
        if not report:raise ValueError('Empty report')
        return {'mode':'openai','format':'markdown','report':report,'evidence':_evidence(evaluation),
                'notice':'LLM-generated narrative from deterministic solver evidence; verify before distribution.'}
    except Exception as exc:
        return {'mode':'offline_fallback','format':'markdown','report':fallback,'evidence':_evidence(evaluation),
                'notice':f'OpenAI unavailable ({type(exc).__name__}); deterministic report returned.'}
