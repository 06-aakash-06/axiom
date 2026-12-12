"""Inspect or run the isolated Semantic Studio and independent graph reader."""
import argparse
import json
import os
from pathlib import Path

from src.axiom.semantic_bridge import (
    BOUNDARY_QUESTION, FALLBACK_MODEL, FUEL_QUESTION, PRIMARY_MODEL, STORE,
    budget, build_frame, execute_reader_source_inspection, investigate, reader_run, saved_result,
)
from src.axiom.semantic_store import get_claim, graph_version
from src.axiom.semantic_reuse import freeze_study, read_study, run_study
from src.axiom.investigation_agent import encode


def _record(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as output:
        json.dump(value, output, default=encode, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=STORE)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("--mode", choices=("guided", "methodology", "autonomous", "evidence"),
                     default="evidence")
    run.add_argument("--case", choices=("fuel", "boundary"), default="fuel")
    run.add_argument("--question")
    run.add_argument("--selection-only", action="store_true")
    run.add_argument("--endpoint", action="append", default=[])
    run.add_argument("--allocation", choices=("primary", "runtime", "control", "fallback"))
    run.add_argument("--model", choices=(PRIMARY_MODEL, FALLBACK_MODEL), default=PRIMARY_MODEL)
    inspect = commands.add_parser("inspect")
    inspect.add_argument("run_id")
    commands.add_parser("budget")
    read = commands.add_parser("reader")
    read.add_argument("stage", choices=("before", "after"))
    read.add_argument("--model", choices=(PRIMARY_MODEL, FALLBACK_MODEL), default=PRIMARY_MODEL)
    read.add_argument("--claim")
    study = commands.add_parser("reader-study", help="freeze, run or inspect a before/after scope study")
    study.add_argument("stage", choices=("freeze", "before", "after", "inspect"))
    study.add_argument("run_id")
    args = parser.parse_args()
    try:
        if args.command == "run":
            fallback = FUEL_QUESTION if args.case == "fuel" else BOUNDARY_QUESTION
            frame = build_frame(args.question or fallback, args.mode, path=args.store,
                                endpoints=args.endpoint)
            result = investigate(frame, path=args.store, allocation=args.allocation, model=args.model,
                                 selection_only=args.selection_only)
        elif args.command == "inspect":
            result = saved_result(args.run_id, args.store)
            if not result:
                raise ValueError("Unknown Semantic Studio run.")
        elif args.command == "budget":
            result = budget(args.store)
        elif args.command == "reader-study":
            if args.stage == "freeze":
                result = freeze_study(args.store, args.run_id)
            elif args.stage == "inspect":
                result = read_study(args.store, args.run_id)
            else:
                result = run_study(args.store, args.run_id, args.stage)
        else:
            directory = args.store.parent
            current = graph_version(path=args.store)
            save_to = directory / f"reader-{args.stage}.json"
            if save_to.exists():
                raise ValueError("This independent reader stage has already been attempted.")
            if args.stage == "after":
                baseline = json.loads((directory / "reader-before.json").read_text())
                if baseline["model"] != args.model or current["id"] == baseline["graph_version"]:
                    raise ValueError("The original reader model and a new active graph version are required.")
                claim = get_claim(args.claim, args.store) if args.claim else None
                if not claim or dict(current["edges_json"]).get(args.claim) != "published":
                    raise ValueError("An explicitly human-published claim is required to resume.")
            result = {"model": args.model, "graph_version": current["id"],
                      **reader_run("reader_" + args.stage, path=args.store, model=args.model)}
            if args.stage == "after" and result.get("result"):
                try:
                    result["downstream"] = execute_reader_source_inspection(result["result"], path=args.store)
                except (OSError, ValueError, KeyError) as error:
                    result["downstream"] = {"status": "failed", "detail": str(error)[:220]}
            _record(save_to, result)
    except (OSError, ValueError, TypeError, KeyError) as error:
        parser.exit(2, f"{error}\n")
    print(json.dumps(result, default=encode, ensure_ascii=False, indent=2))
    return int(result.get("disposition") == "failed" or "failure" in result)


if __name__ == "__main__":
    raise SystemExit(main())
