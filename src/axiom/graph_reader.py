"""Evidence-bound graph reading that composes with the shared semantic graph."""
import json
from dataclasses import asdict
import re
import uuid

from src.axiom.data import QueryError
from src.axiom.graph_neighborhood import graph_neighborhood
from src.axiom.methodology import RELATION as SOURCE_RELATION, SOURCE_SCOPE
from src.axiom.semantic_store import (
    STORE, evidence_rows, graph_version as read_graph_version,
)


MAX_READER_EVIDENCE = 8
MAX_READER_PATHS = 12
_SOURCE_NAMES = {
    "cpi": "MoSPI CPI", "wpi": "MoSPI WPI",
    "kerala_market": "Kerala DES market prices",
    "kerala_des": "Kerala DES state prices",
    "kerala_agriculture": "Kerala agriculture",
    "ppac": "PPAC fuel prices",
}
_EVIDENCE_FIELDS = {
    "area", "base_year", "calendar", "category_path", "definition",
    "frequency", "geography", "label", "measure", "measurements", "native_labels",
    "population", "product", "transaction_stage", "unit", "units",
    "document_scope", "excerpt", "limit",
}
_METADATA_AUTHORITIES = {
    "official_catalogue_metadata", "captured_official_source",
    "captured_source_term_metadata", "economic_catalogue_series", "official_publisher_methodology",
}
_READER_REASON_CODES = (
    "identity_only", "related_context", "scope_not_aligned",
    "direct_join_blocked", "more_evidence_needed",
    "no_published_path", "no_applicable_evidence", "question_out_of_scope",
)
_NEXT_ACTIONS_BY_USE = {
    "metadata_identity_only": {"inspect_native_series", "compare_scope_metadata"},
    "context_only": {
        "retain_as_context", "inspect_native_series", "compare_scope_metadata",
        "request_more_evidence",
    },
    "scope_review": {
        "inspect_native_series", "compare_scope_metadata", "request_more_evidence",
    },
    "block_direct_join": {"exclude_direct_join", "compare_scope_metadata"},
}


