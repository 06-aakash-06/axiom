# 02 Open-ended agentic economic investigation experiment

## Research question & hypothesis

**Question:** Can an LLM-driven agent use Axiom's verified statistical capabilities (`capabilities.py`, `runtime.py`, `verifier.py`, `graph.py`) to autonomously investigate broad, multi-faceted economic objectives, adapt its tool calls to intermediate findings, and produce a more useful evidence-grounded report than a fixed deterministic template?

## Experimental setup

- **Frozen objectives (`artifacts/phase5/objectives.json`, SHA-256 `73febad8...`):** Six unseen, multi-step analytical objectives created and hashed prior to model runs (`scripts/phase5/objectives.py`):
  - `OBJ01`: All India inflation evolution Aug–Oct 2026 across sectors, divisions, and provisional/revision context.
  - `OBJ02`: Kerala vs All India Combined headline gap in September 2026 (`5.26%` vs `5.54%`, `-0.28` pp) + accounting vs causation limits.
  - `OBJ03`: October 2026 food price pressures across Division `01`, `CFPI`, and rural–urban patterns without concept conflation.
  - `OBJ04`: Linked Back series (`2014–2022`) vs `2026` Current CPI reconciliation limits and release-status stability.
  - `OBJ05`: October 2026 Transport division (`07`) inflation and whether official evidence supports quantifying crude-oil pass-through.
  - `OBJ06`: Sparse-coverage trap — Chandigarh Rural vs Urban headline/division dynamics in October 2026 and final-edition availability.
- **Registry state:** `artifacts/phase3/demo/sandbox_reviews.jsonl` (sandbox `yoy@3`, `contribution@1`, `comparison@1` active).
- **Action budget & tool constraints:** Max `6` typed tool calls + `1` structured report synthesis call (`budget = 6`). No arbitrary SQL, no arbitrary Python, no guard overrides, no rule approvals.
- **Routes compared (`scripts/phase5/investigate_exp.py`):**
  1. **Baseline A1 (`phase4_single_shot`):** Existing `src.axiom.planner.run(objective, registry)`.
  2. **Baseline A2 (`fixed_template`):** Deterministic 6-step national macro briefing (`fact(2026-10)`, `contrast(2026-10 vs 2026-09)`, `contribution_change(2026-10, 01)`, `food_pair(2026-10)`, `availability(2026-10)`, `revision(2026-08)`) independent of objective.
  3. **Baseline B (`conventional_agent`):** Local Ollama (`qwen2.5:7b-instruct-q4_K_M` and `llama3.1:8b`) with plain tool descriptions only — no active capability/blocker preview, no rule/precision limitations in tool returns, no claim-ID grounding prompt.
  4. **Proposed C (`axiom_agent`):** Same local Ollama models with Axiom's active capability directory (`describe()`), precision/accounting notes, and claim-ID grounding instructions.

## Quantitative results (`artifacts/phase5/investigation-metrics.json`)

| Route | Model | Scope matched | Reports parsed | Verified claims | Tool calls (Redundant) | Failures / Recoveries | Model calls | Tokens (In / Out) | Time (s) | Unsupported decimals |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `phase4_single_shot` | Deterministic | `0/6` | `6/6` | `3` | `2 (0)` | `0 / 0` | `0` | `0 / 0` | `0.61` | `0` |
| `fixed_template` | Deterministic | `2/6` | `6/6` | `54` | `36 (0)` | `0 / 0` | `0` | `0 / 0` | `7.09` | `0` |
| `conventional_agent` | `qwen2.5:7b-instruct-q4_K_M` | `1/6` | `3/6` | `135` | `25 (4)` | `3 / 2` | `36` | `28,801 / 5,770` | `291.91` | `0` |
| `axiom_agent` | `qwen2.5:7b-instruct-q4_K_M` | `1/6` | `6/6` | `123` | `34 (4)` | `3 / 2` | `41` | `55,423 / 5,528` | `294.94` | `0` |
| `conventional_agent` | `llama3.1:8b` | `0/6` | `4/6` | `2` | `36 (28)` | `5 / 1` | `42` | `27,390 / 3,077` | `190.21` | `0` |
| `axiom_agent` | `llama3.1:8b` | `0/6` | `4/6` | `56` | `36 (14)` | `7 / 1` | `42` | `49,815 / 5,094` | `313.37` | `0` |

*(All local Ollama runs incurred `$0.00` API cost.)*

## Key findings (honest negative & diagnostic results)

1. **Neither local 7B–8B agent outperformed the fixed deterministic template:**
   - `fixed_template` matched `2/6` objective scopes cleanly (`OBJ01`, `OBJ03`) in `7.09 s` with zero errors, whereas `qwen2.5:7b` (`1/6`) and `llama3.1:8b` (`0/6`) took `190–313 s` and missed `OBJ02` (Kerala), `OBJ04` (Back), `OBJ05` (explicit Transport `07`), and `OBJ06` (Chandigarh).
   - `phase4_single_shot` scored `0/6` (`3` claims total), confirming that Phase 4's single-operation lexical planner cannot handle broad multi-step objectives without a multi-step layer.
2. **Where Axiom scaffolding helped (without solving parameter binding):**
   - With `qwen2.5:7b`, Axiom's capability context and structured claim-ID synthesis improved valid JSON report completion from `3/6` (`conventional_agent`, which truncated 3 reports enumerating claim IDs) to `6/6`.
   - With `llama3.1:8b`, Axiom's feedback halved duplicate tool-call loops (`14` redundant calls vs `28` in `conventional_agent`) and raised verified claims from `2` to `56`.
   - On `OBJ05`, both `axiom_agent` (`qwen2.5:7b`) and `conventional_agent` (`qwen2.5:7b`) triggered `mechanism` traversal and correctly abstained from estimating a causal oil effect, listing the 7 missing evidence requirements.
3. **Critical failure mode — scope misattribution despite verified numbers:**
   - Because optional schema arguments (`geography`, `period`, `category`) were nullable free-text fields (`["string", "null"]`) rather than fixed enums, both 7B–8B models overwhelmingly filled only enum fields (`series`, `edition`, `operation_for_rule`) and left `geography`/`period`/`category` null.
   - Tool execution defaulted safely to `All India` / `2026-10` (or `Tamil Nadu` in `partition_gap`) and returned mathematically verified numbers (`0` unsupported decimals). However, `qwen2.5:7b` then **misattributed those verified defaults in prose**—e.g., reporting `6.09%` as Kerala's September rate (`OBJ02`), Chandigarh's rate (`OBJ06`), August's rate (`OBJ01`), and CFPI (`OBJ05`)!
   - **Research takeaway:** Checking that a report's numbers match verified tool numbers (`unsupported_decimals == 0`) is **not sufficient**. A synthesis verifier must also bind every reported number to its **claim scope** (`geography`, `period`, `category`, `series`).

## Final architectural decision

- **Retain deterministic planning as the default production path** in Axiom (`src/axiom/planner.py`).
- Do **not** replace deterministic routing or arithmetic with an unconstrained local 7B–8B tool-calling agent in the December 7 / December 14 submission.
- Present the Phase 5A open-ended experiment honestly as empirical evidence justifying **why** Axiom uses deterministic scope resolution + strict typed tools + claim-level verification instead of generic LLM tool calling.
