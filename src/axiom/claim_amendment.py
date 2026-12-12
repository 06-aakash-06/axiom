"""Immutable corrections for publisher navigation and exact measurement distinctions."""
from dataclasses import asdict
import json
from uuid import uuid4

from src.axiom import methodology
from src.axiom.semantic_contracts import Claim, NativeBinding, Obligation, canonical, digest
from src.axiom.semantic_projection import resolve_binding
from src.axiom.semantic_store import (
    STORE, append_event, evidence_rows, finish_run, get_claim, graph_version,
    reader, save_claim, save_run,
)

FUEL_ORIGINAL = "claim:beadd5237ba79450ed15591857d20c5cd36ed1f602395d9909b6fb6fc33e6be5"
PADDY_ORIGINAL = "claim:ba70c2b6cb3c3904ecc56353e52ad88e7089e262c11776a114d8dfa3e11e6acb"
AMENDMENT_REQUIRED = {FUEL_ORIGINAL, PADDY_ORIGINAL}
MODE = "scoped_amendment"


def _native_scopes(parent, projection, catalogue, path):
    scopes = {}
    citations = evidence_rows(json.loads(parent["evidence_ids"]), path)
    with reader(path) as db:
        for card in citations:
            if card["authority"] != "economic_catalogue_series":
                continue
            row = db.execute(
                "SELECT term_id,selector,descriptor_digest FROM native_binding "
                "WHERE projection_id=? AND dataset=? AND series_id=? AND capture_id=?",
                (projection, card["dataset"], card["locator"], card["capture_id"]),
            ).fetchone()
            if row is None or row["term_id"] in scopes:
                raise ValueError("The correction needs one exact projected binding per endpoint.")
            binding = NativeBinding(card["dataset"], card["locator"], card["capture_id"],
                                    json.loads(row["selector"]), row["descriptor_digest"])
            descriptor = asdict(resolve_binding(binding, catalogue))
            if canonical(descriptor) != canonical(json.loads(dict(card["content"])["descriptor"])):
                raise ValueError("The cited descriptor differs from the capture-pinned binding.")
            scopes[row["term_id"]] = {**asdict(binding), "evidence_id": card["id"],
                                      "transaction_stage": descriptor["transaction_stage"],
                                      "calendar": descriptor["calendar"]}
    if set(scopes) != {parent["subject_id"], parent["object_id"]} or len(scopes) != 2:
        raise ValueError("Exactly two distinct endpoint bindings must replay.")
    return scopes


def _correction(parent, projection, catalogue, path):
    bindings = _native_scopes(parent, projection, catalogue, path)
    left, right = (bindings[parent[key]] for key in ("subject_id", "object_id"))
    if parent["relation"] == methodology.RELATION:
        correction = "Separate the publisher's documented role from the displayed series' unverified lineage."
        scope = methodology.SOURCE_SCOPE | {"binding_role": "scope examples only"}
        rationale = (
            "MoSPI identifies PPAC as a source of retail fuel-price information for CPI compilation. "
            "PPAC’s metro retail-price publication is relevant for further investigation. "
            "The evidence does not establish that the displayed city series or metro table was used "
            "in any particular CPI observation."
        )
        obligations = tuple(Obligation(item["name"], item["status"], tuple(item["evidence_ids"]),
                                       "Publisher sourcing and publication scope are distinct.")
                            for item in json.loads(parent["obligations"]))
    elif parent["relation"] == "distinct_from":
        a, b = left["selector"], right["selector"]
        facets = ("measure", "unit", "frequency", "area", "base_year", "population")
        differences = [key for key in facets if a[key] != b[key] and "unknown" not in (a[key], b[key])]
        if not differences:
            raise ValueError("The exact scopes do not show a known measurement difference.")
        correction = "Restrict the claim to the two cited measurements and their captured scopes."
        scope = {"authority_scope": "exact native measurement distinction",
                 "differences": ", ".join(differences),
                 "limits": "scope comparison only; no term-wide exclusion or causal claim"}
        rationale = ("The two bound measurements differ in " + scope["differences"] +
                     ". Their raw values cannot be substituted or directly joined as the same measurement. "
                     "Any linked analysis needs an explicit geographic and temporal mapping.")
        obligations = (Obligation("distinguishing_feature", "satisfied",
                                  tuple(sorted([left["evidence_id"], right["evidence_id"]]))),)
    else:
        raise ValueError("This relation has no supported scoped amendment.")
    return correction, scope | {"subject_binding": canonical(left), "object_binding": canonical(right)}, rationale, obligations