def build_reader_packet(question, *, root, projection_id, graph_version_id,
                        evidence_budget=MAX_READER_EVIDENCE, depth=3, node_limit=40,
                        path=STORE, catalogue=None, public_context=(), public_action=None):
    """Build a compact packet and a server-only identity map from one graph snapshot."""
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        raise QueryError("A bounded natural-language graph question is required.")
    if type(evidence_budget) is not int or not 1 <= evidence_budget <= MAX_READER_EVIDENCE:
        raise QueryError("Reader evidence budget must be from one to eight source cards.")
    version = read_graph_version(graph_version_id, path)
    if not version or version["projection_id"] != projection_id:
        raise QueryError("Reader graph version and projection must match an available snapshot.")
    active = read_graph_version(path=path)
    if not active or active["id"] != graph_version_id:
        raise QueryError("Authoritative graph reading requires the current published version.")

    neighborhood = graph_neighborhood(
        root, projection_id=projection_id, graph_version_id=graph_version_id,
        depth=depth, node_limit=node_limit, path=path, catalogue=catalogue,
    )
    nodes_by_id = {item["id"]: item for item in neighborhood["nodes"]}
    edges_by_id = {item["id"]: item for item in neighborhood["edges"]}
    allowed_edges = {
        edge_id: edge for edge_id, edge in edges_by_id.items()
        if edge.get("authority") != "unpublished_semantic_proposal"
        and edge.get("status") in {
            "published", "reviewed", "publisher_derived", "native_binding",
        }
        and edge.get("view") == "current"
    }
    ordered_paths = []
    for path_record in neighborhood["paths"]:
        edge_ids = tuple(path_record["edge_ids"])
        if not edge_ids or not set(edge_ids) <= set(allowed_edges):
            continue
        if not _path_is_contiguous(path_record, allowed_edges):
            raise QueryError("Graph reader rejected a noncontiguous path.")
        ordered_paths.append(path_record)

    evidence_ids = tuple(dict.fromkeys(
        evidence_id for path_record in ordered_paths for evidence_id in path_record["evidence_ids"]
    ))
    evidence_records = evidence_rows(evidence_ids, path)
    evidence_by_id = {item["id"]: item for item in evidence_records}
    if len(evidence_records) != len(evidence_ids) or set(evidence_by_id) != set(evidence_ids):
        raise QueryError("One or more graph path evidence references are unavailable.")

    # Rank intact root paths by question overlap, then length. Add a path only when
    # all of its authoritative evidence fits the shared evidence budget.
    query_terms = {word for word in re.findall(r"[a-z0-9]+", question.casefold()) if len(word) > 2}

    def path_priority(path_record):
        labels = [nodes_by_id[node_id]["label"] for node_id in path_record["node_ids"]
                  if node_id in nodes_by_id]
        edge_text = [
            str(allowed_edges[edge_id].get("relation", "")) + " "
            + str(allowed_edges[edge_id].get("rationale", ""))
            for edge_id in path_record["edge_ids"] if edge_id in allowed_edges
        ]
        text = " ".join((*labels, *edge_text)).casefold()
        overlap = sum(term in text for term in query_terms)
        source_lookup = bool(query_terms & {"source", "sources", "publisher", "publishers", "methodology"})
        source_path = source_lookup and any(
            allowed_edges[edge_id]["relation"] == SOURCE_RELATION
            for edge_id in path_record["edge_ids"])
        return (not source_path, -overlap, len(path_record["edge_ids"]), path_record["path_id"])

    candidates = sorted((item for item in ordered_paths if item["edge_ids"]), key=path_priority)
    selected_paths = []
    selected_evidence_order = []
    for path_record in candidates:
        if len(selected_paths) >= MAX_READER_PATHS:
            break
        ids = tuple(path_record["evidence_ids"])
        if not ids or any(evidence_by_id[item]["authority"] not in _METADATA_AUTHORITIES
                          for item in ids):
            continue
        additions = [item for item in ids if item not in selected_evidence_order]
        if len(selected_evidence_order) + len(additions) > evidence_budget:
            continue
        selected_evidence_order.extend(additions)
        selected_paths.append(path_record)
    selected_evidence_ids = tuple(selected_evidence_order)
    evidence_handles = {item_id: f"E{index}" for index, item_id in enumerate(selected_evidence_ids)}
    included_node_ids = {neighborhood["root_id"]}
    included_edge_ids = set()
    for item in selected_paths:
        included_node_ids.update(item["node_ids"])
        included_edge_ids.update(item["edge_ids"])

    node_handles = {item_id: f"N{index}" for index, item_id in enumerate(sorted(included_node_ids))}
    edge_handles = {item_id: f"R{index}" for index, item_id in enumerate(sorted(included_edge_ids))}
    path_handles = {
        item["path_id"]: f"P{index}" for index, item in enumerate(selected_paths)
    }
    compact_nodes = []
    for node_id in sorted(included_node_ids):
        node = nodes_by_id[node_id]
        attributes = node.get("attributes", {})
        card = {"handle": node_handles[node_id], "kind": node["kind"], "label": node["label"]}
        dataset = attributes.get("dataset")
        if dataset:
            card["publisher"] = _SOURCE_NAMES.get(dataset, dataset)
        definition = attributes.get("definition")
        if definition:
            card["meaning"] = str(definition)[:240]
        scope = {
            key: attributes[key] for key in (
                "measure", "measurements", "unit", "units", "geography_levels",
                "grade", "variety", "collection_stage",
            ) if key in attributes
        }
        if scope:
            card["scope"] = scope
        compact_nodes.append(card)

    compact_edges = []
    for edge_id in sorted(included_edge_ids):
        edge = allowed_edges[edge_id]
        relevant_evidence = tuple(
            evidence_handles[item] for item in edge["evidence_ids"]
            if item in evidence_handles
        )
        compact_edges.append({
            "handle": edge_handles[edge_id],
            "from": node_handles[edge["source"]],
            "relation": edge["relation"],
            "to": node_handles[edge["target"]],
            "authority": edge["authority"],
            "status": edge["status"],
            "scope": (edge["scope"] if edge["scope"].get("authority_scope") else
                      SOURCE_SCOPE if edge["relation"] == SOURCE_RELATION else edge["scope"]),
            "rationale": ("Consult the named publisher for source context under the documented scope."
                          if edge["relation"] == SOURCE_RELATION else str(edge["rationale"])[:240]),
            "evidence_handles": relevant_evidence,
        })
    compact_paths = []
    for path_record in selected_paths:
        compact_paths.append({
            "handle": path_handles[path_record["path_id"]],
            "node_handles": [node_handles[item] for item in path_record["node_ids"]],
            "edge_handles": [edge_handles[item] for item in path_record["edge_ids"]],
            "edge_directions": list(path_record["edge_directions"]),
            "evidence_handles": [
                evidence_handles[item] for item in path_record["evidence_ids"]
                if item in evidence_handles
            ],
            "authorities": list(path_record["authorities"]),
        })
    compact_evidence = []
    for evidence_id in selected_evidence_ids:
        item = evidence_by_id[evidence_id]
        content = _compact_evidence_content(item["content"])
        compact_evidence.append({
            "handle": evidence_handles[evidence_id],
            "source": _SOURCE_NAMES.get(item["dataset"], item["dataset"]),
            "authority": item["authority"],
            "content": content,
        })
    server_bindings = {
        "root_id": neighborhood["root_id"],
        "projection_id": projection_id,
        "graph_version_id": graph_version_id,
        "nodes": {handle: item_id for item_id, handle in node_handles.items()},
        "edge_handles": {handle: item_id for item_id, handle in edge_handles.items()},
        "edges": {
            edge_id: {
                "source": edge["source"], "target": edge["target"],
                "relation": edge["relation"], "evidence_ids": tuple(edge["evidence_ids"]),
                "claim_id": edge["claim_id"], "authority": edge["authority"],
                "status": edge["status"],
            } for edge_id, edge in allowed_edges.items() if edge_id in included_edge_ids
        },
        "paths": {
            path_handles[item["path_id"]]: {
                "path_id": item["path_id"],
                "root_id": item["root_id"],
                "target_id": item["target_id"],
                "node_ids": tuple(item["node_ids"]),
                "edge_ids": tuple(item["edge_ids"]),
                "edge_directions": tuple(item["edge_directions"]),
                "evidence_ids": tuple(item["evidence_ids"]),
                "claim_ids": tuple(item["claim_ids"]),
            } for item in selected_paths
        },
        "evidence": {
            handle: {
                "evidence_id": evidence_id,
                "dataset": evidence_by_id[evidence_id]["dataset"],
                "capture_id": evidence_by_id[evidence_id]["capture_id"],
                "authority": evidence_by_id[evidence_id]["authority"],
                "locator": evidence_by_id[evidence_id]["locator"],
                "digest": evidence_by_id[evidence_id]["digest"],
            } for evidence_id, handle in evidence_handles.items()
        },
        "claim_ids": tuple(dict.fromkeys(
            claim_id for item in selected_paths for claim_id in item["claim_ids"]
        )),
    }
    packet = {
        "question": question.strip(),
        "root_handle": node_handles[neighborhood["root_id"]],
        "projection": "Q0",
        "graph_version": "G0",
        "nodes": compact_nodes,
        "relationships": compact_edges,
        "ordered_paths": compact_paths,
        "source_evidence": compact_evidence,
        "limits": {
            "depth": depth, "nodes": node_limit, "evidence_cards": evidence_budget,
            "association_is_not_causation": True,
        },
        "gaps": [
            {
                **{key: value for key, value in gap.items()
                   if key not in {"entity_id", "evidence_id"}},
                **({"entity_handle": node_handles[gap["entity_id"]]}
                   if gap.get("entity_id") in node_handles else {}),
                **({"evidence_handle": evidence_handles[gap["evidence_id"]]}
                   if gap.get("evidence_id") in evidence_handles else {}),
            } for gap in neighborhood["gaps"]
        ],
        "coverage": {
            **neighborhood["omissions"],
            "available_paths": len(ordered_paths),
            "included_paths": len(selected_paths),
            "omitted_paths": max(0, len(ordered_paths) - len(selected_paths)),
            "available_evidence": len(evidence_ids),
            "included_evidence": len(selected_evidence_ids),
            "omitted_evidence": max(0, len(evidence_ids) - len(selected_evidence_ids)),
            "evidence_truncated_paths": max(0, len(ordered_paths) - len(selected_paths)),
        },
    }
    if public_context:
        packet["public_source_context"] = list(public_context)
    if public_action:
        packet["public_source_action"] = public_action
    return {
        "packet": packet,
        "server_bindings": server_bindings,
        "neighborhood": neighborhood,
    }


