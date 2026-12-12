"""Versioned semantic catalogue for the existing Axiom graph projection."""
from contextlib import closing
from dataclasses import dataclass, replace
from enum import StrEnum

from src.axiom.data import QueryError, catalogue
from src.axiom.dataset_qualification import geography_id
from src.axiom.datasets import CATALOGUE, CITIES, DES, WPI, FrozenDatasets, Request, Series
from src.axiom.registry import fingerprint
from src.discovery.fixtures import connect

VERSION = "1.0.0"
ONION = "01.1.7.4.1.01"
BRINJAL = "01.1.7.2.1.03"
TRANSPORT = "07"
FUEL = "07.2.2"
PASSENGER = "07.3"
PETROL = "07.2.2.2.1.01"
DIESEL = "07.2.2.1.1.01"
YOY_RULE = "rule:axiom:cpi-rate-reconciliation@2"
COMPARATOR = "rule:axiom:cpi-comparator-decomposition@1"


class Kind(StrEnum):
    CONCEPT = "concept"
    FAMILY = "commodity_family"
    GRADE = "commodity_grade"
    CATEGORY = "cpi_category"
    GEOGRAPHY = "geography"
    SERIES = "statistical_series"
    DATASET = "dataset"
    PUBLISHER = "publisher"
    MEASURE = "measure"
    MARKET = "market_stage"
    COVERAGE = "population_and_sampling"
    RULE = "statistical_rule"
    SOURCE = "source_evidence"
    OBSERVATION = "observation_reference"
    COMPARISON = "comparison_reference"
    SOURCE_TERM = "source_term"
    NATIVE_SERIES = "native_economic_series"


class Relation(StrEnum):
    IS_A = "is_a"
    COMPONENT_OF = "component_of"
    MEASURED_BY = "measured_by"
    CONTEXTUAL_EVIDENCE_FOR = "contextual_evidence_for"
    AVAILABLE_FROM = "available_from"
    LOCATED_IN = "located_in"
    MARKET_STAGE = "market_stage"
    HAS_MEASURE = "has_measure"
    HAS_COVERAGE = "has_coverage"
    POTENTIALLY_INFLUENCES = "potentially_influences"
    DEPENDS_ON = "depends_on"
    SUPPORTED_BY = "supported_by"
    OBSERVED_COMPARISON = "observed_comparison"
    CLASSIFIED_UNDER = "classified_under"
    HAS_NATIVE_SERIES = "has_native_series"
    DENOTES = "denotes"
    SEMANTIC_EQUIVALENT = "semantic_equivalent"
    RELATED_TO = "related_to"
    DOCUMENTED_PRICE_SOURCE = "documented_price_source"
    DISTINCT_FROM = "distinct_from"
    VARIANT_OF = "variant_of"


class Review(StrEnum):
    PROPOSED = "proposed"
    REVIEWED = "reviewed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


STRUCTURAL = {Relation.IS_A, Relation.COMPONENT_OF, Relation.AVAILABLE_FROM, Relation.LOCATED_IN,
              Relation.MARKET_STAGE, Relation.HAS_MEASURE, Relation.HAS_COVERAGE,
              Relation.CLASSIFIED_UNDER, Relation.HAS_NATIVE_SERIES}
MAPPING = {Relation.MEASURED_BY, Relation.CONTEXTUAL_EVIDENCE_FOR}
SEMANTIC_RELATIONS = {Relation.DENOTES, Relation.SEMANTIC_EQUIVALENT, Relation.RELATED_TO,
                      Relation.DISTINCT_FROM, Relation.VARIANT_OF, Relation.DOCUMENTED_PRICE_SOURCE}