def _successor(run_id, parent, scope, rationale, obligations):
    return Claim.create(run_id, parent["subject_id"], parent["relation"], parent["object_id"],
                        scope=scope.items(), rationale=rationale, obligations=obligations,
                        evidence_ids=json.loads(parent["evidence_ids"]), predecessor=parent["id"],
                        version=parent["version"] + 1)


def prepare_amendment(claim_id, *, path=STORE, catalogue=None):
    from src.axiom.economic_catalogue import EconomicCatalogue
    from src.axiom.semantic_governance import validate_claim
    catalogue = catalogue or EconomicCatalogue()
    version = graph_version(path=path)
    parent = get_claim(claim_id, path)
    if not version or not parent or parent["predecessor"] or claim_id in dict(version["edges_json"]):
        raise ValueError("Choose an original unpublished claim in the active projection.")
    projection = version["projection_id"]
    valid, detail = validate_claim(claim_id, projection, path=path, catalogue=catalogue)
    if not valid:
        raise ValueError(detail)
    correction, scope, rationale, obligations = _correction(parent, projection, catalogue, path)
    run_id = "amendment:" + uuid4().hex
    claim = _successor(run_id, parent, scope, rationale, obligations)
    save_run(run_id, projection, MODE, {"author": "Axiom coding assistant",
             "method": "deterministic correction prepared for owner review",
             "correction": correction, "predecessor": claim_id}, {"model_calls": 0}, path)
    append_event(run_id, "tool", {"action": "replay_predecessor_evidence",
                 "result": [{"evidence_id": ref} for ref in claim.evidence_ids]}, path)
    save_claim(claim, path)
    finish_run(run_id, "reviewable", correction, path)
    return amendment_package(claim.id, path=path)


def validate_amendment(claim, projection, catalogue, path):
    parent = get_claim(claim["predecessor"], path)
    with reader(path) as db:
        author = db.execute("SELECT mode,status,model_config FROM semantic_run WHERE id=?",
                            (claim["run_id"],)).fetchone()
        prior = db.execute("SELECT projection_id FROM semantic_run WHERE id=?",
                           (parent["run_id"],)).fetchone() if parent else None
    if (not author or author["mode"] != MODE or author["status"] != "reviewable"
            or not prior or prior["projection_id"] != projection or parent["predecessor"]):
        raise ValueError("Invalid amendment provenance or original projection.")
    correction, scope, rationale, obligations = _correction(parent, projection, catalogue, path)
    attribution = json.loads(author["model_config"])
    if attribution.get("correction") != correction or attribution.get("predecessor") != parent["id"]:
        raise ValueError("Amendment attribution does not match its correction.")
    expected = _successor(claim["run_id"], parent, scope, rationale, obligations)
    for key in ("id", "rationale", "relation", "subject_id", "object_id", "version", "predecessor"):
        if claim[key] != getattr(expected, key):
            raise ValueError("Amendment does not match the verified scoped correction.")
    for key in ("scope", "evidence_ids", "obligations", "alternatives"):
        if canonical(json.loads(claim[key])) != canonical(asdict(expected)[key]):
            raise ValueError("Amendment changed validated scope, evidence or obligations.")


def amendment_package(claim_id, *, path=STORE, graph_id=None):
    claim = get_claim(claim_id, path)
    version = graph_version(graph_id, path)
    if not claim or not claim["predecessor"] or not version:
        raise ValueError("Unknown amendment or review graph.")
    with reader(path) as db:
        run = db.execute("SELECT mode,model_config FROM semantic_run WHERE id=?",
                         (claim["run_id"],)).fetchone()
    if run["mode"] != MODE:
        raise ValueError("The claim is not a scoped amendment.")
    result = {"graph_version": version["id"], "claim": claim,
              "predecessor": get_claim(claim["predecessor"], path),
              "authoring": json.loads(run["model_config"]),
              "evidence": evidence_rows(json.loads(claim["evidence_ids"]), path)}
    return result | {"review_digest": digest(result)}


def is_amendment(claim, path=STORE):
    if not claim["predecessor"]:
        return False
    with reader(path) as db:
        return bool(db.execute("SELECT 1 FROM semantic_run WHERE id=? AND mode=?",
                               (claim["run_id"], MODE)).fetchone())
