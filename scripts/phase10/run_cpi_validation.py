"""Run mandatory live CPI checks with response caches isolated to a temporary directory."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tests.test_references import REFERENCE, ReferenceValidation
import src.sources as source_module
from src.releases import RAW as RELEASE_RAW


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "artifacts" / "phase10" / "cpi_reference_validation.json"


def _rows_for(reference, key):
    period, geography, category = key
    year, month = period.split("-")
    return [row for row in reference[period]
            if (row["state"], row["sector"], row["division"]) ==
            (geography, "Combined", category)
            and row["base_year"] == "2024" and row["series"] == "Current"
            and row["year"] == year
            and row["month"] == {"09": "September", "10": "October"}[month]
            and row["group"] is None]


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def run_validation():
    if OUTPUT.exists():
        raise FileExistsError("CPI validation receipt already exists; preserve its vintage.")
    started = datetime.now(timezone.utc)
    previous_raw = source_module.RAW
    with tempfile.TemporaryDirectory(prefix="axiom-phase10-cpi-cache-") as cache_root:
        source_module.RAW = Path(cache_root)
        stream = io.StringIO()
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReferenceValidation)
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    source_module.RAW = previous_raw
    if not result.wasSuccessful():
        raise RuntimeError("Live CPI reference validation failed: " + stream.getvalue())

    checks = []
    for key, expected in REFERENCE.items():
        rows = _rows_for(ReferenceValidation.responses, key)
        if len(rows) != 1:
            raise RuntimeError("Live CPI result did not resolve to one exact native row.")
        live = {"index": str(Decimal(rows[0]["index"])),
                "yoy_inflation_percent": str(Decimal(rows[0]["inflation"]))}
        release_index, release_inflation = ReferenceValidation.release[key]
        if live != {"index": str(expected[0]), "yoy_inflation_percent": str(expected[1])}:
            raise RuntimeError("Live CPI values differ from the assignment reference.")
        checks.append({
            "period": key[0], "geography": key[1], "category": key[2],
            "live_api": live,
            "archived_release": {"index": str(release_index),
                                 "yoy_inflation_percent": str(release_inflation)},
            "matches_assignment_reference": True,
        })

    october_pdf = RELEASE_RAW / "publications" / "october.pdf"
    september_pdf = RELEASE_RAW / "publications" / "september.pdf"
    record = {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "started_at_utc": started.isoformat(timespec="seconds"),
        "finished_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "elapsed_seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 3),
        "validation": "PASS",
        "tests_run": result.testsRun,
        "live_source": "MoSPI eSankhyiki CPI API",
        "archived_release": {
            "publisher": "MoSPI",
            "release_date": "2026-11-12",
            "file": "October 2026 CPI release PDF",
            "october_vintage": "provisional",
            "september_vintage": "final",
            "october_pdf_sha256": _sha256(october_pdf),
            "september_pdf_sha256": _sha256(september_pdf),
        },
        "response_cache_location": "temporary directory, removed after test",
        "repository_data_modified": False,
        "checks": checks,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


if __name__ == "__main__":
    print(json.dumps(run_validation(), ensure_ascii=False, indent=2))
