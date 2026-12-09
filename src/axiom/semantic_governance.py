"""Deterministic claim checks and trusted local publication for semantic knowledge."""
from getpass import getuser
import json

from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_contracts import EvidenceRef, RELATIONS
from src.axiom.semantic_projection import DATASET_IDS
from src.axiom.semantic_store import (
    STORE, evidence_rows, get_claim, record_decision, set_claim_status, writer,
)

REQUIRED_OBLIGATIONS = {
    "denotes": ("definition_match", "native_identity", "counterexample_search"),
    "is_a": ("definition_scope", "hierarchy_check", "counterexample_search"),
    "semantic_equivalent": ("definition_match", "scope_match", "counterexample_search"),
    "related_to": ("relationship_basis", "non_equivalence_check"),
    "distinct_from": ("distinguishing_feature",),
    "variant_of": ("variant_attribute", "broader_concept_check"),
    "potentially_influences": ("mechanism_rationale", "alternative_explanation", "testable_observation"),
}


def validate_claim(claim_id, projection_id, *, path=STORE, catalogue=None):
    """Check run-scoped evidence integrity; this does not prove semantic sufficiency."""
    catalogue = catalogue or EconomicCatalogue()
    claim = get_claim(claim_id, path)
    if not claim:
        return False, "Unknown semantic claim."
    if claim["relation"] not in RELATIONS:
        return False, "Unsupported claim relation."
    from src.axiom.semantic_store import reader
    with reader(path) as db:
        run = db.execute("SELECT projection_id,model_config FROM semantic_run WHERE id=?",
                         (claim["run_id"],)).fetchone()
        if not run or run["projection_id"] != projection_id:
            return False, "Claim and evidence must be reviewed in their originating projection."
        projection = db.execute("SELECT datasets FROM projection WHERE id=?", (projection_id,)).fetchone()
        if not projection:
            return False, "The originating projection is unavailable."
        captures = {item[0]: item[1] for item in json.loads(projection["datasets"])}
        terms = {row[0] for row in db.execute(
            "SELECT id FROM source_term WHERE projection_id=?", (projection_id,)
        )}
        concepts = {row[0] for row in db.execute(
            "SELECT id FROM semantic_concept WHERE run_id=?", (claim["run_id"],)
        )}
        tool_events = db.execute(
            "SELECT payload FROM run_event WHERE run_id=? AND kind='tool' ORDER BY sequence",
            (claim["run_id"],),
        ).fetchall()

    exposed_evidence = set()

    def collect_handles(value):
        if isinstance(value, dict):
            handle = value.get("evidence_id")
            if isinstance(handle, str):
                exposed_evidence.add(handle)
            for child in value.values():
                collect_handles(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                collect_handles(child)

    for event_row in tool_events:
        tool_event = json.loads(event_row["payload"])
        if tool_event.get("action") not in {"propose", "finish"}:
            collect_handles(tool_event.get("result"))
    endpoints = {claim["subject_id"], claim["object_id"]}
    if any(endpoint not in terms and endpoint not in concepts for endpoint in endpoints):
        return False, "A semantic endpoint is unavailable in the current graph."
    evidence_ids = tuple(json.loads(claim["evidence_ids"]))
    evidence = evidence_rows(evidence_ids, path)
    if not evidence_ids or len(evidence) != len(set(evidence_ids)):
        return False, "Claim evidence is missing or unresolved."
    if not set(evidence_ids) <= exposed_evidence:
        return False, "Claim evidence was not exposed by tools in its authoring run."
    for item in evidence:
        if item["dataset"] not in DATASET_IDS:
            return False, "Evidence cites an unknown dataset."
        available = {record.id for record in catalogue.captures(item["dataset"])}
        if item["capture_id"] not in available or item["capture_id"] != captures.get(item["dataset"]):
            return False, "Evidence capture is no longer resolvable."
        content = tuple(sorted(map(tuple, item["content"])))
        replayed = EvidenceRef.create(item["dataset"], item["capture_id"], item["authority"],
                                      item["locator"], content)
        if replayed.id != item["id"] or replayed.digest != item["digest"]:
            return False, "Stored evidence record digest is internally inconsistent."
    obligations = json.loads(claim["obligations"])
    found = {item["name"]: item for item in obligations}
    for required in REQUIRED_OBLIGATIONS[claim["relation"]]:
        item = found.get(required)
        if not item:
            return False, f"Required evidence obligation is absent: {required}."
        if item["status"] not in {"satisfied", "model_asserted"}:
            return False, f"Required evidence obligation is {item['status']}: {required}."
        references = set(item.get("evidence_ids", ()))
        if not references or not references <= set(evidence_ids):
            return False, f"Required evidence is not bound to obligation: {required}."
        if not references <= exposed_evidence:
            return False, f"Obligation evidence was not exposed in the authoring run: {required}."
    model_config = json.loads(run["model_config"])
    if not model_config:
        return False, "The authoring run configuration is unavailable."
    return True, ("Run-scoped evidence integrity and obligation references pass. "
                  "This is not independent proof of semantic sufficiency; a trusted human must review it.")


def review_claim(claim_id, decision, reason, expected_graph_version, *, reviewer=None,
                 projection_id=None, path=STORE, catalogue=None):
    """Only a local trusted operator can publish a semantic claim."""
    current_user = getuser()
    reviewer = reviewer or current_user
    if reviewer.casefold() != current_user.casefold():
        raise PermissionError("Review attribution must match the local operating-system account.")
    if decision not in {"publish", "reject", "leave_unresolved"} or not reason.strip():
        raise ValueError("Select publish, reject or leave_unresolved with a reason.")
    claim = get_claim(claim_id, path)
    if not claim:
        raise ValueError("Unknown semantic claim.")
    if claim["status"] in {"published", "reviewed", "rejected"}:
        raise ValueError("Published or terminal claims require a new version to change.")
    projection_id = projection_id or _active_projection(path)
    next_status = {
        "publish": "reviewed" if claim["relation"] == "potentially_influences" else "published",
        "reject": "rejected",
        "leave_unresolved": "unresolved",
    }[decision]
    if decision == "publish":
        valid, explanation = validate_claim(claim_id, projection_id, path=path, catalogue=catalogue)
        if not valid:
            raise ValueError(explanation)
    decision_label = {"publish": "human_publish", "reject": "human_reject",
                      "leave_unresolved": "human_unresolved"}[decision]
    return record_decision(
        claim_id, decision_label, reviewer, reason, expected_graph_version, next_status, projection_id, path,
    )


def _active_projection(path):
    from src.axiom.semantic_store import graph_version
    version = graph_version(path=path)
    if not version:
        raise ValueError("There is no active graph version.")
    return version["projection_id"]


def validate_evidence_handle(evidence_id, *, path=STORE):
    rows = evidence_rows((evidence_id,), path)
    return rows[0] if rows else None


def mark_adjudicated(claim_id, status, reason, projection_id, *, path=STORE):
    if status not in {"adjudicated", "unresolved", "rejected"}:
        raise ValueError("Invalid adjudication status.")
    set_claim_status(claim_id, status, reason, projection_id, path)
