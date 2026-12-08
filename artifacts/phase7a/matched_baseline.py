import json, time
from pathlib import Path
from fractions import Fraction
from tempfile import TemporaryDirectory
from artifacts.phase7.screening_runner import RecordingProvider, raw_proposal, score_factual
from artifacts.phase6e.run_live import public
from src.axiom.factual import Session, run
from src.axiom.registry import Registry
p=Path('artifacts/phase7'); manifest=json.loads((p/'stage-d-manifest.json').read_text()); ground={x['id']:x for x in json.loads((p/'stage-d-ground-truth.json').read_text())['factual']}
provider=RecordingProvider('qwen2.5:7b-instruct-q4_K_M'); sessions={}
with TemporaryDirectory() as d, open('artifacts/phase7a/qwen-baseline.jsonl','x') as out:
 reg=Registry(Path(d)/'rules.jsonl',sandbox=True)
 for case in manifest['factual_turns']:
  start=len(provider.calls); t=time.perf_counter(); result=run(case['question'],reg,session=sessions.setdefault(case['session'],Session()),provider=provider); calls=provider.calls[start:]; g=ground[case['id']]; value=Fraction(str(g['value'])) if case['expected']['disposition']=='answer' else None
  row={'case':case['id'],'question':case['question'],'expected':case['expected'],'result':public(result),'provider_calls':calls,'raw_proposal':raw_proposal({'provider_calls':calls},case['proposal_expected']),'scoring':score_factual(case,result,calls,value),'elapsed_s':time.perf_counter()-t}
  out.write(json.dumps(row,ensure_ascii=False)+'\n'); out.flush(); print(case['id'],row['scoring']['end_to_end_correct'],flush=True)
