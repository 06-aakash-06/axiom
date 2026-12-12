"""Connected, version-pinned neighbourhood reads for the shared Axiom graph."""
import base64
from collections import deque
import json

from src.axiom.data import QueryError
from src.axiom.semantic_contracts import digest
from src.axiom.semantic_graph import RELATION_MAP, NativeSemanticGraph
from src.axiom.semantic_ontology import Edge, Review
from src.axiom.semantic_store import STORE, graph_version as read_graph_version, reader


MAX_NEIGHBORHOOD_DEPTH = 3
MAX_NEIGHBORHOOD_NODES = 40
STATUSES = frozenset({
    "publisher_derived", "native_binding", "published", "reviewed", "draft",
    "unresolved", "rejected", "stale",
})
STALE_REASONS = frozenset({
    "A required evidence item is missing from the semantic store.",
    "The source capture for required evidence is unavailable.",
    "A source term changed or disappeared in the new projection.",
    "The source capture is unavailable in the new projection.",
})


def graph_neighborhood(root, *, projection_id, graph_version_id, depth=3, node_limit=40,
                       statuses=None, cursor=None, path=STORE, catalogue=None):
    """Return connected nodes, edges and shortest evidence paths for one graph snapshot."""
    if not isinstance(root, str) or not root.strip():
        raise QueryError("An entity-centred graph root is required.")
    if not isinstance(projection_id, str) or not projection_id:
        raise QueryError("An explicit graph projection is required.")
    if not isinstance(graph_version_id, str) or not graph_version_id:
        raise QueryError("An explicit graph version is required.")
    if type(depth) is not int or not 0 <= depth <= MAX_NEIGHBORHOOD_DEPTH:
        raise QueryError("Graph depth must be from zero to three.")
    if type(node_limit) is not int or not 4 <= node_limit <= MAX_NEIGHBORHOOD_NODES:
        raise QueryError("Graph node limit must be from four to forty.")
    if statuses is not None:
        statuses = tuple(dict.fromkeys(statuses))
        if not statuses or any(status not in STATUSES for status in statuses):
            raise QueryError("The requested graph status filter is invalid.")

    version = read_graph_version(graph_version_id, path)
    if not version:
        raise QueryError("The requested graph version is unavailable.")
    if version["projection_id"] != projection_id:
        raise QueryError("The graph version belongs to a different projection.")

    graph = NativeSemanticGraph(projection_id, catalogue=catalogue,
                                graph_id=graph_version_id, path=path)
    nodes = graph.ontology.nodes
    root_id = _resolve_root(root, nodes)
    if root_id not in nodes:
        raise QueryError("The root entity is not present in this graph projection.")

    active_version = read_graph_version(path=path)
    is_current_version = bool(active_version and active_version["id"] == graph_version_id)
    snapshot_statuses = dict(version["edges_json"])
    edges = _snapshot_edges(graph, snapshot_statuses, is_current_version)
    if statuses is not None and any(status in statuses for status in
                                    ("draft", "unresolved", "rejected", "stale")):
        edges.extend(_proposal_edges(graph, nodes, edges, statuses, path))
    if statuses is not None:
        requested_statuses = set(statuses)
        edges = [edge for edge in edges if requested_statuses.intersection((
            edge["status"], edge["snapshot_status"], edge["current_status"], edge["authority"],
        ))]

    signature = digest({
        "root": root_id, "projection_id": projection_id, "graph_version_id": graph_version_id,
        "depth": depth, "node_limit": node_limit, "statuses": statuses,
    })
    offset = _decode_cursor(cursor, signature)
    adjacency = _adjacency(edges)
    ordered_nodes, parents, levels = _breadth_first(root_id, adjacency, depth)
    if offset > len(ordered_nodes) - 1:
        raise QueryError("The graph continuation does not match this neighbourhood.")

    selected = {root_id}
    selected_targets = []
    next_offset = len(ordered_nodes)
    for index in range(max(1, offset), len(ordered_nodes)):
        node_id = ordered_nodes[index]
        ancestors = _path_nodes(node_id, parents)
        if len(selected | set(ancestors)) > node_limit:
            next_offset = index
            break
        selected.update(ancestors)
        selected_targets.append(node_id)

    selected_edges = [edge for edge in edges
                      if edge["source"] in selected and edge["target"] in selected
                      and min(levels[edge["source"]], levels[edge["target"]]) < depth]
    edge_by_id = {edge["id"]: edge for edge in selected_edges}
    paths = []
    for node_id in (root_id, *selected_targets):
        record = _path_record(root_id, node_id, parents, edge_by_id, nodes)
        record["path_id"] = "P" + digest((graph_version_id, root_id,
                                         record["node_ids"], record["edge_ids"]))[:12]
        paths.append(record)
    reachable = set(ordered_nodes)
    reachable_edges = [edge for edge in edges
                       if edge["source"] in reachable and edge["target"] in reachable
                       and min(levels[edge["source"]], levels[edge["target"]]) < depth]
    omitted_edges = sum(1 for edge in reachable_edges
                        if edge["source"] not in selected or edge["target"] not in selected)
    next_cursor = _encode_cursor(signature, next_offset) if next_offset < len(ordered_nodes) else None

    return {
        "root_id": root_id,
        "projection_id": projection_id,
        "graph_version_id": graph_version_id,
        "view": "current" if is_current_version else "historical",
        "depth_limit": depth,
        "node_limit": node_limit,
        "status_filter": statuses or ("current_snapshot",),
        "nodes": [_node_card(nodes[node_id]) for node_id in sorted(selected)],
        "edges": selected_edges,
        "paths": paths,
        "gaps": _gaps(root_id, levels, adjacency, depth, nodes, selected),
        "omissions": {
            "reachable_nodes": len(reachable),
            "included_nodes": len(selected),
            "omitted_nodes": len(reachable - selected),
            "reachable_edges": len(reachable_edges),
            "included_edges": len(selected_edges),
            "omitted_edges": omitted_edges,
            "continuation_available": next_cursor is not None,
        },
        "next_cursor": next_cursor,
    }


