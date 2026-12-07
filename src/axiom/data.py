"""Typed CPI lookups. No arbitrary SQL is exposed to callers or models."""
from contextlib import closing
from dataclasses import asdict,dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
import calendar
import gzip
import hashlib
import json
import re

from src.discovery.fixtures import ROOT, connect


class QueryError(ValueError):
    pass


@dataclass(frozen=True)
class Plan:
    operation: str
    period: str
    geography: str="All India"
    sector: str="Combined"
    category: str="GENERAL"
    measure: str="yoy"
    series: str="Current"
    comparison_period: str | None=None
    other_geography: str | None=None
    other_sector: str | None=None
    edition: str | None=None

    def __post_init__(self):
        if self.operation not in ("fact","yoy","contribution","contribution_change","revision","comparison"):
            raise QueryError("Unsupported operation.")
        if self.series not in ("Current","Back") or self.measure not in ("index","yoy"):
            raise QueryError("Unsupported series or measure.")
        if self.sector not in ("Rural","Urban","Combined"):
            raise QueryError("Choose Rural, Urban or Combined.")
        dates=[self.period] if self.comparison_period is None else [self.period,self.comparison_period]
        if any(not isinstance(d,str) or not re.fullmatch(r"20\d{2}-(?:0[1-9]|1[0-2])",d) for d in dates):
            raise QueryError("Specify a reference month and year.")
        if (self.operation=="comparison")!=(self.comparison_period is not None):
            raise QueryError("Comparison needs exactly two reference months.")
        if self.other_geography or self.other_sector:
            if (self.operation!="comparison" or self.period!=self.comparison_period
                    or bool(self.other_geography)==bool(self.other_sector)
                    or self.other_sector not in (None,"Rural","Urban","Combined")):
                raise QueryError("A cross-area or cross-sector contrast requires the same month and exactly one changing dimension.")
        if self.edition is not None:
            if (self.operation!="fact" or self.series!="Current" or not isinstance(self.edition,str)
                    or (self.edition not in ("provisional","final") and not self.edition.startswith("latest:"))):
                raise QueryError("Choose an as-issued edition for a Current-series fact.")
            if self.edition.startswith("latest:"):
                try:
                    date.fromisoformat(self.edition.split(":",1)[1])
                except ValueError as error:
                    raise QueryError("An edition cutoff requires an ISO date.") from error
        if self.series=="Back" and (self.geography!="All India" or self.category!="GENERAL"):
            raise QueryError("The linked Back series contains national General CPI only.")
        if self.operation in ("contribution","contribution_change","revision") and self.series!="Current":
            raise QueryError("This operation requires the Current series.")
        if self.operation!="fact" and self.category=="CFPI" and self.operation!="revision":
            raise QueryError("CFPI archive entries do not establish an API hierarchy operand.")
        if self.operation in ("yoy","comparison","contribution","contribution_change") and self.measure!="yoy":
            raise QueryError("Choose the year-on-year measure for this calculation.")


def shift(period, months):
    year,month=map(int,period.split("-"))
    y,m=divmod(year*12+month-1+months,12)
    return f"{y:04}-{m+1:02}"


@lru_cache(maxsize=1)
def catalogue():
    with closing(connect()) as db:
        return {"geographies":[r[0] for r in db.execute("SELECT source_label FROM geography")],
                "categories":db.execute("SELECT code,label,level FROM category").fetchall()}


def dates_in(text):
    months={name.lower():i for i,name in enumerate(calendar.month_name) if i}
    months.update({name.lower():i for i,name in enumerate(calendar.month_abbr) if i})
    pattern=r"\b(?P<iso>20\d{2}-(?:0[1-9]|1[0-2]))\b|\b(?P<mon>"+"|".join(months)+r")\s*,?\s*(?P<year>20\d{2})\b"
    dates=[m["iso"] or f"{m['year']}-{months[m['mon']]:02}" for m in re.finditer(pattern,text)]
    return list(dict.fromkeys(dates))