SYMMETRIC_SEMANTIC = {Relation.SEMANTIC_EQUIVALENT, Relation.RELATED_TO, Relation.DISTINCT_FROM}
SCOPED_EDGE_IDENTITIES = {Relation.CLASSIFIED_UNDER, Relation.HAS_NATIVE_SERIES} | SEMANTIC_RELATIONS
SUBJECTS = {Kind.CONCEPT, Kind.FAMILY, Kind.GRADE, Kind.CATEGORY}
SEMANTIC_SUBJECTS = SUBJECTS | {Kind.SOURCE_TERM}
ENDPOINTS = {
    Relation.IS_A: (SEMANTIC_SUBJECTS, SEMANTIC_SUBJECTS),
    Relation.COMPONENT_OF: ({Kind.CATEGORY}, {Kind.CATEGORY}),
    Relation.MEASURED_BY: (SUBJECTS, {Kind.SERIES}),
    Relation.CONTEXTUAL_EVIDENCE_FOR: ({Kind.SERIES}, SUBJECTS),
    Relation.AVAILABLE_FROM: ({Kind.SERIES, Kind.DATASET}, {Kind.DATASET, Kind.PUBLISHER}),
    Relation.LOCATED_IN: ({Kind.SERIES, Kind.GEOGRAPHY}, {Kind.GEOGRAPHY}),
    Relation.MARKET_STAGE: ({Kind.SERIES}, {Kind.MARKET}),
    Relation.HAS_MEASURE: ({Kind.SERIES}, {Kind.MEASURE}),
    Relation.HAS_COVERAGE: ({Kind.SERIES}, {Kind.COVERAGE}),
    Relation.POTENTIALLY_INFLUENCES: (SUBJECTS, SUBJECTS),
    Relation.DEPENDS_ON: ({Kind.MEASURE, Kind.RULE}, {Kind.RULE, Kind.MEASURE}),
    Relation.SUPPORTED_BY: ({Kind.DATASET, Kind.RULE, Kind.OBSERVATION}, {Kind.SOURCE}),
    Relation.OBSERVED_COMPARISON: ({Kind.COMPARISON}, {Kind.COMPARISON}),
    Relation.CLASSIFIED_UNDER: ({Kind.SOURCE_TERM}, {Kind.SOURCE_TERM}),
    Relation.HAS_NATIVE_SERIES: ({Kind.SOURCE_TERM}, {Kind.NATIVE_SERIES}),
    Relation.DENOTES: ({Kind.SOURCE_TERM}, {Kind.CONCEPT, Kind.FAMILY, Kind.GRADE}),
    Relation.SEMANTIC_EQUIVALENT: (SEMANTIC_SUBJECTS, SEMANTIC_SUBJECTS),
    Relation.RELATED_TO: (SEMANTIC_SUBJECTS, SEMANTIC_SUBJECTS),
    Relation.DOCUMENTED_PRICE_SOURCE: ({Kind.SOURCE_TERM}, {Kind.SOURCE_TERM}),
    Relation.DISTINCT_FROM: (SEMANTIC_SUBJECTS, SEMANTIC_SUBJECTS),
    Relation.VARIANT_OF: (SEMANTIC_SUBJECTS, SEMANTIC_SUBJECTS),
}


@dataclass(frozen=True)
class Node:
    id: str
    kind: Kind
    label: str
    attributes: tuple[tuple[str, str], ...] = ()
    request: Request | None = None
    native_identity: tuple[str, str, str] | None = None


@dataclass(frozen=True)
class EdgeScope:
    geographies: tuple[str, ...] = ()
    populations: tuple[str, ...] = ()
    commodities: tuple[str, ...] = ()
    periods: tuple[str, ...] = ()


