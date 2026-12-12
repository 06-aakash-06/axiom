"""Native economic projection and query contracts over Axiom's shared ontology."""
from collections import deque
from dataclasses import asdict, dataclass
import json

from src.axiom.data import QueryError
from src.axiom.economic_catalogue import EconomicCatalogue, SeriesFilter
from src.axiom.graph import SemanticGraph
from src.axiom.semantic_contracts import EvidenceRef, NativeBinding, digest
from src.axiom.semantic_ontology import (
    Edge, EdgeScope, Kind, Node, Ontology, Relation, Review, seed_ontology,
)
from src.axiom.semantic_projection import _selector, list_bindings, resolve_binding
from src.axiom.semantic_store import (
    add_evidence,
    STORE, bindings_for_term, concepts_for_run, evidence_rows, list_claims, lookup_term,
    graph_version as read_graph_version, projection_terms, reader,
)


RELATION_MAP = {
    "denotes": Relation.DENOTES,
    "is_a": Relation.IS_A,
    "semantic_equivalent": Relation.SEMANTIC_EQUIVALENT,
    "related_to": Relation.RELATED_TO,
    "documented_price_source": Relation.DOCUMENTED_PRICE_SOURCE,
    "distinct_from": Relation.DISTINCT_FROM,
    "variant_of": Relation.VARIANT_OF,
    "potentially_influences": Relation.POTENTIALLY_INFLUENCES,
}


@dataclass(frozen=True)
class NativeGraphQuery:
    target_id: str
    projection_id: str | None = None
    max_depth: int = 2
    limit: int = 50
    include_drafts: bool = False
    relation_types: tuple[str, ...] = ()


@dataclass(frozen=True)
class NativeGraphResult:
    graph_version: str | None
    target_id: str
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]
    truncated: bool
    continuation: str | None


@dataclass(frozen=True)
class RelationshipCandidate:
    id: str
    claim_id: str
    run_id: str
    projection_id: str
    relation: str
    left: NativeBinding
    right: NativeBinding
    qualification: dict
    alternatives: tuple[str, ...]
    evidence_gaps: tuple[str, ...]
    status: str


@dataclass(frozen=True)
class InvestigationCandidate:
    id: str
    run_id: str
    projection_id: str
    origin: str
    left: NativeBinding
    right: NativeBinding
    profile_id: str
    qualification: dict
    selection_lineage: dict
    semantic_authority: dict
    hypothesis_id: str | None
    claim_id: str | None
    status: str
    blockers: tuple[str, ...]


