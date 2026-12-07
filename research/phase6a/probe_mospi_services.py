#!/usr/bin/env python3
"""Bounded, credential-free probes of public MoSPI ISP and SPPI APIs."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import re
import subprocess
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
BASE = "https://api.mospi.gov.in"
MAX_BYTES = 2 * 1024 * 1024
QUERIES = [
    ("mospi_isp_filters_2024_25", "/api/isp/getISPFilter", {"base_year": "2024-25", "frequency_code": 2}),
    ("mospi_isp_2026_sep_oct", "/api/isp/getISPRecords", {"base_year": "2024-25", "frequency_code": 2, "year": "2026-27", "month_code": "6,7", "limit": 50, "page": 1}),
    ("mospi_sppi_rail_freight_filters", "/api/sppi/get-filters", {"sppi_code": 8}),
    ("mospi_sppi_rail_freight_2026_q1", "/api/sppi/get-records", {"sppi_code": 8, "financial_year": "2026-27", "quarter_code": 1, "limit": 50, "page": 1}),
    ("mospi_sppi_rail_freight_2025_q2", "/api/sppi/get-records", {"sppi_code": 8, "financial_year": "2025-26", "quarter_code": 2, "limit": 50, "page": 1}),
]


def run(name, path, params):
    url = f"{BASE}{path}?{urlencode(params, doseq=True)}"
    meta = {"name": name, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "method": "GET", "source_url": f"{BASE}{path}", "request_url": url,
            "credential_state": "No credentials or API key supplied",
            "tls_verification": "Default urllib certificate validation enabled",
            "timeout_seconds": 20, "response_byte_limit": MAX_BYTES}
    command = ["curl", "--silent", "--show-error", "--max-time", "20",
               "--max-filesize", str(MAX_BYTES), "--user-agent",
               "AxiomPhase6AResearch/1.0 (public statistics feasibility)",
               "--header", "Accept: application/json", "--dump-header", "-", url,
               "--write-out", "\nAXIOM_STATUS=%{http_code}\nAXIOM_URL=%{url_effective}\nAXIOM_TYPE=%{content_type}\n"]
    result = subprocess.run(command, capture_output=True, check=False)
    raw = result.stdout
    marker = b"\nAXIOM_STATUS="
    at = raw.rfind(marker)
    if result.returncode != 0 or at < 0:
        meta.update({"capture": "failed", "curl_exit_code": result.returncode,
                     "error": result.stderr.decode("utf-8", "replace").strip()})
        save(meta, None)
        return meta
    prefix, trailer = raw[:at], raw[at + len(marker):].decode("utf-8", "replace")
    header_end = prefix.find(b"\r\n\r\n")
    if header_end < 0:
        header_end = prefix.find(b"\n\n")
        sep = 2
    else:
        sep = 4
    header_text = prefix[:header_end].decode("iso-8859-1", "replace") if header_end >= 0 else ""
    body = prefix[header_end + sep:] if header_end >= 0 else prefix
    fields = dict(re.findall(r"(?m)^AXIOM_(STATUS|URL|TYPE)=(.*)$", "AXIOM_STATUS=" + trailer))
    status = int(fields.get("STATUS", "0"))
    selected = {}
    for line in header_text.splitlines()[1:]:
        if ":" in line:
            key, value = line.split(":", 1)
            if key.lower() in {"date", "etag", "last-modified", "retry-after"}:
                selected[key] = value.strip()
    meta.update({"http_status": status, "final_url": fields.get("URL", url),
                 "content_type": fields.get("TYPE"), "selected_headers": selected,
                 "response_bytes": len(body), "sha256": sha256(body).hexdigest()})
    if len(body) > MAX_BYTES:
        meta["capture"] = "aborted at response byte limit"
        save(meta, None)
        return meta
    suffix = ".json" if "json" in (meta["content_type"] or "").lower() else ".txt"
    sample = ROOT / "samples" / f"{name}{suffix}"
    sample.write_bytes(body)
    meta.update({"capture": "complete", "sample_path": str(sample.relative_to(ROOT))})
    save(meta, body)
    return meta


def save(meta, body):
    (ROOT / "metadata" / f"{meta['name']}.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
    with (ROOT / "logs" / "requests.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(meta, ensure_ascii=False) + "\n")
    parsed = None
    if body:
        try:
            parsed = json.loads(body.decode("utf-8", "replace"))
        except json.JSONDecodeError:
            parsed = body[:300].decode("utf-8", "replace")
    print(json.dumps({"name": meta["name"], "status": meta.get("http_status"),
                      "capture": meta.get("capture"), "bytes": meta.get("response_bytes"),
                      "body_preview": parsed if isinstance(parsed, dict) else str(parsed)[:350]}, ensure_ascii=False))


if __name__ == "__main__":
    for query in QUERIES:
        run(*query)
