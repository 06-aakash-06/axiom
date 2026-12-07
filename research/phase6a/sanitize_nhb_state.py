#!/usr/bin/env python3
"""Redact ephemeral ASP.NET hidden form state from captured NHB HTML samples."""
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parent
SAMPLES = ROOT / "samples"
METADATA = ROOT / "metadata"
STATE_NAMES = {
    "__VIEWSTATE",
    "__VIEWSTATEGENERATOR",
    "__EVENTVALIDATION",
    "__VIEWSTATEENCRYPTED",
}
INPUT_TAG = re.compile(r"<input\b[^>]*>", re.IGNORECASE)
NAME_ATTR = re.compile(r"""\bname\s*=\s*(["'])(.*?)\1""", re.IGNORECASE)
VALUE_ATTR = re.compile(r"""(\bvalue\s*=\s*)(["'])(.*?)\2""", re.IGNORECASE | re.DOTALL)


def digest(data):
    return sha256(data).hexdigest()


def redact(html):
    replaced = []
    def clean_tag(match):
        tag = match.group(0)
        name = NAME_ATTR.search(tag)
        if not name or name.group(2) not in STATE_NAMES:
            return tag
        value = VALUE_ATTR.search(tag)
        if not value or value.group(3) == "[REDACTED]":
            return tag
        replaced.append(name.group(2))
        quote = value.group(2)
        replacement = value.group(1) + quote + "[REDACTED]" + quote
        return tag[:value.start()] + replacement + tag[value.end():]
    return INPUT_TAG.sub(clean_tag, html), replaced


def main():
    updated = []
    for sample in sorted(SAMPLES.glob("nhb*.html")):
        original = sample.read_bytes()
        text = original.decode("utf-8", errors="replace")
        clean, fields = redact(text)
        clean_bytes = clean.encode("utf-8")
        if clean_bytes == original:
            continue
        sample.write_bytes(clean_bytes)
        sidecar = METADATA / f"{sample.stem}.json"
        if sidecar.exists():
            meta = json.loads(sidecar.read_text(encoding="utf-8"))
            response_hash = (
                meta.get("response_sha256_before_redaction")
                or meta.get("sha256")
                or meta.get("redacted_sha256")
            )
            meta["response_sha256_before_redaction"] = response_hash
            meta["sha256"] = digest(clean_bytes)
            meta["redacted_sha256"] = digest(clean_bytes)
            meta["redaction"] = {
                "fields": sorted(set(fields)),
                "replacement_count": len(fields),
                "reason": "ephemeral ASP.NET hidden form state removed from stored sample",
            }
            sidecar.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")
        updated.append({"sample": sample.name, "fields_redacted": len(fields)})
    print(json.dumps({"updated_sample_count": len(updated), "updated": updated}, ensure_ascii=False))


if __name__ == "__main__":
    main()
