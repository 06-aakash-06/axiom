"""Private, process-safe inference reservation for the bounded 9D.2B campaign."""
from fcntl import LOCK_EX, LOCK_UN, flock
import json
import os
from pathlib import Path


MAX_EXPERIMENT_CALLS = 10
MAX_RESERVED_OUTPUT_TOKENS = 7680


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


def _read_rows(stream):
    stream.seek(0)
    rows = []
    for line_number, line in enumerate(stream, 1):
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"Private runtime ledger is malformed at line {line_number}.") from error
        if not isinstance(row, dict):
            raise ValueError(f"Private runtime ledger line {line_number} is not an object.")
        rows.append(row)
    return rows


def reserve_runtime_call(path, *, run_id, action, model, output_tokens, prompt_sha256,
                         max_calls=MAX_EXPERIMENT_CALLS, max_tokens=MAX_RESERVED_OUTPUT_TOKENS):
    """Atomically reserve one of ten calls and its generated-token ceiling before I/O."""
    if (not isinstance(run_id, str) or not isinstance(action, str) or not isinstance(model, str)
            or type(output_tokens) is not int or output_tokens < 1
            or not isinstance(prompt_sha256, str) or len(prompt_sha256) != 64
            or type(max_calls) is not int or not 1 <= max_calls <= 100
            or type(max_tokens) is not int or not 180 <= max_tokens <= 18000):
        raise ValueError("Runtime reservation metadata is malformed.")
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as stream:
        os.chmod(path, 0o600)
        flock(stream.fileno(), LOCK_EX)
        try:
            rows = _read_rows(stream)
            reservations = [row for row in rows if row.get("event") == "reserved"]
            spent_tokens = sum(row.get("reserved_output_tokens", 0) for row in reservations)
            if len(reservations) >= max_calls:
                return None, "ten_call_ceiling_reached"
            if spent_tokens + output_tokens > max_tokens:
                return None, "generated_token_ceiling_reached"
            ordinal = len(reservations) + 1
            record = {
                "event": "reserved", "ordinal": ordinal, "run_id": run_id,
                "action": action, "model": model,
                "reserved_output_tokens": output_tokens,
                "cumulative_reserved_output_tokens": spent_tokens + output_tokens,
                "prompt_sha256": prompt_sha256,
            }
            stream.seek(0, os.SEEK_END)
            stream.write(_canonical(record) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            return ordinal, "reserved"
        finally:
            flock(stream.fileno(), LOCK_UN)


def append_runtime_record(path, record):
    """Append a raw local response or failure envelope without exposing its packet."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a+", encoding="utf-8") as stream:
        os.chmod(path, 0o600)
        flock(stream.fileno(), LOCK_EX)
        try:
            _read_rows(stream)
            stream.seek(0, os.SEEK_END)
            stream.write(_canonical(record) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        finally:
            flock(stream.fileno(), LOCK_UN)
