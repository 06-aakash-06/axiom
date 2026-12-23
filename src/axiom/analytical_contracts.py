"""Shared v1 analytical contracts, strict validators, budgets, protocols, and error semantics.

Owned by the integrator per COMPONENT-CONTRACTS.md. No evaluator or ground-truth imports.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from enum import StrEnum
import math
import re
from typing import Any, Callable, Protocol, Sequence


SCHEMA_VERSION = "1"
_PERIOD_RE = re.compile(r"^(?:19|20)\d{2}-(?:0[1-9]|1[0-2])$")
_QUARTER_RE = re.compile(r"^(?:19|20)\d{2}-Q[1-4]$")
_MAX_HYBRID_STEPS = 6
_MAX_HYBRID_DEPTH = 1


class ContractError(ValueError):
    """Base error for strict v1 contract, schema, version, and validation failures."""


class Clarification(ContractError):
    """Raised when user intent or scope is ambiguous and requires explicit user choice."""

    def __init__(self, message: str, choices: Sequence[Any] = ()):
        super().__init__(message)
        self.choices = tuple(choices)


class Unsupported(ContractError):
    """Raised when a request falls outside supported analytical or evidence boundaries."""


class BudgetExceeded(ContractError):
    """Raised when a resource, scope, or time budget ceiling is exceeded (no silent truncation)."""

    def __init__(self, budget_name: str, limit: int | float, observed: int | float, message: str | None = None):
        self.budget_name = budget_name
        self.limit = limit
        self.observed = observed
        super().__init__(message or f"Budget {budget_name!r} exceeded: {observed} > {limit}.")


class SeriesKind(StrEnum):
    CURRENT = "Current"
    BACK = "Back"


class Sector(StrEnum):
    RURAL = "Rural"
    URBAN = "Urban"
    COMBINED = "Combined"


class Operation(StrEnum):
    RETRIEVE = "retrieve"
    RANK = "rank"
    THRESHOLD = "threshold"
    COMPARE = "compare"
    HIERARCHY_COUNT = "hierarchy_count"
    WEIGHTED_BASKET = "weighted_basket"
    QUARTERLY_YOY = "quarterly_yoy"
    IMPUTATION_AUDIT = "imputation_audit"
    HYBRID = "hybrid"


class Measure(StrEnum):
    INDEX = "index"
    PUBLISHED_YOY = "published_yoy"
    METADATA = "metadata"


class ToolStatus(StrEnum):
    OK = "ok"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


class ReceiptKind(StrEnum):
    OBSERVATION = "observation"
    WEIGHT = "weight"
    CALCULATION = "calculation"
    EXTERNAL = "external"


class EvidenceType(StrEnum):
    OFFICIAL = "official"
    RESEARCH = "research"
    REPORTING = "reporting"


class ClaimClass(StrEnum):
    OBSERVATION = "observation"
    ASSOCIATION = "association"
    MECHANISM = "mechanism"
    CAUSAL = "causal"


class ResolutionStatus(StrEnum):
    ANSWERED = "answered"
    PARTIAL = "partial"
    CLARIFICATION = "clarification"
    UNSUPPORTED = "unsupported"
    FAILED = "failed"


def _require_keys(data: Any, required: set[str], optional: set[str] = frozenset(), *, label: str = "object") -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ContractError(f"{label} must be a JSON object.")
    keys = set(data)
    unknown = keys - (required | optional)
    if unknown:
        raise ContractError(f"{label} has unknown keys: {sorted(unknown)}.")
    missing = required - keys
    if missing:
        raise ContractError(f"{label} is missing required keys: {sorted(missing)}.")
    return data


def _require_str(value: Any, label: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise ContractError(f"{label} must be a string.")
    if not allow_empty and not value.strip():
        raise ContractError(f"{label} must be a non-empty string.")
    return value


def _require_opt_str(value: Any, label: str) -> str | None:
    if value is None:
        return None
    return _require_str(value, label)


def _require_int(value: Any, label: str, *, minimum: int | None = None) -> int:
    if type(value) is not int:
        raise ContractError(f"{label} must be an integer.")
    if minimum is not None and value < minimum:
        raise ContractError(f"{label} must be >= {minimum}.")
    return value


def _require_bool(value: Any, label: str) -> bool:
    if type(value) is not bool:
        raise ContractError(f"{label} must be a boolean.")
    return value


def _require_enum(enum_cls: type[StrEnum], value: Any, label: str):
    try:
        return enum_cls(value)
    except ValueError as error:
        raise ContractError(f"{label} has invalid enum value: {value!r}.") from error


def _require_finite_decimal_str(value: Any, label: str) -> str:
    raw = _require_str(value, label)
    try:
        dec = Decimal(raw)
    except InvalidOperation as error:
        raise ContractError(f"{label} must be a valid decimal string.") from error
    if not dec.is_finite():
        raise ContractError(f"{label} must be finite.")
    return raw


def _require_str_tuple(value: Any, label: str, *, unique: bool = False, non_empty: bool = False) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise ContractError(f"{label} must be a list of strings.")
    items = tuple(_require_str(item, f"{label}[]") for item in value)
    if non_empty and not items:
        raise ContractError(f"{label} must not be empty.")
    if unique and len(set(items)) != len(items):
        raise ContractError(f"{label} must not contain duplicates.")
    return items


def _check_finite_json(value: Any, path: str = "$") -> Any:
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractError(f"Non-finite float at {path}.")
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ContractError(f"Non-finite Decimal at {path}.")
        return str(value)
    if isinstance(value, dict):
        return {k: _check_finite_json(v, f"{path}.{k}") for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_check_finite_json(v, f"{path}[{i}]") for i, v in enumerate(value)]
    return value


def serialize_json_value(value: Any) -> Any:
    """Recursively convert dataclasses/enums/Decimals to strict JSON-safe primitives."""
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ContractError("Cannot serialize non-finite Decimal.")
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ContractError("Cannot serialize non-finite float.")
        return value
    if isinstance(value, StrEnum):
        return value.value
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return value.to_dict()
    if isinstance(value, (list, tuple)):
        return [serialize_json_value(v) for v in value]
    if isinstance(value, dict):
        return {str(k): serialize_json_value(v) for k, v in value.items()}
    return value


@dataclass(frozen=True)
class CategoryRef:
    code: str
    level: str

    def __post_init__(self):
        _require_str(self.code, "CategoryRef.code")
        _require_str(self.level, "CategoryRef.level")

    @classmethod
    def from_dict(cls, data: Any) -> CategoryRef:
        d = _require_keys(data, {"code", "level"}, label="CategoryRef")
        return cls(code=_require_str(d["code"], "CategoryRef.code"),
                   level=_require_str(d["level"], "CategoryRef.level"))

    def to_dict(self) -> dict[str, str]:
        return {"code": self.code, "level": self.level}


@dataclass(frozen=True)
class Scope:
    dataset: str
    base_year: int
    series: SeriesKind
    geographies: tuple[str, ...]
    sectors: tuple[Sector, ...]
    categories: tuple[CategoryRef, ...]
    periods: tuple[str, ...]
    capture: str

    def __post_init__(self):
        if self.dataset != "cpi":
            raise ContractError("Scope.dataset must be 'cpi'.")
        if type(self.base_year) is not int or self.base_year != 2024:
            raise ContractError("Scope.base_year must be 2024.")
        object.__setattr__(self, "series", _require_enum(SeriesKind, self.series, "Scope.series"))
        geos = _require_str_tuple(self.geographies, "Scope.geographies", unique=True)
        object.__setattr__(self, "geographies", geos)
        if not isinstance(self.sectors, (list, tuple)):
            raise ContractError("Scope.sectors must be a sequence.")
        secs = tuple(_require_enum(Sector, s, "Scope.sectors[]") for s in self.sectors)
        if len(set(secs)) != len(secs):
            raise ContractError("Scope.sectors must not contain duplicates.")
        object.__setattr__(self, "sectors", secs)
        if not isinstance(self.categories, (list, tuple)):
            raise ContractError("Scope.categories must be a sequence.")
        cats = tuple(c if isinstance(c, CategoryRef) else CategoryRef.from_dict(c) for c in self.categories)
        if len({(c.code, c.level) for c in cats}) != len(cats):
            raise ContractError("Scope.categories must not contain duplicates.")
        object.__setattr__(self, "categories", cats)
        periods = _require_str_tuple(self.periods, "Scope.periods", unique=True)
        for p in periods:
            if not _PERIOD_RE.fullmatch(p):
                raise ContractError(f"Scope.periods contains invalid YYYY-MM period: {p!r}.")
        object.__setattr__(self, "periods", periods)
        _require_str(self.capture, "Scope.capture")

    @classmethod
    def from_dict(cls, data: Any) -> Scope:
        d = _require_keys(
            data,
            {"dataset", "base_year", "series", "geographies", "sectors", "categories", "periods", "capture"},
            label="Scope",
        )
        return cls(
            dataset=_require_str(d["dataset"], "Scope.dataset"),
            base_year=_require_int(d["base_year"], "Scope.base_year"),
            series=_require_enum(SeriesKind, _require_str(d["series"], "Scope.series"), "Scope.series"),
            geographies=tuple(d["geographies"]) if isinstance(d["geographies"], list) else d["geographies"],
            sectors=tuple(d["sectors"]) if isinstance(d["sectors"], list) else d["sectors"],
            categories=tuple(CategoryRef.from_dict(c) for c in d["categories"]) if isinstance(d["categories"], list) else d["categories"],
            periods=tuple(d["periods"]) if isinstance(d["periods"], list) else d["periods"],
            capture=_require_str(d["capture"], "Scope.capture"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset": self.dataset,
            "base_year": self.base_year,
            "series": self.series.value,
            "geographies": list(self.geographies),
            "sectors": [s.value for s in self.sectors],
            "categories": [c.to_dict() for c in self.categories],
            "periods": list(self.periods),
            "capture": self.capture,
        }


@dataclass(frozen=True)
class Convention:
    id: str
    version: str
    description: str
    source_uri: str | None = None

    def __post_init__(self):
        _require_str(self.id, "Convention.id")
        _require_str(self.version, "Convention.version")
        _require_str(self.description, "Convention.description")
        _require_opt_str(self.source_uri, "Convention.source_uri")

    @classmethod
    def from_dict(cls, data: Any) -> Convention:
        d = _require_keys(data, {"id", "version", "description", "source_uri"}, label="Convention")
        return cls(
            id=_require_str(d["id"], "Convention.id"),
            version=_require_str(d["version"], "Convention.version"),
            description=_require_str(d["description"], "Convention.description"),
            source_uri=_require_opt_str(d["source_uri"], "Convention.source_uri"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "description": self.description,
            "source_uri": self.source_uri,
        }


@dataclass(frozen=True)
class ExternalRequest:
    query: str
    geography: str | None
    period_start: str | None
    period_end: str | None
    evidence_need: str
    permitted_source_types: tuple[str, ...]

    def __post_init__(self):
        _require_str(self.query, "ExternalRequest.query")
        _require_opt_str(self.geography, "ExternalRequest.geography")
        _require_opt_str(self.period_start, "ExternalRequest.period_start")
        _require_opt_str(self.period_end, "ExternalRequest.period_end")
        _require_str(self.evidence_need, "ExternalRequest.evidence_need")
        pst = _require_str_tuple(self.permitted_source_types, "ExternalRequest.permitted_source_types", unique=True, non_empty=True)
        object.__setattr__(self, "permitted_source_types", pst)

    @classmethod
    def from_dict(cls, data: Any) -> ExternalRequest:
        d = _require_keys(
            data,
            {"query", "geography", "period_start", "period_end", "evidence_need", "permitted_source_types"},
            label="ExternalRequest",
        )
        return cls(
            query=_require_str(d["query"], "ExternalRequest.query"),
            geography=_require_opt_str(d["geography"], "ExternalRequest.geography"),
            period_start=_require_opt_str(d["period_start"], "ExternalRequest.period_start"),
            period_end=_require_opt_str(d["period_end"], "ExternalRequest.period_end"),
            evidence_need=_require_str(d["evidence_need"], "ExternalRequest.evidence_need"),
            permitted_source_types=_require_str_tuple(d["permitted_source_types"], "ExternalRequest.permitted_source_types", unique=True, non_empty=True),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "geography": self.geography,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "evidence_need": self.evidence_need,
            "permitted_source_types": list(self.permitted_source_types),
        }


@dataclass(frozen=True)
class ExternalEvidence:
    id: str
    canonical_url: str
    publisher: str
    title: str
    published_at: str | None
    retrieved_at: str
    content_sha256: str
    excerpt: str
    scope: str
    evidence_type: EvidenceType
    claim_class: ClaimClass
    limitations: tuple[str, ...]

    def __post_init__(self):
        _require_str(self.id, "ExternalEvidence.id")
        _require_str(self.canonical_url, "ExternalEvidence.canonical_url")
        _require_str(self.publisher, "ExternalEvidence.publisher")
        _require_str(self.title, "ExternalEvidence.title")
        _require_opt_str(self.published_at, "ExternalEvidence.published_at")
        _require_str(self.retrieved_at, "ExternalEvidence.retrieved_at")
        _require_str(self.content_sha256, "ExternalEvidence.content_sha256")
        _require_str(self.excerpt, "ExternalEvidence.excerpt")
        _require_str(self.scope, "ExternalEvidence.scope")
        object.__setattr__(self, "evidence_type", _require_enum(EvidenceType, self.evidence_type, "ExternalEvidence.evidence_type"))
        object.__setattr__(self, "claim_class", _require_enum(ClaimClass, self.claim_class, "ExternalEvidence.claim_class"))
        lims = _require_str_tuple(self.limitations, "ExternalEvidence.limitations")
        object.__setattr__(self, "limitations", lims)

    @classmethod
    def from_dict(cls, data: Any) -> ExternalEvidence:
        d = _require_keys(
            data,
            {
                "id", "canonical_url", "publisher", "title", "published_at", "retrieved_at",
                "content_sha256", "excerpt", "scope", "evidence_type", "claim_class", "limitations",
            },
            label="ExternalEvidence",
        )
        return cls(
            id=_require_str(d["id"], "ExternalEvidence.id"),
            canonical_url=_require_str(d["canonical_url"], "ExternalEvidence.canonical_url"),
            publisher=_require_str(d["publisher"], "ExternalEvidence.publisher"),
            title=_require_str(d["title"], "ExternalEvidence.title"),
            published_at=_require_opt_str(d["published_at"], "ExternalEvidence.published_at"),
            retrieved_at=_require_str(d["retrieved_at"], "ExternalEvidence.retrieved_at"),
            content_sha256=_require_str(d["content_sha256"], "ExternalEvidence.content_sha256"),
            excerpt=_require_str(d["excerpt"], "ExternalEvidence.excerpt"),
            scope=_require_str(d["scope"], "ExternalEvidence.scope"),
            evidence_type=_require_enum(EvidenceType, _require_str(d["evidence_type"], "ExternalEvidence.evidence_type"), "ExternalEvidence.evidence_type"),
            claim_class=_require_enum(ClaimClass, _require_str(d["claim_class"], "ExternalEvidence.claim_class"), "ExternalEvidence.claim_class"),
            limitations=_require_str_tuple(d["limitations"], "ExternalEvidence.limitations"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "canonical_url": self.canonical_url,
            "publisher": self.publisher,
            "title": self.title,
            "published_at": self.published_at,
            "retrieved_at": self.retrieved_at,
            "content_sha256": self.content_sha256,
            "excerpt": self.excerpt,
            "scope": self.scope,
            "evidence_type": self.evidence_type.value,
            "claim_class": self.claim_class.value,
            "limitations": list(self.limitations),
        }


# --- Discriminated per-operation parameter schemas ---


@dataclass(frozen=True)
class RetrieveParams:
    @classmethod
    def from_dict(cls, data: Any) -> RetrieveParams:
        _require_keys(data, set(), label="retrieve.parameters")
        return cls()

    def to_dict(self) -> dict[str, Any]:
        return {}


@dataclass(frozen=True)
class RankParams:
    n: int
    direction: str
    tie_policy: str = "competition_include_cutoff"

    def __post_init__(self):
        _require_int(self.n, "rank.parameters.n", minimum=1)
        if self.direction not in {"asc", "desc"}:
            raise ContractError("rank.parameters.direction must be 'asc' or 'desc'.")
        if self.tie_policy != "competition_include_cutoff":
            raise ContractError("rank.parameters.tie_policy must be 'competition_include_cutoff'.")

    @classmethod
    def from_dict(cls, data: Any) -> RankParams:
        d = _require_keys(data, {"n", "direction", "tie_policy"}, label="rank.parameters")
        return cls(
            n=_require_int(d["n"], "rank.parameters.n", minimum=1),
            direction=_require_str(d["direction"], "rank.parameters.direction"),
            tie_policy=_require_str(d["tie_policy"], "rank.parameters.tie_policy"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"n": self.n, "direction": self.direction, "tie_policy": self.tie_policy}


@dataclass(frozen=True)
class ThresholdParams:
    operator: str
    value_decimal: str
    reference: Any = None

    def __post_init__(self):
        if self.operator not in {"gt", "lt", "gte", "lte"}:
            raise ContractError("threshold.parameters.operator must be one of gt, lt, gte, lte.")
        _require_finite_decimal_str(self.value_decimal, "threshold.parameters.value_decimal")
        _check_finite_json(self.reference, "threshold.parameters.reference")

    @classmethod
    def from_dict(cls, data: Any) -> ThresholdParams:
        d = _require_keys(data, {"operator", "value_decimal", "reference"}, label="threshold.parameters")
        return cls(
            operator=_require_str(d["operator"], "threshold.parameters.operator"),
            value_decimal=_require_finite_decimal_str(d["value_decimal"], "threshold.parameters.value_decimal"),
            reference=_check_finite_json(d["reference"], "threshold.parameters.reference"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "operator": self.operator,
            "value_decimal": self.value_decimal,
            "reference": serialize_json_value(self.reference),
        }


@dataclass(frozen=True)
class CompareParams:
    dimension: str
    left: str
    right: str
    sign: str = "left_minus_right"

    def __post_init__(self):
        if self.dimension not in {"sector", "geography", "category"}:
            raise ContractError("compare.parameters.dimension must be 'sector', 'geography', or 'category'.")
        _require_str(self.left, "compare.parameters.left")
        _require_str(self.right, "compare.parameters.right")
        if self.left == self.right:
            raise ContractError("compare.parameters.left and right must be distinct.")
        if self.sign != "left_minus_right":
            raise ContractError("compare.parameters.sign must be 'left_minus_right'.")

    @classmethod
    def from_dict(cls, data: Any) -> CompareParams:
        d = _require_keys(data, {"dimension", "left", "right", "sign"}, label="compare.parameters")
        return cls(
            dimension=_require_str(d["dimension"], "compare.parameters.dimension"),
            left=_require_str(d["left"], "compare.parameters.left"),
            right=_require_str(d["right"], "compare.parameters.right"),
            sign=_require_str(d["sign"], "compare.parameters.sign"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"dimension": self.dimension, "left": self.left, "right": self.right, "sign": self.sign}


@dataclass(frozen=True)
class HierarchyCountParams:
    root_codes: tuple[str, ...]
    descendant_level: str
    distinct_by: str = "code"

    def __post_init__(self):
        codes = _require_str_tuple(self.root_codes, "hierarchy_count.parameters.root_codes", unique=True, non_empty=True)
        object.__setattr__(self, "root_codes", codes)
        _require_str(self.descendant_level, "hierarchy_count.parameters.descendant_level")
        if self.distinct_by != "code":
            raise ContractError("hierarchy_count.parameters.distinct_by must be 'code'.")

    @classmethod
    def from_dict(cls, data: Any) -> HierarchyCountParams:
        d = _require_keys(data, {"root_codes", "descendant_level", "distinct_by"}, label="hierarchy_count.parameters")
        return cls(
            root_codes=_require_str_tuple(d["root_codes"], "hierarchy_count.parameters.root_codes", unique=True, non_empty=True),
            descendant_level=_require_str(d["descendant_level"], "hierarchy_count.parameters.descendant_level"),
            distinct_by=_require_str(d["distinct_by"], "hierarchy_count.parameters.distinct_by"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "root_codes": list(self.root_codes),
            "descendant_level": self.descendant_level,
            "distinct_by": self.distinct_by,
        }


@dataclass(frozen=True)
class WeightedBasketParams:
    include_codes: tuple[str, ...]
    exclude_codes: tuple[str, ...]
    weight_basis: str
    output: str

    def __post_init__(self):
        inc = _require_str_tuple(self.include_codes, "weighted_basket.parameters.include_codes", unique=True)
        exc = _require_str_tuple(self.exclude_codes, "weighted_basket.parameters.exclude_codes", unique=True)
        if not inc and not exc:
            raise ContractError("weighted_basket requires include_codes or exclude_codes.")
        if set(inc) & set(exc):
            raise ContractError("weighted_basket include_codes and exclude_codes must be disjoint.")
        object.__setattr__(self, "include_codes", inc)
        object.__setattr__(self, "exclude_codes", exc)
        _require_str(self.weight_basis, "weighted_basket.parameters.weight_basis")
        if self.output not in {"index", "yoy"}:
            raise ContractError("weighted_basket.parameters.output must be 'index' or 'yoy'.")

    @classmethod
    def from_dict(cls, data: Any) -> WeightedBasketParams:
        d = _require_keys(
            data, {"include_codes", "exclude_codes", "weight_basis", "output"}, label="weighted_basket.parameters"
        )
        return cls(
            include_codes=_require_str_tuple(d["include_codes"], "weighted_basket.parameters.include_codes", unique=True),
            exclude_codes=_require_str_tuple(d["exclude_codes"], "weighted_basket.parameters.exclude_codes", unique=True),
            weight_basis=_require_str(d["weight_basis"], "weighted_basket.parameters.weight_basis"),
            output=_require_str(d["output"], "weighted_basket.parameters.output"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "include_codes": list(self.include_codes),
            "exclude_codes": list(self.exclude_codes),
            "weight_basis": self.weight_basis,
            "output": self.output,
        }


@dataclass(frozen=True)
class QuarterlyYoyParams:
    quarters: tuple[str, ...]
    method: str

    def __post_init__(self):
        qs = _require_str_tuple(self.quarters, "quarterly_yoy.parameters.quarters", unique=True, non_empty=True)
        for q in qs:
            if not _QUARTER_RE.fullmatch(q):
                raise ContractError(f"Invalid quarter format (expected YYYY-Q1..Q4): {q!r}.")
        object.__setattr__(self, "quarters", qs)
        if self.method not in {"ratio_of_quarter_mean_indices", "mean_monthly_yoy"}:
            raise ContractError("quarterly_yoy.parameters.method must be 'ratio_of_quarter_mean_indices' or 'mean_monthly_yoy'.")

    @classmethod
    def from_dict(cls, data: Any) -> QuarterlyYoyParams:
        d = _require_keys(data, {"quarters", "method"}, label="quarterly_yoy.parameters")
        return cls(
            quarters=_require_str_tuple(d["quarters"], "quarterly_yoy.parameters.quarters", unique=True, non_empty=True),
            method=_require_str(d["method"], "quarterly_yoy.parameters.method"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {"quarters": list(self.quarters), "method": self.method}


@dataclass(frozen=True)
class ImputationAuditParams:
    include_prior: bool

    def __post_init__(self):
        _require_bool(self.include_prior, "imputation_audit.parameters.include_prior")

    @classmethod
    def from_dict(cls, data: Any) -> ImputationAuditParams:
        d = _require_keys(data, {"include_prior"}, label="imputation_audit.parameters")
        return cls(include_prior=_require_bool(d["include_prior"], "imputation_audit.parameters.include_prior"))

    def to_dict(self) -> dict[str, Any]:
        return {"include_prior": self.include_prior}


@dataclass(frozen=True)
class HybridParams:
    analytical_steps: tuple[PlanV1, ...]
    evidence_needs: tuple[str, ...]

    def __post_init__(self):
        if not isinstance(self.analytical_steps, (list, tuple)) or not self.analytical_steps:
            raise ContractError("hybrid.parameters.analytical_steps must be a non-empty sequence.")
        if len(self.analytical_steps) > _MAX_HYBRID_STEPS:
            raise ContractError(f"hybrid.parameters.analytical_steps exceeds limit of {_MAX_HYBRID_STEPS}.")
        steps = tuple(
            s if isinstance(s, PlanV1) else PlanV1.from_dict(s, _depth=1)
            for s in self.analytical_steps
        )
        for step in steps:
            if step.operation == Operation.HYBRID:
                raise ContractError("Nested hybrid steps cannot themselves be hybrid.")
        object.__setattr__(self, "analytical_steps", steps)
        needs = _require_str_tuple(self.evidence_needs, "hybrid.parameters.evidence_needs", unique=True)
        object.__setattr__(self, "evidence_needs", needs)

    @classmethod
    def from_dict(cls, data: Any, *, _depth: int = 0) -> HybridParams:
        if _depth >= _MAX_HYBRID_DEPTH:
            raise ContractError("Nested hybrid plans are not permitted.")
        d = _require_keys(data, {"analytical_steps", "evidence_needs"}, label="hybrid.parameters")
        raw_steps = d["analytical_steps"]
        if not isinstance(raw_steps, list):
            raise ContractError("hybrid.parameters.analytical_steps must be a list.")
        steps = tuple(PlanV1.from_dict(step, _depth=_depth + 1) for step in raw_steps)
        needs = _require_str_tuple(d["evidence_needs"], "hybrid.parameters.evidence_needs", unique=True)
        return cls(analytical_steps=steps, evidence_needs=needs)

    def to_dict(self) -> dict[str, Any]:
        return {
            "analytical_steps": [s.to_dict() for s in self.analytical_steps],
            "evidence_needs": list(self.evidence_needs),
        }


OperationParams = (
    RetrieveParams
    | RankParams
    | ThresholdParams
    | CompareParams
    | HierarchyCountParams
    | WeightedBasketParams
    | QuarterlyYoyParams
    | ImputationAuditParams
    | HybridParams
)

_PARAMS_BY_OP: dict[Operation, type[OperationParams]] = {
    Operation.RETRIEVE: RetrieveParams,
    Operation.RANK: RankParams,
    Operation.THRESHOLD: ThresholdParams,
    Operation.COMPARE: CompareParams,
    Operation.HIERARCHY_COUNT: HierarchyCountParams,
    Operation.WEIGHTED_BASKET: WeightedBasketParams,
    Operation.QUARTERLY_YOY: QuarterlyYoyParams,
    Operation.IMPUTATION_AUDIT: ImputationAuditParams,
    Operation.HYBRID: HybridParams,
}


def derive_obligations(
    operation: Operation,
    scope: Scope,
    parameters: OperationParams,
    external_requests: Sequence[ExternalRequest] = (),
) -> tuple[str, ...]:
    """Server-derive verification and evidence obligations from validated operation and scope."""
    obligations = ["native_scope_bound", "complete_relevant_coverage", "publisher_source_replay"]
    if operation in {Operation.RANK, Operation.THRESHOLD}:
        obligations.extend(["full_universe_checked", "centi_unit_exact_comparison"])
    if operation == Operation.COMPARE:
        obligations.append("independent_arithmetic_replay")
    if operation == Operation.HIERARCHY_COUNT:
        obligations.append("distinct_native_code_count")
    if operation == Operation.WEIGHTED_BASKET:
        obligations.extend(["matched_period_weights", "independent_arithmetic_replay"])
    if operation == Operation.QUARTERLY_YOY:
        obligations.extend(["six_matched_months_if_ratio", "independent_arithmetic_replay"])
    if operation == Operation.IMPUTATION_AUDIT:
        obligations.append("audit_imputation_flags_y_n_null_absent")
    if external_requests or (operation == Operation.HYBRID and parameters.evidence_needs):
        obligations.extend(["scoped_dated_external_citations", "causal_restraint"])
    if scope.series == SeriesKind.BACK:
        obligations.append("back_series_national_general_only")
    return tuple(dict.fromkeys(obligations))


@dataclass(frozen=True)
class PlanV1:
    schema_version: str
    intent: str
    scope: Scope
    operation: Operation
    measure: Measure
    parameters: OperationParams
    conventions: tuple[Convention, ...]
    obligations: tuple[str, ...]
    external_requests: tuple[ExternalRequest, ...]

    def __post_init__(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"Unsupported PlanV1 schema_version: {self.schema_version!r}.")
        _require_str(self.intent, "PlanV1.intent")
        if not isinstance(self.scope, Scope):
            raise ContractError("PlanV1.scope must be a Scope.")
        op = _require_enum(Operation, self.operation, "PlanV1.operation")
        object.__setattr__(self, "operation", op)
        meas = _require_enum(Measure, self.measure, "PlanV1.measure")
        object.__setattr__(self, "measure", meas)
        expected_cls = _PARAMS_BY_OP[op]
        if not isinstance(self.parameters, expected_cls):
            raise ContractError(f"PlanV1.parameters must be {expected_cls.__name__} for operation {op.value!r}.")
        if not isinstance(self.conventions, (list, tuple)):
            raise ContractError("PlanV1.conventions must be a sequence.")
        convs = tuple(c if isinstance(c, Convention) else Convention.from_dict(c) for c in self.conventions)
        object.__setattr__(self, "conventions", convs)
        obls = _require_str_tuple(self.obligations, "PlanV1.obligations", unique=True, non_empty=True)
        object.__setattr__(self, "obligations", obls)
        if not isinstance(self.external_requests, (list, tuple)):
            raise ContractError("PlanV1.external_requests must be a sequence.")
        reqs = tuple(r if isinstance(r, ExternalRequest) else ExternalRequest.from_dict(r) for r in self.external_requests)
        object.__setattr__(self, "external_requests", reqs)
        self._validate_compatibility()

    def _validate_compatibility(self) -> None:
        op, meas, scope, params = self.operation, self.measure, self.scope, self.parameters
        if scope.series == SeriesKind.BACK and (
            scope.geographies != ("All India",) or any(c.code != "GENERAL" for c in scope.categories)
        ):
            raise ContractError("Back series scope is restricted to All India GENERAL.")
        if op == Operation.HIERARCHY_COUNT:
            if meas != Measure.METADATA:
                raise ContractError("hierarchy_count requires measure='metadata'.")
        elif op == Operation.WEIGHTED_BASKET:
            if meas != Measure.INDEX:
                raise ContractError("weighted_basket requires measure='index'.")
            if len(scope.geographies) != 1 or len(scope.sectors) != 1:
                raise ContractError("weighted_basket requires exactly one geography and one sector.")
        elif op == Operation.QUARTERLY_YOY:
            assert isinstance(params, QuarterlyYoyParams)
            if params.method == "ratio_of_quarter_mean_indices" and meas != Measure.INDEX:
                raise ContractError("quarterly_yoy with ratio_of_quarter_mean_indices requires measure='index'.")
            if params.method == "mean_monthly_yoy" and meas != Measure.PUBLISHED_YOY:
                raise ContractError("quarterly_yoy with mean_monthly_yoy requires measure='published_yoy'.")
        elif op == Operation.HYBRID:
            assert isinstance(params, HybridParams)
        else:
            if meas == Measure.METADATA:
                raise ContractError(f"Operation {op.value!r} cannot use measure='metadata'.")
            if not scope.geographies or not scope.sectors or not scope.categories or not scope.periods:
                raise ContractError(f"Operation {op.value!r} requires non-empty geographies, sectors, categories, and periods.")
        if op == Operation.COMPARE:
            assert isinstance(params, CompareParams)
            if params.dimension == "sector":
                if not ({Sector(params.left), Sector(params.right)} <= set(scope.sectors)):
                    raise ContractError("compare(dimension='sector') endpoints must exist in scope.sectors.")
            elif params.dimension == "geography":
                if not ({params.left, params.right} <= set(scope.geographies)):
                    raise ContractError("compare(dimension='geography') endpoints must exist in scope.geographies.")
            elif params.dimension == "category":
                if not ({params.left, params.right} <= {c.code for c in scope.categories}):
                    raise ContractError("compare(dimension='category') endpoints must exist in scope.categories.")

    @classmethod
    def from_dict(cls, data: Any, *, _depth: int = 0) -> PlanV1:
        d = _require_keys(
            data,
            {
                "schema_version", "intent", "scope", "operation", "measure",
                "parameters", "conventions", "obligations", "external_requests",
            },
            label="PlanV1",
        )
        ver = _require_str(d["schema_version"], "PlanV1.schema_version")
        if ver != SCHEMA_VERSION:
            raise ContractError(f"Unsupported PlanV1 schema_version: {ver!r}.")
        op = _require_enum(Operation, _require_str(d["operation"], "PlanV1.operation"), "PlanV1.operation")
        if op == Operation.HYBRID:
            if _depth >= _MAX_HYBRID_DEPTH:
                raise ContractError("Nested hybrid steps cannot themselves be hybrid.")
            params = HybridParams.from_dict(d["parameters"], _depth=_depth)
        else:
            params = _PARAMS_BY_OP[op].from_dict(d["parameters"])
        if not isinstance(d["conventions"], list):
            raise ContractError("PlanV1.conventions must be a list.")
        if not isinstance(d["external_requests"], list):
            raise ContractError("PlanV1.external_requests must be a list.")
        return cls(
            schema_version=ver,
            intent=_require_str(d["intent"], "PlanV1.intent"),
            scope=Scope.from_dict(d["scope"]),
            operation=op,
            measure=_require_enum(Measure, _require_str(d["measure"], "PlanV1.measure"), "PlanV1.measure"),
            parameters=params,
            conventions=tuple(Convention.from_dict(c) for c in d["conventions"]),
            obligations=_require_str_tuple(d["obligations"], "PlanV1.obligations", unique=True, non_empty=True),
            external_requests=tuple(ExternalRequest.from_dict(r) for r in d["external_requests"]),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "intent": self.intent,
            "scope": self.scope.to_dict(),
            "operation": self.operation.value,
            "measure": self.measure.value,
            "parameters": self.parameters.to_dict(),
            "conventions": [c.to_dict() for c in self.conventions],
            "obligations": list(self.obligations),
            "external_requests": [r.to_dict() for r in self.external_requests],
        }


@dataclass(frozen=True)
class Coverage:
    expected: int
    present: int
    missing_keys: tuple[str, ...]
    null_values: int
    duplicate_keys: tuple[str, ...]
    complete: bool
    truncated: bool

    def __post_init__(self):
        _require_int(self.expected, "Coverage.expected", minimum=0)
        _require_int(self.present, "Coverage.present", minimum=0)
        _require_int(self.null_values, "Coverage.null_values", minimum=0)
        object.__setattr__(self, "missing_keys", _require_str_tuple(self.missing_keys, "Coverage.missing_keys"))
        object.__setattr__(self, "duplicate_keys", _require_str_tuple(self.duplicate_keys, "Coverage.duplicate_keys"))
        _require_bool(self.complete, "Coverage.complete")
        _require_bool(self.truncated, "Coverage.truncated")

    @classmethod
    def from_dict(cls, data: Any) -> Coverage:
        d = _require_keys(
            data,
            {"expected", "present", "missing_keys", "null_values", "duplicate_keys", "complete", "truncated"},
            label="Coverage",
        )
        return cls(
            expected=_require_int(d["expected"], "Coverage.expected", minimum=0),
            present=_require_int(d["present"], "Coverage.present", minimum=0),
            missing_keys=_require_str_tuple(d["missing_keys"], "Coverage.missing_keys"),
            null_values=_require_int(d["null_values"], "Coverage.null_values", minimum=0),
            duplicate_keys=_require_str_tuple(d["duplicate_keys"], "Coverage.duplicate_keys"),
            complete=_require_bool(d["complete"], "Coverage.complete"),
            truncated=_require_bool(d["truncated"], "Coverage.truncated"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "expected": self.expected,
            "present": self.present,
            "missing_keys": list(self.missing_keys),
            "null_values": self.null_values,
            "duplicate_keys": list(self.duplicate_keys),
            "complete": self.complete,
            "truncated": self.truncated,
        }


@dataclass(frozen=True)
class Receipt:
    id: str
    kind: ReceiptKind
    source_uri: str | None
    capture: str | None
    sha256: str | None
    locator: Any
    retrieved_at: str | None
    verification: str
    input_receipt_ids: tuple[str, ...]
    formula: str | None

    def __post_init__(self):
        _require_str(self.id, "Receipt.id")
        object.__setattr__(self, "kind", _require_enum(ReceiptKind, self.kind, "Receipt.kind"))
        _require_opt_str(self.source_uri, "Receipt.source_uri")
        _require_opt_str(self.capture, "Receipt.capture")
        _require_opt_str(self.sha256, "Receipt.sha256")
        _check_finite_json(self.locator, "Receipt.locator")
        _require_opt_str(self.retrieved_at, "Receipt.retrieved_at")
        _require_str(self.verification, "Receipt.verification")
        object.__setattr__(self, "input_receipt_ids", _require_str_tuple(self.input_receipt_ids, "Receipt.input_receipt_ids"))
        _require_opt_str(self.formula, "Receipt.formula")

    @classmethod
    def from_dict(cls, data: Any) -> Receipt:
        d = _require_keys(
            data,
            {
                "id", "kind", "source_uri", "capture", "sha256", "locator",
                "retrieved_at", "verification", "input_receipt_ids", "formula",
            },
            label="Receipt",
        )
        return cls(
            id=_require_str(d["id"], "Receipt.id"),
            kind=_require_enum(ReceiptKind, _require_str(d["kind"], "Receipt.kind"), "Receipt.kind"),
            source_uri=_require_opt_str(d["source_uri"], "Receipt.source_uri"),
            capture=_require_opt_str(d["capture"], "Receipt.capture"),
            sha256=_require_opt_str(d["sha256"], "Receipt.sha256"),
            locator=_check_finite_json(d["locator"], "Receipt.locator"),
            retrieved_at=_require_opt_str(d["retrieved_at"], "Receipt.retrieved_at"),
            verification=_require_str(d["verification"], "Receipt.verification"),
            input_receipt_ids=_require_str_tuple(d["input_receipt_ids"], "Receipt.input_receipt_ids"),
            formula=_require_opt_str(d["formula"], "Receipt.formula"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind.value,
            "source_uri": self.source_uri,
            "capture": self.capture,
            "sha256": self.sha256,
            "locator": serialize_json_value(self.locator),
            "retrieved_at": self.retrieved_at,
            "verification": self.verification,
            "input_receipt_ids": list(self.input_receipt_ids),
            "formula": self.formula,
        }


@dataclass(frozen=True)
class ToolResult:
    schema_version: str
    status: ToolStatus
    rows: tuple[Any, ...]
    units: str
    coverage: Coverage
    receipts: tuple[Receipt, ...]
    warnings: tuple[str, ...]

    def __post_init__(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"Unsupported ToolResult schema_version: {self.schema_version!r}.")
        object.__setattr__(self, "status", _require_enum(ToolStatus, self.status, "ToolResult.status"))
        if not isinstance(self.rows, (list, tuple)):
            raise ContractError("ToolResult.rows must be a sequence.")
        object.__setattr__(self, "rows", tuple(_check_finite_json(r, "ToolResult.rows") for r in self.rows))
        _require_str(self.units, "ToolResult.units", allow_empty=True)
        if not isinstance(self.coverage, Coverage):
            raise ContractError("ToolResult.coverage must be a Coverage.")
        if not isinstance(self.receipts, (list, tuple)):
            raise ContractError("ToolResult.receipts must be a sequence.")
        object.__setattr__(
            self, "receipts", tuple(r if isinstance(r, Receipt) else Receipt.from_dict(r) for r in self.receipts)
        )
        object.__setattr__(self, "warnings", _require_str_tuple(self.warnings, "ToolResult.warnings"))

    @classmethod
    def from_dict(cls, data: Any) -> ToolResult:
        d = _require_keys(
            data,
            {"schema_version", "status", "rows", "units", "coverage", "receipts", "warnings"},
            label="ToolResult",
        )
        ver = _require_str(d["schema_version"], "ToolResult.schema_version")
        if ver != SCHEMA_VERSION:
            raise ContractError(f"Unsupported ToolResult schema_version: {ver!r}.")
        if not isinstance(d["rows"], list) or not isinstance(d["receipts"], list):
            raise ContractError("ToolResult.rows and receipts must be lists.")
        return cls(
            schema_version=ver,
            status=_require_enum(ToolStatus, _require_str(d["status"], "ToolResult.status"), "ToolResult.status"),
            rows=tuple(d["rows"]),
            units=_require_str(d["units"], "ToolResult.units", allow_empty=True),
            coverage=Coverage.from_dict(d["coverage"]),
            receipts=tuple(Receipt.from_dict(r) for r in d["receipts"]),
            warnings=_require_str_tuple(d["warnings"], "ToolResult.warnings"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "status": self.status.value,
            "rows": [serialize_json_value(r) for r in self.rows],
            "units": self.units,
            "coverage": self.coverage.to_dict(),
            "receipts": [r.to_dict() for r in self.receipts],
            "warnings": list(self.warnings),
        }


# --- Shared Budgets & Enforcement ---


@dataclass(frozen=True)
class Budget:
    max_question_chars: int = 600
    max_model_calls: int = 2
    max_input_tokens: int = 8192
    max_output_tokens: int = 1024
    provider_timeout_s: float = 45.0
    max_tool_invocations: int = 8
    max_geographies: int = 36
    max_sectors: int = 3
    max_categories: int = 400
    max_months: int = 36
    max_rows: int = 15000
    sql_timeout_s: float = 20.0
    max_searches: int = 6
    max_fetched_docs: int = 12
    max_doc_bytes: int = 2 * 1024 * 1024
    external_request_timeout_s: float = 10.0
    max_redirects: int = 3
    max_external_wall_s: float = 60.0
    max_job_wall_s: float = 180.0
    max_trace_events: int = 2000

    def __post_init__(self):
        for name, value in asdict(self).items():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                raise ContractError(f"Budget.{name} must be a positive finite number.")


@dataclass
class BudgetTracker:
    budget: Budget = field(default_factory=Budget)
    model_calls: int = 0
    tool_invocations: int = 0
    searches: int = 0
    fetched_docs: int = 0
    trace_events: int = 0
    external_wall_s: float = 0.0
    job_wall_s: float = 0.0

    def check_question(self, question: str) -> None:
        _require_str(question, "question")
        if len(question) > self.budget.max_question_chars:
            raise BudgetExceeded("max_question_chars", self.budget.max_question_chars, len(question))

    def check_scope(self, scope: Scope) -> None:
        checks = (
            ("max_geographies", len(scope.geographies), self.budget.max_geographies),
            ("max_sectors", len(scope.sectors), self.budget.max_sectors),
            ("max_categories", len(scope.categories), self.budget.max_categories),
            ("max_months", len(scope.periods), self.budget.max_months),
        )
        for name, observed, limit in checks:
            if observed > limit:
                raise BudgetExceeded(name, limit, observed)

    def record_model_call(self, *, input_tokens: int = 0, output_tokens: int = 0) -> None:
        if input_tokens > self.budget.max_input_tokens:
            raise BudgetExceeded("max_input_tokens", self.budget.max_input_tokens, input_tokens)
        if output_tokens > self.budget.max_output_tokens:
            raise BudgetExceeded("max_output_tokens", self.budget.max_output_tokens, output_tokens)
        if self.model_calls + 1 > self.budget.max_model_calls:
            raise BudgetExceeded("max_model_calls", self.budget.max_model_calls, self.model_calls + 1)
        self.model_calls += 1

    def record_tool_invocation(self, *, rows: int = 0) -> None:
        if rows > self.budget.max_rows:
            raise BudgetExceeded("max_rows", self.budget.max_rows, rows)
        if self.tool_invocations + 1 > self.budget.max_tool_invocations:
            raise BudgetExceeded("max_tool_invocations", self.budget.max_tool_invocations, self.tool_invocations + 1)
        self.tool_invocations += 1

    def record_search(self) -> None:
        if self.searches + 1 > self.budget.max_searches:
            raise BudgetExceeded("max_searches", self.budget.max_searches, self.searches + 1)
        self.searches += 1

    def record_fetched_doc(self, *, byte_count: int = 0, elapsed_s: float = 0.0) -> None:
        if byte_count > self.budget.max_doc_bytes:
            raise BudgetExceeded("max_doc_bytes", self.budget.max_doc_bytes, byte_count)
        if self.fetched_docs + 1 > self.budget.max_fetched_docs:
            raise BudgetExceeded("max_fetched_docs", self.budget.max_fetched_docs, self.fetched_docs + 1)
        if not math.isfinite(elapsed_s) or elapsed_s < 0:
            raise ContractError("elapsed_s must be finite and non-negative.")
        if self.external_wall_s + elapsed_s > self.budget.max_external_wall_s:
            raise BudgetExceeded("max_external_wall_s", self.budget.max_external_wall_s, self.external_wall_s + elapsed_s)
        self.fetched_docs += 1
        self.external_wall_s += elapsed_s

    def record_trace_event(self) -> None:
        if self.trace_events + 1 > self.budget.max_trace_events:
            raise BudgetExceeded("max_trace_events", self.budget.max_trace_events, self.trace_events + 1)
        self.trace_events += 1

    def check_job_wall(self, elapsed_s: float) -> None:
        if not math.isfinite(elapsed_s) or elapsed_s < 0:
            raise ContractError("elapsed_s must be finite and non-negative.")
        self.job_wall_s = elapsed_s
        if elapsed_s > self.budget.max_job_wall_s:
            raise BudgetExceeded("max_job_wall_s", self.budget.max_job_wall_s, elapsed_s)


# --- Planner / Gate / Coordinator Boundary Dataclasses & Protocols ---


@dataclass(frozen=True)
class Proposal:
    operation: Operation
    measure: Measure
    scope_text: str
    period_phrases: tuple[str, ...]
    candidate_categories: tuple[str, ...]
    candidate_geographies: tuple[str, ...]
    candidate_sectors: tuple[str, ...]
    requested_output: str
    ambiguities: tuple[str, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "operation", _require_enum(Operation, self.operation, "Proposal.operation"))
        object.__setattr__(self, "measure", _require_enum(Measure, self.measure, "Proposal.measure"))
        _require_str(self.scope_text, "Proposal.scope_text", allow_empty=True)
        object.__setattr__(self, "period_phrases", _require_str_tuple(self.period_phrases, "Proposal.period_phrases"))
        object.__setattr__(self, "candidate_categories", _require_str_tuple(self.candidate_categories, "Proposal.candidate_categories"))
        object.__setattr__(self, "candidate_geographies", _require_str_tuple(self.candidate_geographies, "Proposal.candidate_geographies"))
        object.__setattr__(self, "candidate_sectors", _require_str_tuple(self.candidate_sectors, "Proposal.candidate_sectors"))
        _require_str(self.requested_output, "Proposal.requested_output", allow_empty=True)
        object.__setattr__(self, "ambiguities", _require_str_tuple(self.ambiguities, "Proposal.ambiguities"))


@dataclass(frozen=True)
class ProposalResult:
    proposal: Proposal | None
    model_calls: int
    repair_attempted: bool
    trace: tuple[dict[str, Any], ...] = ()
    error: str | None = None


@dataclass(frozen=True)
class GateDecision:
    status: ResolutionStatus
    satisfied_obligations: tuple[str, ...]
    unmet_obligations: tuple[str, ...]
    reasons: tuple[str, ...]

    def __post_init__(self):
        object.__setattr__(self, "status", _require_enum(ResolutionStatus, self.status, "GateDecision.status"))
        object.__setattr__(self, "satisfied_obligations", _require_str_tuple(self.satisfied_obligations, "GateDecision.satisfied_obligations"))
        object.__setattr__(self, "unmet_obligations", _require_str_tuple(self.unmet_obligations, "GateDecision.unmet_obligations"))
        object.__setattr__(self, "reasons", _require_str_tuple(self.reasons, "GateDecision.reasons"))


@dataclass(frozen=True)
class ResearchResult:
    schema_version: str
    status: ResolutionStatus
    plan_v1: PlanV1 | None
    answer: str
    rows: tuple[Any, ...]
    coverage: Coverage | None
    receipts: tuple[Receipt, ...]
    citations: tuple[ExternalEvidence, ...]
    unresolved: tuple[str, ...]
    warnings: tuple[str, ...] = ()

    def __post_init__(self):
        if self.schema_version != SCHEMA_VERSION:
            raise ContractError(f"Unsupported ResearchResult schema_version: {self.schema_version!r}.")
        object.__setattr__(self, "status", _require_enum(ResolutionStatus, self.status, "ResearchResult.status"))
        _require_str(self.answer, "ResearchResult.answer", allow_empty=True)
        object.__setattr__(self, "rows", tuple(_check_finite_json(r, "ResearchResult.rows") for r in self.rows))
        object.__setattr__(self, "unresolved", _require_str_tuple(self.unresolved, "ResearchResult.unresolved"))
        object.__setattr__(self, "warnings", _require_str_tuple(self.warnings, "ResearchResult.warnings"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "status": self.status.value,
            "plan_v1": self.plan_v1.to_dict() if self.plan_v1 is not None else None,
            "answer": self.answer,
            "rows": [serialize_json_value(r) for r in self.rows],
            "coverage": self.coverage.to_dict() if self.coverage is not None else None,
            "receipts": [r.to_dict() for r in self.receipts],
            "citations": [c.to_dict() for c in self.citations],
            "unresolved": list(self.unresolved),
            "warnings": list(self.warnings),
        }


class CatalogueView(Protocol):
    """Read-only bounded catalogue metadata (no observations or reference answers)."""

    def geographies(self) -> tuple[str, ...]: ...
    def sectors(self) -> tuple[str, ...]: ...
    def categories(self) -> tuple[CategoryRef, ...]: ...
    def periods(self) -> tuple[str, ...]: ...
    def captures(self) -> tuple[str, ...]: ...
    def conventions(self) -> tuple[Convention, ...]: ...


class SemanticPlannerProtocol(Protocol):
    def propose(self, question: str, catalogue: CatalogueView, anchor: str, budget: Budget) -> ProposalResult: ...
    def bind(self, proposal: Proposal, catalogue: CatalogueView) -> PlanV1 | Clarification | Unsupported: ...


class CpiAnalyticalEngineProtocol(Protocol):
    def execute(self, plan: PlanV1, *, budget: Budget) -> ToolResult: ...


class ExternalResearchProtocol(Protocol):
    def search(self, request: ExternalRequest, *, budget: Budget) -> list[ExternalEvidence]: ...


class CompletionGateProtocol(Protocol):
    def evaluate(
        self,
        plan: PlanV1,
        tool_results: Sequence[ToolResult],
        evidence: Sequence[ExternalEvidence],
    ) -> GateDecision: ...


class CoordinatorProtocol(Protocol):
    def run(self, plan: PlanV1, *, budget: Budget, emit: Callable[[str, dict[str, Any]], None]) -> ResearchResult: ...