def reader_response_schema(packet):
    path_handles = tuple(item["handle"] for item in packet["ordered_paths"])
    evidence_handles = tuple(item["handle"] for item in packet["source_evidence"])
    if path_handles and evidence_handles:
        answer = {
            "type": "object",
            "properties": {
                "status": {"type": "string", "enum": ["answered"]},
                "path_decisions": {"type": "array", "items": {
                    "type": "object",
                    "properties": {
                        "path_handle": {"type": "string", "enum": list(path_handles)},
                        "permitted_use": {"type": "string", "enum": [
                            "metadata_identity_only", "context_only", "scope_review",
                            "block_direct_join",
                        ]},
                        "next_action": {"type": "string", "enum": sorted({
                            action for actions in _NEXT_ACTIONS_BY_USE.values()
                            for action in actions
                        })},
                    },
                    "required": ["path_handle", "permitted_use", "next_action"],
                    "additionalProperties": False,
                }, "minItems": 1, "maxItems": 3},
            },
            "required": ["status", "path_decisions"],
            "additionalProperties": False,
        }
    else:
        answer = None
    abstain = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["abstain"]},
            "reason_code": {"type": "string", "enum": list(_READER_REASON_CODES[5:])},
            "missing_evidence_handles": {"type": "array", "items": {
                "type": "string", "enum": list(evidence_handles),
            }, "maxItems": 6},
        },
        "required": ["status", "reason_code", "missing_evidence_handles"],
        "additionalProperties": False,
    }
    branches = [answer, abstain] if answer else [abstain]
    if packet.get("public_source_action"):
        branches.append({"type": "object", "properties": {
            "status": {"type": "string", "enum": ["public_source_only"]},
            "action": {"type": "string", "enum": [packet["public_source_action"]["handle"]]},
        }, "required": ["status", "action"], "additionalProperties": False})
    return {"oneOf": branches}


