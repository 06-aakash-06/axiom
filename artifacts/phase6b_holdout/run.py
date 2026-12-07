import json,time,traceback
from dataclasses import asdict
from pathlib import Path
from src.axiom.factual import Session,run
from src.axiom.registry import Registry,DEFAULT
from src.discovery.model import Ollama
p=Path('artifacts/phase6b_holdout'); cases=json.loads((p/'manifest.json').read_text()); sessions={}; registry=Registry(DEFAULT)
class Capture:
 def __init__(self): self.provider=Ollama('qwen2.5:7b-instruct-q4_K_M'); self.call=None; self.error=None
 def propose(self,prompt,schema):
  try:
   call=self.provider.propose(prompt,schema); self.call=asdict(call); return call
  except Exception as e:
   self.error=repr(e); raise

def state(s):return {'scope':asdict(s.scope) if s.scope else None,'previous':s.previous}
with (p/'traces.jsonl').open('x') as f:
 for case in cases:
  s=sessions.setdefault(case['session'],Session()); before=state(s); provider=Capture(); start=time.perf_counter()
  try: result=run(case['question'],registry,session=s,provider=provider); error=None
  except Exception: result=None; error=traceback.format_exc()
  elapsed=time.perf_counter()-start
  row={'id':case['id'],'question':case['question'],'session':case['session'],'session_before':before,'session_after':state(s),'model_call':provider.call,'provider_error':provider.error,'result':result,'exception':error,'end_to_end_seconds':elapsed}
  f.write(json.dumps(row,ensure_ascii=False,default=str)+'\n'); f.flush()
  print(case['id'],result['status'] if result else 'exception',round(elapsed,2),flush=True)
