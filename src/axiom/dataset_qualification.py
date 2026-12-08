"""Deterministic suitability checks for typed investigative questions."""
from dataclasses import dataclass, replace
from enum import StrEnum

from src.axiom.data import QueryError
from src.axiom.datasets import CoverageError, FrozenDatasets, Request, U


class Status(StrEnum):
    DIRECT = "directly_applicable"
    CONTEXT = "contextual_evidence_only"
    INCOMPATIBLE = "incompatible"
    INSUFFICIENT = "insufficient_coverage"
    UNKNOWN = "unknown_qualification"


@dataclass(frozen=True)
class Finding:
    dimension: str
    status: Status
    reason: str


class VintageStatus(StrEnum):
    COMPATIBLE = "known_compatible"
    ALLOWED_UNKNOWN = "unknown_accepted_by_policy"
    UNAVAILABLE = "required_edition_unavailable"
    INCOMPATIBLE = "incompatible_publication_requirements"
    UNVERIFIED = "required_vintage_unverified"


def geography_id(name: str, granularity: str) -> str:
    """Canonical entity identity within the typed catalogue, independent of sampling."""
    level = "state_or_ut" if granularity in {"state", "state_or_ut"} else granularity
    return f"geo:{level}:{name.casefold().replace(' ', '-')}"


@dataclass(frozen=True)
class VintagePolicy:
    require_final: bool = False
    allow_unknown: bool = True
    edition: str | None = None
    vintage: str | None = None

    def __post_init__(self):
        if (type(self.require_final) is not bool or type(self.allow_unknown) is not bool
                or any(value is not None and (not isinstance(value, str) or not value.strip() or value == U)
                       for value in (self.edition, self.vintage))):
            raise QueryError("Invalid publication policy.")


@dataclass(frozen=True)
class Qualification:
    status: Status
    findings: tuple[Finding, ...]
    vintage: VintageStatus


# These are contextual subject relationships, with no substitution or causal authority.
TRANSPORT = {"07", "07.2.2", "07.3"}


def contextual_link(candidate, target):
    if target.dataset != "cpi":
        return False
    if candidate.dataset == "cpi":
        return ((candidate.geography, candidate.population) == (target.geography, target.population)
                and (candidate.code == target.code or (
                    target.code == "07" and candidate.code in TRANSPORT)))
    if candidate.dataset == "kerala_des" and target.geography != "Kerala":
        return False
    if candidate.dataset == "wpi" and candidate.concept == "crude_petroleum":
        return target.code in TRANSPORT
    if candidate.dataset == "ppac":
        return candidate.geography == "Chennai" and target.geography == "Tamil Nadu" and target.code in TRANSPORT
    if candidate.dataset in {"wpi", "kerala_des"}:
        return candidate.concept == target.concept and target.concept in {"onion", "brinjal"}
    return False


