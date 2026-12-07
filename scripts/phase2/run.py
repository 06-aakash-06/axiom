"""Score frozen experiments and preserve every selection trace."""
from dataclasses import replace
import json

from src.discovery.evidence import retrieve
from src.discovery.fixtures import OUTPUT, TABLES, load, save, verify
from src.discovery.grammar import generate, make
from src.discovery.search import Search, exhaustive, race, validate
from src.discovery.ontology import build_overlay

SEEDS = (3, 7, 11, 19, 29, 41, 53, 71, 101, 149)
TRUTH = dict(zip(TABLES, ("relative:12:100", "weighted_mean", "symmetric:4:50", "weighted_square"), strict=True))
BUDGET = 8


def model_records():
    return [json.loads(p.read_text()) for p in sorted((OUTPUT / "model_calls").glob("*.json"))]


def run():
    manifest = verify()
    results = []
    traces = []
    frozen = []
    model = model_records()
    for task in TABLES:
        dev = list(load(task, "dev"))
        candidates = generate(task)
        print(task, "discovery", len(dev), "grammar size", len(candidates), flush=True)
        frozen.append((task, "exhaustive", None, exhaustive(candidates, dev), None))
        flat = tuple(replace(c, tier=0) for c in candidates)
        for seed in SEEDS:
            frozen.append((task, "flat_grammar_random", seed, race(flat, dev, seed=seed, budget=BUDGET,
                                                                  strategy="random", refine=False), None))
            for name, options in (
                ("targeted", {}),
                ("random", {"strategy": "random"}),
                ("no_refinement", {"refine": False}),
            ):
                frozen.append((task, name, seed, race(candidates, dev, seed=seed, budget=BUDGET, **options), None))
        for call in (x for x in model if x["task"] == task):
            try:
                candidate = make(**call["proposal"])
                if candidate not in candidates:
                    raise ValueError("Model proposal lies outside the frozen search grammar")
            except (KeyError, TypeError, ValueError):
                candidate = None
            frozen.append((task, f"model_{call['condition']}", None, Search(candidate), call))
            if call["condition"] == "examples_once":
                for seed in SEEDS:
                    exp = race(candidates, dev, seed=seed, budget=BUDGET, initial=candidate)
                    frozen.append((task, "model_seeded_targeted", seed, exp, call))

    # Capture selected candidate IDs before loading validation labels or official documents.
    save(OUTPUT / "selection_lock.json", [
        {"task": t, "method": m, "seed": seed, "candidate": r.candidate.id if r.candidate else None,
         "model": call["model"] if call else None} for t, m, seed, r, call in frozen])
    heldout = {task: list(load(task, "test")) for task in TABLES}
    cache = {}
    for task, _, _, search, _ in frozen:
        if search.candidate:
            key = task, search.candidate.id
            if key not in cache:
                cache[key] = validate(search.candidate, heldout[task])
    save(OUTPUT / "holdout_lock.json", [
        {"task": task, "candidate": name, "validation": score}
        for (task, name), score in sorted(cache.items())
    ])
    evidence = retrieve()
    save(OUTPUT / "methodology_evidence.json", evidence)
    for task in TABLES:
        entry = evidence.get(task)
        candidate = next((c for c in generate(task) if entry and c.id == entry["reviewed_candidate"]), None)
        frozen.append((task, "metadata_and_methodology", None, Search(candidate), None))
        frozen.append((task, "schema_only", None, Search(None), None))

    for task, method, seed, search, call in frozen:
        candidate = search.candidate
        row = {"task": task, "method": method, "seed": seed, "model": call["model"] if call else None,
               "candidate": candidate.id if candidate else None,
               "examined": search.examined, "label_evaluations": search.label_evaluations,
               "prediction_probes": search.prediction_probes, "rejected_candidates": search.rejected,
               "expansions": search.tiers, "first_singleton_at": search.first_unique_at,
               "search_seconds": search.seconds, "correct_identity": bool(candidate and candidate.id == TRUTH[task]),
               "model_call_reused": call is not None, "prompt_labels": 6 if call and call["condition"] == "examples_once" else 0}
        if candidate:
            key = task, candidate.id
            if key not in cache:
                cache[key] = validate(candidate, heldout[task])
            validation = cache[key]
            row["validation"] = validation
            row["discovery_selected"] = validate(candidate, search.chosen) if search.chosen else None
            row["selected_incorrect"] = not row["correct_identity"]
            row["passes_heldout_gate"] = validation["pass"] == validation["size"]
            row["incorrect_acceptance"] = row["selected_incorrect"] and row["passes_heldout_gate"]
            row["evidence_status_without_confirmation"] = ("empirically_supported" if row["passes_heldout_gate"]
                                                            else "contradicted")
            row["evidence_status"] = ("methodologically_confirmed" if row["passes_heldout_gate"] and task in evidence
                                      and candidate.id == evidence[task]["reviewed_candidate"]
                                      else row["evidence_status_without_confirmation"])
        else:
            row.update({"validation": None, "discovery_selected": None, "selected_incorrect": False,
                        "passes_heldout_gate": False, "incorrect_acceptance": False,
                        "evidence_status": "insufficient_evidence",
                        "evidence_status_without_confirmation": "insufficient_evidence"})
        results.append(row)
        if search.trace:
            traces.append({"task": task, "method": method, "seed": seed, "model": row["model"],
                           "events": search.trace})
    save(OUTPUT / "results.json", {"design": {"seeds": SEEDS, "budget": BUDGET, "oracle": TRUTH},
         "snapshot_sha256": manifest["snapshot_sha256"], "runs": results,
         "unique_model_calls": [{"model": x["model"], "task": x["task"], "condition": x["condition"],
                                 **{k: v for k, v in x.get("call", {}).items() if k != "response"}}
                                for x in model]})
    trace_file = OUTPUT / "traces.jsonl"
    with trace_file.open("w") as handle:
        for row in traces:
            handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    build_overlay(results, evidence)
    return results


if __name__ == "__main__":
    print("Runs scored:", len(run()))
