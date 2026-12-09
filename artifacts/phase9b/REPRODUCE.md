# Reproduce Phase 9B

Run from the repository root on Python 3.13.11 with Poppler's `pdftotext`. Graphviz is needed to regenerate the diagram.

```sh
python3.13 -m venv .venv313
.venv313/bin/python -m pip install -r requirements.lock
```

## Offline replay with pinned sources

Restore the [original CPI bundle](../../docs/repository-data.md) into `data/raw/` and `data/processed/cpi.sqlite`, including the pinned release PDFs and PPAC posted retail PDF. Phase 6A frozen samples are required for replaying the original investigations and for the before inventory. For Phase 9B, restore the file paths named in [pinned-manifest.json](pinned-manifest.json) relative to the repository root. Restore the 127 WPI files named in [wpi-bulk-manifest.json](wpi-bulk-manifest.json) into `data/raw/phase9b/wpi-bulk/`. Use the authorized original bytes for captures that have changed at their source.

```sh
.venv313/bin/python -m scripts.phase9b.data ingest artifacts/phase9b/pinned-manifest.json --root .
.venv313/bin/python -m scripts.phase9b.data ingest artifacts/phase9b/wpi-bulk-manifest.json --root data/raw/phase9b/wpi-bulk
.venv313/bin/python -m scripts.phase9b.audit
.venv313/bin/python -m unittest discover -s tests
```

The default output is the ignored `data/processed/economic.sqlite`. A clean rebuild can use a new path with `scripts.phase9b.data --db /path/to/economic.sqlite ingest ...` and `scripts.phase9b.audit --db /path/to/economic.sqlite`. The audit checks the recorded captures and original local evidence files. The offline fixture tests run with just Python and this checkout.

```sh
.venv313/bin/python -m unittest discover -s tests -p test_economic_phase9b.py
```

## New acquisition

```sh
.venv313/bin/python -m scripts.phase9b.acquire data/raw/phase9b/des-next --dataset kerala_market --dataset kerala_des
.venv313/bin/python -m scripts.phase9b.acquire data/raw/phase9b/wpi-next --dataset wpi --base 2022-23 --years 2025,2026
.venv313/bin/python -m scripts.phase9b.data ingest data/raw/phase9b/des-next/manifest.json
```

The destination directory must be new. The command writes one complete sorted-page manifest after download. For a fresh WPI snapshot, ingest its own manifest with the same method as the DES example. Multiple captures can coexist. The current WPI catalogue, latest data, published dates and revision status can change. Comparison with the original capture requires checking the original manifest. The [DES refresh manifest](des-refresh-manifest.json) documents the separately saved downloads whose hashes matched the original files.

For the agricultural capture, restore the 2024–25 PDF when it is absent locally. The pinned ingest verifies the downloaded bytes.

```sh
mkdir -p research/phase9a/samples
test ! -e research/phase9a/samples/kerala_agricultural_statistics_2024-25.pdf &&
  curl --fail --location https://ecostat.kerala.gov.in/storage/publications/1949.pdf \
    --output research/phase9a/samples/kerala_agricultural_statistics_2024-25.pdf
```

For a current CPI acquisition, follow [CPI source inventory](../../docs/02_data_inventory.md) and the [data policy](../../docs/repository-data.md). Rebuilding from live sources produces a snapshot of the responses then available. Exact publication reference checks require the original pinned bank.

## Query and verify

```sh
.venv313/bin/python -m scripts.phase9b.data datasets
.venv313/bin/python -m scripts.phase9b.data captures wpi
.venv313/bin/python -m scripts.phase9b.data series kerala_market --search 'potato' --limit 5
.venv313/bin/python -m scripts.phase9b.data observe kerala_des --code 'Tomato (Kg.)' --area state_or_ut India Kerala --period 2026-11
.venv313/bin/python -m scripts.phase9b.data coverage kerala_agriculture --code '3:Coconut' --measure yield --area district India Kerala Kannur
.venv313/bin/python -m scripts.phase9b.data observe cpi --code GENERAL --area national India --population Combined --measure index --native-edition Current --period 2026-10 --publication-edition latest:2026-11-12
dot -Tsvg artifacts/phase9b/diagrams/economic-data.dot -o artifacts/phase9b/diagrams/economic-data.svg
```

Commands return JSON with the requested statistical identity and exact numerator and denominator. A request requiring an explicit capture prints a diagnostic and returns a failure code when the capture is ambiguous or unavailable.