def qualify(candidate: Request, target: Request, periods: tuple[str, ...], *,
            require_final: bool = False, datasets: FrozenDatasets | None = None,
            vintage_policy: VintagePolicy | None = None, evidence_obligation: bool = False,
            contextual_mapping: bool | None = None) -> Qualification:
    """Assess evidence for a target statistic and the stated reference periods."""
    if (not isinstance(periods, tuple) or not periods
            or any(not isinstance(period, str) for period in periods)
            or len(set(periods)) != len(periods) or type(require_final) is not bool
            or type(evidence_obligation) is not bool
            or (contextual_mapping is not None and type(contextual_mapping) is not bool)
            or (vintage_policy is not None and (not isinstance(vintage_policy, VintagePolicy) or require_final))):
        raise QueryError("Specify a nonempty tuple of distinct typed periods and a boolean vintage requirement.")
    data = datasets or FrozenDatasets()
    c, t = data.series(candidate), data.series(target)
    # Both requests anchor their native scope. The tuple names all periods the
    # investigation needs, including periods beyond either anchor date.
    for period in periods:
        replace(candidate, period=period)
        if not evidence_obligation:
            replace(target, period=period)
    if candidate.period not in periods or (not evidence_obligation and target.period not in periods):
        raise QueryError("Qualification periods must include both request anchors.")
    linked = contextual_link(c, t) if contextual_mapping is None else contextual_mapping
    fallback = Status.CONTEXT if linked else Status.INCOMPATIBLE

    def compare(name, match, same, different):
        return Finding(name, Status.DIRECT if match else fallback, same if match else different)

    findings = [
        compare("conceptual_compatibility", c.dataset == t.dataset,
                "Same publisher dataset and statistical construct.",
                "Distinct statistical constructs; a scoped contextual relationship is required."),
        compare("commodity_mapping", (c.dataset, c.code) == (t.dataset, t.code),
                "Same native series code.",
                "Native codes differ; retain the component, grade or market stage."),
        compare("geography", geography_id(c.geography, c.granularity) == geography_id(t.geography, t.granularity),
                "Same geographic scope.", f"{c.geography} ({c.granularity}) cannot measure {t.geography} ({t.granularity})."),
        compare("sector_or_population", c.population == t.population,
                "Same population designation.", "Sampling or population coverage differs or is unknown."),
        compare("frequency_and_aggregation", c.frequency == t.frequency,
                "Same reference frequency; each native aggregation is retained.",
                "Select compatible periods and an explicit supported aggregation."),
        compare("measure_unit_and_base", (c.measure, c.unit, c.base_year) == (t.measure, t.unit, t.base_year),
                "Same native measure, unit and index base.",
                "Measure, unit or index base differs; restrict calculations to each native series."),
    ]
    observed = []
    missing = []
    for period in periods:
        if c.frequency != t.frequency:
            missing.append(f"{period}: requires an explicit frequency conversion")
            continue
        try:
            observed.append(data.retrieve(replace(candidate, period=period)))
        except CoverageError as error:
            missing.append(str(error))
    if missing:
        findings.append(Finding("temporal_coverage_and_completeness", Status.INSUFFICIENT, "; ".join(missing)))
    else:
        findings.append(Finding("temporal_coverage_and_completeness", Status.DIRECT,
                                "All requested observations exist; any calendar mean has every required day."))
    policy = vintage_policy or VintagePolicy(require_final=require_final)
    vintage_state, vintage = assess_vintage(observed, policy)
    findings.append(vintage)
    for status in (Status.INCOMPATIBLE, Status.INSUFFICIENT, Status.UNKNOWN, Status.CONTEXT):
        if any(item.status == status for item in findings):
            return Qualification(status, tuple(findings), vintage_state)
    return Qualification(Status.DIRECT, tuple(findings), vintage_state)


def assess_vintage(observed, policy: VintagePolicy):
    def finding(vintage, status, reason):
        return vintage, Finding("publication_vintage", status, reason)

    if policy.edition == "posted table" and policy.require_final:
        return finding(VintageStatus.INCOMPATIBLE, Status.INCOMPATIBLE,
                       "The PPAC posted table does not support a final-status requirement.")
    if not observed:
        return finding(VintageStatus.UNAVAILABLE, Status.INSUFFICIENT,
                       "No observation exists to satisfy the publication requirement.")
    if any((policy.edition is not None and row.edition != policy.edition)
           or (policy.vintage is not None and row.vintage != policy.vintage)
           or (policy.require_final and row.publication_status not in {U, "final"})
           for row in observed):
        return finding(VintageStatus.UNAVAILABLE, Status.INSUFFICIENT,
                       "The frozen observations do not bind the requested edition, vintage or final status.")
    unknown = any(row.vintage == U or row.edition == U or row.publication_status == U for row in observed)
    if ((policy.require_final and any(row.publication_status == U for row in observed))
            or (unknown and not policy.allow_unknown)):
        return finding(VintageStatus.UNVERIFIED, Status.UNKNOWN,
                       "The required publication metadata cannot be established.")
    if unknown:
        return finding(VintageStatus.ALLOWED_UNKNOWN, Status.DIRECT,
                       "Policy permits the captured observation with unknown publication metadata.")
    return finding(VintageStatus.COMPATIBLE, Status.DIRECT,
                   "Recorded publication metadata meets the stated policy for each observation.")
