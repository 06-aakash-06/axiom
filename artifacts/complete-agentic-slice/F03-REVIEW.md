# Supplemental review of compact-gate finding F03

The frozen compact scanner compares the candidate with protected fallback `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271` and excludes changed PDF files by extension. The two required public submission PDFs therefore trigger the policy finding when their bytes change. The scanner, frozen expectations and exit behavior were not weakened. The separately recorded compact acceptance JSON is an earlier receipt; the owner handover records the final candidate rerun.

## Exact current assets

| Public release asset | Git blob SHA-1 | SHA-256 | Bytes | Pages |
|---|---|---|---:|---:|
| `artifacts/submission/Axiom-Evaluation-Report.pdf` | `8662c595186432d4c44e6ab984c8dfa2051505cf` | `ca5db8d9d2c3c0efe0c23b019657734f58ea167177a5eb7bcb5e032c4e55e150` | 69,597 | 3 |
| `artifacts/submission/Axiom-Pitch.pdf` | `ab2bfd97002093ae298263d7b0113a0d1edce69e` | `1bdeaccacaa5137b168cf240c970209d6f8c11e0cee699668b0eac95ceca95a8` | 66,655 | 8 |

## Separate content review

For these exact bytes, I checked PDF metadata, extracted text and URL annotations with the unchanged `SECRET_PATTERNS` from `scripts/independent_acceptance/runner.py`. The results were zero credential-pattern matches, zero embedded files and no JavaScript. The PDFs contain the report and pitch, derived results, code/document references and presentation instructions; they do not embed source captures or the original assignment PDF.

This content check is separate from the scanner and does not make F03 pass. It addresses only the two listed assets.

Recheck from the repository root after a clean setup:

```sh
python3.13 - <<'PY'
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from scripts.independent_acceptance.runner import SECRET_PATTERNS

expected = {
    "Axiom-Evaluation-Report.pdf": "ca5db8d9d2c3c0efe0c23b019657734f58ea167177a5eb7bcb5e032c4e55e150",
    "Axiom-Pitch.pdf": "1bdeaccacaa5137b168cf240c970209d6f8c11e0cee699668b0eac95ceca95a8",
}
for name, digest in expected.items():
    path = Path("artifacts/submission") / name
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == digest
    text = check_output(["pdftotext", "-layout", str(path), "-"])
    links = check_output(["pdfinfo", "-url", str(path)])
    assert not check_output(["pdfinfo", "-js", str(path)]).strip()
    assert check_output(["pdfdetach", "-list", str(path)]).strip() == b"0 embedded files"
    assert not any(p.search(part) for part in (raw, text, links) for p in SECRET_PATTERNS)
    print(name, "supplemental content review passed")
PY
```
