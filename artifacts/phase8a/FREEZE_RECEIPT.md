# AXIOM — Phase 8A freeze receipt

## Revision and scope

- **Starting revision:** `5c7cc34a765791a9fc32ba50456edab5b147db9b` (`main`, matched `origin/main` before work).
- **Final application revision:** `5c7cc34a765791a9fc32ba50456edab5b147db9b`. No application source, tests, scripts, configuration, dataset, or rule-ledger files changed.
- **Final repository revision:** the documentation-only Git commit that contains this receipt. Its full SHA is recorded in the final handover and verified against `origin/main`.
- **Files changed:**
  - `README.md`
  - `artifacts/phase8a/MASTER_TECHNICAL_HANDOVER.md`
  - `artifacts/phase8a/EVALUATION_SUMMARY.md`
  - `artifacts/phase8a/WALKTHROUGHS.md`
  - `artifacts/phase8a/REVIEW_BRIEF.md`
  - `artifacts/phase8a/DEMO_RUNBOOK.md`
  - `artifacts/phase8a/TECHNICAL_QA.md`
  - `artifacts/phase8a/EVIDENCE_INDEX.md`
  - `artifacts/phase8a/FREEZE_RECEIPT.md`
  - `artifacts/phase8a/diagrams/README.md`
  - `artifacts/phase8a/diagrams/01-system-architecture.dot` and `.svg`
  - `artifacts/phase8a/diagrams/02-factual-request.dot` and `.svg`
  - `artifacts/phase8a/diagrams/03-agentic-investigation.dot` and `.svg`
  - `artifacts/phase8a/diagrams/04-semantic-graph.dot` and `.svg`
  - `artifacts/phase8a/diagrams/05-rule-governance.dot` and `.svg`
  - `artifacts/phase8a/diagrams/06-verification-boundaries.dot` and `.svg`

## Validation results

- **Offline suite:** `PYTHONPATH=. .venv313/bin/python -m unittest discover -s tests -v` — **98 tests passed**, exit status 0. No model provider was invoked.
- **Historical preservation:** the current Phase 7A preservation checker passed with the Phase 8A documentation paths excluded from its tracked-source comparison. It verified protected historical hashes, including 314/314 baseline source/evidence entries, 967/967 baseline data entries, 5/5 environment entries, 234 Phase 6A capture/sidecar hashes, 2/2 Phase 6C source captures, the Phase 4 and Phase 6B/6B1/6B2 frozen groups, and six byte-identical Phase 6D exports.
- **SQLite:** read-only `PRAGMA quick_check` returned `ok`.
- **Documentation links:** all internal Markdown links resolve after the receipt is present.
- **Diagrams:** all six DOT sources regenerate byte-identical SVGs with Graphviz.
- **Application source unchanged:** `git diff` from the starting revision is empty for `src/`, `tests/`, `scripts/`, `data/`, `research/` and `AGENTS.md`; historical artifacts are unchanged outside `artifacts/phase8a/`.
- **Production model configuration unchanged:** `src/discovery/model.py` SHA-256 remains `e4237267c980525067494c2942cc74001b19cb89cdfc5060c53c4c875c4a47a4`.
- **Dataset and local rule state unchanged:** before/after the offline suite, the CPI database SHA-256 remained `21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a`; all 967 raw files (120,060,161 bytes) retained manifest SHA-256 `652547e81ab293d27630d60200aadbe3c029887333d7327077d829c5d5b76d16`; the local `.axiom` review state retained manifest SHA-256 `059a2f43d6c8e6f488ad55209abcba0113c7a8ce8d388b7ba01aee20abdf1987`.
- **Public-content review:** outgoing files contain only the current README and Phase 8A documentation/diagrams. No credential patterns were detected; no raw dataset, source capture, model weight, local environment, rule ledger or confidential assignment PDF is included.
- **Runtime inference calls during Phase 8A:** **zero**.
- **Publication status:** the documentation-only commit was pushed normally to `origin/main`; the final remote head was verified against the local revision.

## Remaining acceptance gap

Full independent factual acceptance remains outstanding. The latest matched Phase 7A baseline was Qwen 20/39 and Llama 14/39 supported correctness. Corrected saved-proposal replay (Qwen 39/39; Llama 31/39) is not fresh model evaluation. Corrected Qwen live regression was 17/17 on a targeted subset, while fresh scope confirmation was 3/4 because the requested Rice PDS observation was unavailable. The earlier Phase 6B2 confirmation also failed its 85% threshold at 13/17 and preserved a wrong-measure provisional-edition answer. No model promotion occurred.

## Freeze recommendation

Maintain the development freeze through the December 9 design review. Use the current code revision, this handover, the documented demo procedure and saved traces to understand and defend the design. The review brief records the decisions still requiring reviewer input. No new implementation phase or model experiment is part of this consolidation.

## Canonical handover

- [Master technical handover](MASTER_TECHNICAL_HANDOVER.md)
- [Canonical architecture diagrams](diagrams/README.md)
- [Worked execution walkthroughs](WALKTHROUGHS.md)
- [Evaluation summary](EVALUATION_SUMMARY.md)
- [December 9 review brief](REVIEW_BRIEF.md)
- [Demonstration runbook](DEMO_RUNBOOK.md)
- [Technical defence questions and answers](TECHNICAL_QA.md)
- [Evidence index](EVIDENCE_INDEX.md)