def validate_reader_response(response, packet, server_bindings):
    """Validate typed path use and complete citations, then render facts from server records."""
    if isinstance(response, str):
        response = json.loads(response, object_pairs_hook=_unique_pairs)
    if not isinstance(response, dict):
        raise ValueError("validation_path=$; constraint=response_must_be_object")
    schema = reader_response_schema(packet)
    matching = [
        branch for branch in schema["oneOf"]
        if set(response) == set(branch["required"])
        and response.get("status") in branch["properties"]["status"]["enum"]
    ]
    if len(matching) != 1:
        raise ValueError(
            "validation_path=$; constraint=one_bounded_answer_or_abstention_shape; "
            "detail=reader response does not match the bounded answer/abstention contract"
        )
    if response["status"] == "public_source_only":
        if response["action"] != packet["public_source_action"]["handle"]:
            raise ValueError("The public source action must be present in the reader packet.")
        return {"status": "public_source_only", "action": response["action"], "citations": (),
                "graph_version_id": server_bindings["graph_version_id"],
                "projection_id": server_bindings["projection_id"]}
    if response["status"] == "abstain":
        missing = response["missing_evidence_handles"]
        if response["reason_code"] not in _READER_REASON_CODES[5:]:
            raise ValueError("validation_path=$.reason_code; constraint=reader_abstention_reason")
        if (not isinstance(missing, list) or len(missing) > 6
                or any(not isinstance(item, str) for item in missing)
                or len(set(missing)) != len(missing)
                or not set(missing) <= set(server_bindings["evidence"])):
            raise ValueError(
                "validation_path=$.missing_evidence_handles; "
                "constraint=unique_available_evidence_handles_max_6"
            )
        return {
            "status": "abstain", "reason_code": response["reason_code"],
            "missing_evidence": tuple({"handle": handle, **server_bindings["evidence"][handle]}
                                      for handle in missing),
            "citations": (), "graph_version_id": server_bindings["graph_version_id"],
            "projection_id": server_bindings["projection_id"],
        }

    decisions = response["path_decisions"]
    if not isinstance(decisions, list) or not 1 <= len(decisions) <= 3:
        raise ValueError("validation_path=$.path_decisions; constraint=item_count_1_to_3")
    path_map = server_bindings["paths"]
    evidence_map = server_bindings["evidence"]
    packet_paths = {item["handle"]: item for item in packet["ordered_paths"]}
    packet_edges = {item["handle"]: item for item in packet["relationships"]}
    packet_nodes = {item["handle"]: item for item in packet["nodes"]}
    cited_paths = []
    rendered_decisions = []
    cited_evidence = []
    for index, decision in enumerate(decisions):
        decision_path = f"$.path_decisions[{index}]"
        required_keys = {"path_handle", "permitted_use", "next_action"}
        if not isinstance(decision, dict) or set(decision) != required_keys:
            raise ValueError(
                f"validation_path={decision_path}; constraint=exact_reader_decision_fields; "
                "detail=reader path decision has an invalid typed shape"
            )
        handle = decision["path_handle"]
        if not isinstance(handle, str) or handle not in path_map or handle in cited_paths:
            raise ValueError(
                f"validation_path={decision_path}.path_handle; "
                "constraint=unique_server_bound_path; detail=missing or duplicate graph path"
            )
        path_record = path_map[handle]
        if not _server_path_is_contiguous(path_record, server_bindings["edges"]):
            raise ValueError(
                f"validation_path={decision_path}.path_handle; constraint=server_path_contiguous"
            )
        path_card = packet_paths.get(handle)
        if not path_card:
            raise ValueError(
                f"validation_path={decision_path}.path_handle; constraint=path_in_packet"
            )
        required_evidence = {
            evidence_handle for evidence_handle, card in evidence_map.items()
            if card["evidence_id"] in path_record["evidence_ids"]
        }
        if not required_evidence:
            raise ValueError(
                f"validation_path={decision_path}.path_handle; "
                "constraint=selected_path_has_applicable_source_evidence"
            )
        selected_evidence = sorted(required_evidence)
        permitted_use = decision["permitted_use"]
        next_action = decision["next_action"]
        if (not isinstance(permitted_use, str) or not isinstance(next_action, str)
                or permitted_use not in _NEXT_ACTIONS_BY_USE
                or next_action not in _NEXT_ACTIONS_BY_USE[permitted_use]):
            raise ValueError(
                f"validation_path={decision_path}; constraint=permitted_use_next_action_pair"
            )
        relations = [server_bindings["edges"][edge_id]["relation"]
                     for edge_id in path_record["edge_ids"]]
        if permitted_use == "metadata_identity_only" and any(
                relation != "denotes" for relation in relations):
            raise ValueError(
                f"validation_path={decision_path}.permitted_use; "
                "constraint=identity_use_requires_denotes_only"
            )
        if permitted_use == "block_direct_join" and "distinct_from" not in relations:
            raise ValueError(
                f"validation_path={decision_path}.permitted_use; "
                "constraint=direct_join_block_requires_published_distinct_from; "
                "detail=direct-join exclusion requires a published distinct_from relationship"
            )
        if permitted_use == "block_direct_join" and any(
                packet_edges[edge]["scope"].get("authority_scope") == "exact native measurement distinction"
                for edge in path_card["edge_handles"]):
            raise ValueError("An exact binding distinction supports scope review only in this term-root reader.")
        reason_code = {
            "metadata_identity_only": "identity_only",
            "context_only": "related_context",
            "block_direct_join": "direct_join_blocked",
            "scope_review": (
                "scope_not_aligned" if next_action in {"inspect_native_series", "compare_scope_metadata"}
                else "more_evidence_needed"
            ),
        }[permitted_use]

        edge_handles = path_card["edge_handles"]
        relation_facts = []
        for edge_handle in edge_handles:
            edge = packet_edges[edge_handle]
            relation_facts.append({
                "subject": packet_nodes[edge["from"]]["label"],
                "relation": edge["relation"],
                "object": packet_nodes[edge["to"]]["label"],
                "scope": edge["scope"],
                "authority": edge["authority"],
                "status": edge["status"],
            })
        cited_paths.append(handle)
        cited_evidence.extend(selected_evidence)
        rendered_decisions.append({
            "path_handle": handle,
            "facts": tuple(relation_facts),
            "permitted_use": permitted_use,
            "next_action": next_action,
            "reason_code": reason_code,
            "evidence_handles": tuple(selected_evidence),
        })

    citations = tuple({"path_handle": handle, **path_map[handle]} for handle in cited_paths)
    evidence_citations = tuple({"handle": handle, **evidence_map[handle]}
                               for handle in dict.fromkeys(cited_evidence))
    return {
        "status": "answered",
        "decisions": tuple(rendered_decisions),
        "citations": citations,
        "evidence": evidence_citations,
        "authority_limits": {
            "semantic_metadata_only": True,
            "statistical_association_authorized": False,
            "causal_authority": False,
            "series_merge_authorized": False,
        },
        "graph_version_id": server_bindings["graph_version_id"],
        "projection_id": server_bindings["projection_id"],
        "claim_ids": server_bindings["claim_ids"],
    }


