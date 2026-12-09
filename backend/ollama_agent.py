"""Local Ollama-backed supply-planning copilot with tightly scoped read-only tools.

Uses only the loopback Ollama API; model choice is server-configured. The
browser cannot control the destination URL, tool code or arbitrary commands.
"""
from __future__ import annotations
import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

OLLAMA_URL = 'http://127.0.0.1:11434'


def model_name() -> str:
    return os.getenv('OLLAMA_MODEL', 'llama3.2')


def _request(path: str, payload: dict | None = None, timeout: int = 60) -> dict:
    body = None if payload is None else json.dumps(payload).encode('utf-8')
    address = os.getenv('OLLAMA_BASE_URL', OLLAMA_URL).rstrip('/')
    parsed = urlsplit(address)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError('Invalid backend OLLAMA_BASE_URL')
    if os.getenv('RENDER') and parsed.hostname in ('localhost', '127.0.0.1', '::1'):
        raise ConnectionError('Render cannot reach a user local Ollama through localhost')
    request = Request(address + path, data=body,
                      headers={'Content-Type':'application/json'},
                      method='POST' if payload is not None else 'GET')
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(4_000_000).decode('utf-8'))


def status() -> dict:
    try:
        data = _request('/api/tags',timeout=2)
        installed = [m.get('name','') for m in data.get('models',[])]
        return {'available':True,'model':model_name(),'installed_models':installed,
                'model_installed':(model_name() in installed or (':' not in model_name() and model_name()+':latest' in installed)),'host':urlsplit(os.getenv('OLLAMA_BASE_URL', OLLAMA_URL)).hostname}
    except (OSError,ValueError,TimeoutError):
        return {'available':False,'model':model_name(),'installed_models':[],
                'model_installed':False,'host':urlsplit(os.getenv('OLLAMA_BASE_URL', OLLAMA_URL)).hostname}


def chat(messages: list[dict],tools: list[dict] | None = None) -> dict:
    payload = {'model':model_name(),'messages':messages,'stream':False,
               'options':{'temperature':0.2,'num_predict':900}}
    if tools is not None:payload['tools']=tools
    return _request('/api/chat',payload,timeout=120).get('message',{})


def reply(question: str,base:dict) -> dict:
    from ai_agent import SYSTEM,TOOL_SPECS,invoke_tool
    tool_specs=[{'type':'function','function':{k:v for k,v in spec.items() if k!='type' and k!='strict'}}
                for spec in TOOL_SPECS]
    messages=[{'role':'system','content':SYSTEM},{'role':'user','content':question}]
    trace=[]
    try:
        for _ in range(4):
            message=chat(messages,tools=tool_specs)
            calls=message.get('tool_calls') or []
            if not calls:
                return {'mode':'ollama','answer':message.get('content') or 'No answer generated.',
                        'tools':trace,'model':model_name(),'local':True}
            messages.append({'role':'assistant','content':message.get('content',''),
                             'tool_calls':calls[:4]})
            for item in calls[:4]:
                function=item.get('function') or {}
                name=function.get('name','')
                args=function.get('arguments') or {}
                if isinstance(args,str):
                    try:args=json.loads(args)
                    except ValueError:args={}
                if not isinstance(args,dict):args={}
                result=invoke_tool(name,args,base)
                trace.append({'name':name,'arguments':args,'result':result})
                messages.append({'role':'tool','tool_name':name,'content':json.dumps(result)})
        return {'mode':'ollama','answer':'Maximum tool iterations reached. Narrow the question.',
                'tools':trace,'model':model_name(),'local':True}
    except (OSError,ValueError,KeyError,TypeError) as exc:
        return {'mode':'error','answer':f'Local Ollama request failed ({type(exc).__name__}). '
                'Check that Ollama is running and the configured model has been pulled.',
                'tools':trace,'model':model_name(),'local':True}
