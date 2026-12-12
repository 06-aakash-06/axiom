"""Compose bounded, capture-pinned semantic claims from model-selected evidence."""
from dataclasses import asdict
import json
from uuid import uuid4

from src.axiom import methodology
from src.axiom.data import QueryError
from src.axiom.datasets import NA, U
from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_contracts import Claim, EvidenceRef, NativeBinding, Obligation, canonical, digest
from src.axiom.semantic_projection import _selector, selector_filter
from src.axiom.semantic_store import (
    add_evidence, append_event, evidence_rows, finish_run, get_claim, graph_version, reader,
    save_claim, save_run,
)

MODE = "evidence_composition_v1"
FACETS = ("measure", "unit", "frequency")
OPERATORS = ("publisher_navigation", "measurement_distinction", "unknown")


def evidence_frame(projection, selectors, *, path, catalogue=None):
    """Resolve the offered bindings and independent publisher passages from pinned sources."""
    if not 2 <= len(selectors) <= 8:
        raise ValueError("Offer two to eight exact binding selectors.")
    catalogue = catalogue or EconomicCatalogue()
    with reader(path) as db:
        row = db.execute("SELECT datasets FROM projection WHERE id=?", (projection,)).fetchone()
        if not row:
            raise ValueError("The evidence projection is unavailable.")
        captures = {item[0]: item[1] for item in json.loads(row["datasets"])}
        bindings = {}
        seen = set()
        for index, selector in enumerate(selectors):
            dataset = selector["dataset"]
            capture = captures.get(dataset)
            if not capture:
                raise ValueError(f"No projected capture for {dataset}.")
            series = catalogue.resolve(selector_filter(selector), capture=capture)
            term = db.execute(
                "SELECT id,dataset,code FROM source_term WHERE projection_id=? AND dataset=? AND code=?",
                (projection, dataset, series.code),
            ).fetchone()
            key = (capture, series.id)
            if not term or key in seen:
                raise ValueError("Each offered series must resolve to a projected term and be unique.")
            seen.add(key)
            descriptor = asdict(series)
            binding = NativeBinding(dataset, series.id, capture, _selector(series), digest(descriptor))
            ref = EvidenceRef.create(dataset, capture, "economic_catalogue_series", series.id,
                                     (("descriptor", canonical(descriptor)),))
            bindings[f"B{index}"] = (dict(term), binding, descriptor, ref)
    documents = {}
    for index, passage in enumerate(methodology.passages()):
        capture = captures.get(passage["dataset"])
        if capture and passage["dataset"] in {selector["dataset"] for selector in selectors}:
            documents[f"D{index}"] = (passage, methodology.evidence_for(passage, capture))
    return bindings, documents


def model_frame(frame):
    bindings, documents = frame
    return {
        "bindings": {handle: {key: descriptor[key] for key in
                     ("dataset", "label", "area", "base_year", "population", "native_edition", *FACETS)}
                     for handle, (_, _, descriptor, _) in bindings.items()},
        "documents": {handle: {key: passage[key] for key in ("locator", "excerpt", "document_scope", "limit")}
                      for handle, (passage, _) in documents.items()},
    }


def _measurement(a, b, facets):
    if not set(facets) & {"measure", "unit"} or any(
        key not in FACETS or a[key] in (None, "", U, NA) or b[key] in (None, "", U, NA) or a[key] == b[key]
        for key in facets
    ):
        raise ValueError("A distinction needs witnessed, known differences in the selected facets, including measure or unit.")
    return {key: (a[key], b[key]) for key in sorted(facets)}


