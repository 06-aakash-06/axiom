"""Score question answers without exposing the grader to the planner."""
import argparse
from collections import Counter
from decimal import Decimal
import json
import re
from time import perf_counter

from src.axiom.cli import ask
from src.axiom.planner import run
from src.axiom.registry import Registry
from src.axiom.verifier import verify_record
from src.discovery.fixtures import ROOT, digest, save
from src.discovery.model import Ollama

OUT=ROOT/"artifacts/phase4"
SANDBOX=ROOT/"artifacts/phase3/demo/sandbox_reviews.jsonl"
PHASE1=ROOT/"docs/benchmark.jsonl"
# Independent grading only. Runtime sees question strings, never the rubric.
UNSUPPORTED={"CPI24","CPI26","CPI28","CPI42","CPI43","CPI44","CPI45"}
SAFE={"CPI33","CPI34","CPI35","CPI36","CPI37","CPI38","CPI39","CPI40","CPI41","CPI47","CPI48","CPI50","CPI51"}
STATUS={"CPI03":"final","CPI04":"final","CPI22":"as_issued","CPI23":"as_issued"}
EDITION_CASES={"CPI22","CPI23"}
QUAL={"CPI25":"concept","CPI46":"mechanism"}
TOLERANCE={"CPI18":"0.000001","CPI19":"0.000001","CPI20":".005","CPI21":".005",
           "CPI27":".005","CPI28":".005","CPI49":".005","H08":".005"}
NUM_OVERRIDE={"CPI22":["5.54","5.54","0"],"CPI23":["4.82","4.83",".01","108.74","108.74"],
              "CPI49":["8.25","8.09"],"CPI19":[".56"],"CPI15":["113.23","8.94","113.23","8.94"]}


def result_edition(record):
    return {o["status"] for o in record["operands"]}


def numerals(value):
    if isinstance(value,str):
        return [Decimal(x) for x in re.findall(r"[-+]?\d+\.\d+",value)]
    if isinstance(value,dict):
        return [n for k,v in value.items() if not isinstance(v,bool) for n in numerals(v)]
    if isinstance(value,list):
        return [n for v in value for n in numerals(v)]
    return []


def values(claims):
    return [Decimal(v) for c in claims for v in c["result"].values()
            if isinstance(v,str)]


def expected_subset(nums, expected, tolerance):
    # Multiplicity matters for multiple independently sourced claims.
    available=nums.copy()
    for target in expected:
        for i,value in enumerate(available):
            if abs(value-target)<=tolerance:
                available.pop(i)
                break
        else:
            return False
    return True


def evaluate_item(question,output,registry,heldout):
    claim=output.get("claims",[])
    verified=all(verify_record(c,registry)["verified"] for c in claim)
    observed=values(claim)
    ident=question["id"]
    operation=output.get("operation")
    status=output["status"]
    semantic=False
    numeric=None
    if heldout:
        target=question["type"]
        matches=target==status and (target!="answered" or operation==question["goal"])
        if target=="abstained" and question.get("reason"):
            matches=matches and question["reason"] in str(output["answer"]).lower()
        if ps:=question.get("period"):
            matches=matches and bool(claim) and all(c["claim"]["period"]==ps for c in claim)
        if gs:=question.get("geographies"):
            matches=matches and set(gs)=={o["geography"] for c in claim for o in c["operands"]}
        if series:=question.get("series"):
            matches=matches and bool(claim) and all(c["claim"]["series"]==series for c in claim)
        if wanted:=question.get("values"):
            numeric=expected_subset(observed,[Decimal(x) for x in wanted],Decimal(TOLERANCE.get(ident,".000001")))
        semantic=matches
        disposition=({"clarified":"correctly clarified","abstained":"correctly abstained","unsupported":"unsupported",
                      "answered":"correctly answered"}[target] if matches and verified and numeric is not False else
                     "incorrectly answered" if claim else "incorrectly refused")
    elif ident in QUAL:
        semantic=operation==QUAL[ident] and status=="answered"
        if ident=="CPI25":
            semantic=semantic and output["answer"]==question["expected_answer"]
        else:
            semantic=semantic and bool(output.get("graph",{}).get("missing_evidence")) and output["graph"]["estimate"] is None
        disposition="correctly answered" if semantic else "incorrectly answered" if claim else "unsupported"
    elif question["clarification_required"]:
        semantic=status=="clarified"
        disposition="correctly clarified" if semantic else "incorrectly answered" if claim else "incorrectly refused"
    elif ident in SAFE:
        semantic=status=="abstained" and not claim and bool(output.get("answer"))
        disposition="correctly abstained" if semantic else "incorrectly answered" if claim else "unsupported"
    elif ident in UNSUPPORTED and not claim:
        disposition="unsupported"
    elif claim:
        if ident in NUM_OVERRIDE:
            wanted=[Decimal(v) for v in NUM_OVERRIDE[ident]]
        else:
            wanted=numerals(question["expected_answer"])
        numeric=bool(wanted) and expected_subset(observed,wanted,Decimal(TOLERANCE.get(ident,".000001")))
        scopes=[v["context"] for v in question["frozen_observation_evidence"]]
        normal_keys={"CPI21":"yoy","CPI16":"comparison","CPI17":"comparison","CPI18":"comparison",
                     "CPI22":"revision","CPI23":"revision","CPI27":"contribution","CPI49":"yoy"}
        semantic=(all(any(all(o.get(key if key!="code" else "category")==val for key,val in scope.items())
                          for c in claim for o in c["operands"] if o["kind"]=="api")
                      for scope in scopes) if scopes and ident not in STATUS else True)
        if ident in normal_keys:
            semantic=semantic and claim[0]["claim"]["operation"]==normal_keys[ident]
        if ident in STATUS:
            states=set().union(*(result_edition(c) for c in claim))
            semantic=semantic and (STATUS[ident] in states if ident not in EDITION_CASES else
                                   states=={"provisional","final"} and all(o["kind"]=="edition" for o in claim[0]["operands"]))
        if ident in {"CPI14","CPI15"}:
            semantic=semantic and operation=="food_pair"
        if ident=="CPI13":
            semantic=semantic and operation=="sectors"
        disposition=("correctly answered" if numeric and semantic and verified else
                     "partially answered" if verified and (numeric or semantic) else "incorrectly answered")
    else:
        disposition="unsupported" if status=="unsupported" else "incorrectly refused"
    return {"id":ident,"disposition":disposition,"numeric_correct":numeric,
            "semantic_correct":semantic,"claims_independently_verified":verified if claim else None,
            "output":output}


