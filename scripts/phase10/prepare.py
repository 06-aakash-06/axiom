"""Create an isolated semantic-store snapshot and freeze fresh Phase 10 cases."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat

from src.axiom.semantic_compiler import build_candidate_frame, write_public_case_freeze
from src.axiom.semantic_store import STORE, latest_projection, reader


ROOT = Path(__file__).resolve().parents[2]
PRIVATE_ROOT = ROOT / ".axiom" / "phase10"
PHASE10_STORE = PRIVATE_ROOT / "semantic.sqlite"
RELEASE_ROOT = PRIVATE_ROOT / "release-gate-v1"
RELEASE_STORE = RELEASE_ROOT / "semantic.sqlite"
FREEZE_ROOT = RELEASE_ROOT / "freezes"
PUBLIC_EVIDENCE = ROOT / "artifacts" / "phase10" / "release-gate-v1-preflight.json"


def _private_directory(path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        path.chmod(0o700)
    except OSError:
        pass


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_snapshot(source=STORE, destination=PHASE10_STORE):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file():
        raise FileNotFoundError("The captured semantic store is unavailable.")
    if destination.exists():
        raise FileExistsError("Phase 10 snapshot already exists; refusing to overwrite it.")
    _private_directory(destination.parent)
    source_uri = source.as_uri() + "?mode=ro"
    src = sqlite3.connect(source_uri, uri=True)
    dst = sqlite3.connect(destination)
    try:
        src.backup(dst, pages=256)
        check = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError("Isolated semantic-store backup failed its integrity check.")
    finally:
        dst.close()
        src.close()
    try:
        destination.chmod(stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    return destination


def _assert_model_safe_freeze(value):
    forbidden = {
        "capture_id", "capture_map", "digest", "descriptor_digest", "projection_id",
        "native_code", "series_id", "term_id", "run_id", "locator",
    }
    def visit(item):
        if isinstance(item, dict):
            bad = forbidden & set(item)
            if bad:
                raise ValueError("Case freeze contains a source identity outside the model-safe view.")
            for child in item.values():
                visit(child)
        elif isinstance(item, (list, tuple)):
            for child in item:
                visit(child)
    visit(value)


def prepare_cases(cases=("open", "boundary"), *, store=RELEASE_STORE,
                  freeze_root=FREEZE_ROOT, public_evidence=PUBLIC_EVIDENCE):
    store = Path(store).resolve()
    if not store.is_file():
        raise FileNotFoundError("Create the isolated Phase 10 store snapshot before case preparation.")
    if Path(public_evidence).exists():
        raise FileExistsError("Preflight evidence already exists; preserving the frozen run.")
    _private_directory(Path(freeze_root))
    projection = latest_projection(store)
    if not projection:
        raise RuntimeError("The isolated store has no captured publisher projection.")
    # Imported after prepare helpers are defined to avoid a module initialization cycle.
    from scripts.phase10.run_campaign import validate_request_budgets

    with reader(store) as db:
        term_count = db.execute(
            "SELECT count(*) FROM source_term WHERE projection_id=?", (projection["id"],)
        ).fetchone()[0]
        edge_count = db.execute(
            "SELECT count(*) FROM semantic_edge WHERE projection_id=?", (projection["id"],)
        ).fetchone()[0] if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='semantic_edge'"
        ).fetchone() else projection.get("edge_count", 0)

    cases_summary = {}
    for case_id in cases:
        if case_id not in {"open", "boundary"}:
            raise ValueError("Fresh case IDs are open and boundary only.")
        case = build_candidate_frame(case_id, projection_id=projection["id"], path=store)
        request_budget = validate_request_budgets(case, store=store)
        if request_budget["total_reserved_tokens"] > 8_000:
            raise RuntimeError("Frozen request budget exceeds the authorized free-tier TPM limit.")
        freeze = Path(freeze_root) / f"{case_id}.json"
        model_facing = {
            "question": case["question"],
            "candidate_menu": [{key: item[key] for key in (
                "candidate_id", "common_terms", "source_pair", "left", "right",
            )} for item in case["candidate_menu"]],
        }
        _assert_model_safe_freeze(model_facing)
        freeze_sha = write_public_case_freeze(case, output=freeze)
        try:
            freeze.chmod(0o600)
        except OSError:
            pass
        families = {}
        for item in case["candidate_menu"]:
            key = " × ".join(item["source_pair"])
            families[key] = families.get(key, 0) + 1
        cases_summary[case_id] = {
            "question": case["question"],
            "eligible_cross_source_pairs": case["candidate_frame_size"],
            "qualified_menu_size": len(case["candidate_menu"]),
            "source_family_counts": families,
            "lexical_comparator_candidate": case["lexical_comparator_candidate"],
            "private_freeze_sha256": freeze_sha,
            "private_freeze_path": str(freeze.relative_to(ROOT)),
            "request_budget_preflight": request_budget,
        }

    public = {
        "phase": "phase10",
        "preflight_version": "phase10-release-gate-v1-sampled-binding-facets-stage-budgets",
        "prepared_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "isolated_store": "private .axiom/phase10 snapshot; authoritative store unchanged",
        "captured_source_projection": {
            "term_count": term_count,
            "edge_count": edge_count,
            "projection_identity_disclosed": False,
        },
        "cases": {
            key: {
                "question": row["question"],
                "eligible_cross_source_pairs": row["eligible_cross_source_pairs"],
                "qualified_menu_size": row["qualified_menu_size"],
                "source_family_counts": row["source_family_counts"],
                "lexical_comparator_candidate": row["lexical_comparator_candidate"],
                "candidate_freeze_sha256": row["private_freeze_sha256"],
                "request_budget_preflight": row["request_budget_preflight"],
            }
            for key, row in cases_summary.items()
        },
        "gates": {
            "hosted_inference_performed": False,
            "raw_observations_sent": False,
            "credentials_or_capture_identifiers_in_freezes": False,
            "candidate_frame_frozen_before_model_outcomes": True,
            "primary_attempt_limit": 8,
            "per_explorer_case_limit": 3,
            "allocation_roles": {
                "open_explorer": 3, "boundary_explorer": 3,
                "reader_before": 1, "reader_after": 1,
            },
            "stop_at_human_reviewable_candidate": True,
            "human_publication_required": True,
            "post_publication_reader_external_transfer": "requires user authorization",
        },
    }
    public_path = Path(public_evidence)
    public_path.parent.mkdir(parents=True, exist_ok=True)
    public_path.write_text(json.dumps(public, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"public_evidence": public_path, "cases": cases_summary,
            "store": store, "store_sha256_private": _sha256(store)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    snapshot_parser = subparsers.add_parser("snapshot", help="Back up the source store into a private Phase 10 database.")
    snapshot_parser.add_argument("--source", type=Path, default=PHASE10_STORE)
    snapshot_parser.add_argument("--destination", type=Path, default=RELEASE_STORE)
    prepare_parser = subparsers.add_parser("prepare", help="Freeze both fresh offline cases.")
    prepare_parser.add_argument("--case", choices=("open", "boundary"), action="append")
    prepare_parser.add_argument("--store", type=Path, default=RELEASE_STORE)
    prepare_parser.add_argument("--freeze-root", type=Path, default=FREEZE_ROOT)
    prepare_parser.add_argument("--public-evidence", type=Path, default=PUBLIC_EVIDENCE)
    args = parser.parse_args()
    if args.command == "snapshot":
        result = create_snapshot(args.source, args.destination)
        print(json.dumps({"snapshot_created": True,
                          "path": str(result.relative_to(ROOT))}, indent=2))
    else:
        result = prepare_cases(tuple(args.case or ("open", "boundary")), store=args.store,
                              freeze_root=args.freeze_root,
                              public_evidence=args.public_evidence)
        print(json.dumps({
            "preflight_evidence": str(result["public_evidence"].relative_to(ROOT)),
            "cases": {key: {name: row[name] for name in (
                "eligible_cross_source_pairs", "qualified_menu_size", "source_family_counts",
                "lexical_comparator_candidate")}
                for key, row in result["cases"].items()},
            "model_calls": 0,
        }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
