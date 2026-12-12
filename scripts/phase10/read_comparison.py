"""Use the bounded independent reader before and after a human graph review decision."""
import argparse
import json
import os
from pathlib import Path
import stat

from src.axiom.groq_provider import GroqCloudProvider
from src.axiom.graph_reader import read_with_graph
from src.axiom.semantic_compiler import build_candidate_frame
from src.axiom.semantic_graph import NativeSemanticGraph
from src.axiom.semantic_store import graph_version as read_graph_version
from scripts.phase10.prepare import _private_directory
from scripts.phase10.run_campaign import (
    RELEASE_ROOT, RELEASE_STORE, _read_api_key, check_model_access,
)


ROOT = Path(__file__).resolve().parents[2]
RUN_ROOT = RELEASE_ROOT / "runs"
BEFORE_PATH = RUN_ROOT / "reader_before.json"
AFTER_PATH = RUN_ROOT / "reader_after.json"
COMPARISON_PATH = RUN_ROOT / "reader_comparison.json"


def _write_private(path, value):
    path = Path(path)
    _private_directory(path.parent)
    descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                         stat.S_IRUSR | stat.S_IWUSR)
    try:
        os.write(descriptor, (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _actions(result):
    return tuple((item.get("permitted_use"), item.get("next_action"))
                 for item in result.get("decisions", ()))


def _case_and_question(run_result, store):
    if run_result.get("status") != "reviewable_candidate":
        raise ValueError("A reader comparison requires a reviewable semantic compiler candidate.")
    claim = ((run_result.get("compiler") or {}).get("claim") or {})
    decision = run_result.get("decision") or {}
    candidate_id = ((decision.get("selection") or {}).get("candidate_id"))
    if not claim.get("claim_id") or not candidate_id:
        raise ValueError("The private run does not bind one reviewable claim to a selected candidate.")
    case = build_candidate_frame(run_result["case_id"], path=store)
    selected = next((item for item in case["candidate_menu"]
                     if item["candidate_id"] == candidate_id), None)
    if not selected or set((selected["left_id"], selected["right_id"])) != set((
            claim.get("subject_id"), claim.get("object_id"))):
        raise ValueError("The stored claim endpoints do not exactly match the selected frozen native pair.")
    question = (
        "An analyst is considering a direct comparison between "
        f"{selected['left']['publisher']}: {selected['left']['literal_label']} and "
        f"{selected['right']['publisher']}: {selected['right']['literal_label']}. "
        "What source-relationship restriction or next action is supported by the current published graph?"
    )
    return claim, selected["left_id"], question


def run(action, *, run_path=RUN_ROOT / "open.json", store=RELEASE_STORE,
        graph_version_id=None, key_file=None):
    if action not in {"before", "after"}:
        raise ValueError("Choose reader comparison action before or after.")
    target = BEFORE_PATH if action == "before" else AFTER_PATH
    if target.exists():
        raise FileExistsError("This reader allocation already has a receipt; no retry is permitted.")
    private_run = json.loads(Path(run_path).read_text(encoding="utf-8"))
    claim, root_id, question = _case_and_question(private_run, store)
    current = read_graph_version(path=store)
    if not current:
        raise RuntimeError("The isolated graph has no current version for the reader comparison.")
    version_id = graph_version_id or current["id"]
    if current["id"] != version_id:
        raise RuntimeError("The reader comparison must use the active graph version at each checkpoint.")
    if action == "after" and not BEFORE_PATH.is_file():
        raise RuntimeError("Run the one-time pre-publication reader before requesting human review.")
    if action == "after" and not Path(run_path).is_file():
        raise FileNotFoundError("The private reviewable compiler run is unavailable.")
    graph_claim = NativeSemanticGraph(
        graph_id=current["id"], path=store,
    ).claim(claim["claim_id"])
    if action == "before" and graph_claim["visible_at_graph_version"]:
        raise RuntimeError("The baseline reader must run before the human publication decision.")
    if action == "after":
        before = json.loads(BEFORE_PATH.read_text(encoding="utf-8"))
        if before["graph_version_id"] == current["id"]:
            raise RuntimeError("After-review comparison requires a new graph version from human review.")
        if (not graph_claim["visible_at_graph_version"]
                or graph_claim["status_at_graph_version"] != "published"):
            raise RuntimeError("The after-reader requires the explicitly published claim in the active graph.")

    access = check_model_access(key_file=key_file or Path.home() / ".config/axiom/groq.key")
    api_key = _read_api_key(key_file or Path.home() / ".config/axiom/groq.key")
    os.environ["GROQ_API_KEY"] = api_key
    try:
        result = read_with_graph(
            question, root=root_id, projection_id=private_run["projection_id"],
            graph_version_id=version_id, provider=GroqCloudProvider(
                response_mode="strict_schema", stage="reader", min_interval_seconds=60,
            ), path=store, allocation_role=f"reader_{action}", attempt_root=RELEASE_ROOT,
        )
    finally:
        os.environ.pop("GROQ_API_KEY", None)

    record = {
        "action": action,
        "case_id": private_run["case_id"],
        "claim_id": claim["claim_id"],
        "claim_relation": claim["relation"],
        "question": question,
        "root_term_id": root_id,
        "graph_version_id": version_id,
        "model_reader_result": result,
    }
    _write_private(target, record)
    if action == "before":
        return {
            "status": "baseline_recorded", "graph_version_id": version_id,
            "reader_status": result["status"], "reader_actions": _actions(result),
            "remaining_reader_calls": 1,
            "private_receipt": str(target.relative_to(ROOT)),
        }

    before = json.loads(BEFORE_PATH.read_text(encoding="utf-8"))
    before_result = before["model_reader_result"]
    after_actions = _actions(result)
    action_changed = _actions(before_result) != after_actions
    new_claim_used = claim["claim_id"] in result.get("claim_ids", ())
    if claim["relation"] == "distinct_from":
        meaningful_action = any(use == "block_direct_join" and next_action == "exclude_direct_join"
                                for use, next_action in after_actions)
    else:
        meaningful_action = any(use == "context_only" and next_action == "retain_as_context"
                                for use, next_action in after_actions)
    passed = result.get("status") == "answered" and new_claim_used and action_changed and meaningful_action
    comparison = {
        "status": "pass" if passed else "failed_semantic_reader_gate",
        "before_graph_version": before["graph_version_id"],
        "after_graph_version": version_id,
        "same_question_and_root": (
            before["question"] == question and before["root_term_id"] == root_id
        ),
        "before_reader_status": before_result["status"],
        "after_reader_status": result["status"],
        "before_actions": _actions(before_result),
        "after_actions": after_actions,
        "published_claim_cited": new_claim_used,
        "meaningful_relation_specific_action": meaningful_action,
        "action_changed": action_changed,
        "model_calls": 1,
        "no_retry": True,
        "published_automatically": False,
        "after_private_receipt": str(target.relative_to(ROOT)),
    }
    _write_private(COMPARISON_PATH, comparison)
    return comparison


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("before", "after"))
    parser.add_argument("--run", type=Path, default=RUN_ROOT / "open.json")
    parser.add_argument("--store", type=Path, default=RELEASE_STORE)
    parser.add_argument("--graph-version")
    parser.add_argument("--key-file", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.action, run_path=args.run, store=args.store,
                         graph_version_id=args.graph_version, key_file=args.key_file),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
