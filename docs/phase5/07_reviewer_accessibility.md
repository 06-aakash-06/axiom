# 07 Reviewer accessibility and reproducibility

## The submission reproducibility risk

The repository currently `.gitignore`s `data/raw/*`, `data/processed/*`, `.venv*/`, and `.axiom/`. A reviewer cloning the GitHub repository receives code, tests, docs, and `artifacts/` (~10 MB), **not** `data/processed/cpi.sqlite` (278 MB) or `data/raw/` (117 MB). Running `README.md` commands without the frozen data bundle will fail immediately on `cpi.sqlite` or `data/raw/publications/`.

## Measured inventory and disk requirements

| Component | Path | Size on disk | Required for offline demo & 35 tests? |
|---|---|---:|---|
| Fact store | `data/processed/cpi.sqlite` | 278 MB | Yes |
| Raw API JSON pages (`.json.gz` + `.http.json`) | `data/raw/cpi/` | 47 MB | Yes (source digest & row replay in `verifier.py`) |
| Official PDFs/HTML & weights | `data/raw/publications/` | 68 MB | Yes for CPI release PDFs, `methodology.pdf`, `weights.xlsx`, `rbi_pass_through.html`, `ppac_october.pdf` (note: ~28 MB are auxiliary external PDFs/HTML like `ppac_old_reckoner.pdf` 14 MB and `sppi_methods.pdf` 5.8 MB) |
| Metadata, coverage, validation cache | `data/raw/{metadata,coverage.json,validation,...}` | 1.9 MB | Yes (`test_references.py` offline cache & `prepare.py`) |
| Virtual environment | `.venv313/` (8 locked packages) | 22 MB | Yes |
| Local Ollama models (optional) | Ollama store (`qwen2.5:7b-instruct-q4_K_M`, `llama3.2:3b`) | 4.7 GB / 2.0 GB | **No** — offline deterministic demo & all 35 tests require zero models and zero network |
| **Compressed frozen data archive** | `tar -czf` of `cpi.sqlite` + `data/raw/` essentials | **~160 MB** (`167,413,760` bytes) | Transferable single archive |

## Environment, path, and OS audit

- **Hardcoded paths:** Inspected `src/`, `scripts/`, and `tests/`. Zero hardcoded `/Users/` or `/tmp/` paths exist; all modules derive `ROOT = Path(__file__).resolve().parents[2]`.
- **Python compatibility:** Locked to `Python 3.13.11` (`pyproject.toml` requires `>=3.13,<3.14`). Only 3 direct packages (`requests==2.32.5`, `pypdf==6.10.2`, `openpyxl==3.1.5`) and 5 transitive dependencies in `requirements.lock`.
- **Poppler binary dependency:** `src/releases.py` invokes `pdftotext -layout` via `subprocess`. Tested with Poppler `25.06.0`. Missing `pdftotext` breaks `test_references.py`, `verifier.py` edition replay, and `scripts/prepare.py`.
- **POSIX OS assumptions:** `src/axiom/registry.py` and `src/axiom/impact.py` import `fcntl` (`flock`), `pwd` (`getpwuid`), and check `os.getuid()`, `os.O_NOFOLLOW`, and `0o077` permissions. **Native Windows Python will raise `ModuleNotFoundError: No module named 'fcntl'`**. Reviewers on Windows must use **WSL2 (Ubuntu)** or a **Linux Docker container**.
- **Fresh acquisition trap (`scripts/acquire.py`):** Re-running `scripts/acquire.py` + `scripts/prepare.py` downloads live MoSPI pages (hundreds of paginated requests, several minutes, ~0.7 GB workspace budget). Crucially, **after the December 14, 2026 November CPI release or any upstream revision**, fresh acquisition produces a *different* `cpi.sqlite` SHA-256 digest, which will fail `artifacts/phase4/preserved.sha256` and `snapshot_sha256` checks in `proposals.json` and `claims.jsonl`.

## Clean isolated setup test (measured)

On 5 December 2026, we copied the repository (excluding `.venv313`, `.axiom`, `.git`) into a clean `/tmp/axiom-repro-test` directory, created a fresh `.venv`, installed `requirements.lock`, ran all 35 tests, and ran the 6-route UI smoke test:

| Step | Measured time |
|---|---:|
| Workspace + data copy (`395 MB`) | `2.59 s` |
| `python3.13 -m venv` + `pip install -r requirements.lock` | `4.06 s` |
| `python -m unittest discover -s tests -v` (35/35 OK) | `18.54 s` |
| `python -m scripts.phase4.smoke` (6/6 HTTP 200 OK) | `1.55 s` |
| **Total clean setup + full verification** | **`26.73 s`** |

*(On a fresh machine without local pip wheel cache, downloading the 8 pure-Python wheels plus fetching a ~160 MB authorized data bundle typically adds 1–3 minutes, comfortably within the 15-minute assignment requirement.)*

## Source distribution & recommended setup architecture for December 14

1. **Do NOT commit `cpi.sqlite` or `data/raw/` into Git** (both exceed GitHub's 100 MB single-file limit and raise third-party redistribution questions).
2. **Copyright & attribution check:** MoSPI classifies published aggregated CPI under Category A open reuse with attribution and accuracy conditions (`mospi.gov.in/CopyrightPolicy`), while excluding third-party copyrighted material (such as external bulletins or reports). Do not claim blanket redistribution rights for non-MoSPI files (e.g., RBI HTML / PPAC PDFs).
3. **Recommended two-route reviewer setup:**
   - **Route 1 — Authorized frozen snapshot bundle (Default for grading):** Provide evaluators with an authorized, checksummed `axiom-dec4-snapshot.tar.gz` (~160 MB) via the submission link / private release asset containing `data/processed/cpi.sqlite` and `data/raw/` (or a script `scripts/fetch_snapshot.sh` if hosted at an authorized URL), plus a one-command setup script that checks `python3.13`, `pdftotext`, installs `requirements.lock`, verifies `preserved.sha256`, runs `unittest`, and starts `local_ui --sandbox`.
   - **Route 2 — Model-free & offline by default:** Keep deterministic planning (`local_ui --sandbox`, `scripts.phase4.demo`, `unittest`) as the primary reviewer path. Document live eSankhyiki (`MOSPI_LIVE_VALIDATION=1`) and local Ollama (`--model qwen2.5:7b-instruct-q4_K_M`) strictly as optional extras.
   - **Route 3 — Fresh acquisition in separate workspace:** Document that running `scripts/acquire.py` + `scripts/prepare.py` constructs a *new* dated snapshot and should never overwrite the frozen December 4 snapshot.
