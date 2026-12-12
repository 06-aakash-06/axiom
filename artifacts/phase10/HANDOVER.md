# Phase 10 handover

**Assessment date:** 12 December 2026
**Implementation branch:** `codex/phase10-product-completion`
**Spend:** ₹0
**Scope:** isolated implementation, hosted attempt accounting, captured-data verification, reviewer rehearsal, and product readiness.

> **Latest release-gate status (12 December 2026):** the corrected strict-schema selection request received a Groq HTTP 400 `json_validate_failed` response before producing an application decision. No evidence, claim, human decision or reader followed; the runner stopped after one attempt. See the [release-gate handover](RELEASE_GATE_HANDOVER.md) for the exact diagnosis, final regression and remaining submission blockers. The older result below is preserved as historical evidence.

## Decision and delivered implementation

Phase 10 implements the selected hybrid semantic compiler on the existing graph. A bounded Explorer can select a native-source comparison and request specific evidence. Deterministic code binds native terms, checks relation-specific obligations and evidence applicability, constructs review candidates, and preserves version and provenance. Human review remains the publication authority. A typed independent reader path checks which evidence supports the answer. A separate read-only review surface exposes isolated Phase 10 evidence without changing the authoritative graph.

The implementation also changes catalogue-wide candidate enumeration and survey selection to balance exact native endpoint exposure. The previous policy remains available inside the matched offline comparison for a fair retrospective baseline.

## Evidence and limits

| Capability | Phase 10 evidence | Limit |
|---|---|---|
| CPI factual route | Four real UI-route checks matched official API values against the archived October 2026 release: Oct All India General 6.09% (index 110.05, provisional); Sep General 5.54% (109.49, final); Oct Food and beverages 8.51%; Oct Tamil Nadu General 7.29%. | Offline intent fixtures supplied only typed request proposals; retrieval and verification used production code and the pinned local database. No claim of live model intent parsing. |
| CPI explanation | The actual `/investigation` POST preview-and-confirm route completed Kerala Rural Tomato CPI September-to-October 2026 decomposition. Calculation, independent result replay, and scope/operand replay passed with zero model calls. | Verified arithmetic decomposition is not a causal explanation. Contextual hypotheses were not used as authority. |
| Broad economic discovery | Matched offline comparison on one predeclared Kerala frame. Both variants used 24 descriptor attempts, 12 evaluations, and replayed all 12 results. | Retrospective single-frame selector evidence, not unseen-frame generalization or catalogue-wide coverage. |
| Endpoint exposure | The endpoint-balanced policy raised evaluated unique native endpoints from 14 to 22 and lowered maximum pair exposure from 10 to 2. Attempt exposure fell from 11 to 3. CPI×CPI evaluations rose from 1 to 5; DES×DES fell from 10 to 6; cross-source remained 1. | The policy changed which candidates were eligible under the bounded enumeration order. The comparison does not establish model agency or semantic correctness. |
| Relationship variety | The selected set contained three moderate negative, three moderate positive, two strong positive, and four weak positive results. Sensitivity dispositions included unqualified, short-history consistent, magnitude instability, and unstable. | Descriptive statistics only. The 24-lag budget differed by policy (legacy 32; balanced 24); coefficient magnitude was not the selection objective. |
| Hosted semantic selection | One Groq GPT‑OSS 120B JSON Object Mode inference returned an HTTP response, then failed local application schema validation at `compiler_selection`. | Zero evidence tools, zero decisions, zero claims, zero human approvals, and zero reader attempts. No retry; boundary case not started. Raw response was not retained. Input/output token use and elapsed duration are unknown because the exception receipt omitted usage. The authoritative graph did not change. |
| Reproducibility | A clean local clone completed the documented setup in 30.9 seconds after local restore. All 1,103 raw/processed file hashes and 12 pinned capture entries passed; the isolated 2,161-term projection, app startup, four factual cases, scoped decomposition, and 12/12 discovery replays passed. Cached package artifacts were used. | Data restore and manifest creation were excluded from timing. The raw/processed bundle and 12 sample captures are excluded from Git and unavailable to a fresh external reviewer by default. The setup helper refuses to overwrite its isolated reviewer store. |

The predeclared endpoint-balance gate passed: at least one fewer maximum selected endpoint exposure, at least two additional unique evaluated endpoints, no source-family loss, and replay of all displayed results. Freeze digest: `74998b7ba47fa2345ce6dc03c581b44a70c5c9cad962d372ec8428032f6e92b2`. The result is a bounded discovery-quality improvement, not causal or semantic authority.

## Honest demonstration path

1. Retrieve October All India General CPI and show the native geography, period, release vintage, index, YoY value, and source receipt. Then retrieve the other three reference cases.
2. Use the existing CPI decomposition workflow to explain the movement from its named operands and replay receipt. Keep arithmetic explanation separate from contextual hypotheses.
3. Ask for broad Kerala economic discovery without naming a commodity. Show denominators, endpoint coverage, positive and negative findings, short histories, unstable findings, and independent numerical replay. Do not present correlation as an explanation.
4. Show the isolated candidate/review workspace and the local compiler gate that stopped at invalid selection. State plainly that the human approval and post-approval reader handoff have not been demonstrated. Do not approve a fixture or imply a real review.

The intended model-owned decision and human-approval chain is still unproven. Until an independently valid semantic candidate is produced and actually reviewed, present the deterministic fallback as the working product and the semantic chain as implemented but unqualified.

## Reproduction

See [reviewer setup](REVIEWER_SETUP.md). The clean-checkout path needs Python 3.13.11, Poppler, locked packages, the authorized owner-restored raw and processed bundle, an owner-supplied checksum manifest, and a fresh isolated semantic store. Setup makes no model or official-source requests.

Measured in a clean local clone on 12 December 2026: **30.891 seconds** from the setup helper start through verification and replay. Package wheels/metadata came from the local pip cache; restore and manifest generation were done first and are excluded. No model or official economic-data requests were made. See the [machine-readable setup receipt](reviewer_setup_result.json).

The offline regression command is `python -m pytest -q --ignore=tests/test_references.py` in the Phase 10 environment. The live CPI source result is preserved in the local validation receipt; the public handover records the four matched values without including response bodies or the data bundle.

## Remaining work and freeze

- Keep main and its graph outside this branch. Do not retry the failed model case or spend the remaining allowance without a new explicit authorization and independently re-frozen gates.
- A real human review requires a valid candidate, source evidence and counterexamples, a visible digest/version checkpoint, and an actual reviewer decision. A human-authored or fixture edge cannot stand in for model agency.
- A knowledge-reuse demo requires that real approved edge and a distinct reader run citing its exact path and applicable evidence. Until then, report the gate as incomplete.
- Reviewer availability of the excluded data bundle and report/video production remain owner-controlled. The private submission draft stays under ignored `.axiom/phase10/`.
