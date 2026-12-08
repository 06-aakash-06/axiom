"""Historical evidence projections and typed, scope-qualified semantic graph queries."""
from collections import defaultdict, deque
from contextlib import closing
from dataclasses import dataclass, replace
from enum import StrEnum

from src.axiom.data import QueryError, publication, shift
from src.axiom.dataset_qualification import (
    Finding, Qualification, Status, VintagePolicy, VintageStatus, geography_id, qualify,
)
from src.axiom.datasets import FrozenDatasets, Request
from src.axiom.registry import fingerprint
from src.axiom.semantic_ontology import (
    COMPARATOR, MAPPING, SUBJECTS, VERSION, YOY_RULE, Edge, Kind, Ontology, Relation, Review,
    seed_ontology, series_id,
)
from src.discovery.fixtures import connect


def traverse(start,end):
    rbi=publication("rbi_pass_through.html")
    ppac=publication("ppac_october.pdf")
    method=publication("methodology.pdf",60)
    edges=[
      {"from":"crude_oil","to":"domestic_fuel","type":"document_supported_mechanism",
       "evidence":[rbi,ppac],"missing":["aligned INR landed exposure","household pump price panel","tax and price-policy controls"]},
      {"from":"domestic_fuel","to":"transport_cost","type":"document_supported_mechanism",
       "evidence":[rbi],"missing":["continuous comparable national road-freight cost series","route and fuel exposure weights"]},
      {"from":"transport_cost","to":"headline_inflation","type":"unverified_event_effect",
       "evidence":[rbi],"missing":["event-level identification and confounder strategy","lagged downstream retail-price transmission"]},
      {"from":"transport_division","to":"headline_inflation","type":"mathematical_accounting",
       "evidence":[method],"missing":[]},
      {"from":"transport_division","to":"general_cpi","type":"category_hierarchy","evidence":[method],"missing":[]},
    ]
    todo=deque([(start,[])])
    seen=set()
    while todo:
        node,path=todo.popleft()
        if node==end:
            gaps=list(dict.fromkeys(x for step in path for x in step["missing"]))
            return {"path":path,"missing_evidence":gaps,"estimate":None,
                    "status":"abstain_event_effect" if gaps else "documented_relation",
                    "empirical_association_status":"not_estimated_in_this_demo"}
        if node not in seen:
            seen.add(node)
            todo.extend((edge["to"],[*path,edge]) for edge in edges if edge["from"]==node)
    return {"path":[],"status":"no_evidence_path","estimate":None}


def rule_graph(registry):
    events,staged,statuses,active=registry.state()
    edges=[]
    for key,spec in staged.items():
        for concept in (*spec["types"]["inputs"],spec["types"]["output"]):
            edges.append((key,"connects_concept",concept))
        edges.append((key,"dataset","mospi:cpi:2024"))
        for predicate in spec["policy"]["guards"]:
            edges.append((key,"requires",predicate))
        for doc in spec["evidence"]:
            edges.append((key,"cites",doc["url"]))
        edges.append((key,"has_counterexamples",spec["known_counterexamples"]))
        if spec["supersedes_if_approved"]:
            edges.append((key,"supersedes_if_approved",spec["supersedes_if_approved"]))
    for e in events:
        if e["event"]!="stage":
            edges.append((e["rule"],"review_event",e["hash"]))
    with closing(connect()) as db:
        edges.extend((f"cpi:category:{code}","child_of",f"cpi:category:{parent}")
                     for code,parent in db.execute("SELECT code,parent_code FROM category WHERE parent_code IS NOT NULL ORDER BY code"))
    for key,spec in staged.items():
        if spec["operation"]=="contribution":
            edges.append((key,"uses_division_partition_of","cpi:category:GENERAL"))
    edges.append(("transport_division","resolves_to","cpi:category:07"))
    return {"edges":edges,"statuses":statuses,"active":active,"namespace":registry.namespace}


class Direction(StrEnum):
    UPSTREAM = "upstream"
    DOWNSTREAM = "downstream"
    NONE = "none"


class Obligation(StrEnum):
    MOVEMENT = "native_movement"
    COMPARATORS = "cpi_index_comparators"