@dataclass(frozen=True)
class Edge:
    subject: str
    relation: Relation
    object: str
    rationale: str
    provenance: str
    scope: EdgeScope = EdgeScope()
    preconditions: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    evidence_requirements: tuple[str, ...] = ()
    status: Review = Review.ACCEPTED
    version: int = 1
    claim_id: str | None = None

    @property
    def id(self):
        identity = (self.subject, self.relation, self.object)
        if self.claim_id is not None or self.relation in SCOPED_EDGE_IDENTITIES:
            identity += (tuple(vars(self.scope).items()), self.claim_id)
        return "edge:" + fingerprint(identity)[:24]

    @property
    def semantics(self):
        if self.relation in STRUCTURAL:
            return "structural"
        if self.relation in MAPPING:
            return "measurement"
        if self.relation == Relation.POTENTIALLY_INFLUENCES:
            return "mechanism_hypothesis"
        if self.relation in SEMANTIC_RELATIONS:
            return "semantic"
        if self.relation in {Relation.SUPPORTED_BY, Relation.OBSERVED_COMPARISON}:
            return "evidence"
        return "statistical_dependency"


def series_id(request: Request) -> str:
    return "series:" + ":".join((request.dataset, request.code, request.geography.casefold().replace(" ", "-"),
                                 request.population.casefold(), request.frequency, request.unit))


def scope_for(series: Series) -> EdgeScope:
    return EdgeScope((geography_id(series.geography, series.granularity),), (series.population,), (series.concept,))