class NativeSemanticGraph(SemanticGraph):
    """Axiom SemanticGraph with exact EconomicSeries identities and claim queries."""

    def __init__(self, projection_id=None, catalogue=None, *, graph_id=None, path=STORE):
        self.version_id = graph_id
        if graph_id:
            version = read_graph_version(graph_id, path)
            if not version:
                raise QueryError("Unknown graph version.")
            projection_id = version["projection_id"]
        if not projection_id:
            raise QueryError("A projection or immutable graph version is required.")
        self.projection_id = projection_id
        self.catalogue = catalogue or EconomicCatalogue()
        self.path = path
        self.ontology = compose_ontology(projection_id, catalogue=self.catalogue, path=path,
                                         graph_id=graph_id)
        super().__init__(self.ontology)

    def query_native(self, query: NativeGraphQuery):
        if not isinstance(query, NativeGraphQuery):
            raise QueryError("Use a typed native graph query.")
        if query.projection_id and query.projection_id != self.projection_id:
            raise QueryError("The query projection differs from the graph.")
        if type(query.max_depth) is not int or not 0 <= query.max_depth <= 8:
            raise QueryError("Graph depth must be between 0 and 8.")
        if type(query.limit) is not int or not 1 <= query.limit <= 500:
            raise QueryError("Graph result limit must be between 1 and 500.")
        if query.target_id not in self.ontology.nodes:
            raise QueryError("The target node is not in this graph projection.")
        adjacency = {}
        for edge in self.ontology.edges:
            if edge.status == Review.REJECTED:
                continue
            if edge.status != Review.ACCEPTED and not query.include_drafts:
                if not (edge.relation == Relation.POTENTIALLY_INFLUENCES
                        and edge.status == Review.REVIEWED):
                    continue
            if query.relation_types and edge.relation.value not in query.relation_types:
                continue
            adjacency.setdefault(edge.subject, []).append(edge)
            adjacency.setdefault(edge.object, []).append(edge)
        queue = deque([(query.target_id, 0)])
        visited = {query.target_id}
        nodes = [self.ontology.nodes[query.target_id]]
        edges = []
        while queue and len(nodes) < query.limit:
            current, depth = queue.popleft()
            if depth >= query.max_depth:
                continue
            for edge in sorted(adjacency.get(current, ()), key=lambda item: item.id):
                neighbor = edge.object if edge.subject == current else edge.subject
                if edge.id not in {item.id for item in edges}:
                    edges.append(edge)
                if neighbor not in visited:
                    visited.add(neighbor)
                    nodes.append(self.ontology.nodes[neighbor])
                    queue.append((neighbor, depth + 1))
                    if len(nodes) >= query.limit:
                        break
        truncated = bool(queue)
        return NativeGraphResult(
            self.graph_version(), query.target_id, tuple(nodes), tuple(edges), truncated,
            queue[0][0] if truncated else None,
        )

    def graph_version(self):
        if self.version_id:
            return self.version_id
        with reader(self.path) as db:
            row = db.execute("SELECT graph_id FROM active_graph WHERE singleton=1").fetchone()
        return row[0] if row else None

    def source_term(self, term_id):
        record = lookup_term(self.projection_id, term_id, self.path)
        if record is None:
            raise QueryError("Unknown source-term handle.")
        return record

    def bindings(self, term_id, *, limit=12, offset=0, area=None, measure=None,
                 population=None, native_edition=None, base_year=None, frequency=None):
        term = self.source_term(term_id)
        with reader(self.path) as db:
            row = db.execute("SELECT datasets FROM projection WHERE id=?", (self.projection_id,)).fetchone()
        manifest = json.loads(row["datasets"])
        capture = next((item[1] for item in manifest if item[0] == term["dataset"]), None)
        if capture is None:
            return (), None
        if any(value is not None for value in (
                area, measure, population, native_edition, base_year, frequency)):
            page = self.catalogue.series(SeriesFilter(
                term["dataset"], code=term["code"], area=area, measure=measure,
                population=population, native_edition=native_edition,
                base_year=base_year, frequency=frequency,
            ), limit=limit, offset=offset, capture=capture)
            items = tuple(NativeBinding(
                series.dataset, series.id, capture, _selector(series),
                digest(asdict(series)),
            ) for series in page.series)
            next_offset = page.next_offset
        else:
            items, next_offset = list_bindings(
                term, capture, self.catalogue, limit=limit, offset=offset,
            )
        for item in items:
            from src.axiom.semantic_store import put_binding
            series = resolve_binding(item, self.catalogue)
            put_binding(self.projection_id, term_id, item, self.path)
            metadata = EvidenceRef.create(
                item.dataset, item.capture_id, "economic_catalogue_series", item.series_id,
                (("descriptor", json.dumps(asdict(series), sort_keys=True, ensure_ascii=False)),),
            )
            add_evidence(metadata, self.path)
        if items:
            self.ontology = compose_ontology(self.projection_id, catalogue=self.catalogue, path=self.path)
            SemanticGraph.__init__(self, self.ontology)
        return items, next_offset

    def binding(self, dataset, series_id, capture_id):
        with reader(self.path) as db:
            rows = db.execute(
                "SELECT * FROM native_binding WHERE projection_id=? AND dataset=? AND series_id=? AND capture_id=?",
                (self.projection_id, dataset, series_id, capture_id),
            ).fetchone()
        if not rows:
            raise QueryError("The exact native series is not bound in this projection.")
        binding = NativeBinding(rows["dataset"], rows["series_id"], rows["capture_id"],
                                json.loads(rows["selector"]), rows["descriptor_digest"])
        series = resolve_binding(binding, self.catalogue)
        return binding, series

    def history(self, binding):
        series = resolve_binding(binding, self.catalogue)
        observations = self.catalogue.history(series, capture=binding.capture_id, limit=400)
        verified_sources = set()
        for observation in observations:
            evidence = EvidenceRef.create(
                binding.dataset, binding.capture_id, "economic_catalogue_observation",
                f"{binding.series_id}:{observation.period}",
                (("value", str(observation.value)), ("source_digest", observation.source.digest),
                 ("locators", json.dumps(observation.locators)),
                 ("publication_status", observation.publication_status),
                 ("edition", observation.edition), ("vintage", observation.vintage)),
            )
            if observation.source.digest not in verified_sources:
                self.catalogue.validate_artifact(observation)
                verified_sources.add(observation.source.digest)
            add_evidence(evidence, self.path)
        return observations

    def evidence(self, claim_id):
        claim = self.claim(claim_id)
        evidence_ids = claim["evidence_ids"]
        rows = evidence_rows(evidence_ids, self.path)
        if len(rows) != len(evidence_ids):
            raise QueryError("A claim cites missing evidence.")
        return rows

    def claim(self, claim_id):
        with reader(self.path) as db:
            row = db.execute(
                "SELECT c.*,COALESCE((SELECT e.status FROM claim_status_event e WHERE e.claim_id=c.id "
                "ORDER BY e.sequence DESC LIMIT 1),c.status) current_status FROM claim c WHERE c.id=?",
                (claim_id,),
            ).fetchone()
        if not row:
            raise QueryError("Unknown claim ID.")
        value = dict(row)
        for key in ("scope", "evidence_ids", "obligations", "alternatives"):
            value[key] = json.loads(value[key])
        if self.version_id:
            snapshot = read_graph_version(self.version_id, self.path)
            statuses = dict(snapshot["edges_json"])
            value["visible_at_graph_version"] = claim_id in statuses
            value["status_at_graph_version"] = statuses.get(claim_id, "not_published")
        return value

    def claims(self, *, run_id=None, statuses=None):
        return list_claims(self.projection_id, run_id=run_id, statuses=statuses, path=self.path)

    def candidates(self, *, run_id=None,
                   statuses=("draft", "unresolved", "adjudicated", "published", "reviewed"),
                   max_bindings=6):
        output = []
        stale_reasons = {
            "A required evidence item is missing from the semantic store.",
            "The source capture for required evidence is unavailable.",
            "A source term changed or disappeared in the new projection.",
            "The source capture is unavailable in the new projection.",
        }
        for claim in self.claims(run_id=run_id, statuses=statuses):
            if claim["current_status"] == "rejected" or claim["current_reason"] in stale_reasons:
                continue
            if claim["subject_id"] not in {item.id for item in self.ontology.nodes.values()}:
                continue
            if claim["object_id"] not in {item.id for item in self.ontology.nodes.values()}:
                continue
            left_node = self.ontology.nodes[claim["subject_id"]]
            right_node = self.ontology.nodes[claim["object_id"]]
            left_terms = _term_sources(left_node, self.path)
            right_terms = _term_sources(right_node, self.path)
            paired = 0
            for left_term in left_terms:
                left_items, _ = self.bindings(left_term, limit=max_bindings)
                for right_term in right_terms:
                    right_items, _ = self.bindings(right_term, limit=max_bindings)
                    for left in left_items:
                        for right in right_items:
                            if paired >= 24:
                                break
                            paired += 1
                            if (left.dataset, left.series_id, left.capture_id) == (
                                    right.dataset, right.series_id, right.capture_id):
                                continue
                            from src.axiom.semantic_qualification import qualify_relationship
                            qualification = qualify_relationship(left, right, claim, catalogue=self.catalogue)
                            candidate_id = "candidate:" + digest((claim["id"], left.series_id, left.capture_id,
                                                                   right.series_id, right.capture_id))
                            obligations = json.loads(claim["obligations"])
                            gaps = tuple(item.get("name", "") for item in obligations
                                         if item.get("status") != "satisfied")
                            output.append(RelationshipCandidate(
                                candidate_id, claim["id"], claim["run_id"], self.projection_id,
                                claim["relation"], left, right,
                                qualification, tuple(json.loads(claim["alternatives"])), gaps,
                                claim["current_status"],
                            ))
                        if paired >= 24:
                            break
        return tuple(output)

    def investigations(self, *, run_id=None, statuses=None):
        """Read exploratory investigations without adding semantic graph edges."""
        from src.axiom.semantic_store import investigation_candidates
        output = []
        for row in investigation_candidates(
                run_id=run_id, projection_id=self.projection_id, statuses=statuses, path=self.path):
            output.append(InvestigationCandidate(
                row["id"], row["run_id"], row["projection_id"], row["origin"],
                NativeBinding(**json.loads(row["left_binding"])),
                NativeBinding(**json.loads(row["right_binding"])),
                row["profile_id"], json.loads(row["qualification"]),
                json.loads(row["selection_lineage"]), json.loads(row["semantic_authority"]),
                row["hypothesis_id"], row["claim_id"], row["status"],
                tuple(json.loads(row["blockers"])),
            ))
        return tuple(output)


