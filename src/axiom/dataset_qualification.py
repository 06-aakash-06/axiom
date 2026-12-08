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


@dataclass(frozen=True)
class Qualification:
    status: Status
    findings: tuple[Finding, ...]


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
            require_final: bool = False, datasets: FrozenDatasets | None = None) -> Qualification:
    """Assess evidence for a target statistic and the stated reference periods."""
    if (not isinstance(periods, tuple) or not periods
            or any(not isinstance(period, str) for period in periods)
            or len(set(periods)) != len(periods) or type(require_final) is not bool):
        raise QueryError("Specify a nonempty tuple of distinct typed periods and a boolean vintage requirement.")
    data = datasets or FrozenDatasets()
    c, t = data.series(candidate), data.series(target)
    # Both requests anchor their native scope. The tuple names all periods the
    # investigation needs, including periods beyond either anchor date.
    for period in periods:
        replace(target, period=period)
    if candidate.period not in periods or target.period not in periods:
        raise QueryError("Qualification periods must include both request anchors.")
    linked = contextual_link(c, t)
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
        compare("geography", (c.geography, c.granularity) == (t.geography, t.granularity),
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
    statuses = {row.publication_status for row in observed}
    if require_final and statuses - {U, "final"}:
        vintage = Finding("publication_vintage", Status.INSUFFICIENT, "At least one observation is not marked final.")
    elif require_final and (not observed or U in statuses):
        vintage = Finding("publication_vintage", Status.UNKNOWN, "The required final status cannot be established.")
    else:
        reason = "Final status verified." if require_final else "The question allows captured editions with unknown status."
        vintage = Finding("publication_vintage", Status.DIRECT, reason)
    findings.append(vintage)
    for status in (Status.INCOMPATIBLE, Status.INSUFFICIENT, Status.UNKNOWN, Status.CONTEXT):
        if any(item.status == status for item in findings):
            return Qualification(status, tuple(findings))
    return Qualification(Status.DIRECT, tuple(findings))
