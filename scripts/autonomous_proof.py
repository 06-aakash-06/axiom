"""Freeze and evaluate the production Semantic Studio path in isolated local stores."""
import argparse
import json
from pathlib import Path
from uuid import uuid4

from scripts.semantic_bridge import _record
from src.axiom.semantic_bridge import (
    PRIMARY_MODEL, _fingerprint, _render_scope_verdict, _scope_verdict_schema, acquire,
    build_frame, compile_decision, investigate, visible_menu,
)
from src.axiom.semantic_compiler import validate_json_decision
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import finish_run, graph_version, save_run
from src.axiom.semantic_tools import SemanticTools

QUESTIONS = {
    "household": ("For household food inflation in Kerala, how should an analyst use official onion, "
                  "tomato and potato reports to choose the next investigation?"),
    "production": ("For a Kerala analyst balancing production reports and market prices, how should "
                   "official banana and coconut data be used to investigate changes in local supply "
                   "and food prices?"),
    "product_scope": ("For Kerala household food prices, which official data on coconut, coconut oil "
                      "and tapioca would you compare to investigate a change in prices without "
                      "confusing products or market scopes?"),
}
ALLOCATIONS = {"household": "primary", "production": "control", "product_scope": "runtime"}
AUDIT_QUESTION = (
    "Do the exact native descriptor and cited official passages establish the Kannur quote's "
    "transaction stage or explicitly exclude it from CPI inputs? Does the proposed downstream "
    "action depend on resolving either point?"
)


def comparator(frame, path):
    """Use the first ranked candidate, acquire the available facets and compare known scopes."""
    version = graph_version(path=path)
    if version["id"] != frame["graph_version"]:
        raise ValueError("The comparator requires the same pre-publication projection and graph.")
    run_id = "proof-comparator:" + uuid4().hex
    save_run(run_id, frame["projection"], "proof_comparator", {"provider": "lexical rules"},
             {"max_model_attempts": 0, "max_tool_calls": 8}, path)
    tools = SemanticTools(NativeSemanticGraph(frame["projection"], path=path), run_id,
                          path=path, max_tool_calls=8)
    candidate = frame["menu"][0]
    evidence = acquire(frame, candidate, "both", tools)
    left, right = evidence["S1"]["content"], evidence["S2"]["content"]
    changes = [key for key in ("measure", "unit", "frequency", "geography")
               if left[key] != right[key]]
    document_handles = {card["owner"]: handle for handle, card in evidence.items()
                        if card["kind"] == "official_methodology"}
    lhs, rhs = candidate["endpoints"]
    decision = {
        "relation": "distinct_from" if changes else "abstain",
        "left_scope": "S1", "right_scope": "S2",
        "left_document": document_handles.get(lhs["id"], "none"),
        "right_document": document_handles.get(rhs["id"], "none"),
        "interpretation": (f"The sampled {left['label']} and {right['label']} series differ in "
                           f"{', '.join(changes)}." if changes else
                           "The selected native facets do not certify a distinguishing measurement."),
        "alternative": "A shared label cannot establish a directly substitutable official series.",
        "uncertainty": "The exact input lineage and statistical relationship remain unverified.",
        "next_action": "exclude_direct_join" if changes else "request_evidence",
    }
    result = {"run_id": run_id, "candidate": candidate["id"], "decision": decision,
              "evidence": evidence, "tool_calls": 3 if document_handles else 2}
    try:
        if frame.get("reasoning") == "typed_scope":
            original = {key: decision[key] for key in ("relation", "left_scope", "right_scope",
                        "left_document", "right_document", "next_action")}
            original.update(basis=changes[:3], unresolved="input_lineage" if changes else "more_evidence_needed",
                            rejected_alternative="direct_substitution" if changes else "none")
            checked = validate_json_decision(json.dumps(original),
                                            _scope_verdict_schema(evidence, candidate["endpoints"]))
            decision = _render_scope_verdict(checked, evidence)
            result.update(original_decision=original, decision=decision)
        result.update(compile_decision(decision, evidence, candidate["endpoints"], tools,
                                       scoped=bool(candidate.get("scopes"))))
    except (OSError, ValueError, KeyError) as error:
        result.update(disposition="failed", reason=str(error))
    finish_run(run_id, result["disposition"], result.get("reason", result["disposition"]), path)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True,
                        help="Private output directory with independently projected semantic.sqlite")
    parser.add_argument("stage", choices=("freeze", "comparator", "explorer", "reconsider"))
    parser.add_argument("case", choices=QUESTIONS)
    args = parser.parse_args()
    if args.stage == "reconsider" and args.case != "household":
        parser.error("Only the frozen household evidence challenge has a reconsideration allowance.")
    root = args.directory
    store = root / "semantic.sqlite"
    if not store.is_file():
        parser.error("Create a fresh, isolated projection at semantic.sqlite first.")
    frozen = root / f"{args.case}-freeze.json"
    if args.stage == "freeze":
        frame = build_frame(QUESTIONS[args.case], "autonomous", path=store,
                            typed_reasoning=args.case == "product_scope")
        if len(frame["menu"]) < 3 or "methodology_sha256" not in frame:
            parser.error("This evaluation requires at least three scoped alternatives.")
        result = {"frame": frame, "model": PRIMARY_MODEL, "frame_sha256": _fingerprint(frame),
                  "menu": visible_menu(frame)}
        _record(frozen, result)
    else:
        data = json.loads(frozen.read_text())
        frame = data["frame"]
        if _fingerprint(frame) != data["frame_sha256"] or data["model"] != PRIMARY_MODEL:
            parser.error("The frozen model or candidate frame changed.")
        result_path = root / f"{args.case}-{args.stage}.json"
        _record(root / f"{args.case}-{args.stage}-started.json", {"frame_sha256": data["frame_sha256"]})
        if args.stage == "comparator":
            comparator_store = root / "comparator.sqlite"
            if not comparator_store.is_file():
                parser.error("Project the same captures into a separate comparator.sqlite first.")
            result = comparator(frame, comparator_store)
        elif args.stage == "reconsider":
            previous = json.loads((root / f"{args.case}-explorer.json").read_text())
            result = investigate(frame, path=store, allocation="runtime", model=PRIMARY_MODEL,
                                 evidence_audit={"run_id": previous["run_id"], "question": AUDIT_QUESTION})
        else:
            result = investigate(frame, path=store, allocation=ALLOCATIONS[args.case], model=PRIMARY_MODEL)
        _record(result_path, result)
    print(json.dumps({key: result[key] for key in (
        "frame_sha256", "disposition", "run_id", "claim", "decision", "failure_stage", "reason"
    ) if key in result}, indent=2))


if __name__ == "__main__":
    main()