def read_with_graph(question, *, root, projection_id, graph_version_id, provider,
                    evidence_budget=MAX_READER_EVIDENCE, depth=3, node_limit=40,
                    path=STORE, catalogue=None, allocation_role=None, attempt_root=None,
                    public_context=(), public_action=None):
    """Traverse current published knowledge, call a distinct reader role, and verify citations."""
    result = build_reader_packet(
        question, root=root, projection_id=projection_id, graph_version_id=graph_version_id,
        evidence_budget=evidence_budget, depth=depth, node_limit=node_limit,
        path=path, catalogue=catalogue, public_context=public_context, public_action=public_action,
    )
    packet = result["packet"]
    prompt = (
        "Axiom Graph Reader. Answer the question only from the current published graph paths and "
        "applicable source evidence below. Return no freeform answer prose. Select a path handle "
        "and choose one compatible typed permitted_use and next_action. The server binds every "
        "source citation on the complete selected path; do not select or omit citations. "
        "metadata_identity_only requires a path of "
        "denotes relations. block_direct_join requires a published distinct_from relation. "
        "context_only conveys no statistical association or cause. scope_review can request "
        "native series inspection or scope metadata comparison but cannot merge series. Choose "
        "only a published path and evidence attached to it. If support is insufficient, abstain "
        "using a reason code. The graph version is represented by G0; the server resolves the "
        "exact version and renders factual statements from its records. "
        + ("Public source context is available independently of the graph. Use it to assess "
           "relevance, but cite only complete graph paths for graph-backed actions. "
           if public_context else "")
        + ("If the public source action is useful without a graph path, return public_source_only "
           "with its action handle. If both are useful, prefer a complete applicable graph path. "
           if public_action else "")
        + "Packet: " + json.dumps(packet, ensure_ascii=False, separators=(",", ":"))
    )
    stage_provider = provider.for_stage("reader") if hasattr(provider, "for_stage") else provider
    schema = reader_response_schema(packet)
    attempt_id = None
    request_digest = None
    call = None
    if allocation_role is not None:
        if allocation_role not in {"reader_before", "reader_after"} or attempt_root is None:
            raise ValueError("Bounded reader allocation requires reader_before/reader_after and a private ledger root.")
        from scripts.phase10.attempt_ledger import reserve_attempt, finish_attempt
        from src.axiom.groq_provider import _canonical_json, build_request_body
        run_id = f"reader:{allocation_role}:{uuid.uuid4().hex}"
        attempt_id = reserve_attempt(
            role=allocation_role, stage="reader", run_id=run_id, path=attempt_root,
        )
    else:
        finish_attempt = None
    try:
        if allocation_role is not None:
            from src.axiom.groq_provider import _canonical_json, build_request_body
            request_body, _, _ = build_request_body(
                prompt, schema, stage="reader",
                response_mode=getattr(stage_provider, "response_mode", "strict_schema"),
            )
            request_digest = _digest(_canonical_json(request_body))
        call = stage_provider.propose(prompt, schema)
        if allocation_role is not None and call.model_identity != stage_provider.model:
            raise ValueError(
                "validation_path=$.model_identity; constraint=expected_pinned_model"
            )
        guard_violations = tuple((call.provider_metadata or {}).get("phase9g2_guard_violations", ()))
        if guard_violations:
            raise ValueError("validation_path=$.provider_guard; constraint=no_guard_violations")
        if allocation_role is not None:
            from src.axiom.semantic_compiler import validate_json_decision
            validate_json_decision(call.response, schema)
        response = validate_reader_response(call.response, packet, result["server_bindings"])
        if allocation_role is not None:
            from src.axiom.semantic_compiler import _response_shape, _save_private_response
            finish_attempt(
                attempt_id, status="completed", path=attempt_root,
                request_sha256=request_digest,
                http_status=(call.provider_metadata or {}).get("http_status"),
                http_outcome=(call.provider_metadata or {}).get("http_outcome"),
                model_identity=call.model_identity, finish_reason=call.finish_reason,
                input_tokens=call.input_tokens, output_tokens=call.output_tokens,
                reasoning_tokens=call.thinking_tokens, elapsed_s=call.elapsed_s,
                raw_response_sha256=_digest(call.response), validation="passed",
                safe_response_shape=_response_shape(call.response),
                private_response_path=_save_private_response(attempt_root, attempt_id, call.response),
                provider_metadata=call.provider_metadata,
            )
    except Exception as error:
        if allocation_role is not None:
            from src.axiom.semantic_compiler import _response_shape, _save_private_response
            diagnostics = getattr(error, "diagnostics", {}) or {}
            match = re.search(r"validation_path=([^;]+); constraint=([^;]+)", str(error))
            finish_attempt(
                attempt_id, status="failed", path=attempt_root,
                request_sha256=request_digest,
                http_status=getattr(error, "status_code", diagnostics.get("http_status")),
                http_outcome=(call.provider_metadata or {}).get("http_outcome") if call is not None
                else diagnostics.get("http_outcome", "not_submitted_or_unavailable"),
                model_identity=(diagnostics.get("model_identity")
                                or getattr(stage_provider, "model", None)),
                finish_reason=(getattr(call, "finish_reason", None)
                               if call is not None else diagnostics.get("finish_reason")),
                input_tokens=getattr(call, "input_tokens", None),
                output_tokens=getattr(call, "output_tokens", None),
                reasoning_tokens=getattr(call, "thinking_tokens", None),
                elapsed_s=getattr(call, "elapsed_s", diagnostics.get("elapsed_s")),
                raw_response_sha256=_digest(call.response) if call is not None else None,
                validation="failed", error_type=type(error).__name__,
                validation_error_path=match.group(1) if match else "$.reader_semantics",
                violated_constraint=match.group(2) if match else str(error)[:180],
                safe_response_shape=(_response_shape(call.response) if call is not None
                                     else diagnostics.get("response_shape")),
                private_response_path=(_save_private_response(attempt_root, attempt_id, call.response)
                                       if call is not None else None),
                provider_diagnostics=diagnostics,
            )
        raise
    return {
        **response,
        "model_call": asdict(call),
        "prompt_digest": _digest(prompt),
        "schema_digest": _digest(json.dumps(schema, sort_keys=True, separators=(",", ":"))),
        "packet_digest": _digest(json.dumps(packet, ensure_ascii=False, sort_keys=True,
                                            separators=(",", ":"))),
        "packet": packet,
        "server_bindings": result["server_bindings"],
    }


