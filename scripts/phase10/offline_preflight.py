"""Produce sanitized offline Phase 10 gates without network or model calls."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

from scripts.phase10.attempt_ledger import snapshot as attempt_snapshot
from scripts.phase10.offline_contract_check import run_check as run_offline_contract_check
from scripts.phase10.prepare import PHASE10_STORE, ROOT
from scripts.phase10.run_campaign import validate_request_budgets, verify_frozen_case
from src.axiom.semantic_compiler import CASE_QUESTIONS
from src.axiom.semantic_store import STORE


OUTPUT = ROOT / "artifacts" / "phase10" / "offline_preflight_v3.json"
EXPECTED_CPI_SHA256 = "21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a"


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def run_preflight():
    if OUTPUT.exists():
        raise FileExistsError("Offline preflight receipt already exists; preserve the prior freeze.")
    authoritative_before = _sha256(STORE)
    cases = {}
    for case_id in CASE_QUESTIONS:
        case = verify_frozen_case(case_id)
        budget = validate_request_budgets(case)
        if budget["total_reserved_tokens"] > 8_000 or budget["input_token_upper_bound"] > 5_952:
            raise RuntimeError("A frozen request exceeds the authorized token budget.")
        cases[case_id] = {
            "candidate_count": len(case["candidate_menu"]),
            "source_pair_families": len({tuple(item["source_pair"])
                                         for item in case["candidate_menu"]}),
            "lexical_comparator_candidate": case["lexical_comparator_candidate"],
            "request_shapes_checked": budget["requests_checked"],
            "max_serialized_body_utf8_bytes": budget["serialized_body_utf8_bytes"],
            "max_input_token_upper_bound": budget["input_token_upper_bound"],
            "max_total_reserved_tokens": budget["total_reserved_tokens"],
        }
    fixture_contract = run_offline_contract_check()
    attempts = attempt_snapshot(path=PHASE10_STORE.parent)
    authoritative_after = _sha256(STORE)
    cpi_path = ROOT / "data" / "processed" / "cpi.sqlite"
    cpi_sha = _sha256(cpi_path)
    if cpi_sha != EXPECTED_CPI_SHA256:
        raise RuntimeError("The captured CPI database differs from its pinned reference digest.")
    if authoritative_before != authoritative_after:
        raise RuntimeError("The authoritative semantic store changed during offline preflight.")
    if attempts["primary_attempts_total"] != 0:
        raise RuntimeError("Phase 10 inference attempts already exist; offline preflight is not fresh.")
    if not fixture_contract.get("compiler_integrity") == "pass" or not fixture_contract.get("published") is False:
        raise RuntimeError("The isolated offline compiler contract did not pass safely.")

    record = {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "preflight_version": "phase10-offline-preflight-v3",
        "offline_only": True,
        "network_calls": 0,
        "live_model_calls": 0,
        "candidate_frames": cases,
        "offline_fixture_contract": fixture_contract,
        "primary_attempts_before_hosted_run": attempts,
        "authoritative_semantic_store_unchanged": True,
        "captured_cpi_database_sha256_matches_pin": True,
        "captured_cpi_database_sha256": cpi_sha,
        "privacy_gates": {
            "raw_observations_in_hosted_prompts": False,
            "capture_ids_or_private_digests_in_hosted_prompts": False,
            "intermediate_model_rationales_forwarded_between_stages": False,
            "credentials_in_artifacts": False,
            "automatic_publication": False,
            "post_publication_reader_transfer": "requires later user authorization",
        },
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    print(json.dumps(run_preflight(), ensure_ascii=False, indent=2))
