#!/usr/bin/env python3
"""Create a normalized manifest of captured Phase 6A samples and metadata."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
METADATA = ROOT / "metadata"


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def locate_sample(meta, stem):
    value = meta.get("sample_path")
    if value:
        candidate = ROOT / value
        if candidate.is_file():
            return candidate
    for suffix in (".csv", ".json", ".html", ".txt", ".pdf"):
        candidate = SAMPLES / (stem + suffix)
        if candidate.is_file():
            return candidate
    return None


def main():
    captures = []
    for sidecar in sorted(METADATA.glob("*.json")):
        try:
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(meta, dict):
            # Separate NHB aggregate result files are lists, not request sidecars.
            continue
        sample = locate_sample(meta, sidecar.stem)
        captures.append({
            "name": meta.get("name", sidecar.stem),
            "official_source_url": meta.get("source_url") or meta.get("request_url") or meta.get("final_url"),
            "request_url": meta.get("request_url"),
            "final_url": meta.get("final_url"),
            "retrieved_at_utc": meta.get("requested_at_utc") or meta.get("retrieved_at_utc"),
            "method": meta.get("method"),
            "http_status": meta.get("http_status"),
            "content_type": meta.get("content_type"),
            "response_bytes": meta.get("response_bytes"),
            "response_sha256_before_redaction": meta.get("response_sha256_before_redaction") or meta.get("sha256"),
            "sample_path": str(sample.relative_to(ROOT)) if sample else meta.get("sample_path"),
            "sample_sha256_current": file_hash(sample) if sample else None,
            "redacted_sha256_in_sidecar": meta.get("redacted_sha256"),
            "metadata_path": str(sidecar.relative_to(ROOT)),
            "metadata_sha256": file_hash(sidecar),
            "capture": meta.get("capture"),
            "error": meta.get("error"),
            "redaction": meta.get("redaction"),
        })
    output = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "research_root": str(ROOT),
        "capture_count": len(captures),
        "captures": captures,
    }
    destination = ROOT / "manifest.json"
    destination.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(destination), "capture_count": len(captures)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
