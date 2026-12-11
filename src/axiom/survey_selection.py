"""Typed follow-up selection contract and deterministic survey comparator.

The interface can accept a future model-owned selector. The current production
selector is deterministic and never calls a model.
"""
from dataclasses import dataclass
from collections import Counter
from typing import Literal, Protocol

from src.axiom.discovery_statistics import PROFILES


@dataclass(frozen=True)
class SurveySelectionCandidate:
    candidate_id: str
    source_pair: tuple[str, ...]
    geography_pair: tuple[str, ...]
    product_family: tuple[str, ...]
    profile_id: str
    common_period_count: int
    eligible: bool
    stable_native_key: tuple[str, ...] = ()
    native_endpoint_keys: tuple[tuple[str, str], ...] = ()
    classification: str | None = None
    stability: str | None = None
    replay_verified: bool | None = None

    @property
    def lag_cell_cost(self):
        profile = PROFILES.get(self.profile_id)
        return len(profile.lags) if profile else 10**6


@dataclass(frozen=True)
class FollowupSelectionRequest:
    phase: Literal["initial", "after_initial_screen", "suggested_followup"]
    candidates: tuple[SurveySelectionCandidate, ...]
    previously_selected: tuple[SurveySelectionCandidate, ...]
    selection_limit: int
    lag_cells_remaining: int


@dataclass(frozen=True)
class FollowupSelection:
    candidate_id: str
    rationale: str


@dataclass(frozen=True)
class FollowupSelectionDecision:
    strategy: str
    selections: tuple[FollowupSelection, ...]


class FollowupSelectionHook(Protocol):
    """Future model-led follow-up selectors must return only exposed candidates."""

    def select(self, request: FollowupSelectionRequest) -> FollowupSelectionDecision:
        ...


class DeterministicSurveyComparator:
    """Choose by coverage and endpoint balance, never by correlation magnitude."""

    strategy = "deterministic_comparator"

    def select(self, request: FollowupSelectionRequest) -> FollowupSelectionDecision:
        if (request.selection_limit < 0 or request.lag_cells_remaining < 0
                or request.phase not in {"initial", "after_initial_screen", "suggested_followup"}):
            raise ValueError("Invalid bounded survey selection request.")
        candidates = {
            item.candidate_id: item for item in request.candidates
            if item.eligible and item.lag_cell_cost <= request.lag_cells_remaining
        }
        selected = []
        represented = tuple(request.previously_selected)
        lag_cells_remaining = request.lag_cells_remaining
        target_count = request.selection_limit

        def dimensions(item):
            return {
                "source": item.source_pair,
                "geography": item.geography_pair,
                "product": item.product_family,
                "profile": (item.profile_id,),
            }

        def endpoint_exposure(items):
            return Counter(
                endpoint for item in items for endpoint in item.native_endpoint_keys
            )

        while candidates and len(selected) < target_count:
            chosen = None
            chosen_key = None
            chosen_novel = ()
            for item in candidates.values():
                current = dimensions(item)
                endpoint_counts = endpoint_exposure(represented)
                endpoint_loads = tuple(
                    endpoint_counts[endpoint] for endpoint in item.native_endpoint_keys
                )
                unseen_endpoints = sum(load == 0 for load in endpoint_loads)
                peak_endpoint_load = max(endpoint_loads, default=0)
                total_endpoint_load = sum(endpoint_loads)
                novel = tuple(
                    name for name, value in current.items()
                    if value and not any(dimensions(previous)[name] == value
                                         for previous in represented)
                )
                prior_classes = {previous.classification for previous in represented
                                 if previous.classification}
                prior_stability = {previous.stability for previous in represented
                                   if previous.stability}
                outcome_novelty = int(bool(item.classification and item.classification not in prior_classes))
                outcome_novelty += int(bool(item.stability and item.stability not in prior_stability))
                # Coverage leads; stratum novelty breaks ties before analytical outcome labels.
                key = (
                    len(novel), unseen_endpoints, -peak_endpoint_load,
                    -total_endpoint_load, outcome_novelty,
                    item.common_period_count,
                    int(item.replay_verified is True),
                    -item.lag_cell_cost,
                    item.stable_native_key or (item.candidate_id,),
                )
                if chosen_key is None or key > chosen_key:
                    chosen, chosen_key, chosen_novel = item, key, novel
            if chosen is None:
                break
            if request.phase == "initial":
                basis = "pre-outcome coverage support and source/product/geography/profile diversity"
            elif request.phase == "after_initial_screen":
                basis = "new source/product/geography/profile strata and underrepresented signed or stability outcomes"
            else:
                basis = "unvisited source/product/geography/profile coverage and compatible analysis support"
            rationale = basis
            if chosen_novel:
                rationale += "; adds " + ", ".join(chosen_novel) + " stratum"
            if chosen.native_endpoint_keys:
                rationale += "; balances exact native endpoint exposure"
            rationale += "; coefficient magnitude is not a selection input"
            selected.append(FollowupSelection(chosen.candidate_id, rationale))
            represented += (chosen,)
            del candidates[chosen.candidate_id]
            lag_cells_remaining -= chosen.lag_cell_cost
            candidates = {
                item.candidate_id: item for item in request.candidates
                if item.eligible and item.candidate_id not in {row.candidate_id for row in represented}
                and item.lag_cell_cost <= lag_cells_remaining
            }
        return FollowupSelectionDecision(self.strategy, tuple(selected))
