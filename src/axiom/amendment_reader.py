"""Matched independent fuel-reader study over an isolated before/after graph."""
from fractions import Fraction
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from src.axiom.claim_amendment import amendment_package
from src.axiom.datasets import FrozenDatasets, Request
from src.axiom.graph_reader import read_with_graph
from src.axiom.investigation_runtime import LocalInvestigator
from src.axiom.methodology import AUTHORITY, RELATION
from src.axiom.semantic_bridge import PRIMARY_MODEL, execute_reader_source_inspection
from src.axiom.semantic_contracts import digest
from src.axiom.semantic_governance import validate_claim
from src.axiom.semantic_store import graph_version, reader

QUESTION = ("For CPI petrol, which official retail-price source should I inspect for context, "
            "and what observation can I retrieve without asserting CPI input lineage?")


def _save(path, value):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent) as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
        os.link(stream.name, path)


def freeze_reader(path, claim_id, plan_path):
    package = amendment_package(claim_id, path=path)
    claim = package["claim"]
    version = graph_version(path=path)
    if claim["relation"] != RELATION or claim_id in dict(version["edges_json"]):
        raise ValueError("The matched study needs an unpublished publisher-sourcing amendment.")
    valid, detail = validate_claim(claim_id, version["projection_id"], path=path)
    if not valid:
        raise ValueError(detail)
    evidence = []
    ppac = None
    for item in package["evidence"]:
        content = dict(item["content"])
        if item["authority"] == AUTHORITY:
            evidence.append({key: content[key] for key in
                             ("publication", "url", "locator", "excerpt", "document_scope", "limit")
                             if key in content})
        else:
            descriptor = json.loads(content["descriptor"])
            evidence.append({key: descriptor[key] for key in
                             ("dataset", "label", "area", "frequency", "measure", "unit", "base_year")})
            if item["dataset"] == "ppac":
                ppac = item, descriptor
    item, descriptor = ppac
    action = {"handle": "S0", "source": "PPAC metro retail-price publication",
              "product": descriptor["code"], "city": descriptor["area"]["path"][-1],
              "period": "2026-11-05", "unit": descriptor["unit"], "frequency": descriptor["frequency"]}
    config = {"question": QUESTION, "root": claim["subject_id"], "projection_id": version["projection_id"],
              "depth": 3, "node_limit": 40, "evidence_budget": 8,
              "public_context": evidence, "public_action": action}
    plan = {"claim_id": claim_id, "graph_before": version["id"], "review_digest": package["review_digest"],
            "model": PRIMARY_MODEL, "config": config, "public_capture": item["capture_id"]}
    _save(Path(plan_path), plan | {"sha256": digest(plan)})
    return plan


def _public_lookup(plan):
    action = plan["config"]["public_action"]
    source = FrozenDatasets()
    request = Request("ppac", action["product"], action["city"], action["period"], action["unit"],
                      action["frequency"])
    result = source.retrieve(request)
    if ("ppac:" + result.source.digest != plan["public_capture"]
            or not FrozenDatasets().verify(request, result)):
        raise ValueError("The public source observation did not replay against the frozen capture.")
    return {"status": "verified", "via": "public_source", "value": str(Fraction(result.value)),
            "period": request.period, "unit": request.unit, "source": result.source.url,
            "locators": result.locators}


def run_reader(path, plan_path, stage):
    if stage not in {"before", "after"}:
        raise ValueError("Choose before or after.")
    plan_path = Path(plan_path)
    plan = json.loads(plan_path.read_text())
    seal = plan.pop("sha256")
    if seal != digest(plan) or plan["model"] != PRIMARY_MODEL:
        raise ValueError("The independent reader freeze changed.")
    version = graph_version(path=path)
    claim_id = plan["claim_id"]
    package = amendment_package(claim_id, path=path, graph_id=plan["graph_before"])
    if plan["review_digest"] != package["review_digest"]:
        raise ValueError("The amendment packet differs from the frozen review.")
    before_path = plan_path.with_suffix(".before.json")
    after_path = plan_path.with_suffix(".after.json")
    target = before_path if stage == "before" else after_path
    if target.exists():
        raise ValueError("This independent reader result has already been captured.")
    if stage == "before" and version["id"] != plan["graph_before"]:
        raise ValueError("Baseline requires the frozen graph before publication.")
    if stage == "after":
        baseline = json.loads(before_path.read_text())
        old = graph_version(plan["graph_before"], path)
        expected = dict(old["edges_json"]) | {claim_id: "published"}
        with reader(path) as db:
            decision = db.execute("SELECT decision.*, review_digest FROM decision "
                                  "JOIN amendment_review_receipt ON decision_sequence=sequence WHERE sequence=?",
                                  (version["decision_sequence"],)).fetchone()
        if (baseline.get("study_sha256") != seal or baseline.get("result", {}).get("status")
                not in {"answered", "abstain", "public_source_only"}
                or version["parent_id"] != old["id"] or version["projection_id"] != old["projection_id"]
                or dict(version["edges_json"]) != expected or not decision
                or decision["decision"] != "human_publish" or decision["claim_id"] != claim_id
                or decision["review_digest"] != plan["review_digest"]):
            raise ValueError("The after study requires a valid baseline and the isolated human-approved change.")
    provider = LocalInvestigator(path, "reader", f"fuel-amendment-reader:{stage}")
    record = {"study_sha256": seal, "stage": stage, "graph_version": version["id"]}
    try:
        result = read_with_graph(graph_version_id=version["id"], provider=provider, path=path,
                                 **plan["config"])
        record["result"] = result
        downstream = {"status": "no_verified_action"}
        if result["status"] == "public_source_only":
            downstream = _public_lookup(plan)
        elif any(claim_id in citation["claim_ids"] for citation in result.get("citations", ())):
            downstream = execute_reader_source_inspection(result, path=path,
                                                          period=plan["config"]["public_action"]["period"])
        record["downstream"] = downstream
    except (OSError, ValueError, TypeError, KeyError) as error:
        record["failure"] = f"{type(error).__name__}: {error}"
    _save(target, record)
    return record
