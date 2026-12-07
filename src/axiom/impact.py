"""Content-addressed claim dependencies with historical and current replay."""
import fcntl
import json
import os
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from src.axiom.data import Plan, QueryError
from src.axiom.registry import RegistryError, fingerprint
from src.axiom.runtime import execute_plan
from src.axiom.verifier import verify_record
from src.discovery.fixtures import ROOT


def plan_of(record):
    return Plan(**{k:v for k,v in record["claim"].items() if k not in ("unit","base_year","difference_unit")})


def publication_key(plan):
    return "|".join((str(2024),plan.series,plan.period,plan.geography,plan.sector,plan.category))


def dependencies(record):
    p=plan_of(record)
    edges={
      "rule:"+record["rule"]["key"],
      "concept:"+p.category,
      "series:"+p.series,
      "snapshot:"+record["snapshot_sha256"],
      "publication_family:"+publication_key(p),
    }
    if event:=record["rule"].get("event"):
        edges.add("approval:"+event)
    for o in record["operands"]:
        edges.add(f"{o['kind']}:{o['id']}")
        edges.add(f"vintage:{o['vintage_kind']}:{o['vintage']}")
        edges.add("concept:"+o["category"])
        edges.add("document:"+o["source"]["sha256"])
    edges.update("document:"+r["sha256"] for r in record["documents"])
    return sorted(edges)


class ClaimStore:
    def __init__(self,path=ROOT/".axiom/investigations.jsonl"):
        self.path=Path(path)

    def add(self,question,records,registry,*,follow_latest=False, trace=None, answer=None):
        if not records:
            raise QueryError("Only verified numerical claims are indexed.")
        entries=[]
        for record in records:
            if record.get("schema_version")!=2:
                raise QueryError("New investigations require a pinned snapshot evidence record.")
            verdict=verify_record(record,registry)
            if not verdict["verified"] or record["rule"]["mode"]=="experimental":
                raise QueryError("Claim failed current verification or lacks reviewed provenance.")
            entries.append({"id":fingerprint({"snapshot":record["snapshot_sha256"],"claim":record["claim"],"result":record["result"],
                         "operands":record["operands"],"rule":record["rule"]}),
                            "record":record,"dependencies":dependencies(record)})
        if follow_latest and any(not (plan_of(x["record"]).edition or "").startswith("latest:") for x in entries):
            raise QueryError("Follow-latest policy requires a latest-as-of archive claim.")
        investigation={"question":question,"claims":entries,"follow_latest":follow_latest,
                       "trace":trace or [],"answer":answer}
        investigation["id"]=fingerprint(investigation)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd=os.open(self.path,os.O_NOFOLLOW|os.O_APPEND|os.O_WRONLY|os.O_CREAT,0o600)
        with os.fdopen(fd,"a") as f:
            fcntl.flock(f.fileno(),fcntl.LOCK_EX)
            f.write(json.dumps(investigation,ensure_ascii=False,allow_nan=False)+"\n")
            f.flush()
            os.fsync(f.fileno())
        return investigation["id"]

    def read(self):
        if not self.path.exists():
            return []
        with self.path.open() as f:
            fcntl.flock(f.fileno(),fcntl.LOCK_SH)
            rows=[json.loads(line) for line in f]
        if any(row["id"]!=fingerprint({k:v for k,v in row.items() if k!="id"}) for row in rows):
            raise QueryError("Stored investigation checksum does not match its contents.")
        return rows

    def reverse(self):
        index=defaultdict(set)
        for investigation in self.read():
            for claim in investigation["claims"]:
                for dep in dependencies(claim["record"]):
                    index[dep].add((investigation["id"],claim["id"]))
        return index


def impact(store,registry,event,*,revalidate=True):
    """Report impacts without changing records or the registry."""
    kind=event["kind"]
    if kind=="rule":
        key="rule:"+event["old"]
        # Require a genuine active, updated version, including restore.
        _,specs,states,active=registry.state()
        old,new=event["old"],event["new"]
        operation=specs.get(old,{}).get("operation")
        if old==new or states.get(old)!="approved" or active.get(operation,(None,))[0]!=new:
            raise RegistryError("The claimed replacement is not a different active rule.")
    elif kind=="publication":
        p=Plan(**event["context"])
        if p.operation!="fact" or (p.edition!="final" and p.edition!="provisional"):
            raise QueryError("Publication events require a captured named edition.")
        publication=execute_plan(p,registry)
        if not verify_record(publication,registry)["verified"]:
            raise QueryError("Publication event failed source replay.")
        published_on=publication["operands"][0]["vintage"]
        key="publication_family:"+publication_key(p)
    else:
        raise ValueError("Unknown impact event")
    affected=store.reverse().get(key,set())
    out=[]
    for investigation in store.read():
        for item in investigation["claims"]:
            record=item["record"]
            result={"investigation":investigation["id"],"claim_id":item["id"],
                    "question":investigation["question"],"original_result":record["result"]}
            select=(investigation["id"],item["id"]) in affected
            if select and kind=="publication":
                # A publication cannot displace an edition already available on or after it.
                select=any(o["kind"]=="edition" and o["vintage"]<published_on for o in record["operands"])
            if not select:
                result["status"]="unaffected"
                out.append(result)
                continue
            result["historical_replay"]=verify_record(record,registry,mode="historical")
            result["current_original_record"]=verify_record(record,registry)
            p=plan_of(record)
            if kind=="publication" and not investigation["follow_latest"]:
                result["status"]="historical_claim_preserved"
            elif not revalidate:
                result["status"]="requires_revalidation"
            else:
                if kind=="publication":
                    p=replace(p,edition="latest:"+published_on)
                try:
                    revised=execute_plan(p,registry)
                    verdict=verify_record(revised,registry)
                    if not verdict["verified"]:
                        raise QueryError(verdict["error"])
                    result["status"]=("revalidated_without_change" if revised["result"]==record["result"]
                                      else "revalidated_with_changed_result")
                    result["revalidated"]=revised
                except (QueryError,RegistryError) as error:
                    result["status"]="no_longer_supported"
                    result["reason"]=str(error)
            out.append(result)
    return {"event":event,"dependency":key,"claims":out}
