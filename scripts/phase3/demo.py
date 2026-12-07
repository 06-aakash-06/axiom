"""Run A–G with official operands and explicit isolated approval simulation."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile

from scripts.phase3.freeze import OUT,verify
from src.axiom.cli import ask,proposals
from src.axiom.graph import rule_graph,traverse
from src.axiom.registry import Registry,fingerprint,rule_key
from src.axiom.scope import Policy,assess
from src.axiom.verifier import verify_record
from src.discovery.fixtures import save


def run():
    verify()
    spec=proposals()
    cohort=json.loads((OUT/"scope_evaluation.json").read_text())
    counter=next(c for c in cohort if c["origin"]=="official_back_replay" and c["period"]=="2022-01"
                 and not assess(Policy(),c)["accept"])
    sector={1:"Rural",2:"Urban",3:"Combined"}[counter["from_sector"]]
    question=f"Validate the linked All India {sector} headline inflation for {counter['period']}"
    root=OUT/"demo"
    root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        registry=Registry(Path(folder)/"reviews.jsonl",sandbox=True)
        registry.stage(spec)
        def vote(index,choice="approve"):
            return registry.decide(rule_key(spec[index]),choice,fingerprint(spec[index]),
                                   "Automated isolated demonstration; simulated review only.")
        results={"A":{"real_counterexample":counter,"v1":assess(Policy(),counter),
                      "precision_repair":assess(Policy(precision="series"),counter),
                      "proposal":{"id":rule_key(spec[1]),"standing":"pending human review in operational registry"}},
                 "B":{"unreviewed":ask(question,registry)}}
        vote(0)
        results["B"]["current_only_review"]=ask(question,registry)
        vote(1)
        results["B"]["after_precision_repair"]=ask(question,registry)
        vote(0,"restore")
        results["B"]["after_restore"]=ask(question,registry)
        vote(1,"restore")
        results["B"]["after_final_restore"]=ask(question,registry)
        vote(2)
        vote(3)
        prompts={
          "C":"What was the All India Combined headline inflation in October 2026?",
          "D":"What was the Food and beverages contribution to All India Combined headline inflation in October 2026?",
          "D_change":"What was the month-to-month change in the Food and beverages contribution to headline inflation in October 2026?",
          "E":"Compare provisional and final All India Combined headline inflation for August 2026",
          "E_novel":"What was the Bihar Urban CPI index in June 2026?",
          "E_gap":"Compare provisional and final All India Combined headline inflation in October 2026",
          "CFPI":"What was official food inflation in October 2026?",
          "food_division":"What was Food and beverages inflation in October 2026?",
          "F":"Compare the base 2012 CPI with base 2024 for October 2026",
          "Pp":"What is the difference in All India Combined headline inflation between May 2026 and March 2026?",
        }
        for key,question in prompts.items():
            result=ask(question,registry)
            results[key]=result
            if result["status"]=="verified":
                save(root/f"{key}.json",result["evidence"])
        verified={"C","D","D_change","E","E_novel","Pp","CFPI","food_division"}
        for name in verified:
            if results[name]["status"]!="verified":
                raise ValueError((name,results[name]))
        if [results["B"][k]["status"] for k in ("unreviewed","current_only_review","after_precision_repair","after_restore")]!=["abstain","abstain","verified","abstain"]:
            raise ValueError("Simulated review did not change runtime scope.")
        if results["E_gap"]["status"]!="abstain" or results["F"]["status"]!="abstain":
            raise ValueError("Incompatible query was not safely rejected.")
        claim=results["D"]["evidence"]
        mutations=[]
        changed=deepcopy(claim); changed["result"]["contribution"]="999.000000"; mutations.append(("changed_result",changed))
        changed=deepcopy(claim); changed["operands"][0],changed["operands"][13]=changed["operands"][13],changed["operands"][0]; mutations.append(("swapped_operands",changed))
        changed=deepcopy(claim); changed["rule"]["key"]="axiom:cpi-division-contribution@9"; mutations.append(("wrong_rule_version",changed))
        changed=deepcopy(claim); changed["documents"].pop(); mutations.append(("missing_document",changed))
        results["tampering"]={name:verify_record(changed,registry) for name,changed in mutations}
        if any(out["verified"] for out in results["tampering"].values()):
            raise ValueError("Tampered evidence was replayed.")
        results["G"]=traverse("crude_oil","headline_inflation")
        results["ontology_graph"]=rule_graph(registry)
        # Replay files are a simulation namespace and are never accepted as an operational ledger.
        sandbox=root/"sandbox_reviews.jsonl"
        sandbox.write_bytes(registry.path.read_bytes())
        os.chmod(sandbox,0o600)
        save(root/"B_repaired.json",results["B"]["after_final_restore"]["evidence"])
    save(root/"results.json",results)
    print({key:value.get("status",value.get("proposal","recorded")) for key,value in results.items()})


if __name__=="__main__":
    run()
