"""Label-budgeted counterexample selection, refinement and evaluation."""
from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
import random
from statistics import fmean
from time import perf_counter

from src.discovery.expressions import Inapplicable, execute


@dataclass
class Search:
    candidate: object
    trace: list = field(default_factory=list)
    examined: int = 0
    label_evaluations: int = 0
    prediction_probes: int = 0
    rejected: int = 0
    tiers: int = 0
    seconds: float = 0
    first_unique_at: int | None = None
    chosen: list = field(default_factory=list)


def assess(candidate, case, rounding=True):
    if case.y is None:
        return {"outcome": "inapplicable", "reason": "missing_target"}
    try:
        result = execute(candidate.expr, case, rounding=rounding)
        midpoint = execute(candidate.expr, case, rounding=False).center if rounding else result.center
    except Inapplicable as error:
        return {"outcome": "inapplicable", "reason": str(error)}
    target_half = case.target_half if rounding else 0
    violation = max(case.y-target_half-result.high, result.low-case.y-target_half, 0)
    return {"outcome": "fail" if violation > 1e-10 else "pass",
            "observed": case.y, "predicted": midpoint, "point_error": abs(midpoint-case.y),
            "outside_envelope": violation, "predicted_interval": [result.low, result.high],
            "target_interval": [case.y-target_half, case.y+target_half]}


def validate(candidate, cases):
    counts = Counter()
    residuals = []
    violations = []
    for case in cases:
        result = assess(candidate, case)
        counts[result["outcome"]] += 1
        if "point_error" in result:
            residuals.append(result["point_error"])
        if result["outcome"] == "fail" and len(violations) < 5:
            violations.append({"id": case.id, "stratum": case.stratum, "source": case.source, **result})
    return {"size": len(cases), "pass": counts["pass"], "fail": counts["fail"],
            "inapplicable": counts["inapplicable"], "accuracy": counts["pass"]/len(cases),
            "mae": fmean(residuals) if residuals else None,
            "max_absolute_error": max(residuals, default=None), "example_failures": violations}


def select(shortlist, active, seen, answer):
    def score(case):
        predictions = []
        for candidate in active:
            answer.prediction_probes += 1
            try:
                predictions.append(execute(candidate.expr, case))
            except Inapplicable:
                continue
        separated = sum(a.high+case.target_half*2 < b.low or b.high+case.target_half*2 < a.low
                        for a, b in combinations(predictions, 2))
        spread = (max(x.center for x in predictions)-min(x.center for x in predictions)
                  if predictions else 0)
        return (separated, -seen[case.stratum], spread)

    return max(shortlist, key=score)


def race(candidates, cases, *, seed, strategy="targeted", budget=8, refine=True, initial=None):
    if strategy not in ("targeted", "random") or budget < 1 or budget > len(cases):
        raise ValueError("Invalid race configuration")
    start = perf_counter()
    rng = random.Random(seed)
    groups = {n: [c for c in candidates if c.tier == n and c != initial] for n in range(3)}
    active = groups[0].copy()
    if initial is not None:
        active.insert(0, initial)
    answer = Search(None)
    tier = 0
    todo, exposed = list(cases), []
    seen = Counter()
    comparable = Counter()
    answer.trace.append({"event": "propose", "tier": 0, "candidates": [c.id for c in active]})

    def test(pool, case):
        survivors = []
        for candidate in pool:
            answer.label_evaluations += 1
            result = assess(candidate, case)
            if result["outcome"] == "fail":
                answer.rejected += 1
                answer.trace.append({"event": "counterexample", "candidate": candidate.id,
                                     "case": case.id, "stratum": case.stratum, "source": case.source, **result})
            else:
                # A missing operand supplies no positive evidence.
                comparable[candidate.id] += result["outcome"] == "pass"
                survivors.append(candidate)
                if result["outcome"] == "inapplicable":
                    answer.trace.append({"event": "coverage_failure", "candidate": candidate.id,
                                         "case": case.id, **result})
        return survivors

    while len(exposed) < budget:
        if not active:
            break
        shortlist = rng.sample(todo, min(24, len(todo))) if strategy == "targeted" and exposed else []
        case = select(shortlist, active, seen, answer) if shortlist else rng.choice(todo)
        todo.remove(case)
        exposed.append(case)
        seen[case.stratum] += 1
        answer.trace.append({"event": "query", "step": len(exposed), "case": case.id,
                             "stratum": case.stratum, "shortlist_size": len(shortlist), "observed": case.y})
        active = test(active, case)
        while not active and refine and tier < 2:
            tier += 1
            answer.tiers += 1
            active = groups[tier]
            answer.trace.append({"event": "refine", "tier": tier, "because": "all_active_candidates_contradicted",
                                 "strategy": "expand_lag_domain_or_expression_family",
                                 "candidates": [c.id for c in active]})
            for previous in exposed:
                active = test(active, previous)
        if len(active) == 1 and answer.first_unique_at is None:
            answer.first_unique_at = len(exposed)
        if len(active) == 1 and len(exposed) >= 3 and comparable[active[0].id] == len(exposed):
            break
    eligible = [c for c in active if comparable[c.id] == len(exposed)]
    if len(eligible) == 1 and exposed:
        answer.candidate = eligible[0]
    answer.examined, answer.chosen = len(exposed), exposed
    answer.seconds = perf_counter()-start
    answer.trace.append({"event": "freeze_selection", "candidate": getattr(answer.candidate, "id", None),
                         "surviving": [c.id for c in eligible], "available_labels": budget})
    return answer


def exhaustive(candidates, cases):
    start = perf_counter()
    scored = [(candidate, validate(candidate, cases)) for candidate in candidates]
    survivors = [c for c, score in scored if score["pass"] == len(cases)]
    selected = min(survivors, key=lambda c: (c.complexity, c.id), default=None)
    return Search(selected, [{"event": "enumerate", "candidates": [
        {"id": c.id, "violations": score["fail"], "pass": score["pass"],
         "first_counterexample": next(iter(score["example_failures"]), None)} for c, score in scored]}],
        examined=len(cases), label_evaluations=len(cases)*len(candidates), rejected=len(candidates)-len(survivors),
        seconds=perf_counter()-start, chosen=cases)
