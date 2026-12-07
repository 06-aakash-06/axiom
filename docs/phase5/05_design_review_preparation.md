# 05 December 7 design review preparation

**Total slot:** ~15 minutes. **Demo rule:** Use the offline deterministic route (`--sandbox`) as primary so nothing depends on external Wi-Fi or Ollama latency during the live slot.

---

## Minute-by-minute walkthrough

### 0:00 – 2:00 | Problem & Motivation
- **Core thesis:** In official statistics, **getting authentic numbers from an API or RAG is not enough**—an AI can retrieve real government numbers and still produce a statistically invalid answer.
- **Concrete example:** Ask *"What was food inflation in October 2026?"* Official **CFPI** is **8.94%** (`113.23`), whereas the **Food and beverages** division is **8.51%** (`112.78`). Or take **January 2022 linked CPI**: published YoY is **6.01%**, while `100 × (87.3/82.3 - 1) = 6.075%`, which looks contradictory under a `0.01`-precision rule (`[6.063%, 6.088%]`) even though the formula is right—because linked indices are printed to `0.1`, not `0.01`.
- **Track choice:** Primary **Track B (Semantic Layer)** + Secondary **Track C (Information Retrieval)** over a frozen official CPI snapshot (`1,514,120` observations, Dec 4, 2026).

### 2:00 – 5:00 | Architecture
Walk through the 5 connected layers (`docs/phase4/05_architecture.md`):
1. **Fact Store (`cpi.sqlite` + `data/raw/`):** Exact integer hundredths + byte-hashed API/PDF provenance.
2. **Discovery & Applicability Engine (`src/discovery/`, `src/axiom/scope.py`):** Bounded typed expressions + rounding intervals that detect counterexamples and propose scope/precision repairs.
3. **Governed Semantic Registry (`src/axiom/registry.py`):** Versioned JSON rules, hash-chained OS-owner review ledger (`approve`/`reject`/`restore`), lightweight concept/evidence graph.
4. **Grounded Investigation Engine (`src/axiom/planner.py`, `capabilities.py`):** Lexical scope resolver + capability menu + deterministic typed tools + optional bounded LLM selector.
5. **Independent Verifier & Impact Analysis (`verifier.py`, `impact.py`):** Re-reads raw `.json.gz`/PDFs, replays exact `Fraction` math, verifies `current` vs `historical` rules, and tracks which claims break when a rule or release changes.

### 5:00 – 10:00 | Live Demonstration (Primary 5-minute flow)

**Pre-flight before entering the room:**
```sh
. .venv313/bin/activate
python -m scripts.phase4.demo
python -m src.axiom.local_ui --sandbox
```
*(Keep a terminal tab ready for the CLI fallback commands below.)*

1. **Discovery Laboratory (`/discovery`):**
   - Show the re-executed formula trace (`relative:12:100` selected, 34 rejected, `918/918` held-out).
   - Show the real **January 2022 Back counterexample**: `6.01%` outside V1/V2 (`0.01` precision) and inside V3 (`0.1` precision).
   - Point out `before_repair` (partial/abstained reconciliation under V2) vs `after_repair` (verified reconciliation under V3).
2. **Knowledge Registry (`/registry`):**
   - Show the sandbox hash-chained ledger: `V2` → `V3` proposed → simulated approval → simulated `restore` back to `V2`. Emphasize that operational `.axiom/reviews.jsonl` remains `pending` (no fake approvals).
3. **Ask Axiom (`/`):**
   - Run: `Compare Tamil Nadu and All India headline inflation for October 2026 and show which divisions account for the gap.`
   - Highlight: `7.29% - 6.09% = 1.20` pp headline gap; `Food and beverages` = `+0.572224` pp; sum across 12 divisions = `1.201568` pp with `-0.001568` pp rounding residual; **25 independently replayed claims** (`verify_composition`), explicitly labeled **accounting decomposition, not causation**.
4. **Impact Analysis (`/impact` & `/impact?event=publication`):**
   - **Rule rollback (`V3 → V2`):** Linked Jan 2022 claim becomes `no_longer_supported` under `current` replay, while `historical_replay` remains `verified: true`! Current Oct 2026 claim revalidates unchanged.
   - **Publication revision (`August 2026 final`):** As-issued `4.82%` claim stays `historical_claim_preserved`, while the `follow_latest` tracking claim updates to `4.83%` (`revalidated_with_changed_result`).
5. *(If time permits)* Ask: `Could higher crude oil prices affect headline inflation?` → shows RBI/PPAC documented mechanism + 7 explicit missing evidence items + `estimate: null` (`abstain_event_effect`).

### 10:00 – 12:00 | Experimental Findings (Balanced & Honest)
- **Discovery & Scope:** `918/918` temporal & `756/756` hierarchy; `240/240` valid & `210/210` invalid on applicability—**tying** an informed static policy, while weight-scaling stress (`24/24`) proved source guards remain mandatory.
- **End-to-End Evaluation:** Dev benchmark (`25/51` answered, `4` clarified, `12` abstained, `10` unsupported, `0` errors); frozen 10-item holdout (`7/10` answered, `1` clarified, `1` abstained, `1` unsupported, `0` errors, `6/6` verified).
- **Negative Model Results (Key Engineering Justification):** Local 3B–8B LLMs did **not** beat deterministic planning on formula recovery (`0/16`), structured repair (`3/10` vs `10/10`), constrained Q&A (`6/10` vs `7/10`), or open-ended multi-step parameter binding in Phase 5A (where `qwen2.5:7b` and `llama3.1:8b` struggled with non-enum geography/period arguments and misattributed verified numbers). Therefore, deterministic execution + verification is the default architecture.

### 12:00 – 15:00 | Discussion & Questions for Reviewers

Ask the reviewers:
1. **Applicability maintenance:** In your production data pipelines, how often do failures come from *wrong applicability/precision assumptions* rather than unknown formulas, and would counterexample-to-proposal staging help?
2. **Governance workflow:** What level of human sign-off or role-based authentication do you expect before a semantic rule change activates in production?
3. **Dec 14 prioritization (Breadth vs Depth):** For the final week, would you value **onboarding a second dataset adapter** (e.g., WPI or IIP via eSankhyiki) or **deepening CPI natural-language & blind evaluation coverage**?
4. **Agent autonomy boundary:** Given our measured finding that small local LLMs struggle with exact scope parameters, do you prefer keeping deterministic planning + strict typed tools as the core, or testing a stronger frontier tool-caller purely for open-ended synthesis?
5. **Failure cases:** Which statistical failure modes (cross-base, provisional-to-final revisions, CFPI-like concept traps, causal overclaims) matter most in your platform?

---

## Short 2-minute interruption / fallback plan
If cut short or UI fails, run these 3 CLI commands and narrate:
```sh
python -m src.axiom.platform --sandbox ask 'Compare Tamil Nadu and All India headline inflation for October 2026 and show which divisions account for the gap.' --save /tmp/axiom-gap.json --brief
python -m src.axiom.platform --sandbox verify /tmp/axiom-gap.json --mode both
python -m src.axiom.platform --sandbox impact artifacts/phase4/demo-rule-event.json
```
Or point directly to saved `artifacts/phase4/impact_demo.json`.