def interpret(question):
    text=" ".join(question.casefold().replace("–","-").split())
    if re.search(r"\b(cause[ds]?|causal|predict|forecast|core|district|chennai)\b",text):
        raise QueryError("That scope requires different evidence. Ask for a CPI measure, a documented state/UT, or the causal evidence graph.")
    periods=dates_in(text)
    if not periods:
        raise QueryError("Which reference month and year should I use?")
    names=catalogue()
    places=[g for g in names["geographies"] if re.search(rf"\b{re.escape(g.casefold())}\b",text)]
    if "india" in text and not places:
        places=["All India"]
    if len(places)>1:
        raise QueryError("Choose one geography for this comparison.")
    if not places:
        after_place=re.search(r"\b(?:in|for) ([a-z]+)(?:\s+([a-z]+))?",text)
        if after_place and after_place[1] not in {m.lower() for m in calendar.month_name if m} | {
            m.lower() for m in calendar.month_abbr if m} | {"india","october","the","headline","cpi"}:
            raise QueryError("Specify a supported CPI geography or use All India.")
    geography=places[0] if places else "All India"
    scopes=[s for s in ("Rural","Urban","Combined") if re.search(rf"\b{s.lower()}\b",text)]
    if len(scopes)>1:
        raise QueryError("Choose one sector for this operation.")
    scope=scopes[0] if scopes else "Combined"
    matches=[(code,label,level) for code,label,level in names["categories"] if len(label)>2 and
             re.search(rf"\b{re.escape(label.casefold())}\b",text)]
    if re.search(r"\b(food inflation|cfpi)\b",text):
        if any(code=="01" for code,_,_ in matches):
            raise QueryError("Specify CFPI or the Food and beverages division.")
        code="CFPI"
    else:
        matches.sort(key=lambda r:len(r[1]),reverse=True)
        if matches and any(label.casefold() not in matches[0][1].casefold() for _,label,_ in matches[1:]):
            raise QueryError("Choose one category. This workflow does not compare categories.")
        code=matches[0][0] if matches else "GENERAL"
    series="Back" if re.search(r"\b(back|linked)\b",text) else "Current"
    if re.search(r"\b(2012|2010)\s*(?:-\s*)?base\b|\bbase(?:\s+year)?\s+(?:2010|2012)\b",text):
        raise QueryError("This snapshot serves CPI base 2024. A cross-base comparison needs an explicit bridge.")
    if "month-on-month" in text or re.search(r"\bmom\b",text):
        raise QueryError("Choose the YoY rate or explicitly ask for the month-to-month change in its contribution.")
    if "contribution" in text or "contribute" in text:
        op="contribution_change" if re.search(r"\b(change|acceleration|month-to-month)\b",text) else "contribution"
    elif "provisional" in text and "final" in text:
        op="revision"
    elif re.search(r"\b(verify|validate|reconcile|recompute)\b",text):
        op="yoy"
    elif len(periods)==2 and re.search(r"\b(compare|difference|change)\b",text):
        op="comparison"
    elif re.search(r"\b(compare|difference|versus)\b",text):
        raise QueryError("Specify both reference months and their years.")
    else:
        op="fact"
    if len(periods)!=(2 if op=="comparison" else 1):
        raise QueryError("Clarify which reference period or pair should be evaluated.")
    if code=="GENERAL" and op.startswith("contribution"):
        raise QueryError("Which of the twelve CPI divisions should be used for the contribution?")
    y=bool(re.search(r"\b(inflation|yoy|year-on-year|rate|percentage points?)\b",text))
    x=bool(re.search(r"\bindex(?: level)?\b",text))
    if op in ("fact","revision") and not y and not x:
        raise QueryError("Do you want the price index or the published YoY inflation rate?")
    if op=="fact" and y and x:
        raise QueryError("Choose one measure for an independently replayable answer: index or YoY rate.")
    if op=="fact" and re.search(r"\b(as issued|as published on|first release|originally|provisional|final)\b",text):
        raise QueryError("For archived editions ask to compare provisional and final; single-edition substitution is disabled.")
    if op=="comparison" and x:
        raise QueryError("This comparison tool operates on YoY rates, expressed as a percentage-point difference.")
    measure="index" if op in ("fact","revision") and x and not y else "yoy"
    return Plan(op,periods[0],geography,scope,code,measure,series,periods[1] if op=="comparison" else None)


OBS="""SELECT c.*,p.request_url,p.sha256 AS source_sha256,p.retrieved_at
       FROM cpi c JOIN source_page p USING(raw_path)"""
RELEASE_FIELDS="""published_on,period,status,geography,sector,category,index_text,yoy_text,document,pdf_page,section"""


def as_one(rows,reason):
    rows=rows.fetchall()
    if len(rows)!=1:
        raise QueryError(reason)
    return dict(rows[0])


def publication(name,page=None):
    p=ROOT/"data/raw/publications"/name
    if not p.is_file():
        raise QueryError(f"Missing pinned official publication: {name}")
    meta=json.loads(p.with_name(name+".http.json").read_text())
    return {"path":str(p.relative_to(ROOT)),"url":meta["source_url"],"page":page,"sha256":meta["sha256"]}