class Ontology:
    def __init__(self, nodes, edges, *, datasets=None):
        self.nodes = {node.id: node for node in nodes}
        self.edges = tuple(edges)
        self.datasets = datasets or FrozenDatasets()
        if len(self.nodes) != len(nodes):
            raise QueryError("Duplicate node ID.")
        if len({edge.id for edge in self.edges}) != len(self.edges):
            raise QueryError("Duplicate edge ID.")
        for node in nodes:
            self.validate_node(node)
        for edge in edges:
            self.validate_edge(edge)

    def validate_node(self, node):
        if (not isinstance(node.kind, Kind) or not isinstance(node.id, str) or not node.id.strip()
                or not isinstance(node.label, str) or not node.label.strip()
                or not isinstance(node.attributes, tuple)
                or any(not isinstance(pair, tuple) or len(pair) != 2
                       or any(not isinstance(part, str) or not part.strip() for part in pair)
                       for pair in node.attributes)
                or len(dict(node.attributes)) != len(node.attributes)):
            raise QueryError("Invalid ontology node.")
        if node.kind == Kind.NATIVE_SERIES:
            if (not isinstance(node.native_identity, tuple) or len(node.native_identity) != 3
                    or any(not isinstance(value, str) or not value.strip() for value in node.native_identity)
                    or node.request is not None):
                raise QueryError("A native series node requires dataset, series and capture identity.")
            return
        if node.kind == Kind.SERIES:
            if (not isinstance(node.request, Request) or node.id != series_id(node.request)
                    or node.native_identity is not None):
                raise QueryError("Invalid native series identity.")
            self.datasets.series(node.request)
        elif node.request is not None or node.native_identity is not None:
            raise QueryError("Only native series nodes bind typed requests.")

    def validate_edge(self, edge):
        if not isinstance(edge.scope, EdgeScope):
            raise QueryError("A typed edge scope is required.")
        if (not isinstance(edge.relation, Relation) or not isinstance(edge.status, Review)
                or any(not isinstance(value, str) or not value.strip()
                       for value in (edge.subject, edge.object, edge.rationale, edge.provenance))
                or type(edge.version) is not int or edge.version < 1 or edge.subject == edge.object
                or any(not isinstance(items, tuple)
                       or any(not isinstance(item, str) or not item.strip() for item in items)
                       for items in (*vars(edge.scope).values(), edge.preconditions, edge.limitations,
                                     edge.evidence_requirements))):
            raise QueryError("Invalid ontology edge.")
        subject, obj = self.nodes.get(edge.subject), self.nodes.get(edge.object)
        left, right = ENDPOINTS[edge.relation]
        if subject is None or obj is None or subject.kind not in left or obj.kind not in right:
            raise QueryError("Invalid relationship endpoint.")
        if any(g not in self.nodes or self.nodes[g].kind != Kind.GEOGRAPHY for g in edge.scope.geographies):
            raise QueryError("Unknown geography in relationship scope.")
        if edge.relation == Relation.POTENTIALLY_INFLUENCES:
            if edge.status not in {Review.PROPOSED, Review.REVIEWED, Review.REJECTED} or not edge.evidence_requirements:
                raise QueryError("A mechanism must retain hypothesis status and evidence requirements.")
        if edge.relation == Relation.OBSERVED_COMPARISON and (
                not edge.scope.periods or not edge.limitations or not edge.evidence_requirements):
            raise QueryError("Observed relationships require periods, limitations and evidence.")
        if edge.relation in SEMANTIC_RELATIONS:
            if not edge.evidence_requirements or not edge.provenance:
                raise QueryError("Semantic relations require source evidence and provenance.")
            if edge.relation in SYMMETRIC_SEMANTIC:
                if edge.subject >= edge.object:
                    raise QueryError("Symmetric semantic relations use canonical endpoint order.")
        if edge.relation == Relation.HAS_NATIVE_SERIES and not edge.provenance:
            raise QueryError("Native bindings require catalogue provenance.")
        if edge.relation in MAPPING:
            self.validate_mapping(edge, subject, obj)

    def validate_mapping(self, edge, subject, obj):
        concept, series_node = (subject, obj) if edge.relation == Relation.MEASURED_BY else (obj, subject)
        series = self.datasets.series(series_node.request)
        if edge.scope != scope_for(series):
            raise QueryError("Mapping scope must retain native geography, population and commodity.")
        if not (edge.preconditions and edge.limitations and edge.evidence_requirements):
            raise QueryError("Mapping requires preconditions, limitations and evidence requirements.")
        attributes = dict(concept.attributes)
        if concept.kind == Kind.CATEGORY:
            compatible = (series.dataset == "cpi" and attributes.get("code") == series.code)
        elif concept.kind == Kind.GRADE:
            compatible = (series.dataset == "kerala_des" and attributes.get("native_code") == series.code
                          and attributes.get("concept") == series.concept)
        else:
            compatible = attributes.get("native_concept") == series.concept and series.dataset != "cpi"
        if not compatible:
            raise QueryError("Native statistical construct does not measure the mapped endpoint.")

    def resolve(self, target: str | Request) -> tuple[Node, ...]:
        if isinstance(target, Request):
            self.datasets.series(target)
            node = self.nodes.get(series_id(target))
            return (node,) if node else ()
        if not isinstance(target, str) or not target.strip():
            raise QueryError("Use an ontology ID, exact label, or typed native request.")
        if target in self.nodes:
            return (self.nodes[target],)
        key = target.strip().casefold()
        return tuple(node for node in self.nodes.values()
                     if node.kind in SUBJECTS and node.label.casefold() == key)


def category(code):
    return f"cpi:category:{code}"


def concept(key):
    return f"concept:{key}"


# Cross-source identities are explicit reviewed deployment configuration.
# New CPI categories and scopes do not implicitly receive a complementary mapping.
CPI_SUBJECTS = {ONION: "onion", BRINJAL: "brinjal", PETROL: "petrol", DIESEL: "diesel"}
DES_ADDITIONS = {"01.1.7.5.1.01": "4496", "01.1.7.2.1.01": "4513"}
CITY_PARENT = dict(zip(CITIES, ("NCT of Delhi", "Maharashtra", "Tamil Nadu", "West Bengal"), strict=True))


