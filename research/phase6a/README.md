# Axiom Phase 6A research bundle

Research date: 2026-12-07. Repository root verified as /Users/aakash/Documents/Intern-2.

This directory contains read-only feasibility work for official complementary economic datasets. It does not add an operational adapter, change application code, update the frozen CPI database, or revise earlier experiments. It includes the six requested reports, a machine-readable source inventory, bounded retrieval scripts, small public response samples, retrieval metadata, and derived calculations.

## Reports

1. 01_source_inventory.md
2. 02_dataset_compatibility.md
3. 03_practical_investigations.md
4. 04_recommended_working_slice.md
5. 05_integration_readiness.md
6. 06_executive_handover.md

inventory.json records the source, coverage, access outcome, sample, compatibility limits and evidence stage. manifest.json records current sample and metadata hashes, URLs, timestamps and HTTP outcomes. Request metadata is in metadata/ and the append-only request log is logs/requests.jsonl.
preservation.json records the initial and final repository status plus protected-artifact hash checks.

## Reproduction

From the repository root, run:

    python3 research/phase6a/analyze_kerala_prices.py
    python3 research/phase6a/analyze_fuel_chain.py
    python3 research/phase6a/build_manifest.py

The analyses use Python's standard library, read the frozen CPI database with SQLite mode=ro, validate public sample hashes, and write derived/kerala_prices_vs_cpi.json and derived/tn_fuel_crude_transport.json. The fuel analysis also invokes the already-installed pdftotext command to read the pre-existing PPAC daily RSP PDF without modifying it.

Bounded acquisition scripts are:

    python3 research/phase6a/probe_sources.py --only kerala_monthly_essential_dataset_download --prefix rerun_
    python3 research/phase6a/probe_mospi_services.py
    python3 research/phase6a/probe_nhb_varieties.py
    python3 research/phase6a/sanitize_nhb_state.py

The source probe supports argparse --help and repeatable --only arguments. The MoSPI script runs its small predefined public API sample set. The NHB script makes the bounded public form queries described in the report; it does not support --help and should not be run casually.

Do not rerun the NHB POST probe against a different date/query and treat it as a reproduction of the saved historical attempt; the ASP.NET state is ephemeral. It made ordinary public form submissions and did not bypass authentication or CAPTCHA. The legacy probe_nhb_forms.py imports requests; requests was unavailable in the checked Python environment, so the bounded standard-library probe_nhb_varieties.py was used for the captured attempts. No dependency was installed.

NHB HTML samples have ephemeral ASP.NET form-state fields redacted, including __VIEWSTATEENCRYPTED. For those files, metadata preserves the pre-redaction response SHA-256 and records the redacted-file SHA-256. Captured tokens are not needed to reproduce the observation that the tested queries returned no records.

## Preservation

The frozen CPI and Phase 2/3 protected hashes are recorded in artifacts/phase4/preserved.sha256. Phase 6A did not write to those files. Verify after the research with:

    shasum -a 256 -c artifacts/phase4/preserved.sha256
    sqlite3 -readonly data/processed/cpi.sqlite 'PRAGMA integrity_check;'

No source outside research/phase6a was intentionally modified. The repository was already an unborn main branch with pre-existing untracked project files; see 06_executive_handover.md for pre/post status.
