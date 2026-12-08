# Axiom — statistical intelligence prototype

Axiom is a local, evidence-aware prototype for answering bounded questions about official Indian price statistics. Its current operational application revision is **5c7cc34a765791a9fc32ba50456edab5b147db9b**, including the Phase 7A scope correction from **1d7ea08c56690cc94b3d3d57a7425ccd52587852**. Phase 8A is a documentation-only pre-review freeze.

## Current source of truth

Use the Phase 8A references for the December 9 design review. They describe the code at the frozen application revision above and supersede conflicting status statements in older handovers. Historical documents and experiments remain unchanged and are linked from the evidence index.

- [Master technical handover](artifacts/phase8a/MASTER_TECHNICAL_HANDOVER.md)
- [Worked execution walkthroughs](artifacts/phase8a/WALKTHROUGHS.md)
- [Evaluation summary](artifacts/phase8a/EVALUATION_SUMMARY.md)
- [December 9 review brief](artifacts/phase8a/REVIEW_BRIEF.md)
- [Demonstration runbook](artifacts/phase8a/DEMO_RUNBOOK.md)
- [Technical defence questions and answers](artifacts/phase8a/TECHNICAL_QA.md)
- [Evidence index](artifacts/phase8a/EVIDENCE_INDEX.md)
- [Canonical diagrams](artifacts/phase8a/diagrams/README.md)
- [Freeze receipt](artifacts/phase8a/FREEZE_RECEIPT.md)

## System in one paragraph

The factual route asks a local model for a structured CPI intent, checks that proposal against the user’s original words and the official catalogue, retrieves frozen observations, replays their source bindings, computes only supported operations, and validates the displayed answer. The intent cross-check shares catalogue and vocabulary assumptions with reconciliation, so it is not a fully independent language parser. The agentic investigation route first requires an explicitly confirmed typed scope, then lets a local model select from deterministic, typed evidence tools; orchestration qualifies, executes, verifies and binds the resulting evidence. The rule-discovery and several ontology-evolution experiments are research or governance support, not autonomous production learning.

## Review and demo

The recommended demo uses the confirmed investigation view and saved traces. A live run requires the already installed local Qwen model, the authorized frozen data bundle, Python 3.13.11 and Poppler. The runbook marks commands that were not executed during Phase 8A. This consolidation made zero inference calls.

## Historical material

Phase 1–7 reports, traces, manifests, negative results, preservation logs and source captures remain in their original locations under docs, research and artifacts. They are historical evidence: their claims describe the code and evaluation available at the time of that phase. For current behavior, use the Phase 8A handover and the source files linked from its evidence index.

## Data and publication

The repository is authorized to remain public. Raw and processed datasets, the local SQLite database, ignored source captures, model weights, environments and local review state are not part of this documentation commit. Exact replay requires the matching authorized bundle described in [repository data policy](docs/repository-data.md). Do not distribute the confidential assignment PDF.
