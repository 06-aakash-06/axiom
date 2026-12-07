"""Deterministic statistical planner execution and replayable claims."""
from dataclasses import asdict
from decimal import Decimal as D

from src.axiom.data import QueryError, inputs
from src.axiom.registry import rule_key
from src.axiom.scope import Policy,assess
from src.axiom.contracts import metadata,snapshot_digest

BUILTINS={"fact":"official-observation@1","revision":"official-release-comparison@1"}
FORMULAS={"fact":"published value", "revision":"final published value minus provisional published value"}
LIMITS={
    "fact":"This is the published statistic for the pinned source.",
    "revision":"Both values are as issued in the cited archived editions.",
    "comparison":"Difference between two published YoY rates. The output is in percentage points.",
    "yoy":"Approximate calculation from printed indices. The published rate is authoritative.",
    "contribution":"Approximate contribution to the level of YoY inflation, using published rounded indices.",
    "contribution_change":"Change between two contributions to YoY inflation. Each month uses its own year-ago denominator.",
}


def fmt(number):
    return str(D(number).quantize(D("0.000001")))


def operation_rule(plan):
    return "contribution" if plan.operation.startswith("contribution") else plan.operation


def rule_info(plan,registry,experimental):
    kind=operation_rule(plan)
    if kind in BUILTINS:
        return {"key":BUILTINS[kind],"mode":"publisher_passthrough","expression":FORMULAS[kind]},None
    spec,auth=registry.resolve(kind,experimental=experimental)
    if spec["snapshot_sha256"]!=snapshot_digest():
        raise QueryError("The reviewed rule belongs to a different data snapshot.")
    return {"key":rule_key(spec),"expression":spec["expression"],**auth},spec


def policy_from(spec):
    raw=spec["policy"]
    return Policy(precision=raw["precision"],guards=tuple(raw["guards"]),exclude=tuple(raw["exclude"]),
                  reject=raw["reject"])


def value(row,measure):
    num=row["index_centi" if measure=="index" else "yoy_centi"]
    if num is None:
        raise QueryError("That measure is unavailable in the pinned source.")
    return D(num)/100


def division_pair(part,category):
    present,lag=part[:13],part[13:]
    by_code=[{x["category"]:x for x in group[1:]} for group in (present,lag)]
    if len(part)!=26 or any(len(group)!=12 for group in by_code) or set(by_code[0])!=set(by_code[1]):
        raise QueryError("Both periods need exactly the same twelve divisions.")
    if any(o.get("weight") is None for o in part):
        raise QueryError("A hierarchy operand lacks a weight.")
    weights={code:D(row["weight"]) for code,row in by_code[0].items()}
    if any(w<=0 or w!=D(by_code[1][code]["weight"]) for code,w in weights.items()):
        raise QueryError("Contribution requires positive, unchanged weights.")
    if any(abs(sum(weights.values())-D(group[0]["weight"]))>D("0.000000001") for group in (present,lag)):
        raise QueryError("Division weights do not close to the published parent.")
    denominator=sum(w*value(by_code[1][code],"index") for code,w in weights.items())
    if denominator<=0:
        raise QueryError("The year-ago weighted index denominator must be positive.")
    contribution=100*weights[category]*(value(by_code[0][category],"index")-value(by_code[1][category],"index"))/denominator
    return contribution


def compute(p,rows,spec):
    op=p.operation
    scope=metadata(p,rows,spec)
    if op=="fact":
        return {"published":fmt(value(rows[0],p.measure))}
    if op=="revision":
        before,after=(value(x,p.measure) for x in rows)
        return {"provisional":fmt(before),"final":fmt(after),"final_minus_provisional":fmt(after-before)}
    if op=="comparison":
        a,b=(value(o,"yoy") for o in rows)
        return {"first":fmt(a),"second":fmt(b),"first_minus_second":fmt(a-b)}
    if op=="yoy":
        if p.series=="Back" and p.period in spec["unsupported_back_periods"]:
            raise QueryError("This Back period lacks an independently matched legacy rate; use the published Back observation.")
        present,lag=rows
        curr,prior=value(present,"index"),value(lag,"index")
        case={"operation":"yoy","stratum":p.series,"scope":scope,
              "numbers":{"current":present["index_centi"],"prior":lag["index_centi"],"target":present["yoy_centi"]}}
        outcome=assess(policy_from(spec),case)
        if not outcome["accept"]:
            raise QueryError(f"Reviewed annual reconciliation did not apply: {outcome['reason']}.")
        return {"published":fmt(value(present,"yoy")),"approximate_from_indices":fmt(100*(curr/prior-1)),
                "rounding_envelope":[fmt(x) for x in outcome["interval"]]}
    contribution=division_pair(rows[:26],p.category)
    if op=="contribution":
        return {"contribution":fmt(contribution)}
    previous=division_pair(rows[26:],p.category)
    return {"current_contribution":fmt(contribution),"previous_contribution":fmt(previous),
            "change_in_contribution":fmt(contribution-previous)}


def claim_metadata(p):
    unit=("index_point" if p.measure=="index" else "percentage_point" if p.operation in
         ("comparison","contribution","contribution_change") else "percent_yoy")
    args={k:v for k,v in asdict(p).items() if v is not None or k=="comparison_period"}
    return {**args,"base_year":2024,"unit":unit,
            **({"difference_unit":"index_point" if p.measure=="index" else "percentage_point"}
               if p.operation=="revision" else {})}


def execute_plan(plan,registry, *, experimental=False):
    rule,spec=rule_info(plan,registry,experimental)
    operands,documents=inputs(plan)
    if spec:
        documents.extend(spec["evidence"])
    documents=list({(d["path"],d.get("page")):d for d in documents}.values())
    result=compute(plan,operands,spec)
    return {"schema_version":2,"snapshot_sha256":snapshot_digest(),"claim":claim_metadata(plan),"rule":rule,"operands":operands,
            "documents":documents,"result":result,"applicability":{"status":"passed","snapshot_rule":rule["key"],
             "operands":len(operands),"publication_bases":list(dict.fromkeys(o["vintage_kind"] for o in operands))},
            "precision_limitation":LIMITS[plan.operation],"verification":"pending"}
