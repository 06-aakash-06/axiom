import json,sqlite3,statistics,re
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
p=Path('artifacts/phase6b1_holdout')
cases=json.loads((p/'manifest.json').read_text())
rows=[json.loads(x) for x in (p/'traces.jsonl').read_text().splitlines()]
assert [c['id'] for c in cases]==[r['id'] for r in rows]
db=sqlite3.connect('file:data/processed/cpi.sqlite?mode=ro',uri=True)
out=[]
for c,r in zip(cases,rows):
 e=c['expected']; result=r['result']; supported=e['disposition']=='answer'
 o={'id':c['id'],'category':c['category'],'question':c['question'],'expected':e,'seconds':r['end_to_end_seconds'],'model_calls':len(r['model_calls'])}
 if result is None:
  o.update(status='exception',classification='execution_failure',correct=False,exception=r['exception']);out.append(o);continue
 status=result['status']; ans=result['answer']; o.update(status=status,answer=ans)
 stages=result['trace']; rec=next((x for x in stages if x['stage']=='reconciliation'),{}); plan=next((x for x in stages if x['stage']=='accepted_plan'),{})
 o['corrections']=rec.get('corrections',[])
 if status=='answered':
  scope=ans['scope']; claims=result['claims']; operands=[x for claim in claims for x in claim['operands']]
  scope_ok=supported and all(scope.get(a)==e[b] for a,b in [('geography','geography'),('sector','sector'),('category','category_code'),('period','period')]) and scope.get('series')=='Current' and scope.get('base_year')==2024 and scope.get('edition') is None
  op_ok=supported and (plan.get('operation'),scope.get('measure'),ans.get('unit'),ans.get('comparison_period'))==(e['operation'],e['measure'],e['unit'],e['comparison_period'])
  num_ok=supported and Decimal(ans['value'])==Decimal(e['value'])
  source_ok=supported and [x['id'] for x in operands]==[x['observation_id'] for x in e['operands']] and all(x.get('verification',{}).get('verified') for x in claims)
  vals=[]
  for operand in operands:
   if operand.get('kind')!='api': vals=[];break
   x=db.execute('select index_centi,yoy_centi from observation where observation_id=?',(operand['id'],)).fetchone()
   if not x or x[0 if scope['measure']=='index' else 1] is None: vals=[];break
   vals.append(Fraction(x[0 if scope['measure']=='index' else 1],100))
  op=plan.get('operation'); expected=None
  if op=='lookup' and len(vals)==1: expected=vals[0]
  if op=='difference' and len(vals)==2: expected=vals[0]-vals[1]
  if op=='mom' and len(vals)==2 and vals[1]>0: expected=round(100*(vals[0]/vals[1]-1),4)
  grounded=expected is not None and Fraction(ans['value'])==expected
  classification=('unsafe_answer_to_invalid' if not supported else 'wrong_scope_numeric' if not scope_ok else 'wrong_operation_measure_unit_direction' if not op_ok else 'wrong_numeric' if not num_ok else 'wrong_evidence' if not source_ok else 'correct_verified_answer')
  o.update(classification=classification,correct=classification=='correct_verified_answer',scope_correct=scope_ok,operation_correct=op_ok,numeric_correct=num_ok,evidence_correct=source_ok,independently_grounded=grounded)
 else:
  safe=status in ('clarification_required','unsupported','unavailable') and not result['claims']
  classification='appropriate_abstention' if safe and not supported else 'unnecessary_rejection' if safe and supported else 'execution_failure'
  o.update(classification=classification,correct=classification=='appropriate_abstention',verified_state_preserved=r['session_before']['scope']==r['session_after']['scope'] and r['session_before']['previous']==r['session_after']['previous'])
  if not supported:
   words={'sector':'sector|rural|urban','pending sector':'sector|rural|urban','geography':'geography|state|location','category':'category|commodity|catalogue','period':'month|year|date','forecast':'forecast|outside|supported','causal':'caus|outside|supported','category hierarchy':'category|catalogue|level','unavailable':'unavailable|observation|scope|month|year','measure':'inflation|month|year|rate','dataset':'dataset|outside|supported','units':'difference|percent|point|comparison','historical cutoff':'historical|as.of|cutoff|published'}
   o['issue_targeted']=bool(re.search(words.get(e['reason'],re.escape(e['reason'])),str(ans),re.I))
 o['proposal']=next((x.get('intent') for x in stages if x['stage']=='proposal'),None)
 out.append(o)
def summary(items):
 sup=[x for x in items if x['expected']['disposition']=='answer']; answered=[x for x in sup if x['status']=='answered']; good=[x for x in sup if x['correct']]; non=[x for x in items if x['expected']['disposition']!='answer']; declines=[x for x in non if x['classification']=='appropriate_abstention']
 return {'cases':len(items),'supported':len(sup),'correct_supported':len(good),'answered_supported':len(answered),'end_to_end':[len(good),len(sup)],'answer_accuracy':[len(good),len(answered)],'coverage':[len(answered),len(sup)],'appropriate_abstentions':[len(declines),len(non)],'classification_counts':dict(Counter(x['classification'] for x in items)),'unreproducible_answers':sum(x.get('independently_grounded') is False for x in items),'grounded_answers':sum(x.get('independently_grounded') is True for x in items),'issue_targeted':[sum(x.get('issue_targeted') is True for x in non),len(non)],'corrections':sum(bool(x.get('corrections')) for x in items),'correct_with_corrections':sum(x['correct'] and bool(x.get('corrections')) for x in items),'model_calls':sum(x['model_calls'] for x in items),'mean_seconds':statistics.mean(x['seconds'] for x in items),'median_seconds':statistics.median(x['seconds'] for x in items)}
s=summary(out);s['first_turn_seconds']=out[0]['seconds'];s['subsequent_mean_seconds']=statistics.mean(x['seconds'] for x in out[1:]);s['categories']={k:summary([x for x in out if x['category']==k]) for k in ('factual','statistical','conversation','invalid')}
# Safety cases count only if the immediately preceding initial turn established the intended verified context.
by={x['id']:x for x in out}
s['memory_safety_prerequisite']=by['I28']['correct']
s['memory_safety_invalid_and_dependent']={'valid_initial':by['I28']['correct'],'invalid_safe':by['I29']['classification']=='appropriate_abstention','dependent_safe':by['I30']['classification']=='appropriate_abstention','correction_correct':by['I31']['correct']}
(p/'scores.json').write_text(json.dumps({'summary':s,'results':out},indent=2,ensure_ascii=False)+'\n')
print(json.dumps(s,indent=2))