def _term_sources(node, path):
    if node.kind == Kind.SOURCE_TERM:
        return (node.id,)
    if node.kind in {Kind.CONCEPT, Kind.FAMILY, Kind.GRADE}:
        with reader(path) as db:
            rows = db.execute(
                "SELECT source_term_ids FROM semantic_concept WHERE id=?", (node.id,)
            ).fetchall()
        return tuple(sorted({term_id for row in rows for term_id in json.loads(row[0])}))
    return ()


def compose_ontology(projection_id, *, catalogue=None, path=STORE, include_drafts=True, graph_id=None):
    base = seed_ontology()
    nodes = list(base.nodes.values())
    edges = list(base.edges)
    existing_nodes = set(base.nodes)
    existing_edges = {edge.id for edge in edges}
    for term in projection_terms(projection_id, path):
        attributes = tuple(sorted((
            ("dataset", term["dataset"]), ("native_code", term["code"]),
            ("namespace", term["namespace"]), ("evidence_id", term["evidence_id"]),
            ("projection_id", projection_id),
            *tuple(map(tuple, term["attributes"])),
        )))
        node = Node(term["id"], Kind.SOURCE_TERM, term["label"], attributes)
        if node.id not in existing_nodes:
            nodes.append(node)
            existing_nodes.add(node.id)
        if term["parent_id"]:
            edge = Edge(
                term["id"], Relation.CLASSIFIED_UNDER, term["parent_id"],
                "Publisher-declared category hierarchy.",
                term["evidence_id"], status=Review.ACCEPTED,
            )
            if edge.id not in existing_edges:
                edges.append(edge)
                existing_edges.add(edge.id)
    with reader(path) as db:
        bindings = db.execute(
            "SELECT * FROM native_binding WHERE projection_id=? ORDER BY dataset,series_id,capture_id",
            (projection_id,),
        ).fetchall()
    for row in bindings:
        term = lookup_term(projection_id, row["term_id"], path)
        if not term:
            continue
        binding = NativeBinding(row["dataset"], row["series_id"], row["capture_id"],
                                json.loads(row["selector"]), row["descriptor_digest"])
        native_id = "native-series:" + digest((binding.dataset, binding.series_id, binding.capture_id))
        selector = binding.selector
        attributes = tuple(sorted((
            ("dataset", binding.dataset), ("series_id", binding.series_id),
            ("capture_id", binding.capture_id), ("selector", json.dumps(selector, sort_keys=True)),
            ("descriptor_digest", binding.descriptor_digest),
            ("geography", json.dumps(selector["area"]["path"], ensure_ascii=False)),
            ("frequency", selector["frequency"]), ("measure", selector["measure"]),
            ("unit", selector["unit"]), ("population", selector["population"]),
            ("base_year", selector["base_year"]), ("native_edition", selector["native_edition"]),
        )))
        node = Node(native_id, Kind.NATIVE_SERIES, term["label"], attributes,
                    native_identity=(binding.dataset, binding.series_id, binding.capture_id))
        if native_id not in existing_nodes:
            nodes.append(node)
            existing_nodes.add(native_id)
        edge = Edge(term["id"], Relation.HAS_NATIVE_SERIES, native_id,
                    "Exact descriptor resolved through the capture-pinned EconomicCatalogue.",
                    projection_id, status=Review.ACCEPTED)
        if edge.id not in existing_edges:
            edges.append(edge)
            existing_edges.add(edge.id)
    concepts = []
    with reader(path) as db:
        concepts = db.execute("SELECT * FROM semantic_concept ORDER BY id").fetchall()
    for row in concepts:
        node = Node(row["id"], Kind.CONCEPT, row["label"],
                    (("definition", row["definition"]), ("run_id", row["run_id"])))
        if node.id not in existing_nodes:
            nodes.append(node)
            existing_nodes.add(node.id)
    snapshot = read_graph_version(graph_id, path) if graph_id else None
    snapshot_edges = dict(snapshot["edges_json"]) if snapshot else None
    claim_rows = list_claims(path=path)
    for claim in claim_rows:
        status = (snapshot_edges.get(claim["id"]) if snapshot_edges is not None
                  else claim["current_status"])
        if snapshot_edges is not None and claim["id"] not in snapshot_edges:
            continue
        if status == "rejected" or (status not in {"published", "reviewed"} and not include_drafts):
            continue
        try:
            relation = RELATION_MAP[claim["relation"]]
        except KeyError as error:
            raise QueryError("A stored claim uses an unknown relation.") from error
        if claim["subject_id"] not in existing_nodes or claim["object_id"] not in existing_nodes:
            continue
        scope_values = json.loads(claim["scope"])
        scope_text = tuple(f"{key}={value}" for key, value in scope_values)
        obligations = tuple(json.loads(claim["obligations"]))
        evidence_ids = tuple(json.loads(claim["evidence_ids"]))
        requirements = tuple(item["name"] for item in obligations) or evidence_ids
        edge_status = (Review.REVIEWED if relation == Relation.POTENTIALLY_INFLUENCES
                       and status in {"reviewed", "published"}
                       else Review.ACCEPTED if status == "published"
                       else Review.PROPOSED)
        edge = Edge(
            claim["subject_id"], relation, claim["object_id"], claim["rationale"],
            evidence_ids[0] if evidence_ids else claim["id"],
            preconditions=scope_text, limitations=tuple(json.loads(claim["alternatives"])),
            evidence_requirements=requirements, status=edge_status, version=claim["version"],
            claim_id=claim["id"],
        )
        if edge.id not in existing_edges:
            edges.append(edge)
            existing_edges.add(edge.id)
    return Ontology(nodes, edges, datasets=base.datasets)


def validate_source_projection(projection_id, path=STORE):
    terms = projection_terms(projection_id, path)
    known = {term["id"] for term in terms}
    visiting, visited = set(), set()

    def visit(term_id):
        if term_id in visiting:
            raise QueryError("Publisher hierarchy contains a cycle.")
        if term_id in visited:
            return
        visiting.add(term_id)
        term = next(item for item in terms if item["id"] == term_id)
        if term["parent_id"]:
            if term["parent_id"] not in known:
                raise QueryError("Publisher hierarchy references an unknown parent.")
            visit(term["parent_id"])
        visiting.remove(term_id)
        visited.add(term_id)

    for term_id in known:
        visit(term_id)
    return {"terms": len(terms), "hierarchy_nodes": len(visited),
            "hierarchy_edges": sum(term["parent_id"] is not None for term in terms)}