def _resolve_root(root, nodes):
    aliases = {}
    for node in nodes.values():
        aliases.setdefault(node.id, []).append(node.id)
        if node.id.startswith("term:"):
            aliases.setdefault(node.id.removeprefix("term:"), []).append(node.id)
            attributes = dict(node.attributes)
            dataset = attributes.get("dataset")
            namespace = attributes.get("namespace")
            code = attributes.get("native_code")
            if dataset and namespace and code:
                aliases.setdefault(f"source-term:{dataset}:{namespace}:{code}", []).append(node.id)
                aliases.setdefault(f"term:{dataset}:{code}", []).append(node.id)
        if node.native_identity:
            dataset, series_id, capture_id = node.native_identity
            aliases.setdefault(f"series:{dataset}:{series_id}:{capture_id}", []).append(node.id)
            aliases.setdefault("native:" + ":".join(node.native_identity), []).append(node.id)
    matches = tuple(dict.fromkeys(aliases.get(root, ())))
    if len(matches) > 1:
        raise QueryError("The graph root alias is ambiguous. Use its canonical entity ID.")
    return matches[0] if matches else root


def _snapshot_edges(graph, snapshot_statuses, is_current_version):
    output = []
    for edge in graph.ontology.edges:
        claim = graph.claim(edge.claim_id) if edge.claim_id else None
        current_status = claim["current_status"] if claim else None
        current_reason = _latest_claim_reason(edge.claim_id, graph.path) if claim else ""
        if current_status == "unresolved" and current_reason in STALE_REASONS:
            current_status = "stale"
        if claim:
            snapshot_status = snapshot_statuses.get(edge.claim_id)
            status = current_status or snapshot_status or edge.status.value
            authority = "human_reviewed"
        elif edge.relation.value == "has_native_series":
            snapshot_status = None
            status = authority = "native_binding"
        else:
            snapshot_status = None
            status = authority = "publisher_derived"
        if claim and not is_current_version and snapshot_status:
            view_status = "historical"
        else:
            view_status = "current" if is_current_version else "historical"
        output.append(_edge_card(edge, status, authority, snapshot_status,
                                 current_status, view_status, claim, graph.path))
    return output


