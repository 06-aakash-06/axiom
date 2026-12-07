"""Bounded, capability-aware investigation. The language model never supplies numbers."""
import calendar
from contextlib import closing
from fractions import Fraction
import json
import re

from src.axiom.capabilities import TOOLS, describe
from src.axiom.data import Plan, QueryError, catalogue, checked_bytes, dates_in, inputs, publication
from src.axiom.graph import rule_graph, traverse
from src.axiom.registry import RegistryError, rule_key
from src.axiom.runtime import execute_plan
from src.axiom.verifier import verify_composition, verify_record
from src.discovery.fixtures import connect

MONTHS=tuple(x.lower() for x in calendar.month_name if x)
SECTORS=("Rural","Urban","Combined")
MONTH_PATTERN=r"\b(?:"+"|".join(MONTHS)+r")\b"


def hits(text,values):
    pairs=[]
    for value in values:
        found=re.search(r"\b"+re.escape(value.casefold())+r"\b",text)
        if found:
            pairs.append((found.start(),value))
    return [y for _,y in sorted(pairs)]


def harmonize(text,anchor_year=None):
    explicit=dates_in(text)
    if not explicit and anchor_year is None:
        return explicit
    year=explicit[-1][:4] if explicit else str(anchor_year)
    if len({p[:4] for p in explicit})>1:
        return explicit
    return dates_in(re.sub(r"("+MONTH_PATTERN+r")(?!\s*,?\s*20\d{2})",lambda m:f"{m[1]} {year}",text))


