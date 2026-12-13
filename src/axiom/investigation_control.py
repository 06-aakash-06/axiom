"""Completion policy and receipt interpretation for bounded investigations."""

from dataclasses import dataclass
from enum import StrEnum
from fractions import Fraction
from math import isfinite


class Resolution(StrEnum):
    VERIFIED = "verified"
    UNAVAILABLE = "unavailable"
    UNSUPPORTED = "unsupported"
    OUTSIDE_SCOPE = "outside_scope"


class Completion(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    CLARIFICATION = "clarification"
    REFUSED = "refused"


@dataclass(frozen=True)
class Obligation:
    key: str
    action: str | None = None


@dataclass(frozen=True)
class Evidence:
    """Admission by the objective's trusted tool adapter, never by the model."""

    resolution: Resolution
    reference: str
    reason: str = ""

    def __post_init__(self):
        if not isinstance(self.resolution, Resolution) or not self.reference.strip():
            raise ValueError("An obligation resolution requires a typed state and evidence reference.")
        if self.resolution != Resolution.VERIFIED and not self.reason.strip():
            raise ValueError("A limitation requires a verified reason.")


@dataclass(frozen=True)
class FinishGate:
    disposition: Completion | None
    finish_allowed: bool
    outstanding: tuple[str, ...]
    admissible_actions: tuple[str, ...]
    required_action: str | None
    evidence: dict[str, Evidence]
    reason: str = ""


def assess_finish(
    obligations: tuple[Obligation, ...],
    evidence: dict[str, Evidence],
    *,
    scope: Evidence | None,
) -> FinishGate:
    """Use objective obligations and verified scope to decide whether to stop."""
    keys = {item.key for item in obligations}
    if not keys or len(keys) != len(obligations) or evidence.keys() - keys:
        raise ValueError("The objective must declare distinct obligations and known evidence keys.")
    if scope is None:
        return FinishGate(Completion.CLARIFICATION, False, (), (), None, {},
                          "An exact investigation scope is required.")
    if scope.resolution in {Resolution.UNSUPPORTED, Resolution.OUTSIDE_SCOPE}:
        return FinishGate(Completion.REFUSED, False, (), (), None, {}, scope.reason)
    if scope.resolution != Resolution.VERIFIED:
        return FinishGate(Completion.PARTIAL, False, tuple(sorted(keys)), (), None, {}, scope.reason)
    pending = tuple(item for item in obligations if item.key not in evidence)
    actions = tuple(dict.fromkeys(item.action for item in pending if item.action is not None))
    if pending:
        sole_required = actions[0] if len(actions) == 1 and all(item.action for item in pending) else None
        return FinishGate(Completion.PARTIAL, False, tuple(item.key for item in pending), actions,
                          sole_required, dict(evidence), "Required evidence is still outstanding.")
    disposition = (Completion.COMPLETE if all(item.resolution == Resolution.VERIFIED for item in evidence.values())
                   else Completion.PARTIAL)
    return FinishGate(disposition, True, (), ("finish",), None, dict(evidence))


class SignRelation(StrEnum):
    REVERSES = "reverses"
    SAME = "same"
    TOUCHES_ZERO = "touches_zero"
    BOTH_ZERO = "both_zero"


@dataclass(frozen=True)
class SensitivityFinding:
    baseline_r: float
    sensitivity_r: float
    sign_relation: SignRelation
    near_zero_in_both: bool
    near_zero_absolute_max: float


def interpret_sensitivity(receipt, *, near_zero: float) -> SensitivityFinding:
    sensitivity = receipt["sensitivity"]
    if (receipt["status"] != "computed" or receipt["replay"]["fully_verified"] is not True
            or sensitivity["status"] != "computed"):
        raise ValueError("A computed and independently replayed sensitivity is required.")
    baseline, reduced = receipt["pearson"], sensitivity["pearson"]
    if not all(isfinite(value) and abs(value) <= 1 for value in (baseline, reduced)) or not 0 < near_zero < 1:
        raise ValueError("Correlation or near-zero threshold is outside its valid range.")
    if baseline == reduced == 0:
        relation = SignRelation.BOTH_ZERO
    elif baseline == 0 or reduced == 0:
        relation = SignRelation.TOUCHES_ZERO
    elif (baseline > 0) != (reduced > 0):
        relation = SignRelation.REVERSES
    else:
        relation = SignRelation.SAME
    return SensitivityFinding(baseline, reduced, relation, max(abs(baseline), abs(reduced)) <= near_zero, near_zero)


class AccountingTerm(StrEnum):
    PRIOR_YEAR_BASE = "prior_year_base"
    CURRENT_INDEX = "current_index"
    EQUAL_MAGNITUDE = "equal_magnitude"


@dataclass(frozen=True)
class AccountingFinding:
    arithmetically_consistent: bool
    largest_absolute_term: AccountingTerm


def interpret_accounting(receipt) -> AccountingFinding:
    findings = receipt.get("findings", {}).get("mathematical", ())
    if (receipt["status"] != "complete" or len(findings) != 1
            or findings[0]["verification"] != "scope_and_operands_replayed"):
        raise ValueError("An independently replayed decomposition is required.")
    finding = findings[0]
    prior, current, change, baseline, reference = (
        Fraction(finding[key]) for key in ("prior_year_index_effect", "current_index_effect",
                                          "derived_rate_change", "baseline_derived_rate", "reference_derived_rate")
    )
    if abs(prior) == abs(current):
        largest = AccountingTerm.EQUAL_MAGNITUDE
    else:
        largest = AccountingTerm.PRIOR_YEAR_BASE if abs(prior) > abs(current) else AccountingTerm.CURRENT_INDEX
    return AccountingFinding(prior + current == change == reference - baseline, largest)
