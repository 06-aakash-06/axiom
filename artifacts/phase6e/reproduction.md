# Reproduce Phase 6E locally

Run from the repository root using Python 3.13, the original authorized frozen bundle, and Poppler's `pdftotext`. Ollama must already be serving the installed `qwen2.5:7b-instruct-q4_K_M` model locally. The recorded tag resolved to model ID `845dbda0ea48`. The application needs no paid API or new data downloads. [Frozen data policy](../../docs/repository-data.md)

## Preservation and offline suite

```sh
PYTHONPATH=. .venv313/bin/python artifacts/phase6e/check_preservation.py
.venv313/bin/python -m unittest discover -s tests -v
PYTHONPATH=. .venv313/bin/python artifacts/phase6e/coverage.py
.venv313/bin/python artifacts/phase6e/check_traces.py
```

## Investigations

```sh
.venv313/bin/python -m src.axiom.investigation_agent \
  --request artifacts/phase6e/example-request.json
.venv313/bin/python -m src.axiom.investigation_agent \
  --question 'Explain Tomato CPI annual inflation in Kerala (Rural) from 2026-09 to 2026-10 with qualified context.'
```

The second command displays the resolved proposal and waits for literal `YES`. Use a new path with `--save` to retain the local trace, including source locators. The Python API exposes `stage_question`, `stage_override`, `confirm`, and `investigate` for trusted integrations. A saved investigation exit code of 3 signals bounded abstention. Exit code 2 reports invalid input or absent confirmation.

## Live development replay

```sh
shasum -a 256 -c artifacts/phase6e/development-followup.sha256
PYTHONPATH=. .venv313/bin/python artifacts/phase6e/run_live.py \
  artifacts/phase6e/local-followup.jsonl --manifest development-followup.json
```

The runner writes one JSON line per case, refuses to overwrite the supplied output, verifies the manifest hash and prints measurements as each case finishes. Its default full manifest contains all nine cases. Replay outcomes can vary with model runtime, implementation revision and host load. Historical protocol commits are recorded in the handover. The four manifests and their traces are exposed development evidence.

## Design-review diagram

```sh
dot -Tsvg artifacts/phase6e/architecture.dot -o artifacts/phase6e/architecture.svg
dot -Tpng -Gdpi=130 artifacts/phase6e/architecture.dot -o artifacts/phase6e/architecture.png
```
