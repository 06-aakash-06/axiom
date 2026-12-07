"""Evaluate frozen scope policies and build reviewable proposal artefacts."""
from dataclasses import asdict
from collections import defaultdict
import json

from scripts.phase3.freeze import OUT, verify
from src.axiom.scope import GUARDS, Policy, assess, expressions, learn, score
from src.discovery.fixtures import ROOT, save
from src.discovery.grammar import make
from src.discovery.expressions import execute
from src.discovery.fixtures import Case
from src.sources import RAW


def official_ref(file):
    folder=RAW/"publications"/file
    meta=json.loads(folder.with_name(file+".http.json").read_text())
    return {"path":str(folder.relative_to(ROOT)),"sha256":meta["sha256"],"url":meta["source_url"]}


def build():
    manifest=verify()
    dev,test=[json.loads((OUT/f"scope_{s}.json").read_text()) for s in ("discovery","evaluation")]
    chosen,steps=learn(dev)
    save(OUT/"policy_lock.json",{"policy":asdict(chosen),"steps":steps})
    baselines={"broad":Policy(),"static_current_only":Policy(guards=tuple(GUARDS),exclude=("Back",)),
               "exclude_failed_stratum":Policy(exclude=("Back",)),
               "static_precision_aware":Policy(guards=tuple(GUARDS),precision="series"),"learned":chosen}
    by_origin=defaultdict(list)
    for c in test:
        by_origin[c["origin"]].append(c)
    results={key:{"policy":asdict(policy),"discovery":score(policy,dev),"evaluation":score(policy,test),
                  "evaluation_strata":{name:score(policy,rows) for name,rows in by_origin.items()}}
             for key,policy in baselines.items()}
    discrepancies=[]
    interval_check={"cases":0,"phase2_and_exact_disagreements":0}
    formula=make("relative",12,100).expr
    for case in [*dev,*test]:
        if case["operation"]!="yoy" or case["origin"] not in ("official","official_back_replay"):
            continue
        for precision in ("hundredths","series"):
            if case["origin"]=="official" and precision=="series":
                continue
            half=.05 if precision=="series" else .005
            n=case["numbers"]
            inputs=Case(case["id"],n["current"]/100,n["target"]/100,{12:n["prior"]/100},(),
                        half,.005,case["stratum"],{})
            p=execute(formula,inputs)
            f=p.low<=inputs.y+.005+1e-10 and p.high>=inputs.y-.005-1e-10
            exact=assess(Policy(precision=precision),case)["accept"]
            interval_check["cases"]+=1
            if f!=exact:
                interval_check["phase2_and_exact_disagreements"]+=1
                discrepancies.append(case["id"])
    # Documentary bridge independently matches the published Back values from the legacy API.
    audit=json.loads((ROOT/"data/processed/quality.json").read_text())["legacy_bridge_test"]
    payload={"evaluation":results,"precision_check":interval_check,"disagreements":discrepancies,
             "legacy_bridge_phase1_evidence":audit,"snapshot_sha256":manifest["hashes"]["data/processed/cpi.sqlite"]}
    save(OUT/"scope_results.json",payload)
    old=json.loads((ROOT/"artifacts/phase2/ontology_overlay.json").read_text())
    prior=next(r for r in old["rules"] if r["id"]=="axiom:cpi-rate-reconciliation" and r["version"]==2)
    def proposal(ident,version,operation,policy,formula,evidence,old_ref=None):
        concepts={
          "yoy":(["index","index_lag_12","published_yoy"],"percent_yoy"),
          "contribution":(["child_index","lagged_child_index","fixed_weight","parent_partition"],"percentage_point"),
          "comparison":(["published_yoy", "prior_published_yoy"],"percentage_point"),
        }
        inputs,unit=concepts[operation]
        return {"id":ident,"version":version,"operation":operation,"expression":formula,
           "types":{"inputs":inputs,"output":unit},"required_metadata":["series","base_year","period","geography","sector","category","vintage"],
           "policy":asdict(policy),"source_defined_constraints":["compatible statistical context",
              "preserve the release basis and published measures",
              "closed fixed positive weight partition for contributions"],
           "precision_evidence":"Current at 0.01; linked levels empirically at 0.1; rates at 0.01. Linked validation is reconciliation only.",
           "evidence":evidence,
           "unsupported_back_periods":sorted({r["period"] for r in audit["rate_differences"]})
                                      if operation=="yoy" else [],
           "validation":{k:v for k,v in results["learned"]["evaluation"].items() if k!="seconds"}
                        if operation=="yoy" and version==3 else None,
           "known_counterexamples":"artifacts/phase3/policy_lock.json","supersedes_if_approved":old_ref,
           "status":"proposed","approval":"pending","snapshot_sha256":payload["snapshot_sha256"]}
    references=[official_ref(f) for f in ("launch.pdf","october.pdf","pandemic_2020.pdf")]
    specs=[
       proposal(prior["id"],2,"yoy",Policy(precision="hundredths",guards=tuple(GUARDS),exclude=("Back",)),
                expressions()["yoy"],references),
       proposal(prior["id"],3,"yoy",chosen,expressions()["yoy"],references,prior["id"]+"@2"),
       proposal("axiom:cpi-division-contribution",1,"contribution",Policy(guards=("require_children","require_weights","require_hierarchy")),
                {"formula":"100 * w_i * (I_i,t - I_i,t-12) / sum_j(w_j * I_j,t-12)","change":"subtract adjacent month contributions"},
                [official_ref(f) for f in ("methodology.pdf","october.pdf","weights.xlsx")]),
       proposal("axiom:cpi-yoy-comparison",1,"comparison",Policy(guards=("require_dimensions","require_vintage")),
                {"formula":"published YoY percent A minus published YoY percent B"},
                [official_ref("launch.pdf"),official_ref("october.pdf")]),
    ]
    save(OUT/"proposals.json",specs)
    print({method:{k:m["evaluation"][k] for k in ("valid_accepted","valid_total","false_accepts","incorrect_abstentions")}
           for method,m in results.items()})


if __name__=="__main__":
    build()