def snapshot_ref(row):
    return {"kind":"api","id":row["observation_id"],"period":row["period"],"category":row["code"],
            "geography":row["geography"],"sector":row["sector"],"series":row["series"],"base_year":row["base_year"],
            "status":row["release_status"],"vintage":row["retrieved_at"],"vintage_kind":"snapshot_retrieved_at",
            "index_centi":row["index_centi"],"yoy_centi":row["yoy_centi"],"weight":row["weight_text"],
            "source":{"path":"data/raw/"+row["raw_path"],"row":row["source_row"],"url":row["request_url"],
                      "sha256":row["source_sha256"]}}


def release_ref(row):
    from decimal import Decimal
    return {"kind":"edition","id":"|".join(row[k] for k in ("published_on","period","geography","sector","category")),
            "period":row["period"],"category":row["category"],"geography":row["geography"],"sector":row["sector"],
            "series":"Current","base_year":2024,"status":row["status"],"vintage":row["published_on"],
            "vintage_kind":"as_issued","index_centi":int(Decimal(row["index_text"])*100),
            "yoy_centi":int(Decimal(row["yoy_text"])*100),
            "source":{**publication(row["document"],row["pdf_page"]),"section":row["section"]}}


def inputs(plan):
    """Return ordered, scoped operands from the frozen official snapshot."""
    import sqlite3
    p=plan
    with closing(connect()) as db:
        db.row_factory=sqlite3.Row

        def obs(period,code=p.category,geography=p.geography,sector=p.sector):
            return as_one(db.execute(OBS+""" WHERE c.base_year=2024 AND c.period=? AND c.geography=?
                AND c.sector=? AND c.series=? AND c.code=?""",(period,geography,sector,p.series,code)),
                f"No official CPI observation for {geography}, {sector}, {code}, {period} ({p.series}).")

        def releases():
            label="CFPI" if p.category=="CFPI" else as_one(db.execute("SELECT label FROM category WHERE code=?",(p.category,)),
                                                           "Unknown category.")["label"]
            return [dict(r) for r in db.execute(f"""SELECT {RELEASE_FIELDS} FROM release_observation
               WHERE period=? AND geography=? AND sector=? AND category=? ORDER BY published_on""",
               (p.period,p.geography,p.sector,label))]

        if p.operation=="revision":
            rows=releases()
            original=next((r for r in rows if r["status"]=="provisional"),None)
            final=next((r for r in rows if r["status"]=="final"),None)
            if not original or not final:
                raise QueryError("Both as-issued editions are required. No snapshot substitution was made.")
            return [release_ref(original),release_ref(final)],[]
        if p.operation.startswith("contribution"):
            refs=[]
            periods=(p.period,shift(p.period,-1)) if p.operation=="contribution_change" else (p.period,)
            hierarchy=[r[0] for r in db.execute("SELECT code FROM category WHERE level='division' AND parent_code='GENERAL' ORDER BY code")]
            if len(hierarchy)!=12 or p.category not in hierarchy:
                raise QueryError("Contribution requires a published CPI division and the complete 12-division partition.")
            for t in periods:
                for period in (t,shift(t,-12)):
                    refs.extend(snapshot_ref(obs(period,code)) for code in ("GENERAL",*hierarchy))
            return refs,[]
        if p.category=="CFPI" or p.edition:
            rows=releases()
            if p.edition in ("provisional","final"):
                rows=[r for r in rows if r["status"]==p.edition]
            elif p.edition:
                cut=p.edition.split(":",1)[1]
                rows=[r for r in rows if r["published_on"]<=cut]
            if not rows:
                raise QueryError("That official edition is absent from the captured release archive.")
            return [release_ref(rows[-1])],[]
        periods={"fact":(p.period,),"yoy":(p.period,shift(p.period,-12)),
                 "comparison":(p.period,p.comparison_period)}[p.operation]
        if p.operation=="comparison" and (p.other_geography or p.other_sector):
            rows=[obs(p.period),obs(p.comparison_period,geography=p.other_geography or p.geography,
                                   sector=p.other_sector or p.sector)]
        else:
            rows=[obs(period) for period in periods]
    documents=[]
    for row in rows:
        if row["status_document"]:
            documents.append(publication(row["status_document"]))
    return [snapshot_ref(row) for row in rows],list({d["path"]:d for d in documents}.values())


def checked_bytes(source):
    path=ROOT/source["path"]
    if not path.resolve().is_relative_to((ROOT/"data/raw").resolve()):
        raise QueryError("Evidence path is outside the official data root.")
    body=path.read_bytes()
    if path.suffix==".gz":
        body=gzip.decompress(body)
    if hashlib.sha256(body).hexdigest()!=source["sha256"]:
        raise QueryError("Official source digest mismatch.")
    return body
