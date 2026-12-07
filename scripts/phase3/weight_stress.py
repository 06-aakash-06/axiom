"""Post-hoc control: scale every child weight and preserve the numeric mean."""
from dataclasses import replace
from decimal import Decimal
import json

from scripts.phase3.freeze import OUT,verify
from src.axiom.scope import Policy,learn,score
from src.discovery.fixtures import save


def run():
    verify()
    def perturb(label):
        originals=[c for c in json.loads((OUT/f"scope_{label}.json").read_text())
                   if c["operation"]=="aggregate" and c["oracle"]["valid"]]
        out=[]
        for c in originals:
            out.append({**c,"id":c["id"]+":uniform_weight_scale","origin":"controlled_posthoc",
                        "numbers":{**c["numbers"],"children":[[x,str(2*Decimal(w))] for x,w in c["numbers"]["children"]]},
                        "oracle":{"valid":False,"diagnosis":"nonclosing_scaled_weights","repair":"require_weights"}})
        return originals+out

    dev,test=perturb("discovery"),perturb("evaluation")
    primary=json.loads((OUT/"policy_lock.json").read_text())["policy"]
    policy=Policy(primary["precision"],tuple(primary["guards"]),tuple(primary["exclude"]),primary["reject"])
    discovered,trace=learn(dev)
    with_guard=replace(policy,guards=(*policy.guards,"require_weights"))
    outcome={"kind":"posthoc_controlled_same_mean_different_weight_total",
           "primary_policy":score(policy,test),"weight_guard_policy":score(with_guard,test),
           "relearned_on_perturbed_development_only":score(discovered,test),
           "learning_trace":trace,
           "interpretation":"A weighted mean cannot detect uniform scaling; source-based closure remains mandatory."}
    save(OUT/"weight_stress.json",outcome)
    print({k:outcome[k]["false_accepts"] for k in ("primary_policy","weight_guard_policy","relearned_on_perturbed_development_only")})


if __name__=="__main__":
    run()
