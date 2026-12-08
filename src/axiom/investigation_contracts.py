"""Typed inputs and session state for bounded statistical investigations."""
from dataclasses import dataclass, field, replace
from enum import StrEnum
from uuid import uuid4

from src.axiom.data import QueryError
from src.axiom.dataset_qualification import VintagePolicy
from src.axiom.datasets import FrozenDatasets, Request
from src.axiom.registry import fingerprint


class Objective(StrEnum):
    MOVEMENT = "explain_movement"
    MECHANISM = "investigate_mechanism"
    COMPARE = "compare_qualified_series"
    DIVERGENCE = "investigate_divergence"
    GAPS = "identify_evidence_requirements"


class Purpose(StrEnum):
    NATIVE = "native_statistical_evidence"
    CONTEXT = "qualified_context"
    REQUIREMENTS = "evidence_requirements"


@dataclass(frozen=True)
class InvestigationRequest:
    target: Request
    baseline: str
    objective: Objective
    purpose: Purpose
    vintage: VintagePolicy = VintagePolicy()
    concept: str | None = None
    mechanism: str | None = None
    assumptions: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()

    def __post_init__(self):
        if (not isinstance(self.target, Request) or not isinstance(self.baseline, str)
                or not isinstance(self.objective, Objective) or not isinstance(self.purpose, Purpose)
                or not isinstance(self.vintage, VintagePolicy)):
            raise QueryError("Use a typed target, objective, purpose and vintage policy.")
        replace(self.target, period=self.baseline)
        if self.baseline >= self.target.period:
            raise QueryError("The comparison period must precede the reference period.")
        for item in (self.concept, self.mechanism):
            if item is not None and (not isinstance(item, str) or not item.strip() or len(item) > 400):
                raise QueryError("Concept and mechanism must be nonempty bounded text.")
        for items in (self.assumptions, self.constraints):
            if (not isinstance(items, tuple) or len(items) > 8
                    or any(not isinstance(s, str) or not s.strip() or len(s) > 400 for s in items)):
                raise QueryError("Use bounded text tuples for assumptions and unresolved constraints.")


def parse_request(payload):
    """Decode the public JSON request without accepting observation values or extra fields."""
    if not isinstance(payload, dict):
        raise QueryError("An investigation request must be an object.")
    try:
        fields = {**payload, "target": Request(**payload["target"]),
                  "objective": Objective(payload["objective"]), "purpose": Purpose(payload["purpose"]),
                  "vintage": VintagePolicy(**payload.get("vintage", {}))}
        for name in ("assumptions", "constraints"):
            if name in fields:
                if not isinstance(fields[name], list):
                    raise QueryError(f"{name} must be an array.")
                fields[name] = tuple(fields[name])
        return InvestigationRequest(**fields)
    except (KeyError, TypeError, ValueError) as error:
        raise QueryError(f"Invalid investigation request: {error}") from error


@dataclass(frozen=True)
class Budget:
    rounds: int = 7
    tools: int = 80
    workers: int = 4
    batch: int = 6

    def __post_init__(self):
        for value, cap in zip(vars(self).values(), (12, 160, 8, 6), strict=True):
            if type(value) is not int or not 1 <= value <= cap:
                raise QueryError("Investigation budgets must be positive and within execution limits.")


def resolve_native(data: FrozenDatasets, request: InvestigationRequest):
    if not isinstance(request, InvestigationRequest):
        raise QueryError("Use a typed investigation request.")
    return data.series(request.target)


@dataclass(frozen=True)
class PendingScope:
    request: InvestigationRequest | None
    token: str | None
    issues: tuple[str, ...] = ()


@dataclass
class InvestigationSession:
    """Active results are scoped to one run. Earlier runs remain history only."""

    current: dict | None = None
    history: list[dict] = field(default_factory=list)
    pending: PendingScope | None = None
    revision: int = 0
    identity: str = field(default_factory=lambda: uuid4().hex, init=False, repr=False)

    def stage(self, request=None, issues=()):
        self.revision += 1
        token = fingerprint((self.identity, self.revision, vars(request.target), repr(request))) if request else None
        self.pending = PendingScope(request, token, issues)
        return self.pending

    def accept(self, token):
        if not self.pending or not self.pending.token or token != self.pending.token:
            raise QueryError("Confirm the current fully resolved investigation scope.")
        request = self.pending.request
        self.pending = None
        return request

    def remember(self, result):
        if self.current is not None:
            self.history.append(self.current)
        self.pending = None
        self.current = result

    def reset(self):
        self.current = None
        self.history.clear()
        self.pending = None
        self.revision += 1
