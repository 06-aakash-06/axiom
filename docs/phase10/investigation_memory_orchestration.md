# Persistent investigation memory and bounded orchestration

This is a model-free supporting capability around the existing CPI retrieval and verification services. It does not modify the semantic graph or the compact reviewer command.

## Persistent sessions

Run from a checkout with a local CPI snapshot and its source captures:

```sh
python -m scripts.investigation start
python -m scripts.investigation ask <session-id> "What was CPI inflation in Tamil Nadu in October 2026?"
python -m scripts.investigation ask <session-id> "How does it compare with national inflation?"
python -m scripts.investigation show <session-id>
python -m scripts.investigation reset <session-id>
```

For an existing read-only capture in another checkout, pass `--source-root /path/to/checkout` before the command. Set `--store /private/path/investigations.sqlite` to select the writable session database; otherwise each checkout uses its ignored `.axiom/investigations.sqlite`. The store is owner-only. It is separate from the SQLite source snapshot and the review ledger.

Each session retains the user's statements separately from source-verified findings. A finding includes exact native scope, source row or publication, snapshot identity, operands, verification result and selected measure. The active scope changes only after retrieval and independent replay succeeds. Failed or unresolved questions remain in the conversation history. `reset` clears one session's statements, findings and active scope; it leaves other session IDs alone.

The deterministic follow-up resolver supports a same-period comparison with national CPI and a previous-calendar-month lookup. A fully stated query can replace the active geography or period. A geography-only follow-up such as “What about Kerala?” asks for a month or an explicit same-period instruction; it does not inherit the previous period silently. Other linguistic interpretation is not claimed. Direct contribution requests still require the existing reviewed rule and are not inferred by this resolver.

The graph version is explicitly `not_consulted` for this factual route. A conversational statement never becomes economic knowledge by being stored; only independently verified records populate the findings table.

## Parallel task contract

`batch` consumes typed JSON tasks with these kinds:

- `factual_lookup`: independent published CPI observation. It has no dependencies.
- `verified_comparison`: exact percentage-point difference of two `factual_lookup` receipts, with both task IDs in `depends_on` and one explicit geography or population contrast.

The scheduler validates unique IDs, dependency existence and acyclicity, runs independent tasks in bounded thread pools, and verifies every factual record against the same immutable source snapshot. The aggregation task replays both fact receipts, checks matching measure, period, population, vintage and source identity, then computes the difference with exact decimal fractions. It does not write to the graph. Failed dependencies block only their descendants; unrelated verified receipts remain available.

```sh
python -m scripts.investigation batch tasks.json --workers 4 --timeout 10
python -m scripts.investigation batch tasks.json --workers 4 --timeout 10 --compare
```

The second command reports serial and concurrent receipts for the same task graph, including UTC and monotonic start/end times, verification status, elapsed time, overlap pairs and equality of verified outputs. The timeout requests cancellation and signals cooperative workers. A running local SQLite or source-file call cannot be forcibly interrupted mid-call; the implemented workers are read-only and use bounded local operations.

## Validation boundary

The acceptance demonstration used the captured October 2026 release: Tamil Nadu General CPI YoY was 7.29% and All India was 6.09%, both provisional. The system verified each API row and the official release PDF reference before producing the 1.20 percentage-point difference. September Tamil Nadu and Kerala observations were replayed independently. The graph was not consulted.

Concurrency is an execution option, not a speed claim. In the recorded local comparison, two independent successful lookups overlapped and their results matched the serial run, while the complete concurrent graph took longer than the serial graph. Source reads were CPU and disk bound at this small scale.
