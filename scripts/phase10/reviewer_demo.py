"""Run one model-free, captured-data discovery and replay demonstration."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
import io
import json
from pathlib import Path

from src.axiom.semantic_cli import main as cli_main
from src.axiom.semantic_store import latest_projection


QUESTION = "Explore Kerala's economy and identify interesting relationships worth investigating."
DEFAULT_STORE = Path(".axiom/reviewer/semantic.sqlite")


def _invoke(arguments):
    output = io.StringIO()
    with redirect_stdout(output):
        status = cli_main(arguments)
    try:
        value = json.loads(output.getvalue())
    except json.JSONDecodeError as error:
        raise RuntimeError("The Axiom CLI did not return its documented JSON response.") from error
    return status, value


def run(store_path=DEFAULT_STORE):
    store_path = Path(store_path)
    store_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    prefix = ["--store", str(store_path)]
    if latest_projection(store_path) is None:
        status, _ = _invoke(prefix + ["project"])
        if status:
            raise RuntimeError("Pinned publisher metadata could not be projected from restored data.")
    preview_status, preview = _invoke(prefix + [
        "discovery", "preview", QUESTION, "--scope", "Kerala",
    ])
    if preview_status or preview.get("status") != "preview":
        raise RuntimeError("The model-free catalogue preview did not resolve its exact scope.")
    execute_status, result = _invoke(prefix + [
        "discovery", "execute", preview["run_id"], "--scope", "Kerala",
        "--max-model-calls", "0",
    ])
    rows = result.get("results", ())
    coverage = result.get("coverage", {})
    verified = sum(row.get("replay_receipt", {}).get("fully_verified") is True for row in rows)
    source_pairs = Counter()
    for row in rows:
        bindings = row.get("native_bindings", {})
        pair = tuple(sorted((bindings.get("left", {}).get("dataset", ""),
                             bindings.get("right", {}).get("dataset", ""))))
        source_pairs[" × ".join(pair)] += 1
    if execute_status or result.get("status") != "complete" or verified != len(rows):
        raise RuntimeError("The captured-data survey or independent numerical replay did not complete.")
    if result.get("model_calls") != 0:
        raise RuntimeError("The reviewer demo unexpectedly used a model call.")
    return {
        "status": "pass",
        "workflow": "production semantic CLI catalogue survey",
        "selection_policy": result.get("selection_strategy"),
        "enumeration_policy": result.get("enumeration_policy", "endpoint_balanced_v1"),
        "scope": result.get("scope"),
        "catalogue_terms": coverage.get("catalogue_term_count"),
        "sampled_terms": coverage.get("catalogue_candidate_frame_term_count"),
        "qualified_opportunities": coverage.get("descriptor_pair_opportunities"),
        "attempted_pairs": coverage.get("descriptor_pair_attempts"),
        "evaluated_pairs": len(rows),
        "fully_replayed_pairs": verified,
        "evaluated_source_pair_families": dict(sorted(source_pairs.items())),
        "maximum_endpoint_attempt_exposure": coverage.get(
            "enumeration_endpoint_exposure", {},
        ).get("maximum_attempt_exposure"),
        "maximum_endpoint_pair_exposure": coverage.get(
            "selection_endpoint_exposure", {},
        ).get("maximum_pair_exposure"),
        "causal_authority": False,
        "semantic_publication": "none",
        "model_calls": 0,
        "external_requests": 0,
        "store_path": str(store_path),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=DEFAULT_STORE,
                        help="disposable reviewer semantic store, never the production store")
    args = parser.parse_args()
    print(json.dumps(run(args.store), indent=2, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