@dataclass(frozen=True)
class GraphQuery:
    target: Request
    periods: tuple[str, ...]
    direction: Direction = Direction.UPSTREAM
    max_depth: int = 8
    comparators: bool = False
    vintage: VintagePolicy = VintagePolicy()
    start: str | None = None

    def __post_init__(self):
        if (not isinstance(self.target, Request) or not isinstance(self.periods, tuple)
                or any(not isinstance(period, str) for period in self.periods)
                or not 1 <= len(self.periods) <= 12 or len(set(self.periods)) != len(self.periods)
                or self.target.period not in self.periods or type(self.max_depth) is not int
                or not 0 <= self.max_depth <= 8 or not isinstance(self.direction, Direction)
                or type(self.comparators) is not bool or not isinstance(self.vintage, VintagePolicy)
                or (self.start is not None and not isinstance(self.start, str))):
            raise QueryError("Invalid scoped graph query.")
        for period in self.periods:
            replace(self.target, period=period)
        if self.comparators and (self.target.dataset != "cpi" or len(self.periods) != 2):
            raise QueryError("CPI decomposition requires exactly two distinct reference months.")


@dataclass(frozen=True)
class Step:
    edge: Edge
    forward: bool

    @property
    def destination(self):
        return self.edge.object if self.forward else self.edge.subject


@dataclass(frozen=True)
class Candidate:
    id: str
    series: str
    obligation: Obligation
    path: tuple[Step, ...]
    requests: tuple[Request, ...]
    qualification: Qualification
    permitted_use: str


@dataclass(frozen=True)
class Hypothesis:
    path: tuple[Step, ...]
    missing_evidence: tuple[str, ...]


@dataclass(frozen=True)
class RuleDependency:
    rule: str
    path: tuple[Step, ...]
    operand_roles: tuple[tuple[str, Request], ...]
    candidate_id: str


@dataclass(frozen=True)
class GraphResult:
    ontology_version: str
    query: GraphQuery
    start: str
    candidates: tuple[Candidate, ...]
    hypotheses: tuple[Hypothesis, ...]
    structure: tuple[Edge, ...]
    dependencies: tuple[RuleDependency, ...]