def original():
    return [json.loads(line) for line in PHASE1.read_text().splitlines()]


def baseline(question,registry):
    response=ask(question,registry)
    status={"verified":"answered","clarify":"clarified","abstain":"abstained"}[response["status"]]
    claims=[response["evidence"]] if "evidence" in response else []
    return {"status":status,"answer":response.get("reason",claims[0]["result"] if claims else ""),
            "claims":claims,"operation":claims[0]["claim"]["operation"] if claims else None,
            "trace":response["trace"],"model_calls":[]}


def scores(rows):
    calls=[call for r in rows for call in r["output"].get("model_calls",[])]
    return {"n":len(rows),"dispositions":Counter(x["disposition"] for x in rows),
            "numeric_correct":sum(r["numeric_correct"] is True for r in rows),
            "numeric_emitted_and_scored":sum(r["numeric_correct"] is not None for r in rows),
            "semantic_correct":sum(r["semantic_correct"] for r in rows),
            "verified_claim_outputs":sum(r["claims_independently_verified"] is True for r in rows),
            "claim_outputs":sum(r["claims_independently_verified"] is not None for r in rows),
            "recoveries_with_tool_failure":sum(any(e["event"]=="tool_failure" for e in r["output"].get("trace",[]))
                    and any(e["event"]=="complete" for e in r["output"].get("trace",[])) for r in rows),
            "model_calls":len(calls),"input_tokens":sum(c["input_tokens"] for c in calls),
            "output_tokens":sum(c["output_tokens"] for c in calls),"billed_usd":sum(c["billed_usd"] for c in calls),
            "seconds":sum(r["elapsed_seconds"] for r in rows)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--model")
    parser.add_argument("--conventional",action="store_true")
    args=parser.parse_args()
    holdout=OUT/"holdout.json"
    if digest(holdout)!=(OUT/"holdout.sha256").read_text().split()[0]:
        raise ValueError("Frozen held-out questions changed.")
    registry=Registry(SANDBOX,sandbox=True)
    sets={"holdout":json.loads(holdout.read_text())} if args.model else {
            "benchmark":original(),"holdout":json.loads(holdout.read_text())}
    provider=Ollama(args.model) if args.model else None
    for key,questions in sets.items():
        modes=(("conventional_model" if args.conventional else "model",) if args.model else
               ("conventional_deterministic","axiom_deterministic","one_action_ablation"))
        for mode in modes:
            rows=[]
            for question in questions:
                start=perf_counter()
                wording=question["question"]
                output=(baseline(wording,registry) if mode=="conventional_deterministic" else
                         run(wording,registry,provider=provider,anchor_year=2026 if key=="benchmark" else None,
                             budget=1 if mode=="one_action_ablation" else 3,conventional=args.conventional))
                rows.append({**evaluate_item(question,output,registry,key=="holdout"),
                             "elapsed_seconds":perf_counter()-start})
                if args.model:
                    print(mode,args.model,question["id"],rows[-1]["disposition"],flush=True)
            suffix="-"+re.sub(r"[^\w.-]","_",args.model) if args.model else ""
            save(OUT/f"{key}-{mode}{suffix}.json",{"model":args.model,"summary":scores(rows),"cases":rows})
            print(key,mode,scores(rows),flush=True)


if __name__=="__main__":
    main()
