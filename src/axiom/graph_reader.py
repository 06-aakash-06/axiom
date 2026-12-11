"""Evidence-bound graph reading that composes with the shared semantic graph."""
import json
from dataclasses import asdict
import re

from src.axiom.data import QueryError
from src.axiom.graph_neighborhood import graph_neighborhood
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
}
_METADATA_AUTHORITIES = {
    "official_catalogue_metadata", "captured_official_source",
    "captured_source_term_metadata", "economic_catalogue_series",
}


def build_reader_packet(question, *, root, projection_id, graph_version_id,
                        evidence_budget=MAX_READER_EVIDENCE, depth=3, node_limit=40,
                        path=STORE, catalogue=None):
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
        return (-overlap, len(path_record["edge_ids"]), path_record["path_id"])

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
            "scope": edge["scope"],
            "rationale": str(edge["rationale"])[:240],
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
                "answer": {"type": "string", "minLength": 1, "maxLength": 600},
                "path_handles": {"type": "array", "items": {"type": "string", "enum": list(path_handles)},
                                 "minItems": 1, "maxItems": 3},
                "evidence_handles": {"type": "array", "items": {
                    "type": "string", "enum": list(evidence_handles),
                }, "minItems": 1, "maxItems": 6},
                "limitations": {"type": "array", "items": {
                    "type": "string", "maxLength": 180,
                }, "maxItems": 4},
            },
            "required": ["status", "answer", "path_handles", "evidence_handles", "limitations"],
            "additionalProperties": False,
        }
    else:
        answer = None
    abstain = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "enum": ["abstain"]},
            "reason": {"type": "string", "minLength": 1, "maxLength": 360},
            "missing_evidence": {"type": "array", "items": {
                "type": "string", "maxLength": 180,
            }, "maxItems": 4},
        },
        "required": ["status", "reason", "missing_evidence"],
        "additionalProperties": False,
    }
    return {"oneOf": ([answer, abstain] if answer else [abstain])}


def validate_reader_response(response, packet, server_bindings):
    """Validate model citations against the exact published, ordered server paths."""
    if isinstance(response, str):
        response = json.loads(response, object_pairs_hook=_unique_pairs)
    if not isinstance(response, dict):
        raise ValueError("Reader output must be one JSON object.")
    schema = reader_response_schema(packet)
    matching = [
        branch for branch in schema["oneOf"]
        if set(response) == set(branch["required"])
        and response.get("status") in branch["properties"]["status"]["enum"]
    ]
    if len(matching) != 1:
        raise ValueError("Reader response does not match the bounded answer/abstention contract.")
    if response["status"] == "abstain":
        if (not isinstance(response["reason"], str) or not response["reason"].strip()
                or not isinstance(response["missing_evidence"], list)
                or len(response["missing_evidence"]) > 4
                or any(not isinstance(item, str) or len(item) > 180
                       for item in response["missing_evidence"])):
            raise ValueError("Reader abstention requires an explanation.")
        return {"status": "abstain", "reason": response["reason"],
                "missing_evidence": response["missing_evidence"], "citations": ()}

    if (not isinstance(response["answer"], str) or not response["answer"].strip()
            or len(response["answer"]) > 600
            or not isinstance(response["limitations"], list) or len(response["limitations"]) > 4
            or any(not isinstance(item, str) or len(item) > 180
                   for item in response["limitations"])):
        raise ValueError("A reader answer cannot be empty.")
    path_map = server_bindings["paths"]
    evidence_map = server_bindings["evidence"]
    cited_paths = tuple(dict.fromkeys(response["path_handles"]))
    cited_evidence = tuple(dict.fromkeys(response["evidence_handles"]))
    if not cited_paths or not set(cited_paths) <= set(path_map):
        raise ValueError("Reader cited a path outside the retrieved graph packet.")
    if not cited_evidence or not set(cited_evidence) <= set(evidence_map):
        raise ValueError("Reader cited source evidence outside the retrieved graph packet.")
    path_evidence = set()
    for handle in cited_paths:
        path_record = path_map[handle]
        if not _server_path_is_contiguous(path_record, server_bindings["edges"]):
            raise ValueError("Reader path no longer matches the server-owned graph path.")
        path_evidence.update(
            item for item, card in evidence_map.items()
            if card["evidence_id"] in path_record["evidence_ids"]
        )
    if not set(cited_evidence) <= path_evidence:
        raise ValueError("Reader evidence citations are not applicable to its cited paths.")
    answer_text = response["answer"].casefold()
    disclaims_causality = any(phrase in answer_text for phrase in (
        "does not establish causation", "cannot infer causation", "not causal",
        "does not show causality", "causality is not established",
    ))
    if any(word in answer_text for word in (
        "caus", "correlat", "statistically significant", "inflation contribution",
    )) and not disclaims_causality:
        raise ValueError("Semantic graph evidence cannot support a statistical or causal conclusion.")
    citations = tuple({
        "path_handle": handle,
        **path_map[handle],
    } for handle in cited_paths)
    evidence_citations = tuple({
        "handle": handle, **evidence_map[handle],
    } for handle in cited_evidence)
    return {
        "status": "answered",
        "answer": response["answer"].strip(),
        "citations": citations,
        "evidence": evidence_citations,
        "limitations": tuple(response["limitations"]),
        "graph_version_id": server_bindings["graph_version_id"],
        "projection_id": server_bindings["projection_id"],
        "claim_ids": server_bindings["claim_ids"],
    }


def read_with_graph(question, *, root, projection_id, graph_version_id, provider,
                    evidence_budget=MAX_READER_EVIDENCE, depth=3, node_limit=40,
                    path=STORE, catalogue=None):
    """Traverse current published knowledge, call a distinct reader role, and verify citations."""
    result = build_reader_packet(
        question, root=root, projection_id=projection_id, graph_version_id=graph_version_id,
        evidence_budget=evidence_budget, depth=depth, node_limit=node_limit,
        path=path, catalogue=catalogue,
    )
    packet = result["packet"]
    prompt = (
        "Axiom Graph Reader. Answer the question only from the current published graph paths and "
        "applicable source evidence below. The graph paths are ordered from the root; use their "
        "handles as citations. Cite only evidence attached to a path you cite. If metadata supports "
        "only a scoped semantic relationship, do not claim a measured association or cause. Do not "
        "repeat a proposal as fact if its authority or status is not published. If the supplied "
        "paths and evidence do not answer the question, abstain and state what is missing. "
        "The graph version is represented by G0; the server resolves the exact version. Packet: "
        + json.dumps(packet, ensure_ascii=False, separators=(",", ":"))
    )
    stage_provider = provider.for_stage("reader") if hasattr(provider, "for_stage") else provider
    schema = reader_response_schema(packet)
    call = stage_provider.propose(prompt, schema)
    guard_violations = tuple((call.provider_metadata or {}).get("phase9g2_guard_violations", ()))
    if guard_violations:
        raise ValueError("Reader provider failed its context/telemetry guard: " + ", ".join(guard_violations))
    response = validate_reader_response(call.response, packet, result["server_bindings"])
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