class SemanticGraph:
    version = VERSION

    def __init__(self, ontology: Ontology | None = None):
        self.ontology = ontology or seed_ontology()
        self.data = self.ontology.datasets
        self.outgoing = defaultdict(list)
        self.incoming = defaultdict(list)
        for edge in self.ontology.edges:
            self.outgoing[edge.subject].append(edge)
            self.incoming[edge.object].append(edge)

    def resolve(self, target):
        return self.ontology.resolve(target)

    def steps(self, current, query, geography, *, discovery=True):
        node = self.ontology.nodes[current]
        for forward, edges in ((True, self.outgoing[current]), (False, self.incoming[current])):
            for edge in edges:
                step = Step(edge, forward)
                relation = edge.relation
                if relation == Relation.POTENTIALLY_INFLUENCES:
                    if (discovery and edge.status in {Review.PROPOSED, Review.REVIEWED}
                            and ((forward and query.direction == Direction.DOWNSTREAM)
                                 or (not forward and query.direction == Direction.UPSTREAM))
                            and (not edge.scope.geographies or geography in edge.scope.geographies)
                            and (not edge.scope.populations or query.target.population in edge.scope.populations)
                            and (not edge.scope.periods or set(query.periods) <= set(edge.scope.periods))):
                        yield step
                    continue
                if edge.status != Review.ACCEPTED:
                    continue
                if relation in MAPPING:
                    # A series is a terminal candidate. Only the starting series may seed a concept.
                    if (relation == Relation.MEASURED_BY) == forward or not discovery:
                        yield step
                elif relation == Relation.COMPONENT_OF and not forward:
                    yield step
                elif relation == Relation.IS_A:
                    other = self.ontology.nodes[step.destination]
                    if (forward and node.kind in {Kind.CATEGORY, Kind.GRADE}
                            or not forward and other.kind in {Kind.GRADE, Kind.CATEGORY}):
                        yield step

    def adjacent_structure(self, visited):
        # Show structural context without using parent/sibling paths to broaden evidence.
        relations = {Relation.COMPONENT_OF, Relation.IS_A, Relation.LOCATED_IN}
        nodes = set(visited)
        for key in tuple(nodes):
            for edge in self.outgoing[key]:
                if edge.relation == Relation.LOCATED_IN and edge.status == Review.ACCEPTED:
                    nodes.add(edge.object)
        edges = {edge.id: edge for key in nodes for edge in (*self.outgoing[key], *self.incoming[key])
                 if edge.relation in relations and edge.status == Review.ACCEPTED}
        return tuple(edges[key] for key in sorted(edges))

    def contextual_scope(self, series, target):
        candidate_geo = geography_id(series.geography, series.granularity)
        target_geo = geography_id(target.geography, target.granularity)
        if candidate_geo == target_geo or series.granularity == "national":
            return True
        if series.granularity == "city":
            return any(edge.object == target_geo and edge.relation == Relation.LOCATED_IN
                       and edge.status == Review.ACCEPTED for edge in self.outgoing[candidate_geo])
        return False

    def candidate(self, node, path, query, obligation, periods):
        request = node.request
        series = self.data.series(request)
        target = self.data.series(query.target)
        comparison_target = (replace(query.target, unit="index_point")
                             if obligation == Obligation.COMPARATORS else query.target)
        if request.frequency != query.target.frequency:
            requests = ()
            qualified = Qualification(Status.INSUFFICIENT, (
                Finding("frequency_and_aggregation", Status.INSUFFICIENT,
                        "Native frequency differs; this query requests no frequency conversion."),
            ), VintageStatus.UNVERIFIED)
        else:
            requests = tuple(replace(request, period=period) for period in periods)
            qualified = qualify(requests[0], comparison_target, periods, datasets=self.data,
                                evidence_obligation=True, vintage_policy=query.vintage,
                                contextual_mapping=bool(path) and self.contextual_scope(series, target))
        # Explicitly cap indirect authority even if the route returns to equivalent dimensions.
        if qualified.status == Status.DIRECT and node.id != series_id(comparison_target):
            qualified = replace(qualified, status=Status.CONTEXT)
        accepted = {Status.DIRECT: "direct_native_calculation",
                    Status.CONTEXT: "contextual_same_series_calculation"}
        use = accepted.get(qualified.status, "rejected")
        identity = "candidate:" + fingerprint((self.version, series_id(query.target), node.id, obligation, periods,
                                                tuple((step.edge.id, step.edge.version, step.forward)
                                                      for step in path)))[:24]
        return Candidate(identity, node.id, obligation, path, requests, qualified, use)

    def rule_dependencies(self, query, candidate):
        dependencies = []
        for edge in self.outgoing["measure:yoy"]:
            if edge.object not in {YOY_RULE, COMPARATOR}:
                continue
            for operand in self.outgoing[edge.object]:
                if operand.relation != Relation.DEPENDS_ON or operand.object != "measure:index":
                    continue
                rule_edges = (edge, operand)
                if any(item.relation != Relation.DEPENDS_ON
                       or item.status not in {Review.ACCEPTED, Review.PROPOSED} for item in rule_edges):
                    continue
                baseline, reference = sorted(query.periods)
                requests = {request.period: request for request in candidate.requests}
                roles = tuple((role, requests[period]) for role, period in (
                    ("baseline_current", baseline), ("baseline_lag_12", shift(baseline, -12)),
                    ("reference_current", reference), ("reference_lag_12", shift(reference, -12))))
                dependencies.append(RuleDependency(edge.object, tuple(Step(item, True) for item in rule_edges),
                                                   roles, candidate.id))
        return dependencies

    def query(self, query: GraphQuery) -> GraphResult:
        if not isinstance(query, GraphQuery):
            raise QueryError("Use a typed GraphQuery.")
        resolved = self.resolve(query.target)
        if not resolved:
            raise QueryError("Native target is outside the supported ontology slice.")
        root = resolved[0]
        target = self.data.series(query.target)
        geography = geography_id(target.geography, target.granularity)
        seed_paths = {step.destination: (step,) for step in self.steps(root.id, query, geography, discovery=False)}
        start = root.id
        root_path = ()
        if query.start is not None:
            matches = self.resolve(query.start)
            if len(matches) != 1 or matches[0].kind not in SUBJECTS:
                raise QueryError("Concept start must uniquely map to the typed target series.")
            start = matches[0].id
            association = seed_paths.get(start)
            if association is None:
                for measured, steps in seed_paths.items():
                    match = next((edge for edge in self.outgoing[measured]
                                  if edge.relation == Relation.IS_A and edge.object == start
                                  and edge.status == Review.ACCEPTED), None)
                    if match:
                        association = (*steps, Step(match, True))
                        break
            if association is None or len(association) > query.max_depth:
                raise QueryError("Concept start has no target mapping within the traversal bound.")
            root_path = tuple(Step(step.edge, not step.forward) for step in reversed(association))
        candidates = [self.candidate(root, root_path, query, Obligation.MOVEMENT, query.periods)]
        hypotheses, dependencies = {}, []
        seen_nodes = {root.id}
        if not query.max_depth:
            agenda = deque()
        elif start == root.id:
            agenda = deque(seed_paths.items())
        else:
            agenda = deque([(start, ())])
        while agenda:
            current, path = agenda.popleft()
            if current in seen_nodes:
                continue
            seen_nodes.add(current)
            node = self.ontology.nodes[current]
            if node.kind == Kind.SERIES:
                request = node.request
                if request.dataset == "cpi" and (request.geography, request.population) != (
                        query.target.geography, query.target.population):
                    continue
                candidates.append(self.candidate(node, path, query, Obligation.MOVEMENT, query.periods))
                continue
            if len(path) >= query.max_depth:
                continue
            for step in self.steps(current, query, geography):
                next_path = (*path, step)
                if step.edge.relation == Relation.POTENTIALLY_INFLUENCES:
                    hypotheses.setdefault(step.edge.id, Hypothesis(next_path, step.edge.evidence_requirements))
                if step.destination not in seen_nodes:
                    agenda.append((step.destination, next_path))
        if query.comparators:
            index = replace(query.target, unit="index_point")
            node = self.ontology.nodes.get(series_id(index))
            if node:
                movement = next((item for item in candidates if item.series == node.id), None)
                if movement:
                    periods = tuple(sorted({*query.periods, *(shift(period, -12) for period in query.periods)}))
                    operands = self.candidate(node, movement.path, query, Obligation.COMPARATORS, periods)
                    candidates.append(operands)
                    dependencies.extend(self.rule_dependencies(query, operands))
        return GraphResult(self.version, query, start, tuple(candidates), tuple(hypotheses.values()),
                           self.adjacent_structure(seen_nodes), tuple(dependencies))


