"""Verify the supported local reviewer environment without inference or writes."""
import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from threading import Thread
from urllib.request import urlopen

from src.axiom.local_ui import make_server
from src.axiom.registry import DEFAULT, Registry
from src.axiom.semantic_store import latest_projection, reader


ROOT = Path(__file__).resolve().parents[2]
CPI_DATABASE = ROOT / "data" / "processed" / "cpi.sqlite"
ECONOMIC_DATABASE = ROOT / "data" / "processed" / "economic.sqlite"
SEMANTIC_STORE = ROOT / ".axiom" / "semantic.sqlite"
CPI_DATABASE_SHA256 = "21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a"
DEPENDENCY_LOCK = ROOT / "requirements.lock"
CAPTURE_MANIFEST = ROOT / "artifacts" / "phase9b" / "pinned-manifest.json"


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_sqlite(path, required_tables):
    if not Path(path).is_file():
        return {"status": "missing", "path": str(Path(path).relative_to(ROOT))}
    db = sqlite3.connect(f"file:{Path(path).resolve()}?mode=ro", uri=True)
    try:
        integrity = db.execute("PRAGMA quick_check").fetchone()[0]
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
    finally:
        db.close()
    missing = sorted(set(required_tables) - tables)
    return {
        "status": "pass" if integrity == "ok" and not missing else "fail",
        "path": str(Path(path).relative_to(ROOT)),
        "integrity": integrity,
        "missing_tables": missing,
    }


def _check_capture_manifest():
    if not CAPTURE_MANIFEST.is_file():
        return {"status": "missing", "manifest": str(CAPTURE_MANIFEST.relative_to(ROOT))}
    manifest = json.loads(CAPTURE_MANIFEST.read_text(encoding="utf-8"))
    rows = []
    for item in manifest.get("captures", ()):
        relative = Path(item["path"])
        if relative.is_absolute() or ".." in relative.parts:
            rows.append({"path": str(relative), "status": "unsafe_manifest_path"})
            continue
        path = ROOT / relative
        if not path.is_file():
            rows.append({"path": str(relative), "status": "missing"})
            continue
        actual = _sha256(path)
        rows.append({
            "path": str(relative),
            "status": "pass" if actual == item["sha256"] else "hash_mismatch",
        })
    failed = sum(item["status"] != "pass" for item in rows)
    return {
        "status": "pass" if rows and not failed else "fail",
        "manifest": str(CAPTURE_MANIFEST.relative_to(ROOT)),
        "entries": len(rows), "failed": failed,
        "failed_paths": [row["path"] for row in rows if row["status"] != "pass"][:10],
    }


def _required_bundle_paths():
    required = set()
    for root in (ROOT / "data" / "raw", ROOT / "data" / "processed"):
        if not root.is_dir():
            return None
        for item in root.rglob("*"):
            if item.is_symlink():
                raise ValueError("Restored bundle contains a symbolic link.")
            if item.is_file():
                required.add(item.relative_to(ROOT).as_posix())
    return required


def _check_bundle_manifest(path, expected_manifest_sha256=None):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        return {"status": "missing", "path": str(Path(path))}
    if not isinstance(expected_manifest_sha256, str) or not re.fullmatch(
            r"[0-9a-fA-F]{64}", expected_manifest_sha256):
        return {"status": "blocked", "reason": "trusted manifest SHA-256 was not supplied"}
    manifest_sha256 = _sha256(path)
    if manifest_sha256.casefold() != expected_manifest_sha256.casefold():
        return {"status": "blocked", "reason": "manifest digest does not match trusted owner digest",
                "manifest_sha256": manifest_sha256}
    base = ROOT.resolve()
    checked = []
    seen = set()
    for raw_line in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        pieces = line.split(None, 1)
        if len(pieces) != 2 or not re.fullmatch(r"[0-9a-fA-F]{64}", pieces[0]):
            checked.append({"path": "", "status": "invalid_manifest_line"})
            continue
        expected, relative_text = pieces
        relative_text = relative_text.lstrip("* ")
        relative = Path(relative_text)
        normalized = relative.as_posix()
        if normalized in seen:
            checked.append({"path": normalized, "status": "duplicate_manifest_path"})
            continue
        seen.add(normalized)
        target = ROOT / relative
        try:
            resolved = target.resolve(strict=True)
            resolved.relative_to(base)
        except (OSError, ValueError):
            checked.append({"path": relative_text, "status": "missing_or_outside_repository"})
            continue
        if relative.is_absolute() or ".." in relative.parts or not resolved.is_file():
            checked.append({"path": relative_text, "status": "invalid_manifest_path"})
            continue
        actual = _sha256(resolved)
        checked.append({"path": normalized,
                        "status": "pass" if actual.casefold() == expected.casefold() else "hash_mismatch"})
    groups = {
        "data/raw": sum(row["status"] == "pass" and row["path"].startswith("data/raw/") for row in checked),
        "data/processed": sum(row["status"] == "pass" and row["path"].startswith("data/processed/") for row in checked),
    }
    failures = sum(row["status"] != "pass" for row in checked)
    expected_paths = _required_bundle_paths()
    manifest_paths = {row["path"] for row in checked if row["path"]}
    exact_coverage = (bool(expected_paths) and manifest_paths == expected_paths
                      and len(manifest_paths) == len(checked))
    complete = bool(checked) and not failures and all(groups.values()) and exact_coverage
    return {
        "status": "pass" if complete else "fail",
        "path": Path(path).name,
        "entries": len(checked), "failed": failures,
        "entries_by_required_area": groups,
        "required_file_count": len(expected_paths or ()),
        "exact_required_file_coverage": exact_coverage,
        "manifest_sha256": manifest_sha256,
        "failed_paths": [row["path"] for row in checked if row["status"] != "pass"][:10],
        "missing_paths": sorted((expected_paths or set()) - manifest_paths)[:10],
        "unlisted_paths": sorted(manifest_paths - (expected_paths or set()))[:10],
    }


