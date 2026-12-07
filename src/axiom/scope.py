"""Counterexample-driven search over executable applicability repairs."""
from dataclasses import dataclass, replace
from fractions import Fraction as F
from time import perf_counter

from src.discovery.grammar import make

GUARDS = {
    "require_dimensions": "same_dimensions",
    "require_vintage": "same_vintage",
    "require_period": "lag_months",
    "correct_mapping": "correct_mapping",
    "require_children": "complete_children",
    "require_weights": "weight_closure",
    "require_hierarchy": "immediate_hierarchy",
}
TEMPORAL_GUARDS = frozenset(tuple(GUARDS)[:4])
HIERARCHY_GUARDS = frozenset(GUARDS) - TEMPORAL_GUARDS
DIAGNOSES = dict(zip(GUARDS, ("incompatible_dimensions","mixed_vintages","wrong_period",
     "incorrect_mapping","missing_children","inconsistent_weights","wrong_hierarchy"), strict=True))


@dataclass(frozen=True)
class Policy:
    precision: str = "hundredths"
    guards: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    reject: bool = False

    def applies(self, case):
        scope, nums = case["scope"], case["numbers"]
        if self.reject or case["stratum"] in self.exclude:
            return "excluded"
        if case["operation"] == "yoy" and any(nums.get(k) is None for k in ("prior","target","current")):
            return "missing_operand"
        relevant = TEMPORAL_GUARDS if case["operation"]=="yoy" else HIERARCHY_GUARDS
        for guard in self.guards:
            if guard not in relevant:
                continue
            key = GUARDS[guard]
            if key == "weight_closure":
                try:
                    weights = [F(w) for _,w in nums["children"]]
                except (KeyError, TypeError, ValueError):
                    return "missing_weights"
                valid = bool(weights) and min(weights)>0 and abs(sum(weights)-F(nums["parent_weight"]))<=F("0.000000001")
            else:
                valid = scope.get(key) == 12 if key == "lag_months" else scope.get(key) is True
            if not valid:
                return DIAGNOSES[guard]
        return None


def interval(nums, half):
    current, previous = F(nums["current"],100), F(nums["prior"],100)
    if previous<=half or current<=half:
        raise ValueError("nonpositive CPI operand")
    return ((current-half)/(previous+half)-1)*100, ((current+half)/(previous-half)-1)*100


def assess(policy, case):
    reason = policy.applies(case)
    if reason:
        return {"accept":False,"reason":reason}
    n=case["numbers"]
    if case["operation"] == "yoy":
        half=F("0.05") if policy.precision=="series" and case["scope"]["basis_hint"]=="linked_index_tenths" else F("0.005")
        low,high=interval(n,half)
    else:
        rows=[(F(v,100),F(w)) for v,w in n["children"]]
        denom=sum(w for _,w in rows)
        if denom<=0:
            return {"accept":False,"reason":"nonpositive_weights"}
        midpoint=sum(v*w for v,w in rows)/denom
        low,high=midpoint-F("0.005"),midpoint+F("0.005")
    target=F(n["target"],100)
    gap=max(low-target-F("0.005"),target-F("0.005")-high,0)
    return {"accept":not gap,"reason":None if not gap else "outside_rounding",
            "interval":[float(low),float(high)],"published":float(target),"gap":float(gap)}


def score(policy,cases):
    start=perf_counter()
    tp=tn=fp=fn=0
    for case in cases:
        allow=assess(policy,case)["accept"]
        valid=case["oracle"]["valid"]
        tp+=allow and valid
        tn+=not allow and not valid
        fp+=allow and not valid
        fn+=not allow and valid
    valid, invalid=tp+fn,tn+fp
    return {"n":len(cases),"valid_accepted":tp,"valid_total":valid,"invalid_rejected":tn,
            "invalid_total":invalid,"false_accepts":fp,"incorrect_abstentions":fn,
            "valid_acceptance_rate":tp/valid if valid else None,
            "invalid_rejection_rate":tn/invalid if invalid else None,
            "false_acceptance_rate":fp/invalid if invalid else None,
            "incorrect_abstention_rate":fn/valid if valid else None,
            "coverage":(tp+fp)/len(cases) if cases else 0,
            "predicate_count":len(policy.guards)+len(policy.exclude)+int(policy.reject),
            "seconds":perf_counter()-start}


