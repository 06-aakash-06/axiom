"""Compact command-line access to Phase 9C semantic runs and the shared graph."""
import argparse
from dataclasses import asdict, is_dataclass
from enum import Enum
import json
import os
from pathlib import Path

from src.axiom.semantic_agent import SemanticAgents
from src.axiom.semantic_discovery import (
    candidate_summary, discover_coverage, investigate_candidate,
)
from src.axiom.graph_neighborhood import graph_neighborhood
from src.axiom.graph_reader import read_with_graph
from src.axiom.context_budget import BudgetedLocalProvider, MODEL_SPECS
from src.axiom.discovery_workflow import DiscoveryCoordinator, WorkflowLimits
from src.axiom.semantic_frontier import search_frontier
from src.axiom.semantic_graph import NativeGraphQuery, NativeSemanticGraph
from src.axiom.exploratory_graph import build_exploratory_graph
from src.axiom.semantic_governance import review_claim
from src.axiom.semantic_projection import project
from src.axiom.semantic_store import (
    STORE, graph_version as read_graph_version, latest_projection, reader,
)
from src.discovery.model import Ollama, local_discovery_provider


def _json(value):
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, Path):
        return str(value)
    raise TypeError(f"Cannot encode {type(value).__name__} as JSON.")


def _print(value):
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, default=_json))


def _events(run_id, path):
    with reader(path) as db:
        rows = db.execute(
            "SELECT sequence,kind,payload,created_at FROM run_event WHERE run_id=? ORDER BY sequence",
            (run_id,),
        )
        return tuple({**dict(row), "payload": json.loads(row["payload"])} for row in rows)


def _latest_projection(path):
    result = latest_projection(path)
    if not result:
        result, _ = project(path=path)
        result = {"id": result.id, "manifest_digest": result.manifest_digest}
    return result


