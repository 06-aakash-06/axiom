"""Exploratory synthetic falsification when informative rows are scarce."""
from dataclasses import replace
import random
from statistics import fmean

from src.discovery.fixtures import Case, OUTPUT, save
from src.discovery.grammar import make
from src.discovery.search import race, validate


def fixture(seed):
    rng = random.Random(seed)
    # Base indexes at two candidate lags mostly coincide; a sparse intervention separates them.
    informative = set(rng.sample(range(240), 6))
    return [Case(f"rare:{seed}:{i}", x, 100*(x/z-1), {3: z-4 if i in informative else z, 12: z},
                 (), 0, 1e-8, "anonymous", {"synthetic": True})
            for i, (x, z) in enumerate((rng.uniform(60, 180), rng.uniform(55, 175)) for _ in range(240))]


def run():
    dev, test = fixture(260501), fixture(260502)
    alternatives = (make("relative", 3, 100), replace(make("relative", 12, 100), tier=0))
    results = []
    for seed in range(40):
        for selector in ("targeted", "random"):
            r = race(alternatives, dev, seed=seed, strategy=selector, budget=8)
            results.append({"seed": seed, "selector": selector, "observations": r.examined,
                            "candidate": r.candidate.id if r.candidate else None, "correct": r.candidate == alternatives[1],
                            "prediction_probes": r.prediction_probes, "first_singleton": r.first_unique_at,
                            "heldout": validate(r.candidate, test) if r.candidate else None, "trace": r.trace})
    summary = {}
    for selector in ("targeted", "random"):
        rows = [r for r in results if r["selector"] == selector]
        summary[selector] = {
            "correct": sum(r["correct"] for r in rows), "runs": len(rows),
            "abstained": sum(r["candidate"] is None for r in rows),
            "mean_labels": fmean(r["observations"] for r in rows),
            "mean_prediction_probes": fmean(r["prediction_probes"] for r in rows),
        }
    save(OUTPUT / "selector_stress.json", {"scope": "exploratory synthetic control, excluded from primary results",
         "informative_dev_fraction": "6/240", "budget": 8, "summary": summary, "runs": results})
    print(summary)


if __name__ == "__main__":
    run()
