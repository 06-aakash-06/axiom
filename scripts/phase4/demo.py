"""Offline integrated demo using isolated, explicitly simulated reviews."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os

from src.axiom.cli import proposals
from src.axiom.contracts import metadata
from src.axiom.data import Plan, QueryError, inputs
from src.axiom.impact import ClaimStore,impact
from src.axiom.planner import run
from src.axiom.registry import Registry,fingerprint,rule_key
from src.axiom.runtime import execute_plan
from src.axiom.scope import Policy, assess, learn, score
from src.discovery.grammar import generate
from src.discovery.search import race, validate
from src.axiom.verifier import verify_record
from src.discovery.fixtures import ROOT,load,save

OUT=ROOT/"artifacts/phase4"
LINKED="Can you reconcile the linked All India Combined rate for January 2022?"
GAP="Compare Tamil Nadu and All India headline inflation for October 2026 and show which divisions account for the gap."


def demo():
    source=ROOT/"artifacts/phase3"
    discovery=json.loads((source/"demo/results.json").read_text())["A"]
    counterexample=discovery["real_counterexample"]
    counterexample.pop("oracle",None)
    back_plan=Plan("yoy","2022-01",series="Back")
    back_rows,_=inputs(back_plan)
    a,b=back_rows
    counterexample["source_ids"]=[a["id"],b["id"]]
    counterexample["scope"]={"series":a["series"],**metadata(back_plan,back_rows)}
    counterexample["numbers"]={"target":a["yoy_centi"],"current":a["index_centi"],"prior":b["index_centi"]}
    discovery["v1"]=assess(Policy(),counterexample)
    discovery["precision_repair"]=assess(Policy(precision="series"),counterexample)
    if discovery["v1"]["accept"] or not discovery["precision_repair"]["accept"]:
        raise ValueError("The source counterexample did not reproduce the precision distinction.")
    family="official_temporal"
    search=race(generate(family),list(load(family,"dev")),seed=3,budget=8)
    if search.candidate is None or search.rejected<1:
        raise ValueError("Expected a selected formula and rejected alternatives.")
    discovered={"task":family,"seed":3,"budget":8,"candidate":search.candidate.id,
                "rejected":search.rejected,"events":search.trace,
                "heldout_recheck":validate(search.candidate,list(load(family,"test")))}
    development=json.loads((source/"scope_discovery.json").read_text())
    repair,steps=learn(development)
    evaluation=json.loads((source/"scope_evaluation.json").read_text())
    refined={"development_trace":steps,"frozen_evaluation_recheck":score(repair,evaluation)}
    with TemporaryDirectory() as folder:
        path=Path(folder)
        registry=Registry(path/"reviews.jsonl",sandbox=True)
        specs=proposals()
        from dataclasses import asdict
        if fingerprint(asdict(repair))!=fingerprint(specs[1]["policy"]):
            raise ValueError("Re-executed repair differs from the preserved proposal.")
        registry.stage(specs)
        store=ClaimStore(path/"claims.jsonl")
        def decide(i,event="approve"):
            spec=specs[i]
            registry.decide(rule_key(spec),event,fingerprint(spec),"isolated sandbox simulation")
        def record(question,response,latest=False):
            if not response["claims"]:
                raise ValueError(f"Expected sourced claims: {question}")
            return store.add(question,response["claims"],registry,follow_latest=latest,
                             trace=response["trace"],answer=response["answer"])
        decide(0)
        decide(2)
        decide(3)
        before=run(LINKED,registry)
        decide(1)
        linked=run(LINKED,registry)
        link_id=record(LINKED,linked)
        current_q="Reconcile All India Combined headline inflation using index levels in October 2026"
        current=run(current_q,registry)
        current_id=record(current_q,current)
        multistep=run(GAP,registry)
        multi_id=record(GAP,multistep)
        August={"operation":"fact","period":"2026-08","edition":"latest:2026-09-14"}
        p=execute_plan(Plan(**August),registry)
        rolling_id=store.add("Latest published August headline as of September 14, tracking revisions",[p],registry,follow_latest=True)
        original=execute_plan(Plan("fact","2026-08",edition="provisional"),registry)
        historic_id=store.add("Original August print",[original],registry)
        revision_event={"kind":"publication","context":{"operation":"fact","period":"2026-08","edition":"final"}}
        publication=impact(store,registry,revision_event)
        revision=run("How was provisional August 2026 headline inflation revised to the final release?",registry)
        mechanism=run("Could higher crude oil prices affect headline inflation?",registry)
        if before["status"]!="partial" or linked["operation"]!="yoy" or len(multistep["claims"])!=25:
            raise ValueError("Review or multi-step integration did not execute as intended")
        same=deepcopy(multistep["claims"][0])
        same["result"]["first_minus_second"]="999.000000"
        verified_tamper=verify_record(same,registry)
        operands,_=inputs(Plan("yoy","2026-10"))
        mismatched=deepcopy(operands)
        mismatched[1]["geography"]="Tamil Nadu"
        try:
            metadata(Plan("yoy","2026-10"),mismatched)
            raise AssertionError("Mismatched operands accepted")
        except QueryError:
            metadata_block=True
        decide(0,"restore")
        event={"kind":"rule","old":rule_key(specs[1]),"new":rule_key(specs[0])}
        pending=impact(store,registry,event,revalidate=False)
        rolled_back=impact(store,registry,event)
        index={k:sorted(v) for k,v in store.reverse().items()}
        artifact={"phase2_hypothesis_trace":discovered,"phase3_refinement_reexecution":refined,"real_counterexample_and_proposal":discovery,
                  "approval_namespace":"sandbox", "before_repair":before,"after_repair":linked,"multi_step":multistep,
                  "revision":revision,"mechanism":mechanism,"dependency_index":index,
                  "rule_update_before_revalidation":pending,"rule_update":rolled_back,"publication_update":publication,
                  "investigations":{"back":link_id,"current":current_id,"contrast":multi_id,
                                    "rolling_edition":rolling_id,"original_edition":historic_id},
                  "ablations":{"metadata_guard":{"enforced_rejects":metadata_block,
                               "unguarded_arithmetic_can_run":all(o["index_centi"] is not None for o in mismatched)},
                               "verifier":{"tampered_payload_has_numbers":bool(same["result"]),"replay":verified_tamper},
                               "current_only_replay_after_restore":verify_record(linked["claims"][0],registry),
                               "historical_replay_after_restore":verify_record(linked["claims"][0],registry,mode="historical")}}
        OUT.mkdir(exist_ok=True)
        for path_in,name in ((registry.path,"sandbox_reviews.jsonl"),(store.path,"claims.jsonl")):
            dest=OUT/name
            dest.write_bytes(path_in.read_bytes())
            os.chmod(dest,0o600)
        save(OUT/"impact_demo.json",artifact)
    print("Integrated demo:",{key:CounterLike(report) for key,report in
                               (("rule",rolled_back),("publication",publication))},flush=True)


def CounterLike(report):
    from collections import Counter
    return dict(Counter(x["status"] for x in report["claims"]))


if __name__=="__main__":
    demo()