def _parser():
    parser = argparse.ArgumentParser(prog="axiom-semantic")
    parser.add_argument("--store", type=Path, default=STORE,
                        help="semantic SQLite store (default: .axiom/semantic.sqlite)")
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("project", help="project pinned publisher metadata and report coverage")

    run = commands.add_parser("run", help="run bounded targeted or general semantic exploration")
    run.add_argument("--mode", choices=("targeted", "survey"), default="targeted")
    run.add_argument("--strategy", choices=("standard", "pairwise"), default="standard")
    run.add_argument("--query", default="")
    run.add_argument("--explorer-model", default=os.environ.get("AXIOM_EXPLORER_MODEL"))
    run.add_argument("--adjudicator-model", default=os.environ.get("AXIOM_ADJUDICATOR_MODEL"))
    run.add_argument("--context-tokens", type=int, default=8192)
    run.add_argument("--output-tokens", type=int, default=500)
    run.add_argument("--timeout", type=int, default=180)
    run.add_argument("--max-calls", type=int, default=18)
    run.add_argument("--max-tools", type=int, default=40)
    run.add_argument("--batches", type=int, default=3)

    graph = commands.add_parser("graph", help="traverse the shared ontology from a source term")
    graph.add_argument("target_id")
    graph.add_argument("--projection")
    graph.add_argument("--version")
    graph.add_argument("--depth", type=int, default=2)
    graph.add_argument("--limit", type=int, default=50)
    graph.add_argument("--include-drafts", action="store_true")
    graph.add_argument("--relation", action="append", default=[])

    exploratory_graph = commands.add_parser(
        "exploratory-graph", help="read the bounded semantic and statistical exploration graph"
    )
    exploratory_graph.add_argument("--run-id", default=None)
    exploratory_graph.add_argument("--limit", type=int, default=24)

    neighborhood = commands.add_parser(
        "neighborhood", help="read a connected, version-pinned economic graph neighborhood"
    )
    neighborhood.add_argument("root", help="canonical entity ID or an unambiguous native alias")
    neighborhood.add_argument("--projection", required=True)
    neighborhood.add_argument("--version", required=True,
                               help="exact graph version ID, or active to resolve once at request time")
    neighborhood.add_argument("--depth", type=int, default=3)
    neighborhood.add_argument("--limit", type=int, default=40)
    neighborhood.add_argument("--status", action="append", default=None)
    neighborhood.add_argument("--cursor", default=None)

    graph_read = commands.add_parser(
        "read", help="answer a question from current published graph paths and source evidence"
    )
    graph_read.add_argument("root", help="canonical entity ID or an unambiguous native alias")
    graph_read.add_argument("question")
    graph_read.add_argument("--projection", required=True)
    graph_read.add_argument("--version", required=True,
                            help="exact current graph version ID, or active")
    graph_read.add_argument("--model", choices=tuple(MODEL_SPECS),
                            default="qwen3:8b-q4_K_M")
    graph_read.add_argument("--evidence-budget", type=int, default=8)
    graph_read.add_argument("--depth", type=int, default=3)
    graph_read.add_argument("--limit", type=int, default=40)

    bindings = commands.add_parser("bindings", help="resolve exact native series for one source term")
    bindings.add_argument("term_id")
    bindings.add_argument("--projection")
    bindings.add_argument("--limit", type=int, default=12)
    bindings.add_argument("--offset", type=int, default=0)

    claim = commands.add_parser("claim", help="inspect one semantic claim and all evidence obligations")
    claim.add_argument("claim_id")
    claim.add_argument("--version")

    candidates = commands.add_parser("candidates", help="export typed Phase 9D relationship candidates")
    candidates.add_argument("--projection")
    candidates.add_argument("--status", action="append", default=[])
    candidates.add_argument("--max-bindings", type=int, default=6)

    review = commands.add_parser("review", help="publish, reject or leave one proposal unresolved")
    review.add_argument("claim_id")
    review.add_argument("--decision", choices=("publish", "reject", "leave_unresolved"), required=True)
    review.add_argument("--reason", required=True)
    review.add_argument("--expected-graph-version", required=True)
    review.add_argument("--review-digest")
    amend = commands.add_parser("amend", help="prepare a separately attributed scoped successor")
    amend.add_argument("claim_id")
    package = commands.add_parser("amendment", help="inspect the immutable correction and review digest")
    package.add_argument("claim_id")
    composition = commands.add_parser("composition", help="inspect an evidence composition and review digest")
    composition.add_argument("claim_id")
    study = commands.add_parser("amendment-reader", help="freeze or run the matched independent reader")
    study.add_argument("stage", choices=("freeze", "before", "after"))
    study.add_argument("plan", type=Path)
    study.add_argument("--claim")

    trace = commands.add_parser("trace", help="read a run's model and typed-tool event log")
    trace.add_argument("run_id")

    frontier = commands.add_parser("frontier", help="inspect one diverse semantic frontier page")
    frontier.add_argument("--query", default="")
    frontier.add_argument("--limit", type=int, default=12)
    frontier.add_argument("--offset", type=int, default=0)

    discover = commands.add_parser("discover", help="generate claim-independent coverage candidates")
    discover.add_argument("--query", default="")
    discover.add_argument("--pages", type=int, default=2)
    discover.add_argument("--max-pairs", type=int, default=24)

    discovery = commands.add_parser("discovery", help="preview or execute a topic-scoped or commodity-free economic survey")
    discovery_commands = discovery.add_subparsers(dest="discovery_action", required=True)
    preview = discovery_commands.add_parser("preview", help="resolve scope and enumerate metadata only")
    preview.add_argument("question", help="natural-language economic request, up to 500 characters; omit a product for catalogue-wide exploration")
    preview.add_argument("--scope", default=None,
                         help="exact geography, for example Kerala or All India")
    preview.add_argument("--mode", choices=("focused", "retrospective"), default="retrospective")
    execute = discovery_commands.add_parser("execute", help="confirm and run a saved preview")
    execute.add_argument("preview_run_id")
    execute.add_argument("--scope", default=None, required=True,
                         help="confirm the exact geographic scope shown in the preview")
    execute.add_argument("--model", default=None,
                         help="optional already-installed local Ollama model")
    execute.add_argument("--max-model-calls", type=int, default=6,
                         help="per-investigation local action ceiling, at most six")

    investigations = commands.add_parser("investigations", help="list exploratory statistical candidates")
    investigations.add_argument("--projection")
    investigations.add_argument("--status", action="append", default=[])

    investigate = commands.add_parser("investigate", help="analyze and independently replay one candidate")
    investigate.add_argument("candidate_id")
    investigate.add_argument("--projection")
    investigate.add_argument("--selected-by", default="operator")
    investigate.add_argument("--selection-reason", default="")
    inquiry = commands.add_parser("inquiry", help="freeze or run a bounded capture-pinned investigation")
    inquiry_commands = inquiry.add_subparsers(dest="inquiry_action", required=True)
    freeze = inquiry_commands.add_parser("freeze")
    freeze.add_argument("question")
    freeze.add_argument("frame", type=Path)
    freeze.add_argument("--series", action="append", required=True,
                        help="dataset:native-code:geography; choose India or a state")
    run = inquiry_commands.add_parser("run")
    run.add_argument("frame", type=Path)
    run.add_argument("--policy", choices=("deterministic", "model"), required=True)
    inquiry_commands.add_parser("budget")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    path = args.store
    if args.command == "inquiry":
        from src.axiom.adaptive_investigation import freeze_inquiry, investigate
        from src.axiom.investigation_runtime import inference_account
        if args.inquiry_action == "freeze":
            result = freeze_inquiry(args.question, args.series, path=path)
            with open(args.frame, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
                json.dump(result, stream, ensure_ascii=False, indent=2)
            _print({"sha256": result["sha256"], "pairs": len(result["pairs"]),
                    "eligible": sum(pair["qualification"]["eligible"] for pair in result["pairs"])})
        elif args.inquiry_action == "run":
            result = investigate(json.loads(args.frame.read_text()), path=path, policy=args.policy)
            _print(result)
            return int(result["status"] != "complete")
        else:
            _print(inference_account(path))
        return 0
    if args.command == "neighborhood":
        version_id = args.version
        if version_id == "active":
            version = read_graph_version(path=path)
            if not version:
                raise SystemExit("There is no active graph version in this semantic store.")
            version_id = version["id"]
        result = graph_neighborhood(
            args.root, projection_id=args.projection, graph_version_id=version_id,
            depth=args.depth, node_limit=args.limit, statuses=args.status,
            cursor=args.cursor, path=path,
        )
        _print(result)
        return 0
    if args.command == "read":
        version_id = args.version
        if version_id == "active":
            version = read_graph_version(path=path)
            if not version:
                raise SystemExit("There is no active graph version in this semantic store.")
            version_id = version["id"]
        result = read_with_graph(
            args.question, root=args.root, projection_id=args.projection,
            graph_version_id=version_id, provider=BudgetedLocalProvider(args.model),
            evidence_budget=args.evidence_budget, depth=args.depth,
            node_limit=args.limit, path=path,
        )
        _print(result)
        return 0
    if args.command == "discovery":
        if args.discovery_action == "preview":
            coordinator = DiscoveryCoordinator(path=path)
            result = coordinator.preview(args.question, scope=args.scope, mode=args.mode)
            _print(result)
            return 0
        if not 0 <= args.max_model_calls <= 6:
            raise SystemExit("--max-model-calls must be between zero and six.")
        provider = local_discovery_provider(args.model) if args.model else None
        coordinator = DiscoveryCoordinator(
            path=path, provider=provider,
            limits=WorkflowLimits(max_model_calls=args.max_model_calls),
        )
        result = coordinator.execute(args.preview_run_id, scope=args.scope)
        result["agent_mode"] = (
            "deterministic_comparator" if result.get("survey_kind") == "catalogue_wide" else
            "model_assisted_live" if result.get("model_calls", 0) > 0 else
            "deterministic_fallback_after_model_failure" if args.model else
            "deterministic_fallback"
        )
        result["model_identity"] = args.model if result.get("survey_kind") != "catalogue_wide" else None
        _print(result)
        return 0 if result.get("status") == "complete" else 2
    if args.command == "exploratory-graph":
        _print(build_exploratory_graph(run_id=args.run_id, limit=args.limit, path=path))
        return 0
    if args.command == "project":
        receipt, coverage = project(path=path)
        _print({"receipt": asdict(receipt), "coverage": coverage})
        return 0
    if args.command == "run":
        explorer_name = args.explorer_model
        if not explorer_name:
            raise SystemExit("Set --explorer-model or AXIOM_EXPLORER_MODEL.")
        adjudicator_name = args.adjudicator_model or explorer_name
        config = {"num_ctx": args.context_tokens, "num_predict": args.output_tokens,
                  "temperature": 0, "seed": 719, "timeout": args.timeout}
        explorer = Ollama(explorer_name, **config)
        adjudicator = Ollama(adjudicator_name, **config)
        projection = _latest_projection(path)
        agent = SemanticAgents(
            explorer, adjudicator, explorer_model=explorer_name,
            adjudicator_model=adjudicator_name, path=path,
            context_tokens=args.context_tokens, output_tokens=args.output_tokens,
        )
        result = agent.run(
            projection["id"], mode=args.mode, query=args.query or None,
            max_calls=args.max_calls, max_tools=args.max_tools, batches=args.batches,
            strategy=args.strategy,
        )
        _print({"run": asdict(result), "events": _events(result.run_id, path)})
        return 0
    if args.command == "graph":
        if bool(args.version) == bool(args.projection):
            raise SystemExit("Choose exactly one of --version or --projection.")
        graph = NativeSemanticGraph(
            args.projection, graph_id=args.version, path=path,
        )
        result = graph.query_native(NativeGraphQuery(
            args.target_id, max_depth=args.depth, limit=args.limit,
            include_drafts=args.include_drafts, relation_types=tuple(args.relation),
        ))
        _print(asdict(result))
        return 0
    if args.command == "bindings":
        projection = args.projection or _latest_projection(path)["id"]
        graph = NativeSemanticGraph(projection, path=path)
        page, next_offset = graph.bindings(args.term_id, limit=args.limit, offset=args.offset)
        _print({"projection_id": projection, "bindings": page, "next_offset": next_offset})
        return 0
    if args.command == "claim":
        if args.version:
            graph = NativeSemanticGraph(graph_id=args.version, path=path)
        else:
            projection = _latest_projection(path)
            graph = NativeSemanticGraph(projection["id"], path=path)
        _print({"claim": graph.claim(args.claim_id), "evidence": graph.evidence(args.claim_id)})
        return 0
    if args.command == "candidates":
        projection = args.projection or _latest_projection(path)["id"]
        graph = NativeSemanticGraph(projection, path=path)
        statuses = tuple(args.status) if args.status else (
            "draft", "unresolved", "adjudicated", "published", "reviewed",
        )
        _print({"projection_id": projection,
                "candidates": graph.candidates(statuses=statuses, max_bindings=args.max_bindings)})
        return 0
    if args.command == "amendment-reader":
        from src.axiom.amendment_reader import freeze_reader, run_reader
        if args.stage == "freeze":
            if not args.claim:
                raise SystemExit("Pass the exact fuel successor with --claim.")
            result = freeze_reader(path, args.claim, args.plan)
        else:
            result = run_reader(path, args.plan, args.stage)
        _print(result)
        return int("failure" in result)
    if args.command in {"amend", "amendment"}:
        from src.axiom.claim_amendment import amendment_package, prepare_amendment
        action = prepare_amendment if args.command == "amend" else amendment_package
        _print(action(args.claim_id, path=path))
        return 0
    if args.command == "review":
        _print({"graph_version": review_claim(
            args.claim_id, args.decision, args.reason, args.expected_graph_version, path=path,
            review_digest=args.review_digest,
        )})
        return 0
    if args.command == "composition":
        from src.axiom.semantic_composition import composition_package
        _print(composition_package(args.claim_id, path=path))
        return 0
    if args.command == "trace":
        _print({"run_id": args.run_id, "events": _events(args.run_id, path)})
        return 0
    if args.command == "frontier":
        projection = _latest_projection(path)["id"]
        _print(search_frontier(projection, query=args.query, limit=args.limit,
                               offset=args.offset, path=path))
        return 0
    if args.command == "discover":
        result = discover_coverage(
            args.query, pages=args.pages, max_pair_attempts=args.max_pairs, path=path,
        )
        _print({
            "run_id": result["run_id"], "projection_id": result["projection_id"],
            "query": result["query"],
            "frontier_pages": [{
                "offset": page["offset"], "next_offset": page["next_offset"],
                "source_counts": page["source_counts"],
                "unvisited_opportunities": page["unvisited_opportunities"],
            } for page in result["frontier_pages"]],
            "candidates": [candidate_summary(item) for item in result["candidates"]],
            "semantic_graph_mutated": result["semantic_graph_mutated"],
        })
        return 0
    if args.command == "investigations":
        projection = args.projection or _latest_projection(path)["id"]
        graph = NativeSemanticGraph(projection, path=path)
        candidates = graph.investigations(statuses=tuple(args.status) if args.status else None)
        _print({"projection_id": projection,
                "candidates": [candidate_summary(item) for item in candidates]})
        return 0
    if args.command == "investigate":
        result = investigate_candidate(
            args.candidate_id, projection_id=args.projection, path=path,
            selected_by=args.selected_by, selection_reason=args.selection_reason,
        )
        _print({
            "candidate": candidate_summary(result["candidate"]),
            "plan": result["plan"], "outcome": result["outcome"],
            "replay": result["replay"],
        })
        return 0
    raise AssertionError("unreachable command")


if __name__ == "__main__":
    raise SystemExit(main())
