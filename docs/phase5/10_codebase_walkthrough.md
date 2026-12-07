# 10 Codebase walkthrough

This walkthrough maps every major source file, class, function, and execution call path in the working repository (`src/`, `scripts/`, `tests/`).

## 1. Module map

### Data acquisition & fact store (`src/` & `scripts/`)

| File | Key symbols & line ranges | Role |
|---|---|---|
| [src/sources.py](file:///Users/aakash/Documents/Intern-2/src/sources.py) | `fetch` (L46–76), `get_json` (L79–80), `cpi` (L83–84), `level` (L87–91), `paginated` (L94–114) | Byte-verified HTTP acquisition, gzip caching, and `.http.json` provenance sidecars under `data/raw/`. |
| [src/releases.py](file:///Users/aakash/Documents/Intern-2/src/releases.py) | `RELEASES` (L10–21), `layout_pages` (L26–29), `key_statistics` (L32–41), `vintages` (L44–82), `references_from_pdf` (L85–88) | Runs `pdftotext -layout` on Feb–Oct 2026 press releases (and HTML parse for June) to extract provisional/final rows and Annexures I & III. |
| [scripts/prepare.py](file:///Users/aakash/Documents/Intern-2/scripts/prepare.py) | `SCHEMA` (L14–70), `centi` (L73–79), `process` (L86–211) | Builds `data/processed/cpi.sqlite` with exact integer hundredths (`index_centi`, `yoy_centi`), `weight_text`, `release_observation`, `source_page`, and the `cpi` view. |

### Discovery & applicability engine (`src/discovery/`)

| File | Key symbols & line ranges | Role |
|---|---|---|
| [src/discovery/fixtures.py](file:///Users/aakash/Documents/Intern-2/src/discovery/fixtures.py) | `Case` (L20–29), `connect` (L45–46), `official` (L65–116), `synthetic` (L119–133), `freeze` (L136–154), `verify` (L157–164), `load` (L167–174) | Read-only SQLite connection (`?mode=ro&immutable=1`) and SHA-256 frozen dev/test splits (`artifacts/phase2/fixtures/`). |
| [src/discovery/expressions.py](file:///Users/aakash/Documents/Intern-2/src/discovery/expressions.py) | `Interval` (L13–23), `Expr` (L33–40), `parse` (L43–50), `infer` (L53–73), `arithmetic` (L76–92), `meets` (L95–109), `execute` (L112–159) | Bounded typed expression AST (`scalar`/`vector`/`boolean`), interval arithmetic for rounding envelopes, and guard checks. |
| [src/discovery/grammar.py](file:///Users/aakash/Documents/Intern-2/src/discovery/grammar.py) | `Candidate` (L9–13), `make` (L16–45), `generate` (L52–58) | Generates tiered candidate formulas across lags `(1,2,3,4,6,9,12)` and hierarchy reductions. |
| [src/discovery/search.py](file:///Users/aakash/Documents/Intern-2/src/discovery/search.py) | `Search` (L13–23), `assess` (L26–39), `validate` (L42–56), `select` (L59–74), `race` (L77–142), `exhaustive` (L145–154) | Counterexample-guided search loop (`targeted` vs `random`) with tier expansion (`refine`). |
| [src/discovery/ontology.py](file:///Users/aakash/Documents/Intern-2/src/discovery/ontology.py) | `legacy_cases` (L32–46), `revision_example` (L49–64), `boundary_test` (L67–147), `build_overlay` (L150–228) | Detects the Back-series precision contradiction, tests 8 applicability cases, and builds `ontology_overlay.json`. |
| [src/discovery/model.py](file:///Users/aakash/Documents/Intern-2/src/discovery/model.py) | `ModelCall` (L16–21), `Ollama` (L28–43), `context` (L56–75), `collect` (L78–98) | Loopback-only (`127.0.0.1:11434`) Ollama adapter with JSON-schema enforcement. |

### Integrated intelligence platform (`src/axiom/`)

| File | Key symbols & line ranges | Role |
|---|---|---|
| [src/axiom/scope.py](file:///Users/aakash/Documents/Intern-2/src/axiom/scope.py) | `GUARDS` (L8–16), `Policy` (L24–51), `interval` (L54–58), `assess` (L61–79), `score` (L82–101), `candidates` (L104–113), `learn` (L122–146), `adjudicate` (L153–164), `test_repair` (L167–180) | Applicability policy learner: diagnoses rounding vs guard vs missing-operand failures, scores repairs, and powers both discovery and runtime `yoy` gating. |
| [src/axiom/registry.py](file:///Users/aakash/Documents/Intern-2/src/axiom/registry.py) | `fingerprint` (L23–24), `validate_spec` (L31–52), `Registry` (L55–174: `read`, `stage`, `decide`, `historical`, `resolve`) | Append-only, POSIX-locked (`fcntl`), hash-chained JSONL rule ledger (`.axiom/reviews.jsonl` or `--sandbox`). |
| [src/axiom/data.py](file:///Users/aakash/Documents/Intern-2/src/axiom/data.py) | `Plan` (L21–67), `shift` (L70–73), `catalogue` (L77–80), `interpret` (L91–157), `inputs` (L199–256), `checked_bytes` (L259–268) | Typed query `Plan` validator, deterministic Phase 3 `interpret()`, read-only SQLite operand fetcher `inputs()`, and SHA-256 raw file verifier `checked_bytes()`. |
| [src/axiom/contracts.py](file:///Users/aakash/Documents/Intern-2/src/axiom/contracts.py) | `snapshot_digest` (L13–15), `metadata` (L18–58) | Derives runtime compatibility checks directly from retrieved SQLite source operands and checks `snapshot_sha256`. |
| [src/axiom/runtime.py](file:///Users/aakash/Documents/Intern-2/src/axiom/runtime.py) | `rule_info` (L30–37), `division_pair` (L53–69), `compute` (L72–100), `execute_plan` (L112–122) | Deterministic statistical arithmetic (`Decimal`), weight closure checks, `Policy` invocation, and schema-v2 evidence record construction. |
| [src/axiom/verifier.py](file:///Users/aakash/Documents/Intern-2/src/axiom/verifier.py) | `raw_check` (L28–55), `group_contribution` (L58–78), `independently_calculate` (L81–111), `verify_record` (L114–177), `verify_composition` (L180–226) | Independent replay using `fractions.Fraction`, raw `.json.gz`/PDF checks (`raw_check`), rule/approval checks (`current` vs `historical`), and 25-claim decomposition verification. |
| [src/axiom/capabilities.py](file:///Users/aakash/Documents/Intern-2/src/axiom/capabilities.py) | `Capability` (L8–15), `TOOLS` (L18–51), `describe` (L54–70) | Capability directory combining static tool contracts with live `Registry.resolve()` blockers. |
| [src/axiom/graph.py](file:///Users/aakash/Documents/Intern-2/src/axiom/graph.py) | `traverse` (L9–36), `rule_graph` (L39–63) | BFS over the RBI/PPAC crude-oil mechanism graph and on-demand rule/evidence/COICOP lineage projection. |
| [src/axiom/planner.py](file:///Users/aakash/Documents/Intern-2/src/axiom/planner.py) | `understand` (L40–168), `execute` (L180–274), `run` (L277–338) | Phase 4 lexical resolver, capability menu generator, deterministic or bounded-LLM (`budget=3`) execution loop, and multi-step `partition_gap` orchestrator. |
| [src/axiom/impact.py](file:///Users/aakash/Documents/Intern-2/src/axiom/impact.py) | `dependencies` (L24–41), `ClaimStore` (L44–91), `impact` (L94–153) | Content-addressed claim index (`claims.jsonl`) and read-only rule-change / publication-revision revalidation engine. |
| [src/axiom/investigate.py](file:///Users/aakash/Documents/Intern-2/src/axiom/investigate.py) | `investigation` (L30–105), `deterministic` (L108–116) | Phase 3 bounded 8-slot semantic repair agent (`validate`, `compare`, `submit`) gated by `adjudicate()`. |
| [src/axiom/cli.py](file:///Users/aakash/Documents/Intern-2/src/axiom/cli.py) | `ask` (L19–39), `main` (L42–112) | Phase 3 CLI for lookup, `stage`, `review`, `decide` (human approval/restore), and `verify`. |
| [src/axiom/platform.py](file:///Users/aakash/Documents/Intern-2/src/axiom/platform.py) | `cli` (L19–75) | Phase 4 CLI (`ask`, `capabilities`, `verify --mode both`, `impact`). |
| [src/axiom/local_ui.py](file:///Users/aakash/Documents/Intern-2/src/axiom/local_ui.py) | `VIEWS` (L14), `view` (L17–36), `page` (L39–59), `make_server` (L62–79) | Loopback standard-library 4-view web UI (`/`, `/discovery`, `/registry`, `/impact`). |

---

## 2. End-to-end call sequences

### Workflow A — Natural-language question to verified claim (`ask`)

```text
platform.cli() [platform.py:47]
  └─▶ planner.run(question, registry, provider=None) [planner.py:277]
        ├─▶ understand(question, anchor_year) [planner.py:40] -> (options, unsafe, prompt, missing)
        ├─▶ describe(registry, name, series) [capabilities.py:54] -> checks active rules & blockers
        ├─▶ (optional) provider.propose(menu, schema) [model.py:32] -> selects 1 action from enum
        └─▶ execute(name, args, registry) [planner.py:180]
              └─▶ _claim(plan, registry) [planner.py:171]
                    ├─▶ execute_plan(plan, registry) [runtime.py:112]
                    │     ├─▶ rule_info() -> registry.resolve() [registry.py:164]
                    │     ├─▶ inputs(plan) [data.py:199] -> SQLite rows + source PDFs
                    │     └─▶ compute() [runtime.py:72] -> metadata() + assess(Policy) + Decimal math
                    └─▶ verify_record(result, registry) [verifier.py:114]
                          ├─▶ inputs(Plan(...)) -> re-queries SQLite
                          ├─▶ checked_bytes(doc) [data.py:259] -> SHA-256 check on raw files
                          ├─▶ raw_check(row, cache) [verifier.py:28] -> decompresses .json.gz / runs pdftotext
                          └─▶ independently_calculate() [verifier.py:81] -> exact Fraction replay
```

*(For `partition_gap`, `execute()` runs 1 `comparison` claim + 24 `contribution` claims (12 divisions × 2 scopes), then calls `verify_composition()` [`verifier.py:180`] to check all 25 claims, partition disjointness, and the signed rounding residual.)*

### Workflow B — Counterexample discovery to human review & runtime change

```text
scripts/phase3/freeze.py -> scope.learn(development) [scope.py:122]
  └─▶ candidates() detects outside_rounding on Back + basis_hint=="linked_index_tenths"
  └─▶ emits axiom:cpi-rate-reconciliation@3 (precision="series") -> artifacts/phase3/proposals.json

cli.py stage -> Registry.stage(specs) [registry.py:128] -> appends pending event to reviews.jsonl
cli.py review axiom:cpi-rate-reconciliation@3 -> displays diff + confirm_digest
cli.py decide ... approve --confirm DIGEST --note "..." -> Registry.decide() [registry.py:141]
  └─▶ appends hash-chained approve event -> active["yoy"] becomes @3
  └─▶ runtime.compute() & capabilities.describe() immediately admit Back YoY reconciliation!
```

### Workflow C — Knowledge impact analysis & historical vs current replay

```text
platform.cli() impact event.json -> impact.impact(store, registry, event) [impact.py:94]
  ├─▶ Rule event: verifies old/new rule transition in registry.state()
  ├─▶ Publication event: executes & verifies named provisional/final edition in release_observation
  ├─▶ store.reverse().get(key) -> locates affected (investigation_id, claim_id) pairs
  └─▶ For each affected claim:
        ├─▶ verify_record(record, registry, mode="historical") -> calls registry.historical(op, event_hash)
        ├─▶ verify_record(record, registry, mode="current")    -> calls registry.resolve(op)
        └─▶ re-executes Plan under current rule (or latest:published_on) -> classifies as:
            unaffected | historical_claim_preserved | revalidated_without_change |
            revalidated_with_changed_result | no_longer_supported
```
