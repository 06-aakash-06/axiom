"""Capability-limited adaptive semantic investigator. It cannot approve knowledge."""
import json
from time import perf_counter

from src.axiom.scope import DIAGNOSES, Policy, adjudicate, assess, test_repair
from src.discovery.model import Ollama, ProposalProvider

TOOLS=("validate","metadata","rules","methodology","counterexamples","compare","submit","abstain")
REPAIRS=(*DIAGNOSES,"require_operand","precision_by_series","exclude_stratum","reject_rule")
CHOICES=tuple(t for t in TOOLS if t not in ("compare","submit"))+tuple(
    f"{t}:{r}" for t in ("compare","submit") for r in REPAIRS)
SCHEMA={"type":"object","properties":{"next":{"type":"string","enum":list(CHOICES)},
    "reason":{"type":"string","maxLength":160}},"additionalProperties":False,"required":["next","reason"]}
GUIDE=(
    "Statistical rule investigation with eight action slots. Output one allowed next value and a brief public reason. "
    "Begin with validate. It returns the numerical outcome and observed metadata. "
    "Inspect exactly the evidence needed; use methodology for a precision or definition question, "
    "or counterexamples for extra data. You do not need to call the other tools if validate is informative. "
    "Use compare:REPAIR once you have a plausible diagnosis. If comparison supports a recovery or shows "
    "the specific safe blocker, immediately use submit:REPAIR with the same repair. "
    "A blocking repair is successful if the original request is incompatible. "
    "Never repeat a call. If unsure choose an informative unused tool or abstain. "
    "Submissions only request human review. Work from tool results."
)

def public_case(case):
    return {k:v for k,v in case.items() if k not in ("oracle","origin","id")}


def investigation(case, evidence, provider: ProposalProvider, *, budget=8, retry=1):
    history=[]
    calls=[]
    used=set()
    compared={}
    invalid=0
    started=perf_counter()
    final=None
    for _ in range(budget):
        choices = []
        for choice in CHOICES:
            key = tuple(choice.split(":",1) if ":" in choice else (choice,"none"))
            if key in used or (key[0]=="submit" and key[1] not in compared):
                continue
            if compared and key[0] in ("metadata","rules","counterexamples","validate"):
                continue
            choices.append(choice)
        schema={**SCHEMA,"properties":{**SCHEMA["properties"],"next":{"type":"string","enum":choices}}}
        payload={"available_next":choices,"operation":case["operation"],
                 "case":case["evaluation_id"],"remaining_actions":budget-len(history),"results":history}
        try:
            answer=provider.propose(GUIDE+"\n"+json.dumps(payload,ensure_ascii=False),schema)
            calls.append({"input_tokens":answer.input_tokens,"output_tokens":answer.output_tokens,
                          "seconds":answer.elapsed_s,"billed_usd":answer.billed_usd,"response":answer.response})
        except (ValueError,OSError) as error:
            history.append({"action":"provider_error","code":type(error).__name__})
            break
        try:
            response=json.loads(answer.response)
            choice,message=response["next"],response["reason"]
            if choice not in choices or set(response)!={"next","reason"}:
                raise ValueError
            action,repair=choice.split(":",1) if ":" in choice else (choice,"none")
            if not isinstance(message,str) or len(message)>160 or (action,repair) in used:
                raise ValueError
        except (KeyError,TypeError,ValueError):
            invalid+=1
            history.append({"action":"error","code":"invalid_or_repeated_tool"})
            if invalid>retry:
                break
            continue
        used.add((action,repair))
        check=assess(Policy(),case)
        if action=="metadata":
            result=case["scope"]
        elif action=="rules":
            result={"rule":"cpi-yoy" if case["operation"]=="yoy" else "parent-index",
                    "existing_precision":"index hundredths","current_variant":"broad experiment"}
        elif action=="methodology":
            result={"references":evidence["official_temporal" if case["operation"]=="yoy" else "official_hierarchy"],
                    "linked_history":"Published linked general indices are at tenths in this snapshot; compare under a separate precision contract.",
                    "compatibility":"Same statistical key, twelve-month lag, consistent vintage, canonical mapping; aggregate requires complete immediate children and fixed closing weights."}
        elif action in ("validate","counterexamples"):
            result={**check,"source_ids":case["source_ids"],"observed_scope":case["scope"]}
            if action=="counterexamples" and case["operation"]=="aggregate":
                result["weight_sum"]=str(sum(float(w) for _,w in case["numbers"]["children"]))
        elif action=="compare":
            result=test_repair(case,repair)
            compared[repair]=result
        elif action=="submit":
            diagnostic,canonical=adjudicate(case)
            allowed=repair in compared and repair==canonical and repair!="reject_rule"
            result={"status":"pending_review" if allowed else "rejected_by_verifier",
                    "blocked_because":None if allowed else "requires matching diagnosis and prior diagnostic comparison"}
            final={"repair":repair,"diagnosis":DIAGNOSES.get(repair,
                    {"precision_by_series":"publication_precision","require_operand":"missing_operand"}.get(repair)),
                    "outcome":result["status"]}
        else:
            result={"status":"abstained"}
            final={"repair":None,"diagnosis":None,"outcome":"abstained"}
        history.append({"action":action,"repair":repair,"decision":message,"result":result})
        if final:
            break
    return {"kind":"live_local_agent","history":history,"model_calls":calls,"invalid":invalid,
            "decisions":len(calls),"actions":len(history),"seconds":perf_counter()-started,
            "decision":final or {"repair":None,"diagnosis":None,"outcome":"budget_or_provider_stop"}}


def deterministic(case):
    start=perf_counter()
    diagnosis,repair=adjudicate(case)
    compared=test_repair(case,repair)
    return {"kind":"deterministic","history":[{"action":"validate","result":assess(Policy(),case)},
          {"action":"compare","repair":repair,"result":compared}],"model_calls":[],"invalid":0,"actions":2,"decisions":0,
          "seconds":perf_counter()-start,
          "decision":{"repair":repair,"diagnosis":diagnosis,
                      "outcome":"pending_review" if repair!="reject_rule" else "abstained"}}