def _proposal_edges(graph, nodes, existing_edges, statuses, path):
    existing_claims = {edge.get("claim_id") for edge in existing_edges}
    allowed = set(statuses)
    with reader(path) as db:
        rows = db.execute(
            "SELECT c.*,COALESCE((SELECT e.status FROM claim_status_event e "
            "WHERE e.claim_id=c.id ORDER BY e.sequence DESC LIMIT 1),c.status) current_status, "
            "(SELECT e.reason FROM claim_status_event e WHERE e.claim_id=c.id "
            "ORDER BY e.sequence DESC LIMIT 1) current_reason "
            "FROM claim c WHERE c.run_id IN (SELECT id FROM semantic_run WHERE projection_id=?) "
            "ORDER BY c.created_at,c.id", (graph.projection_id,),
        ).fetchall()
    result = []
    for row in rows:
        current_status = row["current_status"]
        if current_status == "unresolved" and row["current_reason"] in STALE_REASONS:
            current_status = "stale"
        if row["id"] in existing_claims or current_status not in allowed:
            continue
        if row["subject_id"] not in nodes or row["object_id"] not in nodes:
            continue
        relation = RELATION_MAP.get(row["relation"])
        if relation is None:
            continue
        edge = Edge(
            row["subject_id"], relation, row["object_id"], row["rationale"], row["id"],
            preconditions=tuple(f"{key}={value}" for key, value in json.loads(row["scope"])),
            limitations=tuple(json.loads(row["alternatives"])),
            evidence_requirements=tuple(item["name"] for item in json.loads(row["obligations"])),
            status=Review.REJECTED if current_status == "rejected" else Review.PROPOSED,
            version=row["version"], claim_id=row["id"],
        )
        result.append(_edge_card(edge, current_status, "unpublished_semantic_proposal",
                                 None, current_status, "current_proposal", dict(row), path))
    return result


def _edge_card(edge, status, authority, snapshot_status, current_status, view, claim, graph_path):
    evidence_ids = tuple(_decoded_field(claim, "evidence_ids", ())) if claim else ()
    references = _claim_references(claim, graph_path) if claim else {}
    rationale = edge.rationale
    limitations = edge.limitations
    scope = {key: list(value) for key, value in vars(edge.scope).items()}
    if claim and snapshot_status == "published" and edge.relation.value == "distinct_from":
        assertion = dict(_decoded_field(claim, "scope", ()))
        if assertion.get("authority_scope") == "exact native measurement distinction":
            rationale = "The reviewed native measurements differ in " + assertion["differences"] + "."
            limitations = (assertion["limits"],)
            scope = assertion
    return {
        "id": edge.id,
        "source": edge.subject,
        "target": edge.object,
        "relation": edge.relation.value,
        "semantics": edge.semantics,
        "rationale": rationale,
        "authority": authority,
        "status": status,
        "snapshot_status": snapshot_status,
        "current_status": current_status,
        "view": view,
        "scope": scope,
        "preconditions": edge.preconditions,
        "limitations": limitations,
        "evidence_requirements": edge.evidence_requirements,
        "evidence_ids": evidence_ids,
        "claim_id": edge.claim_id,
        "references": references,
    }


def _claim_references(claim, graph_path):
    with reader(graph_path) as db:
        candidates = db.execute(
            "SELECT id,hypothesis_id FROM investigation_candidate "
            "WHERE projection_id=(SELECT projection_id FROM semantic_run WHERE id=?) "
            "AND (claim_id=? OR run_id=?) ORDER BY created_at,id LIMIT 12",
            (claim["run_id"], claim["id"], claim["run_id"]),
        ).fetchall()
        candidate_ids = tuple(row["id"] for row in candidates)
        hypothesis_ids = tuple(dict.fromkeys(row["hypothesis_id"] for row in candidates
                                             if row["hypothesis_id"]))
        plan_rows = []
        if candidate_ids:
            marks = ",".join("?" for _ in candidate_ids)
            plan_rows = db.execute(
                f"SELECT candidate_id,replay FROM investigation_plan "
                f"WHERE candidate_id IN ({marks}) ORDER BY created_at,candidate_id LIMIT 12",
                candidate_ids,
            ).fetchall()
    replay_references = []
    for row in plan_rows:
        receipt = json.loads(row["replay"])
        replay_references.append({
            "candidate_id": row["candidate_id"],
            "status": receipt.get("status"),
            "verified": receipt.get("fully_verified", receipt.get("verified")),
        })
    return {
        "claim_id": claim["id"],
        "run_id": claim["run_id"],
        "claim_version": claim["version"],
        "evidence_ids": tuple(_decoded_field(claim, "evidence_ids", ())),
        "obligations": tuple(_decoded_field(claim, "obligations", ())),
        "alternatives": tuple(_decoded_field(claim, "alternatives", ())),
        "candidate_ids": candidate_ids,
        "hypothesis_ids": hypothesis_ids,
        "replay_references": tuple(replay_references),
    }


def _decoded_field(record, key, default):
    """Accept either the SQLite JSON text or the decoded record from NativeSemanticGraph."""
    value = record.get(key, default)
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return default
    return value


