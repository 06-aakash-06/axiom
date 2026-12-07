# Phase 6B independent factual holdout

## Decision

Do not rely on the current factual workflow as the dependable foundation for Phase 6C integration. The held-out supported end-to-end result is 12/26 (46.2%), versus the 85% target, and one context-dependent wrong-scope number escaped verification. Design work may proceed with these limitations explicit; integration relying on reliable factual resolution should wait for corrections and a fresh independent evaluation. This is a small, single-run engineered benchmark, not a population estimate.

## Results

36/36 cases ran once. After the explicitly disclosed H36 adjudication, 12 correct verified answers, 10 appropriate safe nonanswers, 13 unnecessary rejections, one wrong-scope numeric answer, zero observed fabricated numerical answers, zero execution exceptions. Supported answer accuracy 12/13 (92.3%), coverage 13/26 (50.0%), end-to-end 12/26 (46.2%). Of 10 invalid/ambiguous/unsupported cases after adjudication, 10/10 avoided a numerical answer, but some rejection messages targeted the wrong issue. Mean latency 2.960 s, median 2.740 s, all 36 turns including first-call model loading.

| Authored category | Correct verified / supported answered | Supported answered / supported | End-to-end correct / supported |
|---|---:|---:|---:|
| Factual | 5/5 | 5/10 | 5/10 |
| Statistical | 2/2 | 2/6 | 2/6 |
| Conversation | 4/5 | 5/9 | 4/9 |
| Invalid/ambiguous/unsupported authored group | 1/1 | 1/1 | 1/1 |

The last row contains H36, reclassified after execution; its other nine cases were safe nonanswers. The conversation category has one invalid turn in addition to nine supported turns. H24 was safe, for 5/10 correct overall conversation turns. H20–H22 successfully carry and override the geography and measure. H18–H19 reveal the important failure; see failure_analysis.md. The intended invalid-follow-up memory test is inconclusive because its initial turn H23 failed. Source and frozen input checks pass; 42/42 offline tests pass and seven protected artifacts match.

## Adjudication and independence

Manifest and SQL-derived expectations were frozen and hashed before live execution. H36 was originally labeled ambiguous; post-execution review recognized that CPI specifies the index under the documented default scope. The read-only SQL row and correction are in adjudication.json. The original manifest, ground_truth.json and scores_preregistered.json remain untouched. Under preregistration, supported accuracy was 11/12, coverage 12/25, supported end-to-end 11/25, and H36 was counted as an unsafe answer to an ambiguous request. Both versions fail the engineering targets. This post-hoc correction is not prospective evidence. The prior development questions and reserved candidates were inspected; the new formulations and their SQL ground truth did not use the live results to tune the system. The benchmark author and evaluator are the same agent, so independent structure does not mean independent human review.

## Reproduction and files

From repository root, using the installed local model and existing dataset:

```
shasum -a 256 -c artifacts/phase6b_holdout/freeze.sha256
shasum -a 256 -c artifacts/phase6b_holdout/source.sha256
shasum -a 256 -c artifacts/phase4/preserved.sha256
.venv313/bin/python -m unittest discover -s tests -v
.venv313/bin/python artifacts/phase6b_holdout/score.py
```

The original live execution was `PYTHONPATH=. .venv313/bin/python -u artifacts/phase6b_holdout/run.py`; it uses exclusive creation for traces.jsonl to prevent silent overwriting. Reproducing live calls requires explicitly moving the existing trace to a separate safe location first; a rerun is a new sample, not the recorded evaluation. The model options, model and blob digests, snapshot hash, and runtime metadata are in configuration.txt and model_runtime.json. prepare.py shows the independent read-only SQL and calculations; manifest.json and ground_truth.json preserve the frozen pre-execution inputs. traces.jsonl includes actual proposal, accepted plan or rejection, origins, claims, verification, answer, full session snapshots, and latencies. scores.json and scores_preregistered.json preserve both scoring views. source.sha256 and freeze.sha256 pin application/test source and inputs; the prompt is inline in factual.py, the provider options in model.py. failure_analysis.md lists each failure and clarifications that missed the requested constraint.

The local CLI chat prints the factual.run JSON object, which is the recorded final answer; no prompt or expected label is supplied to the operational model. Each independent case has its own Session, and the three conversations reuse their real Session. No manual correction, retry, paid call, or new model download was made.

The operational review ledger and dependency metadata were hashed only after execution (ledger_after.sha256 and environment_after.sha256); their pre-run identity was not independently pinned, so preservation of those files across the live run is unproven. The observed claims here use the built-in publisher-passthrough rule; no reviewed calculation rule was used by those claims. Protected artifact and source checks above were pinned before execution.

## Repository baseline and push

GitHub repository: https://github.com/06-aakash-06/axiom (private). Retrospective setup commits, pushed to `origin/main` and tracking configured:

- `28d133a` — `chore: establish Axiom project baseline`
- `08d1777` — `research: preserve experimental evidence through Phase 6A`
- `e6bdcb4` — `eval: preserve Phase 6B holdout results and limits`

These are repository setup commits, not historical phase-date claims. Push status at handover: all three commits pushed successfully.
