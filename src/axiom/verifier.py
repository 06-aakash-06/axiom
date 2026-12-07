"""Independent source and arithmetic replay of the Axiom evidence record."""
from decimal import Decimal,localcontext
from fractions import Fraction as F
import json

from src.axiom.data import Plan,QueryError,catalogue,checked_bytes,inputs,shift
from src.axiom.registry import RegistryError,rule_key
from src.axiom.contracts import metadata,snapshot_digest
from src.releases import vintages

KNOWN_BUILTINS={"fact":("official-observation@1","published value"),
                "revision":("official-release-comparison@1","final published value minus provisional published value")}


def fit(x):
    with localcontext() as ctx:
        ctx.prec=32
        return str((Decimal(x.numerator)/Decimal(x.denominator)).quantize(Decimal("0.000001")))


def published(row,measure):
    n=row["index_centi" if measure=="index" else "yoy_centi"]
    if n is None:
        raise QueryError("Published operand is null.")
    return F(n,100)


def raw_check(ref,cache):
    source=ref["source"]
    if ref["kind"]=="edition":
        checked_bytes(source)
        name=source["path"].rsplit("/",1)[-1]
        if name not in cache:
            cache[name]=list(vintages(only=name))
        candidate=[x for x in cache[name] if "|".join([x[0],x[1],x[3],x[4],x[5]])==ref["id"]]
        if len(candidate)!=1:
            raise QueryError("As-issued source row cannot be replayed.")
        x=candidate[0]
        if (x[2]!=ref["status"] or x[9]!=source["page"] or
                F(x[6])*100!=ref["index_centi"] or F(x[7])*100!=ref["yoy_centi"]):
            raise QueryError("Edition differs from source publication.")
        return
    path=source["path"]
    if path not in cache:
        cache[path]=json.loads(checked_bytes(source))["data"]
    raw=cache[path][source["row"]-1]
    if (raw["state"]!=ref["geography"] or raw["sector"]!=ref["sector"] or
            (raw["code"] or "GENERAL")!=ref["category"] or raw["series"]!=ref["series"] or
            int(raw["base_year"])!=ref["base_year"] or raw["weight"]!=ref["weight"] or
            f"{raw['year']}-{int(raw['month_code']):02}"!=ref["period"]):
        raise QueryError("API row dimensions differ.")
    for key,field in (("index","index_centi"),("inflation","yoy_centi")):
        number=raw[key]
        if (None if number is None or number=="" else F(number)*100)!=ref[field]:
            raise QueryError("API raw operand differs.")


def group_contribution(operands,code,period):
    cohorts=[]
    for t,window in ((period,operands[:13]),(shift(period,-12),operands[13:])):
        if len(window)!=13 or window[0]["category"]!="GENERAL" or any(r["period"]!=t for r in window):
            raise QueryError("Invalid contribution period or incomplete partition.")
        children={r["category"]:r for r in window[1:]}
        if len(children)!=12:
            raise QueryError("Child partition must be disjoint.")
        shares={k:F(r["weight"]) for k,r in children.items()}
        if min(shares.values())<=0 or abs(sum(shares.values())-F(window[0]["weight"]))>F("0.000000001"):
            raise QueryError("Child weights do not close.")
        cohorts.append((children,shares))
    (current,weights),(prior,old_weights)=cohorts
    if weights!=old_weights:
        raise QueryError("Weights changed between periods.")
    lags={k:published(r,"index") for k,r in prior.items()}
    prior_total=sum(weights[k]*lags[k] for k in lags)
    if prior_total<=0 or lags[code]<=0:
        raise QueryError("Nonpositive contribution denominator.")
    effective_share=weights[code]*lags[code]/prior_total
    return effective_share*(published(current[code],"index")/lags[code]-1)*100


