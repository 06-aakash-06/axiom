"""Private, append-only accounting for explicitly bounded hosted attempts."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import uuid


PRIMARY_LIMITS = {
    "open_explorer": 3,
    "boundary_explorer": 3,
    "reader_before": 1,
    "reader_after": 1,
}
PRIMARY_TOTAL_LIMIT = 8
LEDGER_NAME = "attempt_ledger.jsonl"


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _paths(path=None):
    root = Path(path or Path(__file__).resolve().parents[2] / ".axiom" / "phase10")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        root.chmod(0o700)
    except OSError:
        pass
    return root / LEDGER_NAME, root / ".attempt_ledger.lock"


@contextmanager
def _locked(path=None):
    ledger, lock_path = _paths(path)
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield ledger
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


def _read_ledger(ledger):
    if not ledger.exists():
        return []
    records = []
    with ledger.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                value = json.loads(line)
            except json.JSONDecodeError as error:
                raise RuntimeError(f"Private attempt ledger is corrupt at line {line_number}.") from error
            if not isinstance(value, dict) or not isinstance(value.get("attempt_id"), str):
                raise RuntimeError(f"Private attempt ledger has an invalid record at line {line_number}.")
            records.append(value)
    return records


def _append(ledger, record):
    data = (json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
    descriptor = os.open(ledger, os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o600)
    try:
        os.write(descriptor, data.encode("utf-8"))
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    try:
        ledger.chmod(0o600)
    except OSError:
        pass


def _current_attempts(records):
    attempts = {}
    for record in records:
        attempt_id = record["attempt_id"]
        previous = attempts.get(attempt_id)
        if previous is None:
            attempts[attempt_id] = record
            continue
        merged = {**previous, **record}
        # Allocation identity is immutable. Keep the reserved role even if an old
        # terminal record accidentally supplied a stage name in its role field.
        for field in ("campaign", "role", "stage", "run_id"):
            merged[field] = previous[field]
        attempts[attempt_id] = merged
    return attempts


def reserve_attempt(*, role, stage, run_id, path=None):
    """Reserve one non-retryable call before submission; reserved failures still consume a slot."""
    if role not in PRIMARY_LIMITS:
        raise ValueError("Attempt role is outside the authorized primary campaign.")
    if not isinstance(stage, str) or not stage or not isinstance(run_id, str) or not run_id:
        raise ValueError("Attempt stage and run identifier are required.")
    with _locked(path) as ledger:
        current = _current_attempts(_read_ledger(ledger))
        active = [item for item in current.values() if item.get("campaign") == "primary"]
        if len(active) >= PRIMARY_TOTAL_LIMIT:
            raise RuntimeError("The authorized primary hosted attempt allowance is exhausted.")
        role_attempts = [item for item in active if item.get("role") == role]
        if len(role_attempts) >= PRIMARY_LIMITS[role]:
            raise RuntimeError(f"The authorized attempt allowance is exhausted for {role}.")
        attempt_id = "attempt:" + uuid.uuid4().hex
        _append(ledger, {
            "attempt_id": attempt_id,
            "campaign": "primary",
            "role": role,
            "stage": stage,
            "run_id": run_id,
            "status": "reserved",
            "reserved_at_utc": _utc_now(),
        })
        return attempt_id


def finish_attempt(attempt_id, *, status, path=None, **metadata):
    if status not in {"completed", "failed", "skipped"}:
        raise ValueError("Attempt result must be completed, failed or skipped.")
    allowed = {
        "provider_metadata", "input_tokens", "output_tokens", "elapsed_s", "billed_usd",
        "raw_response_sha256", "validation", "error_type", "request_sha256",
        "http_status", "http_outcome", "model_identity", "finish_reason", "reasoning_tokens",
        "validation_error_path", "violated_constraint", "safe_response_shape",
        "private_response_path", "provider_diagnostics",
    }
    if set(metadata) - allowed:
        raise ValueError("Attempt receipt contains fields outside its private allowlist.")
    with _locked(path) as ledger:
        current = _current_attempts(_read_ledger(ledger))
        reserved = current.get(attempt_id)
        if not reserved or reserved.get("status") != "reserved":
            raise RuntimeError("Attempt is unknown or already has a terminal receipt.")
        _append(ledger, {
            "attempt_id": attempt_id,
            "campaign": reserved["campaign"],
            "role": reserved["role"],
            "stage": reserved["stage"],
            "run_id": reserved["run_id"],
            "status": status,
            "finished_at_utc": _utc_now(),
            **metadata,
        })


def snapshot(*, path=None):
    """Return local-only attempt counts with no payloads, IDs or prompt text."""
    with _locked(path) as ledger:
        records = _read_ledger(ledger)
        attempts = _current_attempts(records).values()
    reserved_roles = {}
    terminal_role_mismatches = set()
    for record in records:
        attempt_id = record["attempt_id"]
        if record.get("status") == "reserved":
            reserved_roles[attempt_id] = record.get("role")
        elif (attempt_id in reserved_roles and record.get("role")
              and record["role"] != reserved_roles[attempt_id]):
            terminal_role_mismatches.add(attempt_id)
    counts = {role: 0 for role in PRIMARY_LIMITS}
    statuses = {"reserved": 0, "completed": 0, "failed": 0, "skipped": 0}
    input_tokens = 0
    output_tokens = 0
    attempts_with_missing_usage = 0
    for item in attempts:
        if item.get("campaign") != "primary":
            continue
        counts[item["role"]] += 1
        statuses[item.get("status", "reserved")] += 1
        if type(item.get("input_tokens")) is int and type(item.get("output_tokens")) is int:
            input_tokens += item["input_tokens"]
            output_tokens += item["output_tokens"]
        elif item.get("status") in {"completed", "failed"}:
            attempts_with_missing_usage += 1
    return {
        "primary_attempts_by_role": counts,
        "primary_attempts_total": sum(counts.values()),
        "primary_status_counts": statuses,
        "primary_limit": PRIMARY_TOTAL_LIMIT,
        "legacy_terminal_role_mismatches": len(terminal_role_mismatches),
        "observed_input_tokens": input_tokens,
        "observed_output_tokens": output_tokens,
        "terminal_attempts_with_missing_usage": attempts_with_missing_usage,
        "token_usage_note": "Observed usage only; terminal attempts without provider usage remain unknown.",
        "heldout_allowance_used": 0,
        "heldout_allowance_available_after_gates": 3,
    }
