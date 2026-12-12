"""Investigative overlays and replayed evidence with bounded economic authority."""
from dataclasses import asdict, dataclass
from enum import StrEnum

from src.axiom.data import QueryError, checked_bytes
from src.axiom.discovery_diagnostics import execute_mad_plan, replay_mad_plan
from src.axiom.discovery_statistics import create_coverage_candidate, run_investigation
from src.axiom.semantic_contracts import digest


class EdgeAuthority(StrEnum):
    OFFICIAL_FACT = "official_publisher_fact"
    DOCUMENTED_MECHANISM = "documented_general_mechanism"
    ACCOUNTING = "arithmetic_inclusion"
    HYPOTHESIS = "unverified_event_hypothesis"


@dataclass(frozen=True)
class MechanismEdge:
    source: str
    target: str
    authority: EdgeAuthority
    evidence: tuple[str, ...]
    claim: str
    missing: tuple[str, ...]

    def __post_init__(self):
        if not isinstance(self.authority, EdgeAuthority) or self.source == self.target:
            raise QueryError("A relationship requires a supported authority and distinct nodes.")
        if not self.evidence or not self.claim:
            raise QueryError("A pathway relationship requires scoped evidence and a claim.")
        if self.authority == EdgeAuthority.HYPOTHESIS and not self.missing:
            raise QueryError("An event hypothesis must name evidence needed to investigate it.")

    @property
    def id(self):
        return "mechanism-edge:" + digest(asdict(self))


def investigate_paths(edges, documents, *, start, end):
    """Traverse a bounded analyst-curated overlay in the declared direction."""
    if start == end or not 1 <= len(edges) <= 12:
        raise QueryError("Specify distinct endpoints and at most twelve pathway edges.")
    if len({(edge.source, edge.target) for edge in edges}) != len(edges):
        raise QueryError("Duplicate pathway edges are ambiguous.")
    paths = []
    agenda = [(start, (), frozenset({start}))]
    while agenda:
        node, steps, visited = agenda.pop()
        if node == end:
            paths.append(steps)
            continue
        agenda.extend(
            (edge.target, (*steps, edge), visited | {edge.target})
            for edge in reversed(edges)
            if edge.source == node and edge.target not in visited
        )
    if not paths:
        raise QueryError("No directed evidence pathway links the requested endpoints.")

    used = {ref for path in paths for edge in path for ref in edge.evidence}
    if used - documents.keys():
        raise QueryError("A pathway cites a document outside its evidence manifest.")
    expected_source = {
        EdgeAuthority.OFFICIAL_FACT: "official_publisher_methodology",
        EdgeAuthority.ACCOUNTING: "official_publisher_methodology",
        EdgeAuthority.DOCUMENTED_MECHANISM: "primary_economic_research",
    }
    for path in paths:
        for edge in path:
            required = expected_source.get(edge.authority)
            if required and not any(documents[ref]["authority"] == required for ref in edge.evidence):
                raise QueryError("A pathway edge lacks the declared source authority.")
    for key in sorted(used):
        checked_bytes(documents[key])
    paths = tuple(tuple({"id": edge.id, **asdict(edge)} for edge in path) for path in paths)
    return {
        "paths": paths,
        "documents": {key: {**documents[key], "bytes_verified": True} for key in sorted(used)},
        "event_effect_identified": False,
        "authoritative_publication": False,
    }


def association_evidence(left, right, *, profile, start, end, projection_id, run_id, catalogue, path):
    """Run the existing qualified association workflow and gate its numerical output."""
    candidate = create_coverage_candidate(
        projection_id, run_id, left, right, {"method": "predeclared_economic_question"},
        profile=profile, catalogue=catalogue, path=path,
    )
    plan, outcome, replay = run_investigation(
        candidate, start=start, end=end, catalogue=catalogue, path=path, verify_sources=True,
    )
    result = {
        "plan_id": plan["id"], "status": outcome["status"],
        "qualification": candidate.qualification,
        "authority": "descriptive_association", "causal_authority": False,
    }
    if outcome["status"] != "computed" or not replay.get("fully_verified"):
        return result | {
            "status": "withheld", "computation_status": outcome["status"],
            "replay": {key: replay[key] for key in (
                "status", "replay_verified", "source_verified", "fully_verified",
            ) if key in replay},
        }
    zero = next(row for row in outcome["lag_results"] if row["lag_months"] == 0)
    coefficient = zero["pearson"]
    periods = plan["expected_calendar_periods"]
    selected = {start, end, periods[-2]}
    month = outcome["sensitivity"].get("excluded_month")
    if month is not None:
        selected.update((month, periods[periods.index(month) - 1]))
    return result | {
        "replay": replay,
        "pearson": coefficient,
        "sign": "positive" if coefficient > 0 else "negative" if coefficient < 0 else "zero",
        "paired_changes": zero["usable_paired_changes"],
        "window": outcome["window"],
        "sensitivity": outcome["sensitivity"],
        "selected_paired_changes": tuple(row for row in zero["paired_changes"]
                                         if row[0] in {end, month}),
        "publication_vintage": outcome["publication_vintage"],
        "bindings": outcome["source_series"],
        "selected_operands": {
            side: tuple(row for row in rows if row["period"] in selected)
            for side, rows in outcome["operand_receipt"].items()
        },
    }


def abnormal_evidence(plan, *, catalogue):
    """Run and independently replay a predeclared historical trigger."""
    outcome = execute_mad_plan(plan, catalogue=catalogue)
    replay = replay_mad_plan(plan, outcome, catalogue=catalogue)
    receipt = {
        "plan": plan, "status": outcome["status"], "replay": replay,
        "authority": "retrospective_abnormal_movement_screen",
        "causal_authority": False,
    }
    if outcome["status"] != "computed" or not replay.get("fully_verified"):
        return receipt | {"status": "withheld", "blockers": outcome.get("blockers", ())}
    rows = outcome["observation_receipt"]
    flag_months = {flag["period"] for flag in (
        *outcome["flags"], *outcome["seasonal_sensitivity"].get("flags", ()),
    )}
    flag_operands = {item["period"]: (previous, item)
                     for previous, item in zip(rows, rows[1:]) if item["period"] in flag_months}
    return receipt | {"flag_operands": flag_operands} | {
        key: outcome[key] for key in (
            "baseline", "scan", "flags", "total_flags", "scores", "score_parameters",
            "seasonal_sensitivity", "source_verification", "publication_vintage",
        )
    }


def refuse_event_attribution(assertion):
    """Return the disposition for an event-effect request in this evidence-only workflow."""
    return {
        "assertion": assertion, "status": "unsupported_causal_assertion",
        "causal_estimate": None,
        "reason": "The available evidence has descriptive, accounting and general-mechanism authority. "
                  "Event attribution requires dated exposure, controls and a credible counterfactual.",
    }
