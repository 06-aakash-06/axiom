# Supplemental review of compact gate F03

The unchanged frozen scanner reports F03 as failed. Its comparison base is protected fallback `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271`. The scanner excludes every changed PDF by extension before inspecting its contents. The definitive release revised two public submission PDFs relative to the fallback. They were inherited byte for byte by the UI, historical experiment and this slice. The repeated compact run with its report written outside the checkout lists these two excluded assets, zero credential candidates and zero protected-source fingerprint mismatches. An initial invocation placed its report under the ignored `.axiom` directory and the scanner also classified that generated path. The outside-output rerun isolated the inherited result. The frozen code, expectations and exit status are preserved. [Frozen runner](../../scripts/independent_acceptance/runner.py) · [Compact result](compact-acceptance.json) · [Prior experiment result](../final-agentic-workflow/compact-regression.json)

| Public release asset | Git blob SHA-1 | File SHA-256 | Size | Pages |
| --- | --- | --- | ---: | ---: |
| `artifacts/submission/Axiom-Evaluation-Report.pdf` | `d3cf3c36d0ecc8b491e06518f88e52a2b7d36d05` | `41caecdb5be761bd0c837aec65957e26ae033f93894781333c2d73938e1e64c6` | 62,975 B | 3 |
| `artifacts/submission/Axiom-Pitch.pdf` | `66f0bf40c9c996719e4afad4d560a356656d39b4` | `14f9e6df4c24faf64b4be781345d42b8a7713643f4f936e21d4ccd056e2a711c` | 62,116 B | 8 |

The files are generated report and presentation deliverables with tracked LaTeX sources. I reviewed the extracted text and link annotations. The content consists of architecture descriptions, derived evaluation results and instructions. Links in the report point to nearby tracked documents. The files contain no attached source captures or assignment document. Poppler found zero embedded files and no JavaScript in either. The frozen credential patterns produced zero hits across the raw PDF bytes, extracted text and annotations. The two flagged files are inherited public submission assets. This supplemental check found zero credential-pattern matches and zero embedded files. It is scoped to these exact blobs and does not alter F03. [Report source](../submission/source/evaluation_report.tex) · [Deck source](../submission/source/pitch.tex)

Run the supplemental check from the repository root with Python 3.13 and Poppler. It uses the frozen patterns without changing scanner behavior.

```sh
python3.13 - <<'PY'
from hashlib import sha256
from pathlib import Path
from subprocess import check_output
from scripts.independent_acceptance.runner import SECRET_PATTERNS

release_hashes = {
    "Axiom-Evaluation-Report.pdf": "41caecdb5be761bd0c837aec65957e26ae033f93894781333c2d73938e1e64c6",
    "Axiom-Pitch.pdf": "14f9e6df4c24faf64b4be781345d42b8a7713643f4f936e21d4ccd056e2a711c",
}
for name, expected in release_hashes.items():
    path = Path("artifacts/submission") / name
    raw = path.read_bytes()
    assert sha256(raw).hexdigest() == expected
    blob = check_output(["git", "hash-object", str(path)]).strip()
    for ref in ("b80fa6d", "38bf6a1", "f61ac2c", "HEAD"):
        assert check_output(["git", "rev-parse", f"{ref}:{path}"]).strip() == blob
    text = check_output(["pdftotext", "-layout", str(path), "-"])
    links = check_output(["pdfinfo", "-url", str(path)])
    assert not check_output(["pdfinfo", "-js", str(path)]).strip()
    assert check_output(["pdfdetach", "-list", str(path)]).strip() == b"0 embedded files"
    for content in (raw, text, links):
        assert not any(pattern.search(content) for pattern in SECRET_PATTERNS)
    print(blob.decode(), name)
PY
```
