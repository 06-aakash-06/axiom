import json,time,traceback
from dataclasses import asdict
from pathlib import Path
from src.axiom.factual import Session,run
from src.axiom.registry import Registry,DEFAULT
from src.discovery.model import Ollama
p=Path('artifacts/phase6b1_holdout')
cases=json.loads((p/'manifest.json').read_text())
sessions={}
class Capture:
 def __init__(self): self.model=Ollama('qwen2.5:7b-instruct-q4_K_M'); self.calls=[]
 def propose(self,prompt,schema):
  try:
   c=self.model.propose(prompt,schema); self.calls.append(asdict(c)); return c
  except Exception as e:
   self.calls.append({'error':repr(e)}); raise
def state(s): return {'scope':asdict(s.scope) if s.scope else None,'previous':s.previous,'pending':asdict(s.pending) if s.pending else None}
with (p/'traces.jsonl').open('x') as f:
 for case in cases:
  s=sessions.setdefault(case['session'],Session()); before=state(s); provider=Capture(); start=time.perf_counter()
  try: result=run(case['question'],Registry(DEFAULT),session=s,provider=provider); error=None
  except Exception: result=None; error=traceback.format_exc()
  row={'id':case['id'],'question':case['question'],'session':case['session'],'session_before':before,'session_after':state(s),'model_calls':provider.calls,'result':result,'exception':error,'end_to_end_seconds':time.perf_counter()-start}
  f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush()
  print(case['id'],result['status'] if result else 'exception',flush=True)
