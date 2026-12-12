"""Deterministic claim checks and trusted local publication for semantic knowledge."""
from getpass import getuser
import json

from src.axiom.economic_catalogue import EconomicCatalogue
from src.axiom.semantic_contracts import EvidenceRef, RELATIONS
from src.axiom.semantic_projection import DATASET_IDS, selector_filter
from src.axiom.methodology import AUTHORITY, RELATION, SOURCE_SCOPE, matched_fuel, matches_passage
from src.axiom.semantic_store import (
    STORE, evidence_rows, get_claim, record_decision, set_claim_status, writer,
)

REQUIRED_OBLIGATIONS = {
    "denotes": ("definition_match", "native_identity", "counterexample_search"),
    "is_a": ("definition_scope", "hierarchy_check", "counterexample_search"),
    "semantic_equivalent": ("definition_match", "scope_match", "counterexample_search"),
    "related_to": ("relationship_basis", "non_equivalence_check"),
    RELATION: ("documented_publisher_sourcing", "published_source_scope", "non_equivalence_check"),
    "distinct_from": ("distinguishing_feature",),
    "variant_of": ("variant_attribute", "broader_concept_check"),
    "potentially_influences": ("mechanism_rationale", "alternative_explanation", "testable_observation"),
}


def native_contrast_scope(rows):
    """Derive the assertion boundary from two exact native-series evidence cards."""
    if len(rows) != 2 or any(row["authority"] != "economic_catalogue_series" for row in rows):
        raise ValueError("A native scope contrast needs two exact series descriptors.")
    descriptors = [json.loads(dict(row["content"])["descriptor"]) for row in rows]
    left, right = descriptors
    facets = ("measure", "unit", "frequency", "area", "calendar", "base_year")
    differences = [name for name in facets if left[name] != right[name]
                   and "unknown" not in (left[name], right[name])]
    if not differences:
        raise ValueError("No material, known scope difference was verified.")
    return {
        "authority_scope": "exact native measurement distinction",
        "differences": ", ".join(differences),
        "permitted_use": "compare measurement scope or exclude direct substitution",
        "limits": "no equivalence, observation lineage, statistical association or causal inference",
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
    if any(item["authority"] == AUTHORITY and not matches_passage(item) for item in evidence):
        return False, "Methodology evidence does not match the pinned source passage and locator."
    scoped_contrast = (claim["relation"] == "distinct_from" and
                       dict(json.loads(claim["scope"])).get("authority_scope") ==
                       "exact native measurement distinction")
    if scoped_contrast:
        from dataclasses import asdict
        from src.axiom.semantic_projection import _selector
        scope_refs = next((item["evidence_ids"] for item in obligations
                           if item["name"] == "distinguishing_feature"), ())
        rows = [item for item in evidence if item["id"] in scope_refs]
        try:
            if dict(json.loads(claim["scope"])) != native_contrast_scope(rows):
                return False, "The proposed scope does not match the validated measurement contrast."
            resolved_endpoints = set()
            with reader(path) as db:
                for row in rows:
                    binding = db.execute(
                        "SELECT term_id,selector FROM native_binding WHERE projection_id=? AND "
                        "dataset=? AND series_id=? AND capture_id=?",
                        (projection_id, row["dataset"], row["locator"], row["capture_id"]),
                    ).fetchone()
                    if binding is None:
                        return False, "The distinction cites a series outside the projected bindings."
                    resolved_endpoints.add(binding["term_id"])
                    selector = json.loads(binding["selector"])
                    series = catalogue.resolve(selector_filter(selector), capture=row["capture_id"])
                    if (series.id != row["locator"] or
                            json.loads(json.dumps(_selector(series))) != selector or
                            json.loads(json.dumps(asdict(series))) !=
                            json.loads(dict(row["content"])["descriptor"])):
                        return False, "A distinction citation does not replay against its native descriptor."
            if resolved_endpoints != endpoints:
                return False, "Native scope citations must rebind to both exact endpoints."
        except (ValueError, TypeError, KeyError, OSError):
            return False, "Could not replay the native scope contrast."
    if claim["relation"] == RELATION:
        from src.axiom.semantic_store import lookup_term
        left, right = (lookup_term(projection_id, endpoint, path=path)
                       for endpoint in (claim["subject_id"], claim["object_id"]))
        if not matched_fuel(left, right) or dict(json.loads(claim["scope"])) != SOURCE_SCOPE:
            return False, "The documented source scope requires an exact base-2024 CPI fuel item and its corresponding PPAC product."
        refs = {item["id"]: item for item in evidence}
        for name, key in (("documented_publisher_sourcing", "cpi-fuel-source"),
                          ("published_source_scope", "ppac-metro-table")):
            matching = next((item for item in obligations if item["name"] == name), {})
            if not any(
                ref in refs and refs[ref]["authority"] == AUTHORITY
                and dict(refs[ref]["content"]).get("key") == key
                for ref in matching.get("evidence_ids", ())
            ):
                return False, f"Required publisher evidence is missing: {name}."
        contrast = next((item for item in obligations if item["name"] == "non_equivalence_check"), {})
        descriptors = {}
        for ref in contrast.get("evidence_ids", ()):
            item = refs.get(ref)
            if item and item["authority"] == "economic_catalogue_series":
                try:
                    descriptors[item["dataset"]] = json.loads(dict(item["content"])["descriptor"])
                except (KeyError, TypeError, ValueError):
                    return False, "A native-series scope citation has an invalid descriptor."
        native_cpi, native_ppac = descriptors.get("cpi", {}), descriptors.get("ppac", {})
        if (native_cpi.get("code"), native_cpi.get("base_year"), native_cpi.get("measure"),
                native_cpi.get("unit"), native_cpi.get("frequency")) != (
                    left["code"], "2024", "index", "index_point", "monthly"):
            return False, "The left citation must be the corresponding base-2024 CPI fuel index."
        if (native_ppac.get("code") != right["code"] or native_ppac.get("unit") != "INR/litre"
                or native_ppac.get("measure") != "price"
                or (native_ppac.get("area") or {}).get("level") != "city"):
            return False, "The right citation must be the corresponding PPAC city retail price."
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
