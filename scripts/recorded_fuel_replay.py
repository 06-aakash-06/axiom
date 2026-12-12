"""Replay the recorded fuel publication and observation without a publication API."""
from dataclasses import asdict
import json

from scripts.compact_reviewer import SEMANTIC_STORE
from src.axiom import methodology
from src.axiom.datasets import FrozenDatasets, Request
from src.axiom.graph_neighborhood import _adjacency, _breadth_first, _path_record
from src.axiom.graph_reader import _path_is_contiguous
from src.axiom.semantic_contracts import Claim, EvidenceRef, Obligation, canonical, digest, stable_id
from src.axiom.semantic_ontology import Edge, Kind, Node, Ontology, Relation
from src.axiom.semantic_store import latest_projection, lookup_term
from src.discovery.fixtures import ROOT

RECORD = ROOT / "artifacts/submission/fuel-recorded-replay.json"
RECORD_DIGEST = "dbb29a25152b6a64dffbfd3745829461dd0e32a69732e8f5cd46b190ef0439ba"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def replay_path():
    record = json.loads(RECORD.read_text())
    require(digest(record) == RECORD_DIGEST, "The historical export does not match its published digest.")
    claim, before, after, decision = (record[key] for key in ("claim", "before", "after", "decision"))
    scope = dict(json.loads(claim["scope"]))
    obligations = tuple(Obligation(**item) for item in json.loads(claim["obligations"]))
    rebuilt = Claim.create(
        claim["run_id"], claim["subject_id"], claim["relation"], claim["object_id"],
        scope=scope.items(), rationale=claim["rationale"], evidence_ids=json.loads(claim["evidence_ids"]),
        obligations=obligations, alternatives=json.loads(claim["alternatives"]),
        version=claim["version"], predecessor=claim["predecessor"],
    )
    require(rebuilt.id == claim["id"] and rebuilt.predecessor == record["predecessor"]["id"],
            "The historical claim identity or amendment link changed.")
    require({key: scope[key] for key in methodology.SOURCE_SCOPE} == methodology.SOURCE_SCOPE,
            "The recorded authority must be publisher-level navigation.")
    for version in (before, after):
        graph_digest = digest((version["projection_id"], version["edges_json"]))
        require(graph_digest == version["digest"] and version["id"] == "graph:" + graph_digest,
                "The historical graph snapshot failed hash replay.")
    require(
        before["id"] == after["parent_id"] == decision["expected_graph_version"]
        and before["projection_id"] == after["projection_id"]
        and claim["id"] not in dict(before["edges_json"])
        and dict(after["edges_json"]) == dict(before["edges_json"]) | {claim["id"]: "published"}
        and after["decision_sequence"] == decision["sequence"]
        and decision["decision"] == "human_publish" and decision["claim_id"] == claim["id"],
        "The historical decision must correspond to one published edge.",
    )
    refs = {card["id"]: card for card in record["evidence"]}
    for card in refs.values():
        evidence = EvidenceRef.create(
            card["dataset"], card["capture_id"], card["authority"], card["locator"], card["content"],
        )
        require(evidence.id == card["id"] and evidence.digest == card["digest"], "A source card changed.")
        if card["authority"] == methodology.AUTHORITY:
            require(methodology.matches_passage(card), "The methodology passage differs from its pinned record.")

    source, target = record["terms"]
    for term in (source, target):
        require(term["id"] == stable_id("term", term["dataset"], term["namespace"], term["code"]),
                "A recorded endpoint does not have its publisher-native identity.")
    require(methodology.matched_fuel(source, target), "The two terms do not match the documented fuel scope.")
    nodes = [Node(term["id"], Kind.SOURCE_TERM, term["label"],
                  attributes=(("evidence_id", term["evidence_id"]),)) for term in (source, target)]
    edge = Edge(claim["subject_id"], Relation(claim["relation"]), claim["object_id"],
                claim["rationale"], rebuilt.evidence_ids[0], claim_id=rebuilt.id,
                version=rebuilt.version, evidence_requirements=tuple(item.name for item in obligations))
    ontology = Ontology(nodes, [edge])
    edge_card = {"id": edge.id, "source": edge.subject, "target": edge.object,
                 "claim_id": edge.claim_id, "authority": "human_reviewed", "evidence_ids": rebuilt.evidence_ids}
    edge_map = {edge.id: edge_card}
    reached, parents, _ = _breadth_first(source["id"], _adjacency([edge_card]), 1)
    require(target["id"] in reached, "The recorded graph target is unreachable from the source term.")
    path = _path_record(source["id"], target["id"], parents, edge_map, ontology.nodes)
    path["path_id"] = "P" + digest((after["id"], source["id"], path["node_ids"], path["edge_ids"]))[:12]
    historic_path = record["path"]
    require(_path_is_contiguous(path, edge_map) and all(
        canonical(path[field]) == canonical(historic_path[field])
        for field in ("path_id", "node_ids", "edge_ids", "edge_directions", "evidence_ids", "claim_ids")
    ), "The published relationship did not replay to the recorded path.")
    require(set(path["evidence_ids"]) == set(refs), "The historical evidence bundle is incomplete.")

    left, right = (json.loads(scope[key]) for key in ("subject_binding", "object_binding"))
    for binding, term in ((left, source), (right, target)):
        card = refs[binding["evidence_id"]]
        descriptor = json.loads(dict(card["content"])["descriptor"])
        require(card["authority"] == "economic_catalogue_series"
                and card["locator"] == binding["series_id"] and card["capture_id"] == binding["capture_id"]
                and digest(descriptor) == binding["descriptor_digest"]
                and descriptor["code"] == term["code"], "The recorded source scope failed binding replay.")
    return record, path, edge


def replay():
    record, path, edge = replay_path()
    claim, before, after, decision = (record[key] for key in ("claim", "before", "after", "decision"))
    source, target = record["terms"]
    scope = dict(json.loads(claim["scope"]))
    right = json.loads(scope["object_binding"])
    expected = record["expected_observation"]
    native = right["selector"]
    request = Request("ppac", native["code"], native["area"]["path"][-1], expected["period"],
                      native["unit"], native["frequency"])
    result = FrozenDatasets().retrieve(request)
    require(FrozenDatasets().verify(request, result)
            and right["capture_id"] == "ppac:" + result.source.digest
            and str(result.value) == expected["value"] and request.unit == expected["unit"]
            and request.geography == expected["city"] and result.source.url == expected["source"]
            and tuple(result.locators) == tuple(expected["locators"]), "The native PPAC observation failed replay.")

    projection = latest_projection(SEMANTIC_STORE)
    present = {term["dataset"]: bool(lookup_term(projection["id"], term["id"], path=SEMANTIC_STORE))
               for term in (source, target)}
    return {
        "mode": "recorded human approval, model-free path replay", "new_decisions": 0, "model_calls": 0,
        "graph_before": before["id"], "graph_after": after["id"],
        "historic_review_digest": decision["review_digest"],
        "claim_id": claim["id"], "predecessor": claim["predecessor"],
        "path_id": path["path_id"], "edge_id": edge.id, "citations_replayed": len(path["evidence_ids"]),
        "compact_endpoint_terms_present": present, "authority": scope["authority_scope"],
        "verified_ppac": {"city": request.geography, "period": request.period, "unit": request.unit,
                          "value_exact": str(result.value), "value_decimal": f"{float(result.value):.2f}",
                          "source_url": result.source.url, "source_sha256": result.source.digest,
                          "locators": result.locators},
        "historical_live_reader": record["matched_live_reader"],
    }


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, indent=2))