def understand(question,anchor_year=None):
    """Lexical proposals remain visible and testable; model picks among typed actions."""
    text=" ".join(question.casefold().replace("–","-").split())
    cat=catalogue()
    geos=hits(text,cat["geographies"])
    if re.search(r"\b(india|national|nationwide|countrywide)\b",text) and "All India" not in geos:
        geos.append("All India")
    sectors=hits(text,SECTORS)
    periods=harmonize(text,anchor_year)
    if len(periods)==2 and re.search(r"\b(from|between) [a-z]+.*\b(to|and)\b",text):
        # Chronological delta is the later observation less the earlier.
        temporal_delta=True
    else:
        temporal_delta=False
    matches=[(code,label,level) for code,label,level in cat["categories"]
             if len(label)>2 and hits(text,[label])]
    matches.sort(key=lambda r:-len(r[1]))
    category=matches[0][0] if matches else "GENERAL"
    if re.search(r"\bgroup food\b",text):
        category="01.1"
    cfpi=bool(re.search(r"\b(cfpi|(?:official )?food inflation|official food inflation rate)\b",text))
    revision=bool(re.search(r"\b(revised|revision|finalis(?:ed|ation)|finaliz(?:ed|ation)|first print|first published)\b",text)
                  or ("provisional" in text and "final" in text))
    source_edition="provisional" if re.search(r"\b(provisional|first published|as first issued)\b",text) else (
        "final" if "final" in text else None)
    if cfpi and category=="GENERAL":
        category="CFPI"
    series="Back" if re.search(r"\b(back|linked)\b",text) else "Current"
    index=bool(re.search(r"\b(index|index points)\b",text))
    rate=bool(re.search(r"\b(inflation|yoy|year.on.year|rate|percentage.points?)\b",text))
    if "linked cpi history" in text or (not rate and re.search(r"\b(?:general|headline) cpi\b", text)):
        index=True
    measure="index" if index and not rate else "yoy"
    varied=len(geos)>1 or len(sectors)>1 or len(periods)>1
    options={}
    def offer(name,**args):
        options[name]=args
    unsafe=None
    prompt=None
    missing=None
    if re.search(r"\b(wpi|iip|gdp)\b",text) and not re.search(r"\b(prove|caus|caused)\w*\b",text):
        missing="That supporting series is outside this integrated CPI data adapter."
    elif (re.search(r"\b(?:base(?:\s+year)?[ -]+(?:2010|2012)|(?:2010|2012)[ -]+base)\b",text)):
        unsafe="Cross-base subtraction needs a separately documented series bridge."
    elif re.search(r"\b(chennai|district|city.level)\b",text):
        unsafe="The pinned CPI catalogue has national and state/UT scopes; no city-level series is available."
    elif re.search(r"\b(predict|forecast|exact december|will a permanent)\b",text):
        unsafe="A future official observation or a validated forecast is required."
    elif re.search(r"more expensive|cost.of.living ranking|mean prices rose",text):
        unsafe="A CPI index measures change relative to a base, not a cross-area price level or the current inflation rate."
    elif re.search(r"\b(can we add|prove freight)\b",text):
        unsafe="The proposed operation or causal inference is unsupported. Use a disjoint weighted partition for accounting, and identified evidence for causal claims."
    elif re.search(r"\b(crude|oil.price|oil add)\b",text):
        offer("mechanism",claim_effect=bool(re.search(r"how much .*caused|what .*causal effect|causal share",text)))
    elif re.search(r"\b(?:monthly inflation|inflation rose)\b", text) and not re.search(r"yoy|year.on.year|mom|month.on.month", text):
        prompt="Do you mean month-on-month price change or the change in the published YoY rate?"
    elif re.search(r"reproduc\w* from .*rural and urban indic|next release (?:due|date)", text):
        missing="This request needs a documented geographic weighting or release calendar capability."
    elif "core inflation" in text:
        prompt="Which explicitly defined core basket, publisher and reference month do you mean?"
    elif "ancestors" in text and matches:
        offer("concept",code=category)
    elif not periods:
        prompt="Which reference month, year and statistical scope should I use?"
    elif re.search(r"cannot|unsupported|scope of the rule",text):
        offer("rule",operation="yoy" if series=="Back" else "contribution")
    elif re.search(r"\bmom\b|month.on.month",text) and "contribution" not in text:
        missing="A reviewed month-on-month price-change capability is not available."
    else:
        # Base year is a property of this data adapter, not an inferred label.
        geo=geos[0] if geos else "All India"
        sector=sectors[0] if sectors else "Combined"
        common=dict(period=periods[0],geography=geo,sector=sector,category=category,series=series,measure=measure)
        if len(geos)>2 or len(periods)>2 or (len(geos)>1 and len(sectors)>1):
            prompt="Choose two scopes that differ in only one statistical dimension."
        elif ("contribution" in text or "contribute" in text) and category!="GENERAL":
            change=bool(re.search(r"\b(change|month.to.month|acceleration)\b",text))
            if len(periods)==2:
                from src.axiom.data import shift
                latest=max(periods)
                if not change or min(periods)!=shift(latest,-1):
                    prompt="Contribution change supports two adjacent months."
                common["period"]=latest
            offer("contribution_change" if change else "contribution",**{**common,"measure":"yoy"})
        elif ("which divisions" in text or "decompose" in text) and (len(geos)==2 or len(sectors)==2) and len(periods)==1:
            other=dict(other_geography=geos[1]) if len(geos)==2 else dict(other_sector=sectors[1])
            offer("partition_gap",**{**common,"category":"GENERAL","measure":"yoy"},comparison_period=periods[0],**other)
            offer("contrast",**{**common,"category":"GENERAL","measure":"yoy"},comparison_period=periods[0],**other)
        elif revision:
            offer("revision",**common,include_index=bool(re.search(r"finalis|finaliz|index",text)))
            offer("availability",**common)
        elif cfpi and (category in ("01","01.1") or "beside" in text or "side by side" in text):
            offer("food_pair",**{**common,"category":"01.1" if category=="01.1" else "01"},
                  values_both=bool(re.search(r"display precision|side by side",text)))
        elif "contribution" in text:
            prompt="Which CPI division’s contribution should I analyse?"
        elif len(sectors)>1 and not re.search(r"by how much|higher|lower|difference|exceed|compare",text):
            offer("sectors",**common,sectors=sectors,values_both=index and rate)
        elif varied:
            if sum((len(geos)>1,len(sectors)>1,len(periods)>1))!=1:
                prompt="Which single dimension should vary in the comparison?"
            elif measure=="index":
                missing="The reviewed comparison capability returns a YoY percentage-point contrast."
            else:
                other={}
                if len(geos)>1:
                    other["other_geography"]=geos[1]
                elif len(sectors)>1:
                    other["other_sector"]=sectors[1]
                second=periods[1] if len(periods)>1 else periods[0]
                if temporal_delta and len(periods)>1:
                    common["period"],second=max(periods),min(periods)
                offer("contrast",**common,comparison_period=second,**other)
                if len(sectors)>1:
                    offer("sectors",**common,sectors=sectors,values_both=False)
        elif re.search(r"reconcile|recompute|verify.*linked|published index levels|ratio of linked",text):
            offer("yoy",**{**common,"measure":"yoy"})
            offer("fact",**{**common,"measure":"yoy"})
        elif re.search(r"scheduled|next release|reproduced from|expenditure share|2026 cpi final on",text):
            missing="This request needs a release-calendar or weight/sector interpretation capability beyond the current planner."
        elif not (rate or index):
            prompt="Do you want the price index or the published YoY inflation rate?"
        elif index and rate:
            prompt="Choose an index level or inflation rate, or ask for an explicit reconciliation."
        else:
            offer("fact",**common,edition=source_edition)
            if source_edition:
                offer("availability",**common)
    return options,unsafe,prompt,missing


