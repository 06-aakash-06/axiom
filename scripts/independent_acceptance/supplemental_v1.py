#!/usr/bin/env python3
"""Versioned, zero-inference checks for integrated production entry points.

The frozen 40-case benchmark remains unchanged. This adapter records separate
technical checks that its compact runner cannot execute without full captures.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone


REPO = Path(__file__).resolve().parents[2]
PROTOCOL = REPO / "artifacts/economic-mechanisms/protocol.json"
TASKS = [
    {"task_id": "all_india_oct", "kind": "factual_lookup", "plan": {
        "operation": "fact", "period": "2026-10", "geography": "All India",
        "sector": "Combined", "category": "GENERAL", "measure": "yoy"}},
    {"task_id": "tn_oct", "kind": "factual_lookup", "plan": {
        "operation": "fact", "period": "2026-10", "geography": "Tamil Nadu",
        "sector": "Combined", "category": "GENERAL", "measure": "yoy"}},
    {"task_id": "unavailable_control", "kind": "factual_lookup", "plan": {
        "operation": "fact", "period": "2027-12", "geography": "All India",
        "sector": "Combined", "category": "GENERAL", "measure": "yoy"}},
    {"task_id": "verified_gap", "kind": "verified_comparison", "plan": {
        "operation": "comparison", "period": "2026-10", "geography": "Tamil Nadu",
        "sector": "Combined", "category": "GENERAL", "measure": "yoy",
        "comparison_period": "2026-10", "other_geography": "All India"},
     "depends_on": ["tn_oct", "all_india_oct"]},
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run_json(command: list[str], *, cwd: Path, env: dict[str, str], timeout=180) -> dict:
    proc = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True,
                          timeout=timeout, check=False)
    if proc.returncode:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(command)}\n"
                           f"{proc.stdout}\n{proc.stderr}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as error:
        raise RuntimeError(f"Expected JSON from {' '.join(command)}: {proc.stdout[-1600:]}") from error


def public_receipt(value):
    """Remove owner-local paths while retaining source identities and results."""
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if key == "source_root":
                cleaned[key] = "authorized local source root; path omitted"
            elif key == "store" and isinstance(item, str) and item.startswith(("/", "~")):
                cleaned[key] = "isolated local test store; path omitted"
            else:
                cleaned[key] = public_receipt(item)
        return cleaned
    if isinstance(value, list):
        return [public_receipt(item) for item in value]
    return value


def verify_prerequisites(source_root: Path) -> dict:
    protocol = json.loads(PROTOCOL.read_text())
    pins = {
        "data/processed/cpi.sqlite": "21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a",
        "data/processed/economic.sqlite": protocol["captures"]["economic_sqlite_sha256"],
    }
    checks = []
    for relative, expected in pins.items():
        path = source_root / relative
        actual = sha256(path) if path.is_file() else None
        checks.append({"path": relative, "expected_sha256": expected,
                       "actual_sha256": actual, "status": "pass" if actual == expected else "fail"})
    manifest = REPO / "research/phase6a/manifest.json"
    if manifest.is_file():
        entries = json.loads(manifest.read_text()).get("captures", [])
        sample_checks = []
        for entry in entries:
            expected = entry.get("sample_sha256_current")
            if not expected:
                continue
            relative = entry.get("sample_path", "")
            path = source_root / "research/phase6a" / relative
            actual = sha256(path) if path.is_file() else None
            sample_checks.append(actual == expected)
        checks.append({"path": "research/phase6a/samples (manifest-bound files)",
                       "checked": len(sample_checks),
                       "status": "pass" if sample_checks and all(sample_checks) else "fail"})
    else:
        checks.append({"path": "research/phase6a/manifest.json", "status": "fail"})
    failed = [item for item in checks if item["status"] != "pass"]
    if failed:
        raise RuntimeError("Source prerequisites did not match frozen identities: " + json.dumps(failed))
    return {"status": "pass", "checks": checks,
            "source_root": "authorized local full-data capture bundle; path omitted",
            "cpi_capture": protocol["captures"]["cpi"],
            "economic_db_sha256": protocol["captures"]["economic_sqlite_sha256"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True,
                        help="Authorized full capture checkout; data is read-only")
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="New output directory outside protected source data")
    parser.add_argument("--python", type=Path, default=Path(sys.executable),
                        help="Python environment containing the repository dependencies")
    args = parser.parse_args()
    source_root, output = args.source_root.expanduser().resolve(), args.output_dir.expanduser().resolve()
    if output.exists() and any(output.iterdir()):
        parser.error(f"Output directory must be empty: {output}")
    output.mkdir(parents=True, exist_ok=True)
    prerequisites = verify_prerequisites(source_root)
    env = {**os.environ, "AXIOM_DATA_ROOT": str(source_root),
           "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO)}
    # Keep the venv launcher path intact; resolving its symlink can drop venv isolation.
    python = str(args.python.expanduser())

    economic = run_json([python, "-m", "scripts.economic_mechanisms", "--store",
                         str(output / "economic-replay.sqlite")], cwd=REPO, env=env, timeout=240)
    (output / "economic-replay.json").write_text(json.dumps(economic, indent=2, sort_keys=True) + "\n")
    association = economic["association"]
    abnormal = economic["abnormal_movement"]
    accounting_findings = economic.get("accounting", {}).get("findings") or []
    calendar_months = abnormal.get("seasonal_sensitivity", {}).get("evaluated_months", [])
    controls = economic.get("controls", [])
    economic_checks = {
        "complete": economic.get("status") == "complete",
        "association_replayed": association.get("status") == "computed",
        "association_values_match": association.get("paired_changes") == 21
                                   and abs(association.get("pearson", 0) - 0.0454433532705042) < 1e-10
                                   and association.get("replay", {}).get("fully_verified") is True,
        "sensitivity_replayed": association.get("sensitivity", {}).get("status") == "computed",
        "sensitivity_value_match": abs(association.get("sensitivity", {}).get("pearson", 1)
                                       - (-0.03245581907128995)) < 1e-10,
        "abnormal_screen_replayed": abnormal.get("status") == "computed",
        "abnormal_values_match": abnormal.get("baseline", {}).get("usable_changes") == 71
                                 and abnormal.get("scan", {}).get("usable_changes") == 36
                                 and abnormal.get("total_flags") == 0
                                 and sorted(item.get("period") for item in calendar_months if item.get("flagged"))
                                 == ["2020-04", "2020-09", "2021-05"]
                                 and abnormal.get("replay", {}).get("fully_verified") is True,
        "accounting_replayed": economic.get("accounting", {}).get("status") == "complete",
        "accounting_values_match": bool(accounting_findings)
                                   and accounting_findings[0].get("derived_rate_change") == "342725/409293"
                                   and accounting_findings[0].get("current_index_effect") == "950/5053"
                                   and accounting_findings[0].get("prior_year_index_effect") == "265775/409293"
                                   and accounting_findings[0].get("verification") == "scope_and_operands_replayed",
        "graph_unchanged": economic.get("governance", {}).get("authoritative_publications") == 0
                           and economic.get("governance", {}).get("graph_before")
                           == economic.get("governance", {}).get("graph_after"),
        "causal_refusal_and_scope_control": len(controls) == 2
            and controls[0].get("status") == "incompatible_comparison_refused"
            and controls[0].get("comparison_executed") is False
            and controls[1].get("status") == "unsupported_causal_assertion"
            and economic.get("governance", {}).get("review_status") == "analyst_curated_pending_human_review",
    }

    session_store = output / "sessions.sqlite"
    session_id = "supplemental-v1-session"
    prefix = [python, "-m", "scripts.investigation", "--source-root", str(source_root),
              "--store", str(session_store)]
    started = run_json(prefix + ["start", "--session-id", session_id], cwd=REPO, env=env)
    first = run_json(prefix + ["ask", session_id, "What was All India headline inflation in October 2026?"],
                     cwd=REPO, env=env)
    follow = run_json(prefix + ["ask", session_id, "What about the previous month?"], cwd=REPO, env=env)
    clarification = run_json(prefix + ["ask", session_id, "What about Kerala?"], cwd=REPO, env=env)
    shown = run_json(prefix + ["show", session_id], cwd=REPO, env=env)
    (output / "session-replay.json").write_text(json.dumps(public_receipt(
        {"start": started, "first": first, "follow_up": follow,
         "clarification": clarification, "show": shown}), indent=2, sort_keys=True) + "\n")
    session_findings = shown.get("verified_findings", shown.get("findings", []))
    session_checks = {
        "started": started.get("status") == "created",
        "first_fact_verified": first.get("status") == "answered"
                              and first.get("verification", {}).get("verified") is True
                              and first.get("answer", {}).get("published") == "6.090000",
        "follow_up_verified": follow.get("status") == "answered"
                              and follow.get("verification", {}).get("verified") is True
                              and follow.get("answer", {}).get("published") == "5.540000"
                              and follow.get("context_action") == "previous_month",
        "context_change_requests_clarification": clarification.get("status") == "clarification_required",
        "two_verified_findings_retained": len(session_findings) == 2,
        "graph_unconsulted": shown.get("graph_version_consulted", {}).get("status") == "not_consulted"
                             and shown.get("graph_version_consulted", {}).get("version") is None,
    }

    task_file = output / "tasks.json"
    task_file.write_text(json.dumps({"tasks": TASKS}, indent=2) + "\n")
    batch = run_json([python, "-m", "scripts.investigation", "--source-root", str(source_root),
                      "--store", str(session_store), "batch", str(task_file), "--workers", "4", "--compare"],
                     cwd=REPO, env=env, timeout=120)
    (output / "batch-replay.json").write_text(json.dumps(public_receipt(batch), indent=2, sort_keys=True) + "\n")
    parallel = batch.get("parallel", {})
    receipts = parallel.get("receipts", [])
    verified_gap = next((receipt for receipt in receipts if receipt.get("task_id") == "verified_gap"), {})
    unavailable = next((receipt for receipt in receipts if receipt.get("task_id") == "unavailable_control"), {})
    batch_checks = {
        "serial_parallel_verified_outputs_match": batch.get("same_verified_outputs") is True,
        "partial_failure_reported": parallel.get("status") == "partial",
        "overlap_observed": bool(parallel.get("overlap_pairs")),
        "read_only_graph": parallel.get("authoritative_graph_writes") == 0,
        "verified_comparison_present": verified_gap.get("status") == "succeeded"
                                      and verified_gap.get("verified") is True,
        "aggregation_matches_exact_pp": verified_gap.get("output", {}).get("verification", {}).get("exact_difference")
                                        == "1.200000"
                                        and verified_gap.get("output", {}).get("record", {}).get("result", {}).get("first_minus_second")
                                        == "1.200000",
        "unavailable_task_preserved_as_failure": unavailable.get("status") == "failed"
                                                and unavailable.get("verified") is False,
    }

    economic_observed = {
        "aligned_monthly_changes": association.get("paired_changes"),
        "pearson_r": association.get("pearson"),
        "leave_one_month_out_r": association.get("sensitivity", {}).get("pearson"),
        "abnormal_primary_flags": abnormal.get("total_flags"),
        "calendar_sensitivity_flagged_months": [item.get("period") for item in
            abnormal.get("seasonal_sensitivity", {}).get("flags", []) if item.get("flagged")],
        "transport_yoy_change_pp_fraction": (economic.get("accounting", {}).get("findings") or [{}])[0].get("derived_rate_change"),
    }
    sections = {"source_prerequisites": prerequisites, "economic_checks": economic_checks,
                "economic_observed": economic_observed,
                "persistent_session_checks": session_checks, "orchestration_checks": batch_checks}
    passed = all(item.get("status") == "pass" for item in [prerequisites]) and all(
        all(value is True for value in checks.values())
        for checks in (economic_checks, session_checks, batch_checks))
    results = {"adapter": "supplemental-acceptance-v1", "status": "pass" if passed else "fail",
               "adapter_sha256": sha256(Path(__file__)),
               "frozen_baseline_modified": False, "product_model_calls": 0, "paid_services": 0,
               "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
               "repository_head": subprocess.check_output(
                   ["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip(),
               "sections": sections,
               "limits": ["Technical entry-point checks; not a universal correctness result.",
                          "Frozen blocked statuses and two retrospective model failures are unchanged.",
                          "Concurrent execution is evidenced by overlap; no speedup claim is made."]}
    results = public_receipt(results)
    (output / "results.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    print(json.dumps(results, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
