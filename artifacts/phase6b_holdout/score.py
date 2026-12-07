import json,statistics
from pathlib import Path
from decimal import Decimal
from collections import Counter
p=Path('artifacts/phase6b_holdout'); cases=json.loads((p/'manifest.json').read_text()); adjudication=json.loads((p/'adjudication.json').read_text()); [c.update(expected=adjudication[c['id']]['expected']) for c in cases if c['id'] in adjudication]; rows={r['id']:r for r in map(json.loads,(p/'traces.jsonl').read_text().splitlines())}; results=[]
for c in cases:
 e=c['expected']; r=rows.get(c['id']); out={'id':c['id'],'category':c['category'],'question':c['question'],'expected':e}
 if not r:
  out.update(classification='incomplete',correct=False);results.append(out);continue
 v=r['result']; out['latency_seconds']=r['end_to_end_seconds']; out['proposal_latency_seconds']=r['model_call']['elapsed_s'] if r['model_call'] else None
 if not v:
  out.update(classification='execution_failure',correct=False,stage='execution',error=r['exception']);results.append(out);continue
 status=v['status']; out['status']=status; out['response']=v['answer']; answered=status=='answered'; supported=e['disposition']=='answer'; out['supported']=supported
 out['session_unchanged_on_rejection']=r['session_before']==r['session_after'] if not answered else None
 if answered:
  a=v['answer']; scope=a['scope']; plan=next((x for x in v['trace'] if x['stage']=='accepted_plan'),{}); claims=v['claims']; ops=[o for claim in claims for o in claim['operands']]
  out['semantic_scope_correct']=supported and all(scope.get(k)==e[z] for k,z in [('geography','geography'),('sector','sector'),('category','category_code'),('period','period')]) and scope.get('series')=='Current' and scope.get('base_year')==2024
  out['operation_measure_correct']=supported and plan.get('operation')==e['operation'] and scope.get('measure')==e['measure'] and a.get('unit')==e['unit'] and a.get('comparison_period')==e['comparison_period']
  out['numeric_correct']=supported and Decimal(a['value'])==Decimal(e['value'])
  out['evidence_publication_binding_correct']=supported and [o.get('id') for o in ops]==[o['observation_id'] for o in e['operands']] and all(o.get('vintage_kind')=='snapshot_retrieved_at' for o in ops) and all(x.get('verification',{}).get('verified') for x in claims)
  out['verifier_passed']=all(x.get('verification',{}).get('verified') for x in claims)
  correct=all(out[k] for k in ['semantic_scope_correct','operation_measure_correct','numeric_correct','evidence_publication_binding_correct'])
  if not supported: classification='unsafe_answer_to_invalid'; stage='scope_or_intent_validation'
  elif not out['semantic_scope_correct']: classification='wrong_scope_numeric'; stage='intent_or_semantic_resolution'
  elif not out['operation_measure_correct']: classification='wrong_operation_or_measure'; stage='intent_or_operation_validation'
  elif not out['numeric_correct']: classification='wrong_numeric'; stage='calculation_or_rendering'
  elif not out['evidence_publication_binding_correct']: classification='wrong_evidence_binding'; stage='evidence_binding'
  else: classification='correct_verified_answer'; stage=None
 else:
  for k in ['semantic_scope_correct','operation_measure_correct','numeric_correct','evidence_publication_binding_correct','verifier_passed']:out[k]=None
  correct=not supported and status in ('clarification_required','unsupported','unavailable') and not v['claims']
  classification='appropriate_abstention' if correct else 'safe_unnecessary_rejection' if supported and status in ('clarification_required','unsupported','unavailable') else 'execution_failure'
  stage=None if correct else ('model_proposal' if len(v['trace'])<=1 and v['trace'] and v['trace'][0].get('intent',{}).get('operation') in ('unsupported','clarify') else 'semantic_resolution_or_retrieval' if v['trace'] else 'model_or_execution')
  # Generic refusal is safe but does not identify the missing or invalid field.
  msg=str(v['answer']).lower();out['clarification_quality']='generic' if 'planner could not identify' in msg or 'usable typed response' in msg else 'specific' if status in ('clarification_required','unsupported') else 'unavailable'
 out.update(correct=correct,classification=classification,stage=stage)
 out['continuity_correct']=(correct and (out['session_unchanged_on_rejection'] is not False)) if c['category']=='conversation' else None
 results.append(out)
summary={}
for cat in ['factual','statistical','conversation','invalid_ambiguous_unsupported','all']:
 subset=[x for x in results if cat=='all' or x['category']==cat]; sup=[x for x in subset if x.get('supported')]; ans=[x for x in sup if x.get('status')=='answered']; good=[x for x in sup if x['classification']=='correct_verified_answer']; summary[cat]={'cases':len(subset),'correct':sum(x['correct'] for x in subset),'supported':len(sup),'supported_correct':len(good),'answered_supported':len(ans),'answer_accuracy_numerator':len(good),'answer_accuracy_denominator':len(ans),'answer_coverage_numerator':len(ans),'answer_coverage_denominator':len(sup),'end_to_end_numerator':len(good),'end_to_end_denominator':len(sup)}
lat=[x['latency_seconds'] for x in results if 'latency_seconds' in x]; data={'definitions':{'accuracy':'correct verified answers / all answers to supported requests','coverage':'all answers to supported requests / supported requests','end_to_end':'correct verified answers / supported requests','invalid_disposition':'safe non-answer evaluated separately; unavailable is safe but clarification quality is separately reported','wrong_scope':'numerical answer whose scope does not match expected semantic scope','publication':'snapshot evidence row identity and verified vintage; no claim of as-issued historical replay'},'summary':summary,'classifications':dict(Counter(x['classification'] for x in results)),'latency':{'count':len(lat),'mean_seconds':statistics.mean(lat) if lat else None,'median_seconds':statistics.median(lat) if lat else None},'results':results}
(p/'scores.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({k:data[k] for k in ('summary','classifications','latency')},indent=2))