def _claim(plan,registry):
    result=execute_plan(plan,registry)
    verdict=verify_record(result,registry)
    if not verdict["verified"]:
        raise QueryError(verdict["error"])
    result["verification"]=verdict
    return result


def execute(name,args,registry):
    series=args.get("series","Current")
    descriptor=describe(registry,name,series)
    if not descriptor["available"]:
        raise QueryError("Capability unavailable: "+"; ".join(descriptor["blocked_because"]))
    if name=="mechanism":
        g=traverse("crude_oil","headline_inflation")
        for step in g["path"]:
            for doc in step["evidence"]:
                checked_bytes(doc)
        return {"status":"abstained" if args["claim_effect"] else "answered",
                "answer":"Crude can affect fuel costs and downstream prices. The evidence supports a mechanism; no event-specific effect is identified.",
                "graph":g,"claims":[]}
    if name=="concept":
        with closing(connect()) as db:
            path=[]
            code=args["code"]
            while code:
                row=db.execute("SELECT label,parent_code FROM category WHERE code=?",(code,)).fetchone()
                if not row or row[0] in path:
                    raise QueryError("Category lineage cannot be resolved.")
                path.append(row[0]);code=row[1]
        return {"status":"answered","answer":list(reversed(path)),
                "sources":[publication("methodology.pdf",60)],"claims":[]}
    if name=="availability":
        presence={}
        for edition in ("provisional","final"):
            try:
                rows,_=inputs(Plan("fact",**args,edition=edition))
                presence[edition]=rows[0]["vintage"]
            except QueryError:
                presence[edition]=None
        return {"status":"partial" if any(presence.values()) else "abstained",
                "answer":"Available as-issued publication dates.", "available_editions":presence,"claims":[]}
    if name=="rule":
        try:
            spec,_=registry.resolve(args["operation"])
            for doc in spec["evidence"]:
                checked_bytes(doc)
            graph=rule_graph(registry)
            key=rule_key(spec)
            return {"status":"answered","answer":key,"scope":spec["policy"],
                    "evidence_path":[edge for edge in graph["edges"] if edge[0]==key],
                    "prior":spec["supersedes_if_approved"],"sources":spec["evidence"],
                    "counterexamples":spec["known_counterexamples"],"claims":[]}
        except RegistryError as error:
            return {"status":"abstained","answer":str(error),"claims":[]}
    if name=="partition_gap":
        headline=_claim(Plan("comparison",**args),registry)
        args={k:v for k,v in args.items() if k!="comparison_period"}
        second=dict(args)
        for target,key in (("geography","other_geography"),("sector","other_sector")):
            if value:=args.pop(key,None):
                second[target]=value
            second.pop(key,None)
        division=[(c,label) for c,label,level in catalogue()["categories"] if level=="division"]
        claims=[headline]
        parts=[]
        for code,label in division:
            rate_pair=[_claim(Plan("contribution",**{**scope,"category":code}),registry) for scope in (args,second)]
            claims.extend(rate_pair)
            a,b=[Fraction(row["result"]["contribution"]) for row in rate_pair]
            parts.append({"category":label,"approximate_pp":float(a-b)})
        summed=sum(Fraction(str(p["approximate_pp"])) for p in parts)
        gap=Fraction(headline["result"]["first_minus_second"])
        response={"status":"answered","answer":{"headline_gap_pp":float(gap),
                 "division_terms":sorted(parts,key=lambda r:-abs(r["approximate_pp"])),
                 "sum_pp":float(summed),"rounding_residual_pp":float(gap-summed)},"claims":claims,
                 "composition":{"operation":"sum_of_verified_division_differences","method":"Independently replay each contribution; subtract like divisions across scopes; preserve rounding residual."}}
        verdict=verify_composition(response,registry,component_verdicts=[c["verification"] for c in claims])
        if not verdict["verified"]:
            raise QueryError(verdict["error"])
        return {**response,"composition_verification":verdict}
    if name in ("food_pair","sectors"):
        args=dict(args)
        both=args.pop("values_both")
        series_args=([{"category":args["category"]},{"category":"CFPI"}] if name=="food_pair" else
                     [{"sector":s} for s in args.pop("sectors")])
        measures=("index","yoy") if both else (args["measure"],)
        claims=[_claim(Plan("fact",**{**args,**extra,"measure":measure}),registry)
                for extra in series_args for measure in measures]
        note=("CFPI is the official food rate; the Food and beverages division has a different scope. "
              "Group Food and CFPI can match at published precision without being interchangeable across contexts."
              if name=="food_pair" else "Official values by sector.")
        return {"status":"answered","answer":note,"claims":claims}
    if name=="revision":
        args=dict(args)
        include_index=args.pop("include_index",False)
        rate=_claim(Plan("revision",**args),registry)
        index=_claim(Plan("revision",**{**args,"measure":"index"}),registry) if include_index and args["measure"]!="index" else None
        return {"status":"answered","answer":{**rate["result"],**({"index":index["result"]} if index else {})},
                "claims":[rate,index] if index else [rate]}
    kind="comparison" if name=="contrast" else name
    claim=_claim(Plan(kind,**args),registry)
    return {"status":"answered","answer":claim["result"],"claims":[claim]}


