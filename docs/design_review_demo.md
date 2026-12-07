# December 7 walkthrough

Allow about five minutes. Run from the repository root in the locked Python environment. The offline route uses only frozen data. It creates isolated sandbox review records.

```sh
python -m scripts.phase4.demo
python -m src.axiom.local_ui --sandbox
```

1. Open **Discovery laboratory**. Expand the re-executed formula trace and inspect rejected hypotheses and the held-out check. Show the January 2022 published 6.01% rate outside the original envelope and inside the revised one. Compare the partial answer under V2 and the replayed V3 reconciliation.
2. Open **Knowledge registry**. The sandbox ledger shows the proposal, simulated approval and restore. The active version after the walkthrough is V2. Operational approvals are made only by the authorised reviewer using the separate CLI workflow.
3. Under **Ask Axiom**, ask “Compare Tamil Nadu and All India headline inflation for October 2026 and show which divisions account for the gap.” Show the 1.20 percentage-point headline difference, Food and beverages contribution to the gap of approximately 0.572224 points and the rounding residual. This is an accounting decomposition. The answer includes the sources and independent replay of the 25 component claims and aggregate.
4. Open **Impact analysis**. Under rule change, show that the linked claim has lost current support, still replays historically, and the Current-series claim revalidates unchanged. Switch to publication revision. Compare the 4.82% as-issued claim with the tracked claim that revalidates to 4.83%.
5. Ask “Could higher crude oil prices affect headline inflation?” Show the mechanism path and the missing exposure, freight-price and identification evidence that prevent an event-specific estimate.

CLI fallback:

```sh
python -m src.axiom.platform --sandbox ask 'Compare Tamil Nadu and All India headline inflation for October 2026 and show which divisions account for the gap.' --save /tmp/axiom-gap.json --brief
python -m src.axiom.platform --sandbox verify /tmp/axiom-gap.json --mode both
python -m src.axiom.platform --sandbox impact artifacts/phase4/demo-rule-event.json
python -m src.axiom.platform --sandbox impact artifacts/phase4/demo-publication-event.json
python -m src.axiom.platform --sandbox ask 'Could higher crude oil prices affect headline inflation?' --brief
```

If the UI or a model is unavailable, use the deterministic CLI or the saved `artifacts/phase4/impact_demo.json`. The model comparison is already captured, with live and deterministic outcomes reported separately.