def independently_calculate(p,rows,spec):
    if p.operation=="fact":
        return {"published":fit(published(rows[0],p.measure))}
    if p.operation=="revision":
        if [r["status"] for r in rows]!=["provisional","final"] or rows[0]["vintage"]>=rows[1]["vintage"]:
            raise QueryError("Review needs an older provisional and later final edition.")
        a,b=[published(r,p.measure) for r in rows]
        return {"provisional":fit(a),"final":fit(b),"final_minus_provisional":fit(b-a)}
    if p.operation=="comparison":
        a,b=[published(r,"yoy") for r in rows]
        return {"first":fit(a),"second":fit(b),"first_minus_second":fit(a-b)}
    if p.operation=="yoy":
        if p.series=="Back" and p.period in spec["unsupported_back_periods"]:
            raise QueryError("Reviewed rule lacks compatible vintage evidence for this Back period.")
        if spec["policy"]["reject"] or p.series in spec["policy"]["exclude"] or rows[1]["period"]!=shift(p.period,-12):
            raise QueryError("Reviewed rule scope or lag does not match.")
        a,b=[published(r,"index") for r in rows]
        rate=published(rows[0],"yoy")
        h=F(1,20) if p.series=="Back" and spec["policy"]["precision"]=="series" else F(1,200)
        if min(a,b)<=h:
            raise QueryError("Nonpositive index operand.")
        lo,hi=100*(a-b-2*h)/(b+h),100*(a-b+2*h)/(b-h)
        if rate+F(1,200)<lo or rate-F(1,200)>hi:
            raise QueryError("Published rate disagrees with the validated rounding envelope.")
        return {"published":fit(rate),"approximate_from_indices":fit((a-b)*100/b),
                "rounding_envelope":[fit(lo),fit(hi)]}
    a=group_contribution(rows[:26],p.category,p.period)
    if p.operation=="contribution":
        return {"contribution":fit(a)}
    b=group_contribution(rows[26:],p.category,shift(p.period,-1))
    return {"current_contribution":fit(a),"previous_contribution":fit(b),"change_in_contribution":fit(a-b)}


def verify_record(record,registry, *, allow_experimental=False, mode="current"):
    if mode not in ("current","historical"):
        raise ValueError("Unknown replay mode")
    try:
        version=record["schema_version"]
        if version not in (1,2):
            raise QueryError("Unknown evidence schema.")
        if version==2 and record["snapshot_sha256"]!=snapshot_digest():
            raise QueryError("Pinned fact store does not match this evidence record.")
        claim=record["claim"]
        unit=claim["unit"]
        args={k:v for k,v in claim.items() if k not in ("unit","base_year","difference_unit")}
        p=Plan(**args)
        expected_unit=("index_point" if p.measure=="index" else "percentage_point" if p.operation in
                       ("contribution","contribution_change","comparison") else "percent_yoy")
        if (claim["base_year"]!=2024 or unit!=expected_unit
            or claim.get("difference_unit")!=({"index":"index_point","yoy":"percentage_point"}[p.measure]
                                             if p.operation=="revision" else None)):
            raise QueryError("Measure or units were altered.")
        rows,docs=inputs(p)
        if record["operands"]!=rows:
            raise QueryError("Missing, changed or reordered operands.")

        kind="contribution" if p.operation.startswith("contribution") else p.operation
        spec=None
        supplied=record["rule"]
        if kind in KNOWN_BUILTINS:
            key,expr=KNOWN_BUILTINS[kind]
            active={"key":key,"mode":"publisher_passthrough","expression":expr}
        else:
            experimental=supplied["mode"]=="experimental"
            if experimental and not allow_experimental:
                raise QueryError("Experimental rule replay requires explicit opt-in.")
            if mode=="historical":
                if experimental:
                    raise QueryError("Experimental records have no historical approval event.")
                spec,auth=registry.historical(kind,supplied["event"])
            else:
                spec,auth=registry.resolve(kind,experimental=experimental)
            if spec["snapshot_sha256"]!=snapshot_digest():
                raise QueryError("Rule dataset digest mismatch.")
            active={"key":rule_key(spec),"expression":spec["expression"],**auth}
            docs.extend(spec["evidence"])
        metadata(p,rows,spec)
        if supplied!=active:
            raise QueryError("Rule version or approval decision does not match the selected review context.")
        docs=list({(d["path"],d.get("page")):d for d in docs}.values())
        if record["documents"]!=docs:
            raise QueryError("Required source or method evidence missing or changed.")
        for doc in docs:
            checked_bytes(doc)
        expected_app={"status":"passed","snapshot_rule":active["key"],"operands":len(rows),
                      "publication_bases":list(dict.fromkeys(r["vintage_kind"] for r in rows))}
        if record["applicability"]!=expected_app:
            raise QueryError("Applicability witness was altered.")
        cache={}
        for row in rows:
            raw_check(row,cache)
        if record["result"]!=independently_calculate(p,rows,spec):
            raise QueryError("Numerical claim fails independent replay.")
        return {"verified":True,"source_operands":len(rows),"verification_mode":active["mode"],
                **({"replay":"historical"} if mode=="historical" else {})}
    except (ValueError,RegistryError,TypeError,KeyError,IndexError,OSError,ZeroDivisionError) as error:
        return {"verified":False,"error":str(error)}