def compile_composition(run_id, frame, decision):
    """Interpret the selected proof; never accept free-text factual claims from the model."""
    if not isinstance(decision, dict) or set(decision) != {"operator", "bindings", "premises"}:
        raise ValueError("Choose one operator, binding list and premise list.")
    operator, handles, premises = (decision[key] for key in ("operator", "bindings", "premises"))
    if operator not in OPERATORS or any(
        not isinstance(values, list) or not all(isinstance(item, str) for item in values)
        or len(values) != len(set(values)) for values in (handles, premises)
    ):
        raise ValueError("The operator and unique premise/binding handles must match the contract.")
    if operator == "unknown":
        if handles or premises:
            raise ValueError("An unknown result must not assert premises or endpoints.")
        return None
    bindings, documents = frame
    if len(handles) != 2 or any(handle not in bindings for handle in handles):
        raise ValueError("Select two offered bindings.")
    left, right = (bindings[handle] for handle in handles)
    if left[0]["id"] == right[0]["id"]:
        raise ValueError("A relationship needs two different projected terms.")
    refs = (left[3].id, right[3].id)
    if operator == "publisher_navigation":
        keys = {documents[handle][0]["key"]: documents[handle][1].id
                for handle in premises if handle in documents}
        if len(premises) != 2 or set(keys) != {"cpi-fuel-source", "ppac-metro-table"}:
            raise ValueError("Publisher navigation requires both applicable publisher premises.")
        a, b = left[2], right[2]
        if (not methodology.matched_fuel(left[0], right[0]) or
                (a["base_year"], a["measure"], a["unit"], a["frequency"]) !=
                ("2024", "index", "index_point", "monthly") or
                (b["area"]["level"], b["measure"], b["unit"], b["frequency"]) !=
                ("city", "price", "INR/litre", "daily")):
            raise ValueError("Publisher premises do not apply to this exact pair of bindings.")
        relation = methodology.RELATION
        scope = methodology.SOURCE_SCOPE | {"binding_role": "scope examples only"}
        rationale = ("MoSPI names PPAC as a source of retail fuel prices. The PPAC metro series is "
                     "available for source context. Exact CPI input lineage remains unknown.")
        obligations = (
            Obligation("documented_publisher_sourcing", "satisfied", (keys["cpi-fuel-source"],)),
            Obligation("published_source_scope", "satisfied", (keys["ppac-metro-table"],)),
            Obligation("non_equivalence_check", "satisfied", tuple(sorted(refs))),
        )
        refs += tuple(keys.values())
    else:
        left, right = sorted((left, right), key=lambda endpoint: endpoint[0]["id"])
        differences = _measurement(left[2], right[2], premises)
        relation = "distinct_from"
        scope = {"authority_scope": "exact native measurement distinction",
                 "differences": canonical(differences),
                 "limits": "scope comparison only; publisher sourcing and observation lineage unknown"}
        rationale = ("The two bound series report different " + ", ".join(differences)
                     + " values. Treat them as separate measurements.")
        obligations = (Obligation("distinguishing_feature", "satisfied", tuple(sorted(refs))),)
    for role, (_, binding, descriptor, ref) in (("subject", left), ("object", right)):
        scope[role + "_binding"] = canonical(asdict(binding) | {
            "evidence_id": ref.id, "calendar": descriptor["calendar"],
            "transaction_stage": descriptor["transaction_stage"],
        })
    scope["proof_type"] = MODE
    return Claim.create(run_id, left[0]["id"], relation, right[0]["id"], scope=scope.items(),
                        rationale=rationale, evidence_ids=refs, obligations=obligations)


def save_composition(question, projection, selectors, decision, *, frame_digest, path):
    frame = evidence_frame(projection, selectors, path=path)
    if digest(model_frame(frame)) != frame_digest:
        raise ValueError("The offered evidence changed before compilation.")
    run_id = "composition:" + uuid4().hex
    claim = compile_composition(run_id, frame, decision)
    config = {"question": question, "selectors": selectors, "decision": decision,
              "frame_digest": frame_digest}
    save_run(run_id, projection, MODE, config, {}, path)
    bindings, documents = frame
    refs = [item[3] for item in bindings.values()] + [item[1] for item in documents.values()]
    for ref in refs:
        add_evidence(ref, path)
    append_event(run_id, "tool", {"action": "resolve_composition_evidence",
                                 "result": [{"evidence_id": ref.id} for ref in refs]}, path)
    if claim:
        save_claim(claim, path)
    finish_run(run_id, "reviewable" if claim else "abstained",
               "Compiled evidence composition." if claim else "No supported construction selected.", path)
    return claim


def validate_composition(claim, projection, config, catalogue, path):
    frame = evidence_frame(projection, config["selectors"], path=path, catalogue=catalogue)
    if digest(model_frame(frame)) != config["frame_digest"]:
        raise ValueError("The offered composition evidence has changed.")
    expected = compile_composition(claim["run_id"], frame, config["decision"])
    if not expected:
        raise ValueError("An unknown composition cannot produce a claim.")
    for key, value in asdict(expected).items():
        if key == "status":
            continue
        stored = json.loads(claim[key]) if key in {"scope", "obligations", "evidence_ids", "alternatives"} else claim[key]
        if canonical(stored) != canonical(value):
            raise ValueError(f"Claim differs from its compiled evidence proof: {key}.")


def composition_package(claim_id, *, path, graph_id=None):
    claim = get_claim(claim_id, path)
    graph = graph_version(graph_id, path)
    if not claim or not graph:
        raise QueryError("Unknown composition or graph version.")
    with reader(path) as db:
        run = db.execute("SELECT mode,model_config,projection_id FROM semantic_run WHERE id=?",
                         (claim["run_id"],)).fetchone()
    if run["mode"] != MODE or graph["projection_id"] != run["projection_id"]:
        raise QueryError("The claim is not a composition in this graph projection.")
    packet = {"graph_version": graph["id"], "claim": claim, "decision": json.loads(run["model_config"]),
              "evidence": evidence_rows(json.loads(claim["evidence_ids"]), path)}
    return packet | {"review_digest": digest(packet)}