def seed_ontology(datasets=None, *, scoped_target: Request | None = None):
    """Project catalogue structure and native templates for one investigation.

    The default projection preserves the historical Phase 6D entry point.
    """
    data = datasets or FrozenDatasets()
    nodes, edges = {}, []

    def node(key, kind, label, request=None, **attributes):
        nodes[key] = Node(key, kind, label, tuple(sorted(attributes.items())), request)
        return key

    def edge(subject, relation, obj, rationale, provenance="Phase 6C native dataset catalogue", **metadata):
        edges.append(Edge(subject, relation, obj, rationale, provenance, **metadata))

    with closing(connect()) as db:
        hierarchy = {code: (label, level, parent) for code, label, level, parent in db.execute(
            "SELECT code,label,level,parent_code FROM category ORDER BY code")}
    codes = {TRANSPORT, FUEL, PASSENGER, ONION, BRINJAL, PETROL, DIESEL} & hierarchy.keys()
    for code in tuple(codes):
        parent = hierarchy[code][2]
        while parent is not None:
            codes.add(parent)
            parent = hierarchy[parent][2]
    if scoped_target is not None:
        data.series(scoped_target)
        codes = hierarchy.keys()
    for code in sorted(codes):
        label, level, parent = hierarchy[code]
        node(category(code), Kind.CATEGORY, label, code=code, level=level)
        if parent:
            edge(category(code), Relation.COMPONENT_OF, category(parent), "Official immediate CPI parent.",
                 "Frozen MoSPI CPI category.parent_code",
                 limitations=("Hierarchy conveys membership; partial children cannot reproduce a parent index.",))
    for key, label in (("onion", "Onion"), ("brinjal", "Brinjal"), ("petrol", "Retail petrol"),
                       ("diesel", "Retail diesel"), ("crude_petroleum", "Crude petroleum"),
                       ("onion_supply", "Onion supply")):
        node(concept(key), Kind.CONCEPT, label, native_concept=key)
    for key, label in (("vegetables", "Vegetables"), ("transport_fuels", "Transport fuels")):
        node(concept(key), Kind.FAMILY, label)
    for key, family in (("onion", "vegetables"), ("brinjal", "vegetables"),
                        ("petrol", "transport_fuels"), ("diesel", "transport_fuels")):
        edge(concept(key), Relation.IS_A, concept(family), "Economic concept classification.")
    mappings = CPI_SUBJECTS.copy()
    if scoped_target is not None:
        for code, native_code in DES_ADDITIONS.items():
            label, key = DES[native_code]
            node(concept(key), Kind.CONCEPT, label.removesuffix(" (Kg.)"), native_concept=key)
            mappings[code] = key
    for code, key in mappings.items():
        if code not in codes:
            continue
        edge(category(code), Relation.IS_A, concept(key), "Scoped CPI item denotes this commodity.",
             ("Frozen MoSPI CPI labels and Kerala DES dataset 86 item metadata"
              if code in DES_ADDITIONS else "Frozen MoSPI CPI labels and Phase 6A compatibility report"),
             limitations=("CPI item retains its index basket and sampling frame.",))
    for code, label in (("4500", "Big onion"), ("4487", "Small onion")):
        key = node(f"grade:{code}", Kind.GRADE, label, native_code=code, concept="onion")
        edge(key, Relation.IS_A, concept("onion"), "DES grade belongs to the onion concept.",
             "Phase 6A dataset compatibility report", limitations=("Grades remain separate series.",))
    if scoped_target is None:
        states = ("Kerala", "Tamil Nadu")
        cities = {"Chennai": "Tamil Nadu"}
    else:
        states = tuple(place for place in catalogue()["geographies"] if place != "All India")
        cities = CITY_PARENT
    node(geography_id("All India", "national"), Kind.GEOGRAPHY, "All India", granularity="national")
    for places, level in ((states, "state"), (cities, "city")):
        for place in places:
            node(geography_id(place, level), Kind.GEOGRAPHY, place, granularity=level)
    for place, level, parent, parent_level in (
            *((city, "city", state, "state") for city, state in cities.items()),
            *((state, "state", "All India", "national") for state in states)):
        edge(geography_id(place, level), Relation.LOCATED_IN, geography_id(parent, parent_level),
             "Geographic containment.", limitations=("No statistical roll-up or substitution.",))

    markets = {"cpi": "household_consumer", "wpi": "wholesale", "ppac": "city_pump_retail",
               "kerala_des": "sampled_commodity_retail"}
    sources = {"cpi": "Frozen MoSPI API and release observations", "wpi": "Frozen eSankhyiki WPI captures",
               "ppac": "Frozen PPAC metro price table", "kerala_des": "Frozen Kerala DES monthly CSV"}
    for key, ds in CATALOGUE.items():
        ds_key = node(f"dataset:{key}", Kind.DATASET, ds.construct)
        publisher = node(f"publisher:{key}", Kind.PUBLISHER, ds.publisher)
        market = markets[key]
        node(f"market:{market}", Kind.MARKET, market.replace("_", " "))
        source = node(f"source:{key}", Kind.SOURCE, sources[key], verification="FrozenDatasets.verify")
        edge(ds_key, Relation.AVAILABLE_FROM, publisher, "Native publisher.")
        edge(ds_key, Relation.SUPPORTED_BY, source, "Source bindings are resolved at retrieval.")

    for measure, label in (("index", "Index level"), ("yoy", "Published annual inflation"),
                           ("retail_price", "Native retail price")):
        node(f"measure:{measure}", Kind.MEASURE, label)
    node(YOY_RULE, Kind.RULE, "CPI annual reconciliation", registry_operation="yoy",
         authority="Resolve active rule through Registry, independently of graph metadata.")
    node(COMPARATOR, Kind.RULE, "Mechanical annual inflation change", authority="diagnostic; unregistered")
    edge("measure:yoy", Relation.DEPENDS_ON, YOY_RULE, "Index-derived rate uses the reconciliation identity.",
         "Phase 2 ontology and Axiom rule registry",
         limitations=("Published values remain distinct; registry approval is evaluated separately.",))
    edge("measure:yoy", Relation.DEPENDS_ON, COMPARATOR, "Mechanical change can be decomposed.",
         "Phase 6D numerator-first convention", status=Review.PROPOSED)
    for rule in (YOY_RULE, COMPARATOR):
        edge(rule, Relation.DEPENDS_ON, "measure:index", "Index operand family.",
             "Annual percentage-change identity", evidence_requirements=(
                 "Matching current and twelve-month-prior index observations for each rate.",),
             status=Review.PROPOSED if rule == COMPARATOR else Review.ACCEPTED)

    def bind(request, subject):
        series = data.series(request)
        key = node(series_id(request), Kind.SERIES, series.label, request,
                   base=series.base_year, native_granularity=series.granularity, evidence="FrozenDatasets.retrieve")
        scope = scope_for(series)
        edge(subject, Relation.MEASURED_BY, key, "Mapping to the native statistical construct.",
             ("Frozen Kerala DES dataset 86 page 4 and monthly CSV"
              if series.dataset == "kerala_des" and series.code in DES_ADDITIONS.values()
              else "Phase 6C adapter and Phase 6A dataset compatibility report"), scope=scope,
             preconditions=("Use native typed scope and complete required periods.",),
             limitations=CATALOGUE[series.dataset].limitations,
             evidence_requirements=("Retrieve and verify source-bound observations.",))
        coverage = f"coverage:{series.dataset}:{series.population.casefold()}"
        node(coverage, Kind.COVERAGE, f"{series.dataset} {series.population}",
             sampling="; ".join(CATALOGUE[series.dataset].limitations))
        for rel, obj in ((Relation.AVAILABLE_FROM, f"dataset:{series.dataset}"),
                         (Relation.LOCATED_IN, scope.geographies[0]), (Relation.HAS_COVERAGE, coverage),
                         (Relation.HAS_MEASURE, f"measure:{series.measure}"),
                         (Relation.MARKET_STAGE, f"market:{markets[series.dataset]}")):
            edge(key, rel, obj, "Native catalogue metadata.", scope=scope)

    anchor = "2026-10"
    if scoped_target is None:
        available_geographies = set(catalogue()["geographies"])
        for place in ("Tamil Nadu", "Kerala", "All India"):
            if place not in available_geographies:
                continue
            selected = (ONION, BRINJAL)
            if place == "Tamil Nadu":
                selected += (TRANSPORT, FUEL, PASSENGER, PETROL, DIESEL)
            for code in (code for code in selected if code in codes):
                for population in ("Combined", "Rural", "Urban"):
                    for unit in ("index_point", "percent_yoy"):
                        bind(Request("cpi", code, place, anchor, unit, population=population), category(code))
    elif scoped_target.dataset == "cpi":
        target = scoped_target
        selected = {target.code, *(code for code, (_, _, parent) in hierarchy.items() if parent == target.code)}
        if target.code == TRANSPORT and target.geography == "Tamil Nadu":
            selected.update((FUEL, PASSENGER, PETROL, DIESEL))
        for code in sorted(selected & hierarchy.keys()):
            for unit in ("index_point", "percent_yoy"):
                bind(replace(target, code=code, period=anchor, unit=unit), category(code))
    for code, (_, _, key) in WPI.items():
        bind(Request("wpi", code, "All India", anchor, "index_point"), concept(key))
    des_subjects = {"4500": "grade:4500", "4487": "grade:4487", "4501": concept("brinjal")}
    if scoped_target is not None:
        des_subjects.update((code, concept(DES[code][1])) for code in DES_ADDITIONS.values())
    for code, key in des_subjects.items():
        bind(Request("kerala_des", code, "Kerala", anchor, "INR/kg"), key)
    for city in cities:
        for key in ("petrol", "diesel"):
            bind(Request("ppac", key, city, anchor, "INR/litre"), concept(key))
            if scoped_target is not None:
                bind(Request("ppac", key, city, anchor + "-01", "INR/litre", "daily"), concept(key))

    tn = geography_id("Tamil Nadu", "state")
    for key in ("petrol", "diesel"):
        edge(concept("crude_petroleum"), Relation.POTENTIALLY_INFLUENCES, concept(key),
             "Crude input prices may affect retail fuel after refining, taxes and pricing decisions.",
             "Proposed domain hypothesis; Phase 6A fuel chain design", scope=EdgeScope((tn,), commodities=(key,)),
             status=Review.PROPOSED, preconditions=("Comparable reference windows and landed exposure.",),
             limitations=("No pass-through coefficient or causal claim.",),
             evidence_requirements=("Aligned INR landed crude exposure", "Taxes, subsidies and pricing decisions"))
        for code in (code for code in (FUEL, PASSENGER) if code in codes):
            edge(concept(key), Relation.POTENTIALLY_INFLUENCES, category(code),
                 "Pump price changes may affect household fuel costs or fare-setting.",
                 "Proposed domain hypothesis; Phase 6A fuel chain design", scope=EdgeScope((tn,), commodities=(key,)),
                 status=Review.PROPOSED, preconditions=("Comparable periods and relevant fuel exposure.",),
                 limitations=("Chennai pricing cannot establish statewide exposure.",),
                 evidence_requirements=("Statewide pump-price exposure panel", "Fare schedules and fuel cost weights"))
    edge(concept("onion_supply"), Relation.POTENTIALLY_INFLUENCES, concept("onion"),
         "Changes in supply may affect wholesale and retail prices.", "Proposed domain hypothesis",
         scope=EdgeScope(commodities=("onion",)), status=Review.PROPOSED,
         preconditions=("Match grade, market and seasonal window.",), limitations=("No supply series is qualified.",),
         evidence_requirements=("Grade-matched arrivals or production", "Storage, transport and seasonal controls"))
    return Ontology(tuple(nodes.values()), tuple(edges), datasets=data)
