# Reviewer setup

## Compact public-source route

Requirements are Python 3.13, Poppler (`pdftotext`), a network connection for locked Python packages and the publisher endpoints, and a fresh checkout. No account, API key, paid service, model download or owner archive is required for this route.

```sh
scripts/compact_reviewer.sh
AXIOM_SEMANTIC_STORE=.axiom/compact-reviewer/semantic.sqlite \
  .venv-reviewer/bin/python -m src.axiom.local_ui --port 8765
```

Use Structured CPI lookup at [localhost:8765](http://127.0.0.1:8765). Choose geography, Combined population, category, month, and index or annual inflation. Select **As issued through 12 November 2026** for the historical reference. Choose **Latest captured API snapshot** to replay an available pinned API observation. For September select the final value and use October provisional for October. Then open Semantic Studio, preview the fuel source case, and confirm the zero-call evidence workflow.

The setup obtains five official files directly from MoSPI and PPAC, verifies each pinned byte count and SHA-256, builds an isolated small CPI database, projects the source terms and replays the required observations against the release and each available byte-verified API page. The pin list contains independently verified publisher URLs and digests. The pinned release and PPAC PDF matched the earlier archived captures exactly. Earlier API reference pages matched by byte. The fuel API query binds the native petrol and diesel items for September 2026 and contains two returned rows. A changed API response is rejected and disclosed. The associated reference continues to replay against the immutable as-issued release. A missing fuel API capture disables exact bound fuel scope in the compact mode. To test the two-PDF fallback explicitly, use `scripts/compact_reviewer.sh --archive-only` in a fresh checkout. The compact tool refuses to replace a full CPI database.

- Source payload: 3,963,249 bytes across five files. The publisher files are transferred individually. No separate compressed bundle was built.
- Publisher pin list SHA-256: `63a5ebc327669533fbda1091ae4be92e83bbf4d5173b9dc1fc34608d2d6b8caa`.
- Measured on 12 December 2026: 8.56 seconds elapsed in a fresh local checkout, with pip cache disabled. A second fresh checkout measured 8.09 seconds on the committed implementation. Source acquisition, dependency installation, CPI database assembly and replay were included. Existing Python and Poppler installations, Git clone time, and browser exercises were outside the timer.
- Exact scope: base-2024 national and Tamil Nadu reference values, the compact fuel item API scope, the captured PPAC retail fuel table and the methodology passages. The full Kerala/WPI discovery and CPI decomposition require the authorized full captured-data restore.

For a local live semantic trial, install Ollama and start its loopback service with a supported model already installed. Ministral 3 8B Instruct Q4_K_M is the tested model. Confirm a live mode in Semantic Studio only after its scope and inference ceiling are displayed. The evidence workspace works with Ollama stopped.

## Full reviewer route

The [Phase 10 restore guide](../phase10/REVIEWER_SETUP.md) specifies the authorized full bundle, out-of-band trusted original manifest digest, and pinned capture inventory. The preliminary local manifest is not an original trust anchor. The full reviewer's transfer size and current cold restore time remain unverified. The compact public-source results do not establish the timing or distribution rights of the full restore.