def candidates(policy, case, outcome):
    """Generate repairs from observed metadata violations and measured residuals."""
    violations=[g for g in GUARDS if g not in policy.guards
                and replace(policy,guards=(g,)).applies(case)==DIAGNOSES[g]]
    yield from ((guard,replace(policy,guards=tuple(sorted((*policy.guards,guard))))) for guard in violations)
    if outcome["reason"]=="outside_rounding" and case["scope"].get("basis_hint")=="linked_index_tenths":
        if policy.precision!="series":
            yield "precision_by_series",replace(policy,precision="series")
        if case["stratum"] not in policy.exclude:
            yield "exclude_stratum",replace(policy,exclude=tuple(sorted((*policy.exclude,case["stratum"]))))


def rank(scorecard, policy):
    # Coverage is explicit. Blocking all fails the acceptance objective.
    return (3*scorecard["false_accepts"]+scorecard["incorrect_abstentions"],
            scorecard["incorrect_abstentions"],scorecard["predicate_count"],policy.precision!="series")


def learn(cases):
    policy=Policy()
    steps=[]
    for _ in range(len(GUARDS)+2):
        before=score(policy,cases)
        options={}
        for case in cases:
            finding=assess(policy,case)
            if finding["accept"]==case["oracle"]["valid"]:
                continue
            for name,proposal in candidates(policy,case,finding):
                options.setdefault((name,proposal),{"id":case["id"],"source_ids":case["source_ids"],"result":finding})
        if not options:
            break
        entries=[(name,p,score(p,cases),e) for (name,p),e in options.items()]
        entries.append(("reject_rule",Policy(reject=True),score(Policy(reject=True),cases),{}))
        name,next_policy,after,counter=min(entries,key=lambda x: (rank(x[2],x[1]),x[0]))
        if rank(after,next_policy)>=rank(before,policy):
            break
        steps.append({"repair":name,"before":before,"after":after,"counterexample":counter,
                      "tested":[{"id":n,"score":s} for n,_,s,_ in entries]})
        policy=next_policy
        if policy.reject:
            break
    return policy,steps


def expressions():
    return {k:c.expr.export() for k,c in (("yoy",make("relative",12,100)),("aggregate",make("weighted_mean")))}


def adjudicate(case):
    """Independent expected labels live in fixtures. This diagnoses from inputs only."""
    baseline=assess(Policy(),case)
    options=list(candidates(Policy(),case,baseline))
    guard=next((name for name,_ in options if name in GUARDS),None)
    if guard:
        return DIAGNOSES[guard],guard
    if baseline["reason"]=="missing_operand":
        return "missing_operand","require_operand"
    if any(name=="precision_by_series" and assess(p,case)["accept"] for name,p in options):
        return "publication_precision","precision_by_series"
    return "no_supported_repair","reject_rule"


def test_repair(case, repair):
    if repair=="precision_by_series":
        return assess(Policy(precision="series"),case)
    if repair=="require_operand":
        return assess(Policy(),case)
    if repair=="correct_mapping":
        nums=case["numbers"]
        if not case["scope"].get("verified_alternate_exists") or nums.get("alternate_target") is None:
            return {"accept":False,"reason":"mapping_evidence_missing"}
        return assess(Policy(guards=("correct_mapping",)),{**case,"scope":{**case["scope"],"correct_mapping":True},
                        "numbers":{**nums,"target":nums["alternate_target"]}})
    if repair in GUARDS:
        return assess(Policy(guards=(repair,)),case)
    return {"accept":False,"reason":"rule_rejected"}