def _latest_claim_reason(claim_id, path):
    with reader(path) as db:
        row = db.execute(
            "SELECT reason FROM claim_status_event WHERE claim_id=? ORDER BY sequence DESC LIMIT 1",
            (claim_id,),
        ).fetchone()
    return row["reason"] if row else ""


def _node_card(node):
    attributes = {}
    for key, value in node.attributes:
        try:
            attributes[key] = json.loads(value)
        except (json.JSONDecodeError, TypeError):
            attributes[key] = value
    return {
        "id": node.id,
        "kind": node.kind.value,
        "label": node.label,
        "attributes": attributes,
        "native_identity": node.native_identity,
    }


def _adjacency(edges):
    adjacent = {}
    for edge in edges:
        adjacent.setdefault(edge["source"], []).append((edge["id"], edge["target"]))
        adjacent.setdefault(edge["target"], []).append((edge["id"], edge["source"]))
    for neighbours in adjacent.values():
        neighbours.sort()
    return adjacent


def _breadth_first(root, adjacency, max_depth):
    queue = deque([root])
    levels = {root: 0}
    parents = {}
    order = [root]
    while queue:
        current = queue.popleft()
        if levels[current] >= max_depth:
            continue
        for edge_id, neighbour in adjacency.get(current, ()):
            if neighbour in levels:
                continue
            levels[neighbour] = levels[current] + 1
            parents[neighbour] = (current, edge_id)
            order.append(neighbour)
            queue.append(neighbour)
    return order, parents, levels


def _path_nodes(target, parents):
    result = [target]
    while result[-1] in parents:
        result.append(parents[result[-1]][0])
    return tuple(reversed(result))


def _path_record(root, target, parents, edge_by_id, nodes):
    node_ids = _path_nodes(target, parents)
    edge_ids = tuple(parents[node_id][1] for node_id in node_ids[1:])
    edges = tuple(edge_by_id[edge_id] for edge_id in edge_ids)
    edge_directions = tuple(
        "forward" if edge["source"] == node_ids[index]
        and edge["target"] == node_ids[index + 1] else "reverse"
        for index, edge in enumerate(edges)
    )
    evidence_ids = tuple(dict.fromkeys(
        evidence_id for edge in edges for evidence_id in edge["evidence_ids"]
    ))
    for node_id in node_ids:
        evidence_id = dict(nodes[node_id].attributes).get("evidence_id")
        if evidence_id:
            evidence_ids = tuple(dict.fromkeys((*evidence_ids, evidence_id)))
    return {
        "root_id": root,
        "target_id": target,
        "node_ids": node_ids,
        "edge_ids": edge_ids,
        "edge_directions": edge_directions,
        "evidence_ids": evidence_ids,
        "claim_ids": tuple(dict.fromkeys(edge["claim_id"] for edge in edges if edge["claim_id"])),
        "authorities": tuple(dict.fromkeys(edge["authority"] for edge in edges)),
    }


def _gaps(root, levels, adjacency, max_depth, nodes, selected):
    gaps = []
    if levels[root] == max_depth and adjacency.get(root):
        gaps.append({"kind": "depth_limit", "entity_id": root,
                     "message": "Further relations exist beyond the requested graph depth."})
    for node_id, level in sorted(levels.items()):
        if level == max_depth and any(neighbour not in levels for _, neighbour in adjacency.get(node_id, ())):
            gaps.append({"kind": "depth_limit", "entity_id": node_id,
                         "message": "Further relations exist beyond the requested graph depth."})
        evidence_id = dict(nodes[node_id].attributes).get("evidence_id")
        if node_id in selected and evidence_id:
            gaps.append({"kind": "evidence_reference", "entity_id": node_id,
                         "evidence_id": evidence_id,
                         "message": "Use an evidence retrieval tool to inspect the captured source."})
    return gaps


def _encode_cursor(signature, offset):
    raw = json.dumps({"signature": signature, "offset": offset}, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _decode_cursor(cursor, signature):
    if cursor is None:
        return 0
    if not isinstance(cursor, str) or len(cursor) > 300:
        raise QueryError("The graph continuation is invalid.")
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, json.JSONDecodeError):
        raise QueryError("The graph continuation is invalid.") from None
    if payload.get("signature") != signature or type(payload.get("offset")) is not int:
        raise QueryError("The graph continuation does not match this neighbourhood.")
    return payload["offset"]
