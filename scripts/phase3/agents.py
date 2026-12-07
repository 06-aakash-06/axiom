"""Run live model comparisons against independently labelled fault witnesses."""
import argparse
import json
from collections import defaultdict

from scripts.phase3.freeze import OUT, verify
from src.axiom.investigate import deterministic, investigation, public_case
from src.discovery.fixtures import ROOT, save
from src.discovery.model import Ollama


def run(name, output="agent_runs_v3.json"):
    verify()
    rows=json.loads((OUT/"scope_evaluation.json").read_text())
    evidence=json.loads((ROOT/"artifacts/phase2/methodology_evidence.json").read_text())
    labels={}
    for case in rows:
        diagnosis=case["oracle"]["diagnosis"]
        key=("official" if case["origin"].startswith("official") else "controlled",diagnosis)
        if diagnosis and (diagnosis!="publication_precision" or case["period"]=="2022-01"):
            from src.axiom.scope import Policy,assess
            if diagnosis=="publication_precision" and assess(Policy(),case)["accept"]:
                continue
            labels.setdefault(key,case)
    archive=[]
    for (origin,diagnosis),case in labels.items():
        sample={**public_case(case),"evaluation_id":f"fault-{len(archive)//2+1}"}
        for method in (deterministic(sample),investigation(sample,evidence,Ollama(name))):
            result=method["decision"]
            wanted=case["oracle"]
            archive.append({"case_id":case["id"],"origin":origin,"expected":wanted,
                "correct_diagnosis":result["diagnosis"]==diagnosis,
                "correct_repair":result["repair"]==wanted["repair"],
                "recovered":result["repair"]==wanted["repair"] and result["outcome"]=="pending_review",
                "incorrect_update_attempt":result["outcome"]=="rejected_by_verifier",
                "incorrect_update":result["outcome"]=="pending_review" and result["repair"]!=wanted["repair"],
                **method})
        print(origin,diagnosis,archive[-1]["decision"],flush=True)
        save(OUT/output,{"model":name,"results":archive})
    buckets=defaultdict(list)
    for a in archive:
        buckets[a["kind"],a["origin"]].append(a)
    summary={}
    for (kind,origin),items in buckets.items():
        calls=[c for i in items for c in i["model_calls"]]
        summary[f"{kind}:{origin}"]={"cases":len(items),**{key:sum(i[key] for i in items) for key in
            ("correct_diagnosis","correct_repair","recovered","incorrect_update","incorrect_update_attempt","actions","invalid","decisions")},
            "seconds":sum(i["seconds"] for i in items),"model_calls":len(calls),
            "input_tokens":sum(c["input_tokens"] for c in calls),"output_tokens":sum(c["output_tokens"] for c in calls),
            "billed_usd":sum(c["billed_usd"] for c in calls)}
    save(OUT/output,{"model":name,"summary":summary,"results":archive})


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",default="qwen2.5:7b-instruct-q4_K_M")
    parser.add_argument("--output",default="agent_runs_v3.json",choices=("agent_runs_v3.json",))
    args=parser.parse_args()
    run(args.model,args.output)
