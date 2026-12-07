"""Pre-register separate applicability cohorts before running the repair search."""
from collections import defaultdict
from pathlib import Path
import json

from src.discovery.fixtures import ROOT, STORE, connect, digest, save, stable_rank

OUT = ROOT / "artifacts/phase3"
MANIFEST = OUT / "manifest.json"
P2 = ROOT / "artifacts/phase2"
PRESERVE = [P2 / f for f in ("results.json", "traces.jsonl", "ontology_overlay.json", "split_manifest.json")]


def phase2_ids():
    used = set()
    for path in (P2 / "fixtures").glob("official*.jsonl"):
        for line in path.read_text().splitlines():
            source = json.loads(line)["source"]
            used.add(source["target"])
            used.update(source.get("lags", {}).values())
            used.update(source.get("children", []))
    return used


def compile_cases():
    used = phase2_ids()
    result = {"discovery": [], "evaluation": []}

    def pair(split, oid, prior, series, period, sector, basis, y, old, *, tag="official", success=True,
             diagnosis=None, repair=None, extra=None):
        case = {"id": f"{tag}:{oid}:{diagnosis or 'pair'}", "origin": tag, "operation": "yoy",
                "stratum": series, "source_ids": [oid, prior], "period": period, "from_sector": sector,
                "scope": {"series": series, "same_dimensions": True, "same_vintage": True, "lag_months": 12,
                          "correct_mapping": True, "basis_hint": basis},
                "numbers": {"target": y[1], "current": y[0], "prior": old},
                "oracle": {"valid": success, "diagnosis": diagnosis, "repair": repair}}
        if extra:
            case["scope"].update(extra.get("scope", {}))
            case["numbers"].update(extra.get("numbers", {}))
        result[split].append(case)
        return case

    with connect() as db:
        for row in db.execute("""
            SELECT a.observation_id,b.observation_id,a.period,a.sector_id,a.index_centi,a.yoy_centi,b.index_centi
            FROM observation a CROSS JOIN observation b INDEXED BY observation_timeseries ON b.series=a.series AND b.base_year=a.base_year
            AND b.sector_id=a.sector_id AND b.geography_id=a.geography_id AND b.category_code=a.category_code
            AND b.period=printf('%04d%s',CAST(substr(a.period,1,4) AS INT)-1,substr(a.period,5))
            WHERE a.series='Back' AND a.yoy_centi IS NOT NULL ORDER BY a.period,a.sector_id
        """):
            oid, prior, period, sector, x, y, old = row
            if period in {"2020-04", "2020-05"}:
                continue
            split = "discovery" if period < "2022-01" else "evaluation"
            pair(split, oid, prior, "Back", period, sector, "linked_index_tenths", (x,y), old,
                 tag="official_back_replay", diagnosis="publication_precision", repair="precision_by_series")

        sets = [
            ("discovery", "2026-02", "2026-03", 2, 18),
            ("evaluation", "2026-04", "2026-06", 27, 37),
        ]
        for split, start, end, low, high in sets:
            rows = defaultdict(list)
            for row in db.execute("""
                SELECT a.observation_id,b.observation_id,a.period,a.sector_id,a.index_centi,a.yoy_centi,
                       b.index_centi,a.category_code,a.geography_id
                FROM observation a CROSS JOIN observation b INDEXED BY observation_timeseries ON b.series=a.series AND b.base_year=a.base_year
                AND b.sector_id=a.sector_id AND b.geography_id=a.geography_id AND b.category_code=a.category_code
                AND b.period=printf('%04d%s',CAST(substr(a.period,1,4) AS INT)-1,substr(a.period,5))
                WHERE a.series='Current' AND a.period BETWEEN ? AND ? AND a.geography_id BETWEEN ? AND ?
                AND a.yoy_centi IS NOT NULL
            """, (start,end,low,high)):
                if row[0] not in used and row[1] not in used:
                    rows[row[2],row[3]].append(row)
            selected = [r for key in sorted(rows) for r in sorted(rows[key],key=lambda x:stable_rank(x[0]))[:12]]
            for i,(oid, prior, period, sector, x, y, old, code, geo) in enumerate(selected):
                pair(split, oid, prior, "Current", period, sector, "index_hundredths", (x,y), old)
                if i >= 24:
                    continue
                # A coherent but wrong-context numeric pair forces the test to exercise scope,
                # not just large numerical residuals. Metadata mutations are explicit.
                dimension = ("geography", "base_year", "sector")[i//8]
                pair(split, oid, prior, "Current", period, sector, "index_hundredths", (x,y), old,
                     tag="controlled", success=False, diagnosis="incompatible_dimensions",
                     repair="require_dimensions", extra={"scope":{"same_dimensions":False, "mismatch_axis":dimension}})
                pair(split, oid, prior, "Current", period, sector, "index_hundredths", (x,y), old,
                     tag="controlled", success=False, diagnosis="mixed_vintages", repair="require_vintage",
                     extra={"scope":{"same_vintage":False}})
                pair(split, oid, prior, "Current", period, sector, "index_hundredths", (x,y), old,
                     tag="controlled", success=False, diagnosis="incorrect_mapping", repair="correct_mapping",
                     extra={"scope":{"correct_mapping":False, "verified_alternate_exists":True,
                                     "requested_concept":"yoy_change","resolved_concept":"monthly_index"},
                            "numbers":{"alternate_target":y}})
                # This fixture labels the incoming operation as invalid. A verified remap can recover it.
                pair(split, oid, None, "Current", period, sector, "index_hundredths", (x,y), None,
                     tag="controlled", success=False, diagnosis="missing_operand", repair="require_operand")
                pair(split, oid, prior, "Current", period, sector, "index_hundredths", (x,y), old,
                     tag="controlled", success=False, diagnosis="wrong_period", repair="require_period",
                     extra={"scope":{"lag_months":11}})
            for i,(oid, _, period, sector, _, _, _, _, geo) in enumerate(selected[:24]):
                parent = db.execute("""SELECT observation_id,index_centi,weight_text FROM observation
                    WHERE series='Current' AND period=? AND geography_id=? AND sector_id=? AND category_code='GENERAL'
                """,(period,geo,sector)).fetchone()
                children = db.execute("""SELECT o.observation_id,o.index_centi,o.weight_text FROM observation o
                    JOIN category c ON c.code=o.category_code WHERE c.parent_code='GENERAL'
                    AND o.series='Current' AND o.period=? AND o.geography_id=? AND o.sector_id=? ORDER BY c.code
                """,(period,geo,sector)).fetchall()
                values = [[v,w] for _,v,w in children]
                for d in ("legitimate", "missing_children", "inconsistent_weights", "wrong_hierarchy"):
                    payload = [row[:] for row in values]
                    if d=="missing_children":
                        payload.pop()
                    if d=="inconsistent_weights":
                        from decimal import Decimal
                        payload[0][1]=str(Decimal(payload[0][1])+1)
                    result[split].append({"id":f"partition:{oid}:{d}", "origin":"official" if d=="legitimate" else "controlled",
                        "operation":"aggregate", "stratum":"Current", "period":period,"source_ids":[parent[0],*[r[0] for r in children]],
                        "scope":{"complete_children":len(payload)==len(values),"expected_count":len(values),
                                 "immediate_hierarchy":d!="wrong_hierarchy","series":"Current"},
                        "numbers":{"target":parent[1],"parent_weight":parent[2],"children":payload},
                        "oracle":{"valid":d=="legitimate","diagnosis":None if d=="legitimate" else d,
                                  "repair":{"missing_children":"require_children","inconsistent_weights":"require_weights",
                                            "wrong_hierarchy":"require_hierarchy"}.get(d)}})
        for number,(oid,period,sector,x,y) in enumerate(db.execute("""
            SELECT observation_id,period,sector_id,index_centi,yoy_centi FROM observation
            WHERE series='Back' AND period BETWEEN '2013-01' AND '2013-12' ORDER BY observation_id
        """)):
            pair("discovery" if number<18 else "evaluation",oid,None,"Back",period,sector,
                 "linked_index_tenths",(x,y),None, tag="official_absence",success=False,
                 diagnosis="missing_operand",repair="require_operand")
    return result


def verify():
    manifest=json.loads(MANIFEST.read_text())
    for relative,expected in manifest["hashes"].items():
        if digest(ROOT/relative)!=expected:
            raise ValueError(f"Frozen input changed: {relative}")
    return manifest


def run():
    if MANIFEST.exists():
        return verify()
    OUT.mkdir(parents=True,exist_ok=True)
    paths=[STORE,*PRESERVE]
    counts={}
    for split,rows in compile_cases().items():
        path=OUT/f"scope_{split}.json"
        save(path,rows)
        paths.append(path)
        counts[split]=len(rows)
    save(MANIFEST,{"counts":counts,"hashes":{str(p.relative_to(ROOT)):digest(p) for p in paths},
         "design":"New Current target/lag IDs excluded from all Phase 2 operand and target IDs. "
                  "Back replay reuses Phase 2 historical series; dates are blocked for Phase 3. "
                  "Controlled faults are separately labelled."})
    return verify()


if __name__=="__main__":
    print(run()["counts"])