def run(question,registry,*, provider=None,anchor_year=None, budget=3,conventional=False):
    options,unsafe,prompt,missing=understand(question,anchor_year)
    trace=[]
    usage=[]
    def terminal(status,answer):
        return {"status":status,"answer":answer,"claims":[],"trace":trace,"model_calls":usage,
                "route":"live_model" if provider else "deterministic"}
    if not options:
        return terminal("abstained" if unsafe else "clarified" if prompt else "unsupported",
                        unsafe or prompt or missing)
    names=list(options)
    feedback=None
    failed=None
    for _ in range(budget):
        menu={name:{"description":TOOLS[name].description,"scope":options[name],
                    **({k:v for k,v in describe(registry,name,options[name].get("series","Current")).items()
                        if k in ("available","active_rules","blocked_because")} if not conventional else {})}
              for name in names}
        if provider:
            state={"question":question,"actions":menu,"last_failure":feedback}
            allowed=[*names,"clarify","abstain"]
            schema={"type":"object","properties":{"action":{"type":"string","enum":allowed}},
                    "required":["action"],"additionalProperties":False}
            try:
                result=provider.propose("Select one statistical tool matching the question. Use the latest failure to "
                      "choose a safe alternative. Do not supply numbers or substitute a different publication. "
                      +json.dumps(state,ensure_ascii=False),schema)
                usage.append({k:getattr(result,k) for k in ("input_tokens","output_tokens","elapsed_s","billed_usd","response")})
                payload=json.loads(result.response)
                name=payload["action"]
                if name not in allowed or set(payload)!={"action"}:
                    raise ValueError("Action outside current menu")
            except (ValueError,TypeError,OSError,KeyError) as error:
                trace.append({"event":"invalid_model_action","reason":str(error)})
                return terminal("abstained","The local planner did not return a valid tool selection.")
        else:
            name=names[0]
        if name in ("clarify","abstain"):
            return terminal("clarified" if name=="clarify" else "abstained",
                            "Specify the intended series, scope or as-issued edition." if name=="clarify" else
                            (feedback or "The planner could not establish a supported operation."))
        names.remove(name)
        trace.append({"event":"select","operation":name,"scope":options[name],
                      "requirements":describe(registry,name,options[name].get("series","Current"))})
        try:
            output=execute(name,options[name],registry)
            if name=="fact" and failed=="yoy":
                output["status"]="partial"
                output["answer"]={"published":output["answer"],"reconciliation_unavailable":feedback}
            if name=="availability" and feedback:
                output["status"]="abstained"
                output["answer"]=feedback
            trace.append({"event":"complete","operation":name,"status":output["status"]})
            return {**output,"operation":name,"trace":trace,"model_calls":usage,
                    "route":"live_model" if provider else "deterministic"}
        except (QueryError,RegistryError) as error:
            feedback=str(error)
            trace.append({"event":"tool_failure","operation":name,"reason":feedback})
            failed=name
            if not names:
                break
    return terminal("abstained",feedback or "Investigation budget exhausted.")