def _check_locked_dependencies():
    checks = []
    for line in DEPENDENCY_LOCK.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, expected = line.split("==", 1)
        try:
            actual = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            actual = None
        checks.append({"package": name, "expected": expected, "actual": actual,
                       "status": "pass" if actual == expected else "fail"})
    return {"status": "pass" if checks and all(row["status"] == "pass" for row in checks)
            else "fail", "packages": checks}


def _check_poppler():
    import shutil
    executable = shutil.which("pdftotext")
    if not executable:
        return {"status": "missing", "required_for": "archived PDF replay and extraction"}
    result = subprocess.run([executable, "-v"], capture_output=True, text=True, timeout=5)
    version = (result.stderr or result.stdout).splitlines()[0] if (result.stderr or result.stdout) else "unknown"
    return {"status": "pass" if result.returncode == 0 else "fail", "version": version}


def _check_ui_startup():
    server = make_server(Registry(DEFAULT), 0)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        with urlopen(f"http://127.0.0.1:{server.server_address[1]}/", timeout=5) as response:
            body = response.read().decode("utf-8", "replace")
            ok = response.status == 200 and "Ask Axiom" in body
        return {"status": "pass" if ok else "fail", "route": "/", "http_status": 200}
    except Exception as error:
        return {"status": "fail", "error_type": type(error).__name__}
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=5)


def run(mode, bundle_manifest=None, semantic_store=SEMANTIC_STORE,
        bundle_manifest_sha256=None,
        allow_unprojected_semantic=False):
    version = sys.version.split()[0]
    output = {
        "schema_version": 1,
        "mode": mode,
        "python": {"actual": version, "required": "3.13.11",
                   "status": "pass" if version == "3.13.11" else "fail"},
        "locked_dependencies": _check_locked_dependencies(),
        "poppler": _check_poppler(),
        "application_startup": _check_ui_startup(),
        "network_calls": 0,
        "model_calls": 0,
        "local_inference_required": False,
        "hosted_inference_required": False,
    }
    if mode in {"full", "numerical"}:
        cpi = _check_sqlite(CPI_DATABASE, ("observation", "release_observation", "issue"))
        if cpi.get("status") == "pass":
            cpi["sha256"] = _sha256(CPI_DATABASE)
            cpi["status"] = "pass" if cpi["sha256"] == CPI_DATABASE_SHA256 else "hash_mismatch"
        output["frozen_cpi_database"] = cpi
        output["economic_database"] = _check_sqlite(
            ECONOMIC_DATABASE, ("series", "observation", "capture", "artifact"),
        )
    if mode == "full":
        output["captured_source_manifest"] = _check_capture_manifest()
        semantic_store = Path(semantic_store)
        if not semantic_store.is_absolute():
            semantic_store = ROOT / semantic_store
        if semantic_store.is_file():
            projection = latest_projection(semantic_store)
            with reader(semantic_store) as db:
                term_count = (db.execute(
                    "SELECT count(*) FROM source_term WHERE projection_id=?",
                    (projection["id"],),
                ).fetchone()[0] if projection else 0)
            output["semantic_projection"] = {
                "status": "pass" if projection and term_count else "fail",
                "path": str(semantic_store.relative_to(ROOT)),
                "projection_id": projection["id"] if projection else None,
                "native_term_count": term_count,
            }
        else:
            output["semantic_projection"] = {
                "status": "not_built",
                "next_command": ".venv/bin/python -m src.axiom.semantic_cli project",
            }
        raw = ROOT / "data" / "raw"
        output["raw_bundle_presence"] = {
            "status": "pass" if (raw / "release_archive.json").is_file()
            and (raw / "publications").is_dir() else "missing",
            "bundle_sha256_manifest": (
                _check_bundle_manifest(bundle_manifest, bundle_manifest_sha256) if bundle_manifest else
                {"status": "missing", "next_step": "provide the authorized owner's SHA-256 bundle manifest"}
            ),
        }
    required = [output["python"], output["locked_dependencies"], output["application_startup"]]
    if mode == "full" and output["poppler"]["status"] != "pass":
        required.append(output["poppler"])
    if mode in {"full", "numerical"}:
        required.extend((output["frozen_cpi_database"], output["economic_database"]))
    if mode == "full":
        required.append(output["captured_source_manifest"])
        required.append(output["raw_bundle_presence"])
        required.append(output["raw_bundle_presence"]["bundle_sha256_manifest"])
        if ("semantic_projection" in output and not (
                allow_unprojected_semantic
                and output["semantic_projection"]["status"] == "not_built")):
            required.append(output["semantic_projection"])
    output["status"] = "pass" if all(item["status"] == "pass" for item in required) else "blocked"
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("full", "numerical", "fixture"), default="full")
    parser.add_argument("--bundle-manifest", type=Path,
                        help="owner-supplied sha256sum manifest for restored raw and processed data")
    parser.add_argument("--bundle-manifest-sha256", required=False,
                        help="trusted out-of-band SHA-256 digest of the original owner manifest")
    parser.add_argument("--semantic-store", type=Path, default=SEMANTIC_STORE,
                        help="isolated semantic store to inspect in full-data mode")
    parser.add_argument("--allow-unprojected-semantic", action="store_true",
                        help="validate all restored inputs before building the semantic projection")
    args = parser.parse_args()
    result = run(args.mode, args.bundle_manifest, args.semantic_store,
                 bundle_manifest_sha256=args.bundle_manifest_sha256,
                 allow_unprojected_semantic=args.allow_unprojected_semantic)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