class CatalogueGraph(SemanticGraph):
    """Phase 6E projection for a typed native target; reuse Phase 6D qualification."""

    version = "1.1.0-scoped"

    def __init__(self, target: Request, datasets: FrozenDatasets | None = None):
        if not isinstance(target, Request):
            raise QueryError("The catalogue projection requires a typed native target.")
        self.target = target
        super().__init__(seed_ontology(datasets, scoped_target=target))

    def query(self, query: GraphQuery) -> GraphResult:
        if not isinstance(query, GraphQuery) or series_id(query.target) != series_id(self.target):
            raise QueryError("Use a graph query for the projected native target.")
        return super().query(query)

    def steps(self, current, query, geography, *, discovery=True):
        # An aggregate can discover its official children but cannot inherit
        # their commodity mappings or mechanism permissions. The original TN
        # transport investigation retains its reviewed discovery pathways.
        transport = query.target.dataset == "cpi" and query.target.code == "07" and geography == "geo:state_or_ut:tamil-nadu"
        for step in super().steps(current, query, geography, discovery=discovery):
            node = self.ontology.nodes[current]
            if (not transport and query.target.dataset == "cpi" and node.kind == Kind.CATEGORY
                    and dict(node.attributes)["code"] != query.target.code
                    and step.edge.relation in {Relation.IS_A, Relation.POTENTIALLY_INFLUENCES}):
                continue
            yield step