def verify_composition(payload,registry,*,mode="current",component_verdicts=None):
    """Replay the displayed decomposition, including the separately reported residual."""
    try:
        if payload["composition"]["operation"]!="sum_of_verified_division_differences":
            raise QueryError("Unknown investigation composition.")
        claims=payload["claims"]
        if len(claims)!=25:
            raise QueryError("Expected one contrast and two complete division partitions.")
        verdicts=component_verdicts if component_verdicts is not None else [
            verify_record(c,registry,mode=mode) for c in claims]
        if len(verdicts)!=len(claims) or not all(v["verified"] for v in verdicts):
            raise QueryError("A composition component failed independent replay.")
        contrast=claims[0]
        if contrast["claim"]["operation"]!="comparison" or contrast["claim"]["category"]!="GENERAL":
            raise QueryError("Composition requires a headline contrast.")
        terms={}
        components=[{},{}]
        labels={code:label for code,label,level in catalogue()["categories"] if level=="division"}
        for c in claims[1:]:
            p=c["claim"]
            side=next((i for i,o in enumerate(contrast["operands"])
                       if all(p[k]==o[k] for k in ("base_year","period","geography","sector","series"))),None)
            if side is None or p["operation"]!="contribution":
                raise QueryError("Contribution scope differs from the headline contrast.")
            child=next(o for o in c["operands"] if o["category"]==p["category"])
            if child["category"] in components[side]:
                raise QueryError("Duplicate division contribution on one side.")
            components[side][child["category"]]=(labels[child["category"]],Decimal(c["result"]["contribution"]))
        if len(components[0])!=12 or components[0].keys()!=components[1].keys():
            raise QueryError("Composition does not cover a matched division partition.")
        for code,(label,a) in components[0].items():
            second_label,b=components[1][code]
            if label!=second_label or label in terms:
                raise QueryError("Division labels do not match.")
            terms[label]=a-b
        presented=payload["answer"]
        displayed=presented["division_terms"]
        if len(displayed)!=12 or {p["category"]:Decimal(str(p["approximate_pp"])) for p in displayed}!=terms:
            raise QueryError("Displayed term differs from replayed components.")
        gap=Decimal(contrast["result"]["first_minus_second"])
        total=sum(terms.values())
        for key,value in (("headline_gap_pp",gap),("sum_pp",total),("rounding_residual_pp",gap-total)):
            if Decimal(str(presented[key]))!=value:
                raise QueryError("Displayed decomposition or residual differs.")
        return {"verified":True,"components":len(claims),"replay":mode}
    except (ValueError,TypeError,KeyError,StopIteration,ArithmeticError) as error:
        return {"verified":False,"error":str(error)}
