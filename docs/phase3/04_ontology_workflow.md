# 04 Ontology workflow

Axiom extends the Phase 2 rule identity and retains the earlier overlay. The official rule specs carry input and output concepts, series, periods, precision assumptions, applicability predicates, publication evidence, and counterexample and supersession links. The lightweight graph includes CPI category IDs and parent relationships from SQLite, rule concepts, source evidence, and recorded review events.

## Human review

Use the local owner account and a private ledger. For a prepared proposal, inspect the candidate, its earlier version, evidence and witness IDs. The command prints a full proposal digest. An explicit decision with that digest and a written reason appends a hash-chained event. Approving a replacement changes the active rule for that operation. Rejecting a pending proposal leaves the active rule in place. Restore can reactivate a previously approved version; approval history remains visible. Changing a staged proposal under an existing version is rejected.

```sh
. .venv313/bin/activate
python -m src.axiom.cli review
python -m src.axiom.cli review axiom:cpi-rate-reconciliation@3
# After human review, substitute the printed digest and the review rationale.
python -m src.axiom.cli decide axiom:cpi-rate-reconciliation@3 approve --confirm DIGEST --note "Review rationale"
```

The normal ledger contains pending proposals only. The automated demo uses a separate sandbox namespace with simulated decisions. A sandbox ledger fails normal operational lookup. The operating system account owns the local review boundary; a multi-user deployment would need authenticated identities and a separately protected audit store. The local hash chain detects inconsistent edits and is not a signature from an external authority.

## Runtime effect

V2 refuses Back reconciliation. V3 uses the evidence-backed Back precision and admits supported linked-period requests. Both versions leave published values intact. The April and May 2020 linked rates remain retrievable as official facts, with arithmetic reconciliation held back because the legacy rate comparator is unavailable. After restoring V2, the same Back reconciliation request abstains again. Approval mode, version and decision event travel with every governed claim. A replay under a different active decision fails.

[Generated proposals](../../artifacts/phase3/proposals.json) · [Approval and runtime demo](../../artifacts/phase3/demo/results.json) · [Phase 2 overlay](../../artifacts/phase2/ontology_overlay.json)
