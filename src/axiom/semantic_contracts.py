"""Immutable identities and payload contracts for semantic discovery."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json

SCHEMA_VERSION = 1
RELATIONS = frozenset({
    "denotes", "is_a", "semantic_equivalent", "related_to", "distinct_from",
    "variant_of", "potentially_influences", "documented_price_source",
})


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return sha256(canonical(value).encode()).hexdigest()


def stable_id(prefix, *parts):
    return prefix + ":" + digest(parts)


@dataclass(frozen=True)
class SourceTerm:
    id: str
    dataset: str
    namespace: str
    code: str
    label: str
    parent_id: str | None
    attributes: tuple[tuple[str, str], ...]
    evidence_id: str

    @classmethod
    def create(cls, dataset, namespace, code, label, *, parent_id=None, attributes=(), evidence_id=""):
        identity = stable_id("term", dataset, namespace, code)
        return cls(identity, dataset, namespace, code, label, parent_id,
                   tuple(sorted((str(k), str(v)) for k, v in attributes)), evidence_id)


@dataclass(frozen=True)
class EvidenceRef:
    id: str
    dataset: str
    capture_id: str
    authority: str
    locator: str
    digest: str
    content: tuple[tuple[str, str], ...]

    @classmethod
    def create(cls, dataset, capture_id, authority, locator, content):
        normalized = tuple(sorted((str(k), str(v)) for k, v in content))
        fingerprint = digest((dataset, capture_id, authority, locator, normalized))
        return cls("evidence:" + fingerprint, dataset, capture_id, authority, locator,
                   fingerprint, normalized)


@dataclass(frozen=True)
class Obligation:
    name: str
    status: str
    evidence_ids: tuple[str, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class Claim:
    id: str
    run_id: str
    version: int
    subject_id: str
    relation: str
    object_id: str
    scope: tuple[tuple[str, str], ...]
    rationale: str
    evidence_ids: tuple[str, ...]
    obligations: tuple[Obligation, ...]
    alternatives: tuple[str, ...]
    status: str
    predecessor: str | None = None

    @classmethod
    def create(cls, run_id, subject_id, relation, object_id, *, scope=(), rationale,
               evidence_ids=(), obligations=(), alternatives=(), version=1, predecessor=None):
        if relation not in RELATIONS:
            raise ValueError("Unsupported semantic relation.")
        if relation in {"semantic_equivalent", "related_to", "distinct_from"}:
            subject_id, object_id = sorted((subject_id, object_id))
        normalized_scope = tuple(sorted((str(k), str(v)) for k, v in scope))
        normalized_evidence = tuple(sorted(set(evidence_ids)))
        normalized_obligations = tuple(obligations)
        payload = (run_id, version, subject_id, relation, object_id, normalized_scope, rationale,
                   normalized_evidence, tuple(asdict(item) for item in normalized_obligations),
                   tuple(alternatives), predecessor)
        return cls("claim:" + digest(payload), run_id, version, subject_id, relation, object_id,
                   normalized_scope, rationale, normalized_evidence, normalized_obligations,
                   tuple(alternatives), "draft", predecessor)


@dataclass(frozen=True)
class NativeBinding:
    dataset: str
    series_id: str
    capture_id: str
    selector: dict
    descriptor_digest: str


@dataclass(frozen=True)
class ProjectionReceipt:
    id: str
    schema_version: int
    created_at: str
    manifest_digest: str
    datasets: tuple[tuple[str, str | None, int, int, str], ...]
    term_count: int
    edge_count: int
    missing_datasets: tuple[str, ...] = ()


def record(value):
    return canonical(asdict(value))
