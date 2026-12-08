"""Replay deployment-owned mapping review records without modifying the rule ledger."""
from dataclasses import asdict, dataclass, replace

from src.axiom.data import QueryError
from src.axiom.registry import fingerprint
from src.axiom.semantic_ontology import MAPPING, Edge, Node, Ontology, Review


@dataclass(frozen=True)
class MappingProposal:
    node: Node
    edge: Edge
    author: str

    @property
    def digest(self):
        return fingerprint(asdict(self))


@dataclass(frozen=True)
class MappingDecision:
    proposal_digest: str
    status: Review
    reviewer: str
    note: str


@dataclass(frozen=True)
class MappingReview:
    proposal_digest: str
    status: Review
    validation_error: str | None
    decisions: tuple[MappingDecision, ...]


def review_mappings(base: Ontology, proposals: tuple[MappingProposal, ...],
                    trusted_decisions: tuple[MappingDecision, ...] = ()) -> tuple[Ontology, tuple[MappingReview, ...]]:
    """Replay append-only, Git-reviewed records supplied by the deployment owner.

    Decision strings carry attribution for auditing. Trust belongs to the
    caller's reviewed configuration, as it does for the bundled ontology.
    """
    digests = {proposal.digest for proposal in proposals}
    if len(digests) != len(proposals) or any(decision.proposal_digest not in digests
                                             for decision in trusted_decisions):
        raise QueryError("Duplicate proposal or decision with unknown proposal digest.")
    graph = base
    reviews = []
    for proposal in proposals:
        status = Review.PROPOSED
        validation_error = None
        if (not isinstance(proposal.author, str) or not proposal.author.strip()
                or proposal.edge.status != Review.PROPOSED or proposal.edge.relation not in MAPPING):
            raise QueryError("Only attributed proposals for typed measurement mappings are supported.")
        nodes = list(graph.nodes.values())
        existing = graph.nodes.get(proposal.node.id)
        if existing is None:
            nodes.append(proposal.node)
        try:
            if existing is not None and existing != proposal.node:
                raise QueryError("An existing series identity cannot be changed in place.")
            if proposal.node.request is None or proposal.node.id not in (proposal.edge.object, proposal.edge.subject):
                raise QueryError("The proposal must bind its native series endpoint.")
            validated = Ontology(nodes, (*graph.edges, proposal.edge), datasets=graph.datasets)
        except QueryError as error:
            validation_error = str(error)
        decisions = tuple(decision for decision in trusted_decisions
                          if decision.proposal_digest == proposal.digest)
        for decision in decisions:
            valid_transition = ((status == Review.PROPOSED and decision.status in {Review.REVIEWED, Review.REJECTED})
                                or (status == Review.REVIEWED and decision.status in {Review.ACCEPTED, Review.REJECTED}))
            if (not valid_transition or not isinstance(decision.status, Review)
                    or not isinstance(decision.reviewer, str) or not decision.reviewer.strip()
                    or decision.reviewer.strip().casefold() == proposal.author.strip().casefold()
                    or not isinstance(decision.note, str) or not decision.note.strip()):
                raise QueryError("Review requires an independent reviewer, reason and valid transition.")
            status = decision.status
            if status == Review.ACCEPTED:
                if validation_error:
                    raise QueryError(f"Invalid mapping cannot be accepted: {validation_error}")
                graph = Ontology(nodes, (*graph.edges, replace(validated.edges[-1], status=status)),
                                 datasets=graph.datasets)
        reviews.append(MappingReview(proposal.digest, status, validation_error, decisions))
    return graph, tuple(reviews)
