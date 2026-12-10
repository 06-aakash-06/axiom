"""Bounded read-only projection of authoritative and exploratory Axiom knowledge."""
import json

from src.axiom.semantic_store import STORE, latest_projection, reader


def build_exploratory_graph(*, run_id=None, limit=24, path=STORE):
    """Return sanitized graph data without promoting exploration into the ontology."""
    if type(limit) is not int or not 1 <= limit <= 64:
        raise ValueError("Graph limit must be between 1 and 64.")
    projection = latest_projection(path)
    if not projection:
        return {"projection_id": None, "read_only": True, "nodes": [], "edges": [],
                "truncated": False}
    projection_id = projection["id"]
    nodes, edges = [], []
    with reader(path) as db:
        terms = db.execute(
            "SELECT id,dataset,namespace,code,label,parent_id,evidence_id FROM source_term "
            "WHERE projection_id=? ORDER BY dataset,label,id LIMIT ?",
            (projection_id, limit + 1),
        ).fetchall()
        evidence_ids = tuple(dict.fromkeys(row["evidence_id"] for row in terms))
        evidence_rows = []
        if evidence_ids:
            marks = ",".join("?" for _ in evidence_ids)
            evidence_rows = db.execute(
                f"SELECT id,dataset,capture_id,authority,locator,digest FROM evidence "
                f"WHERE id IN ({marks}) ORDER BY id LIMIT ?", (*evidence_ids, limit + 1),
            ).fetchall()
        bindings = db.execute(
            "SELECT term_id,dataset,series_id,capture_id,selector,descriptor_digest "
            "FROM native_binding WHERE projection_id=? ORDER BY dataset,series_id,capture_id LIMIT ?",
            (projection_id, limit * 2 + 1),
        ).fetchall()
        claims = db.execute(
            "SELECT c.id,c.subject_id,c.relation,c.object_id,c.rationale,c.evidence_ids,c.status "
            "FROM claim c JOIN semantic_run r ON r.id=c.run_id WHERE r.projection_id=? "
            "ORDER BY c.created_at,c.id LIMIT ?",
            (projection_id, limit + 1),
        ).fetchall()
        concepts = db.execute(
            "SELECT id,label,definition,source_term_ids,run_id FROM semantic_concept "
            "WHERE run_id IN (SELECT id FROM semantic_run WHERE projection_id=?) "
            "ORDER BY id LIMIT ?", (projection_id, limit + 1),
        ).fetchall()
        candidates_query = (
            "SELECT id,run_id,left_binding,right_binding,profile_id,qualification,selection_lineage,status,blockers "
            "FROM investigation_candidate WHERE projection_id=?"
        )
        params = [projection_id]
        if run_id:
            candidates_query += " AND run_id=?"
            params.append(run_id)
        candidates = db.execute(candidates_query + " ORDER BY created_at,id LIMIT ?",
                                (*params, limit + 1)).fetchall()
        hypotheses_query = (
            "SELECT id,run_id,version,predecessor,payload,status FROM investigation_hypothesis "
            "WHERE projection_id=?"
        )
        hypothesis_params = [projection_id]
        if run_id:
            hypotheses_query += " AND run_id=?"
            hypothesis_params.append(run_id)
        hypotheses = db.execute(hypotheses_query + " ORDER BY created_at,id LIMIT ?",
                                (*hypothesis_params, limit + 1)).fetchall()
        plans_query = (
            "SELECT p.candidate_id,p.plan,p.outcome,p.replay FROM investigation_plan p "
            "JOIN investigation_candidate c ON c.id=p.candidate_id WHERE c.projection_id=?"
        )
        plan_params = [projection_id]
        if run_id:
            plans_query += " AND c.run_id=?"
            plan_params.append(run_id)
        plans = db.execute(plans_query + " ORDER BY p.created_at,p.candidate_id LIMIT ?",
                           (*plan_params, limit + 1)).fetchall()
        event_rows = []
        if run_id:
            event_rows = db.execute(
                "SELECT kind,payload FROM run_event WHERE run_id=? AND kind IN "
                "('critic_decision','evidence_delivery','analyst_reconsideration','final_critic',"
                "'existing_route_receipt') "
                "ORDER BY sequence LIMIT ?", (run_id, limit + 1),
            ).fetchall()

        latest_claim_status = {}
        for row in claims:
            status = db.execute(
                "SELECT status FROM claim_status_event WHERE claim_id=? "
                "ORDER BY sequence DESC LIMIT 1", (row["id"],),
            ).fetchone()
            latest_claim_status[row["id"]] = status["status"] if status else row["status"]

    truncated = any(len(rows) > limit for rows in (terms, evidence_rows, concepts, claims, candidates,
                                                    hypotheses, plans, event_rows)) or len(bindings) > limit * 2
    def term_node_id(value):
        return value if value.startswith("term:") else "term:" + value
    for row in terms[:limit]:
        term_id = term_node_id(row["id"])
        nodes.append({"id": term_id, "kind": "publisher_native_term",
                      "label": row["label"], "dataset": row["dataset"],
                      "namespace": row["namespace"], "native_code": row["code"],
                      "parent_id": row["parent_id"], "evidence_id": row["evidence_id"],
                      "authority": "publisher_derived_structure", "status": "native_identity"})
    for row in evidence_rows[:limit]:
        nodes.append({"id": row["id"], "kind": "source_capture", "dataset": row["dataset"],
                      "capture_id": row["capture_id"], "authority": row["authority"],
                      "locator": row["locator"], "digest": row["digest"],
                      "status": "captured_identity_only", "content_included": False})
        edges.append({"source": term_node_id(next(
            term["id"] for term in terms if term["evidence_id"] == row["id"])),
            "target": row["id"], "relation": "grounded_by_capture",
            "authority": "publisher_derived_structure"})
    for row in bindings[:limit * 2]:
        series_id = f"series:{row['dataset']}:{row['series_id']}:{row['capture_id']}"
        if not any(node["id"] == series_id for node in nodes):
            nodes.append({"id": series_id, "kind": "native_series_capture",
                          "dataset": row["dataset"], "series_id": row["series_id"],
                          "capture_id": row["capture_id"], "selector": json.loads(row["selector"]),
                          "descriptor_digest": row["descriptor_digest"],
                          "authority": "exact_native_binding", "status": "resolved_identity"})
        edges.append({"source": term_node_id(row["term_id"]), "target": series_id,
                      "relation": "binds_exact_native_series", "authority": "publisher_derived_structure"})
    for row in concepts[:limit]:
        nodes.append({"id": row["id"], "kind": "semantic_concept", "label": row["label"],
                      "definition": row["definition"], "authority": "semantic_review",
                      "status": "exploratory_concept_record"})
        for term_id in json.loads(row["source_term_ids"]):
            edges.append({"source": term_node_id(term_id), "target": row["id"],
                          "relation": "proposed_concept_denotation", "authority": "semantic_review"})
    for row in claims[:limit]:
        status = latest_claim_status.get(row["id"], row["status"])
        authority = "human_reviewed_knowledge" if status in {"reviewed", "published"} else "unpublished_semantic_proposal"
        nodes.append({"id": row["id"], "kind": "semantic_claim", "relation": row["relation"],
                      "rationale": row["rationale"], "status": status, "authority": authority,
                      "evidence_ids": json.loads(row["evidence_ids"])})
        edges.append({"source": row["id"], "target": row["subject_id"],
                      "relation": "claim_subject", "authority": authority})
        edges.append({"source": row["id"], "target": row["object_id"],
                      "relation": row["relation"], "authority": authority})
    candidate_ids = set()
    for row in candidates[:limit]:
        candidate_ids.add(row["id"])
        left_binding = json.loads(row["left_binding"])
        right_binding = json.loads(row["right_binding"])
        endpoints = []
        for binding in (left_binding, right_binding):
            endpoint = (f"series:{binding['dataset']}:{binding['series_id']}:{binding['capture_id']}")
            endpoints.append(endpoint)
        nodes.append({"id": row["id"], "kind": "investigation_candidate",
                      "profile_id": row["profile_id"], "status": row["status"],
                      "native_endpoints": [left_binding, right_binding],
                      "qualification": json.loads(row["qualification"]),
                      "selection_lineage": json.loads(row["selection_lineage"]),
                      "blockers": json.loads(row["blockers"]),
                      "authority": "exploratory_statistical"})
        for endpoint in endpoints:
            edges.append({"source": row["id"], "target": endpoint,
                          "relation": "tests_exact_native_binding",
                          "authority": "exploratory_statistical"})
    hypothesis_by_id = {}
    for row in hypotheses[:limit]:
        payload = json.loads(row["payload"])
        node = {"id": row["id"], "kind": "mechanism_hypothesis",
                "version": row["version"], "predecessor": row["predecessor"],
                "status": row["status"], "statement": payload.get("statement"),
                "mechanism_hypothesis": payload.get("mechanism_hypothesis"),
                "rival_explanation": payload.get("rival_explanation"),
                "discriminating_observable": payload.get("discriminating_observable"),
                "variables": payload.get("variables", ()),
                "source_assertion_review": payload.get("source_assertion_review"),
                "exposure": payload.get("exposure"), "authority": "exploratory_hypothesis"}
        nodes.append(node)
        hypothesis_by_id[row["id"]] = row
        candidate_id = payload.get("candidate_id")
        if candidate_id in candidate_ids:
            edges.append({"source": candidate_id, "target": row["id"],
                          "relation": "has_hypothesis", "authority": "exploratory_hypothesis"})
        if row["predecessor"]:
            edges.append({"source": row["predecessor"], "target": row["id"],
                          "relation": "revised_as", "authority": "exploratory_hypothesis"})
    for row in plans[:limit]:
        if row["candidate_id"] not in candidate_ids:
            continue
        plan, outcome, replay = (json.loads(row[key]) for key in ("plan", "outcome", "replay"))
        lag_zero = next((item for item in outcome.get("lag_results", ())
                         if item.get("lag_months") == 0), {})
        replayed = bool(replay.get("fully_verified"))
        relationship_id = "relationship:" + row["candidate_id"]
        nodes.append({"id": relationship_id, "kind": "descriptive_relationship",
                      "candidate_id": row["candidate_id"], "profile_id": plan.get("profile_id"),
                      "sample_size": lag_zero.get("usable_paired_changes"),
                      "pearson": lag_zero.get("pearson") if replayed else None,
                      "replay_status": replay.get("status", "unavailable"),
                      "source_integrity": outcome.get("source_verification", {}).get("status"),
                      "status": "replayed_descriptive" if replayed else "withheld_unverified",
                      "authority": "exploratory_statistical", "is_semantic_or_causal": False})
        edges.append({"source": row["candidate_id"], "target": relationship_id,
                      "relation": "has_replayed_result", "authority": "exploratory_statistical"})
    for index, row in enumerate(event_rows[:limit]):
        payload = json.loads(row["payload"])
        handle = f"workflow-event:{run_id}:{index}"
        if row["kind"] == "critic_decision":
            item = {"id": handle, "kind": "criticism",
                    "finding": payload.get("decision", {}).get("finding"),
                    "requested_action": payload.get("decision", {}).get("requested_action"),
                    "status": payload.get("status"), "authority": "exploratory_criticism"}
        elif row["kind"] == "evidence_delivery":
            item = {"id": handle, "kind": "evidence_delivery",
                    "delivered": payload.get("delivered"),
                    "applicable_count": payload.get("applicable_count"),
                    "evidence_handles": payload.get("evidence_handles", ()),
                    "status": "applicability_checked", "authority": "documentary_evidence"}
        elif row["kind"] == "analyst_reconsideration":
            decision = payload.get("decision", {})
            item = {"id": handle, "kind": "analyst_reconsideration",
                    "disposition": decision.get("disposition"),
                    "new_evidence_effect": decision.get("new_evidence_effect"),
                    "reason": decision.get("reason"),
                    "status": payload.get("status"), "authority": "exploratory_analyst_decision"}
        elif row["kind"] == "existing_route_receipt":
            item = {"id": handle, "kind": "existing_application_receipt",
                    "receipt_id": payload.get("receipt_id"), "receipt_kind": payload.get("kind"),
                    "summary": payload.get("summary"), "verified": payload.get("verified"),
                    "provenance": payload.get("provenance", {}),
                    "status": "verified_receipt" if payload.get("verified") else "unverified_receipt",
                    "authority": "existing_factual_or_investigation_route"}
        else:
            item = {"id": handle, "kind": "final_critic", "status": payload.get("status"),
                    "authority": "exploratory_criticism"}
        nodes.append(item)
    truncated = truncated or len(nodes) > limit * 4 or len(edges) > limit * 8
    return {"projection_id": projection_id, "run_id": run_id, "read_only": True,
            "authority_partitions": ["publisher_derived_structure", "semantic_review",
                                     "exploratory_statistical", "human_reviewed_knowledge"],
            "nodes": nodes[:limit * 4], "edges": edges[:limit * 8], "truncated": truncated,
            "causal_or_semantic_promotion": False}
