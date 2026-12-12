"""Model-free persistent investigation sessions and bounded CPI task batches."""

import argparse
import json
import os
from pathlib import Path
import sys


REPOSITORY = Path(__file__).resolve().parents[1]


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path,
                        default=Path(os.environ.get("AXIOM_DATA_ROOT", REPOSITORY)),
                        help="Root containing read-only data/processed/cpi.sqlite and data/raw captures")
    parser.add_argument("--store", type=Path, default=REPOSITORY / ".axiom" / "investigations.sqlite",
                        help="Private writable conversation store; defaults inside this checkout")
    commands = parser.add_subparsers(dest="command", required=True)
    start = commands.add_parser("start", help="Create an isolated investigation session")
    start.add_argument("--session-id")
    ask = commands.add_parser("ask", help="Ask one deterministic, evidence-backed follow-up")
    ask.add_argument("session_id")
    ask.add_argument("question")
    show = commands.add_parser("show", help="Show conversation memory and verified findings separately")
    show.add_argument("session_id")
    reset = commands.add_parser("reset", help="Clear one session without affecting other sessions")
    reset.add_argument("session_id")
    batch = commands.add_parser("batch", help="Execute a typed dependency-aware read-only task graph")
    batch.add_argument("tasks_json", type=Path)
    batch.add_argument("--workers", type=int, default=4)
    batch.add_argument("--timeout", type=float, default=10.0)
    batch.add_argument("--serial", action="store_true", help="Run this batch serially")
    batch.add_argument("--compare", action="store_true", help="Run the same tasks serially and concurrently")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    source_root = args.source_root.expanduser().resolve()
    if not source_root.is_dir():
        _parser().error(f"source root does not exist: {source_root}")
    os.environ["AXIOM_DATA_ROOT"] = str(source_root)

    if args.command in {"start", "ask", "show", "reset"}:
        from src.axiom.investigation_memory import InvestigationStore, investigate_turn

        store = InvestigationStore(args.store)
        if args.command == "start":
            session_id = store.create(args.session_id)
            _print({"status": "created", "session_id": session_id,
                    "store": str(store.path), "source_root": str(source_root)})
        elif args.command == "ask":
            _print(investigate_turn(store, args.session_id, args.question))
        elif args.command == "show":
            _print(store.load(args.session_id))
        else:
            store.reset(args.session_id)
            _print({"status": "reset", "session": store.load(args.session_id)})
        return 0

    from src.axiom.investigation_orchestration import InvestigationOrchestrator, InvestigationTask

    try:
        payload = json.loads(args.tasks_json.read_text())
        rows = payload["tasks"] if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            raise ValueError("The task file must contain an array or an object with a tasks array.")
        tasks = [InvestigationTask.from_payload(row) for row in rows]
        runner = InvestigationOrchestrator(max_workers=args.workers, timeout_seconds=args.timeout)
        if args.compare:
            parallel = runner.run(tasks)
            serial = runner.run(tasks, serial=True)
            serial_values = _verified_results(serial)
            parallel_values = _verified_results(parallel)
            _print({"status": "succeeded" if serial_values == parallel_values else "comparison_mismatch",
                    "same_verified_outputs": serial_values == parallel_values,
                    "serial": serial, "parallel": parallel})
        else:
            _print(runner.run(tasks, serial=args.serial))
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        _print({"status": "invalid_task_file", "error": f"{type(error).__name__}: {error}"})
        return 2


def _verified_results(run):
    return {receipt["task_id"]: receipt["output"]["record"]["result"]
            for receipt in run["receipts"] if receipt["status"] == "succeeded" and receipt["output"]}


def _print(value):
    print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    sys.exit(main())