def _compact_evidence_content(content):
    if isinstance(content, dict):
        pairs = content.items()
    elif isinstance(content, (list, tuple)):
        pairs = content
    else:
        return str(content)[:180]
    output = {}
    for key, value in pairs:
        if key not in _EVIDENCE_FIELDS:
            continue
        if isinstance(value, str) and len(value) > 180:
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                value = value[:180]
            else:
                if isinstance(parsed, dict):
                    value = {k: v for k, v in parsed.items()
                             if k in _EVIDENCE_FIELDS and isinstance(v, (str, int, float, bool))}
                else:
                    value = str(parsed)[:180]
        output[key] = value
    return output


def _path_is_contiguous(path_record, edge_map):
    nodes, edge_ids = tuple(path_record["node_ids"]), tuple(path_record["edge_ids"])
    directions = tuple(path_record.get("edge_directions", ()))
    if (not nodes or len(edge_ids) != len(nodes) - 1 or len(directions) != len(edge_ids)
            or nodes[0] != path_record["root_id"]):
        return False
    for index, (edge_id, direction) in enumerate(zip(edge_ids, directions, strict=True)):
        edge = edge_map.get(edge_id)
        expected = ((nodes[index], nodes[index + 1]) if direction == "forward"
                    else (nodes[index + 1], nodes[index]) if direction == "reverse" else None)
        if not edge or (edge["source"], edge["target"]) != expected:
            return False
    return True


def _server_path_is_contiguous(path_record, edge_map):
    nodes, edge_ids = tuple(path_record["node_ids"]), tuple(path_record["edge_ids"])
    return _path_is_contiguous(
        {"node_ids": nodes, "edge_ids": edge_ids,
         "edge_directions": path_record["edge_directions"],
         "root_id": path_record["root_id"]},
        edge_map,
    )


def _unique_pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate reader JSON key {key!r}.")
        value[key] = item
    return value


def _digest(value):
    import hashlib
    return hashlib.sha256(value.encode()).hexdigest()
