# Axiom independent acceptance benchmark v1

## Purpose and scope

This is a small, portable acceptance suite for the protected Axiom submission and later completed revisions. It tests the submission's documented compact reviewer path, source-bound CPI retrieval, selected deterministic contracts, graph replay and governance boundary. It does not modify product code or claim that a deterministic contract test establishes live-model accuracy.

The suite contains 40 cases. Each case has one primary category and one requirement source in `cases.json`. The source classes are deliberately separate:

- `written_assignment`: explicit assignment requirements and must-pass checks.
- `reviewer_feedback`: independent audit concerns or follow-up evidence requests; these are not retroactively treated as assignment requirements.
- `optional_platform_capability`: assignment bonus or platform extension.
- `independent_benchmark_scope`: cases the current evaluation request explicitly requires, not requirements claimed to be in the original assignment.

No 85% target is used. The earlier 85% figure was an internal semantic target, not an assignment threshold. The benchmark does not convert software-test passes into semantic-model passes.

## Freeze and expected outcomes

`cases.json` was defined before the protected baseline run. The initial commit records the exact benchmark and protocol; `freeze.json` records their SHA-256 digests, the protected submission identity, normative source fingerprints and protected-source fingerprints. Runner startup refuses to score if the frozen benchmark assets or pinned public-input manifest differ.

Expected values and outcomes come from: (1) the assignment PDF's four published CPI reference pairs and release note; (2) exact native labels/codes/values in a pinned MoSPI API capture; (3) release and data-source hashes in the protected public-input manifest; (4) Decimal arithmetic over official published values; (5) typed application contracts; and (6) explicit adjudication rules in the case record. No expected answer is derived from an Axiom-generated answer. Prior model outputs are consulted only in two separately labelled retrospective cases, after defining the acceptance criterion as a supported typed decision or evidence-backed claim.

The internship PDF is not copied into Git. Its filename and SHA-256 are recorded in `freeze.json`; the PDF is a local, restricted source. Likewise, downloaded source captures, model records, databases, credentials, private stores and virtual environments are not committed.

## Statuses and scoring

Each case is exactly one of:

- `pass`: the frozen expected outcome was directly observed.
- `fail`: an executed case contradicted its frozen expected outcome.
- `blocked`: a required source, dataset or independent human decision was unavailable.
- `not_executed`: the case was not run, including live-model work prohibited by the zero-inference limit.
- `not_applicable`: the case falls outside the selected assignment track; it is reported, never counted as a success.

For every category, report all status counts and `PASS / applicable baseline cases`; only `not_applicable` cases are excluded from this denominator. Also report execution coverage `(PASS + FAIL) / applicable baseline cases`. Blocked and not executed cases stay in the denominator and never count as successful. The two historic model cases are excluded from the protected-submission baseline denominator and shown in a separate retrospective table. A broad semantic-accuracy percentage is not reported.

`deterministic_contract_test` cases exercise code with scripted/offline providers. They establish behavior of the software interface and guard, not whether a live model selects a good tool, produces an entailed explanation, or generalizes. The current run performs zero product-model calls, no hosted/paid inference, no model downloads and no human publication decisions.

## Executable procedure

Use Python 3.13.11 and Poppler as required by the submission. The runner invokes the submission's compact reviewer setup, places its virtual environment outside the checkout, and keeps downloaded inputs/database files in the isolated worktree's ignored data directories:

```sh
AXIOM_REVIEWER_VENV=/tmp/axiom-acceptance-reviewer \
  python3.13 scripts/independent_acceptance/runner.py \
  --repo-root "$PWD" \
  --output artifacts/independent_acceptance/baseline.json
```

The runner's setup phase invokes the submission's documented, model-free reviewer script. It checks five pinned public inputs, replays the four mandatory CPI pairs against the archive and matching API captures, builds the compact local database, and replays the frozen PPAC path. The evaluation phase checks frozen hashes, rechecks exact native rows and production lookup results, verifies the recorded graph/approval replay, executes a focused set of existing deterministic contract tests, assigns blocked/not-executed statuses to capabilities that cannot be established with the available evidence, and writes structured results.

The output file is an observation record. A `pass` for reference retrieval means those scoped values and bindings replayed on the pinned inputs. It does not mean every possible CPI query is correct. A historical replay proves the export is internally bound to its evidence; it does not recreate the private review event or a new reader run.

## Baseline interpretation limits

- Numerical and provenance checks have small, explicit denominators and pinned source windows.
- Agentic cases marked `pass` use scripted providers and test orchestration contracts only. Live selection quality remains `not_executed`.
- Association, sensitivity and abnormal-movement cases are `blocked` when the authorized full time-series restore is absent. Two observations are not an association study.
- Causal interpretation, citation entailment and human review require independent semantic adjudication. Structural validator success cannot answer those questions.
- Incremental model usefulness on the protected submission is `not_executed`. Earlier Phase 9C.2 and Phase 10 outcomes are retrospective only and are not fresh held-out evaluation.
- The benchmark branch uses only a narrow credential-pattern scan for its outgoing files; the result is not a repository-history or full secret audit.

## Later cross-branch procedure

Run only after each feature branch is complete and pushed. Do not tune the frozen cases or expected outcomes from feature-branch answers. Use the benchmark checkout as the read-only harness and one clean target worktree per candidate:

```sh
git -C "$BENCHMARK_ROOT" fetch origin
git -C "$BENCHMARK_ROOT" worktree add "$TARGET" origin/codex/axiom-semantic-completion
AXIOM_REVIEWER_VENV=/tmp/axiom-reviewer-semantic python3.13 \
  "$BENCHMARK_ROOT/scripts/independent_acceptance/runner.py" \
  --repo-root "$TARGET" --baseline "$BENCHMARK_ROOT/artifacts/independent_acceptance/baseline.json" \
  --output /tmp/axiom-semantic-acceptance.json --assert-no-regression
```

Repeat with separate `TARGET`, venv and output paths for `codex/axiom-economic-mechanisms` and `codex/axiom-memory-orchestration`. Keep every candidate worktree isolated. The runner compares all protected-baseline `PASS` cases and fails the gate if any regress. For the new work, use the frozen semantic/statistical/context cases and only promote them from blocked/not executed after the needed source capture, model evidence and independent human adjudication exist. A scripted test may establish a new deterministic contract but cannot satisfy fresh-model or meaning/entailment cases.

## Final integration quality gate

An integration is acceptable only if all of these checks are satisfied and the evidence is retained per candidate SHA:

1. All protected-baseline `PASS` cases still pass, including the eight assignment index/rate values, pinned-source fingerprints, typed scope checks, graph/approval replay, and compact reviewer route.
2. Each newly claimed capability passes its independently frozen expectation; blocked and unexecuted capabilities stay explicitly open.
3. The README compact reviewer path works from a clean checkout in under 900 seconds, makes no model calls, and does not create new human decisions.
4. No new answer gains unsupported semantic or causal authority; exploratory association, abnormality and mechanism outputs remain scoped and qualified.
5. Publisher-level sourcing, exact native binding, observation/page locators, capture hashes, edition/vintage and graph version remain replayable.
6. No excluded raw dataset, private store, model weight, environment, cache, local credential or assignment PDF appears in a commit.
7. Changed files and history are reviewed before push. Do not merge a candidate or alter the protected release as part of this benchmark.

The frozen inventory, executable runner and structured baseline are the only benchmark deliverables. Historical reports referenced by cases remain historical evidence; they are not rewritten or presented as new experiments.
