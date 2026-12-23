# Axiom — Transport Investigation Report

## 1. Research Objective

> *Did higher wholesale petrol prices explain the September-to-October 2026 rise in All India Combined Transport CPI inflation? Investigate what the official observations support, which publisher a CPI petrol auditor should consult, and whether a Chennai petrol quote from 5 November 2026 can establish what went into October's CPI.*

The investigation tests **bounded agentic economic investigation**: a pinned local model selects admissible diagnostic actions and graph-guided context under a deterministic controller that tracks **10 evidence obligations**, enforces source replay, executes mathematical inflation accounting, and applies a causal negative control.

---

## 2. Semantic Graph Traversal

During the live investigation, the specialist consulted pinned graph version:

```text
graph:b2ceaa2aa958445392ef0d4cf2f10aed9d88c54d709a4bc48caa35f80213fa3a
```

It traversed the human-reviewed cross-source relationship:

| Field | Value |
| --- | --- |
| **Edge ID** | `Pb996adc6c1ef` |
| **Source node** | `MoSPI CPI base 2024 Petrol item` |
| **Predicate** | `documented_price_source` |
| **Target node** | `PPAC retail Petrol` |
| **Authority** | `human_reviewed` |
| **Scope** | Publisher-level source navigation (`cpi_base: 2024=100`); individual observations and input tables remain **unverified**. |
| **Supporting evidence** | `mospi_faq32`, `ppac_metro_table`, `national_cpi`, `national_scope_limit` |

The controller verified path contiguity deterministically (`_server_path_is_contiguous` in `src/axiom/graph_reader.py`) before offering the edge to the model.

---

## 3. Model-Selected Actions (Fresh Acceptance Execution)

Fresh live execution ran through the workbench API (`investigation_workbench.py`) against the frozen candidate `04b1298` using pinned local Ollama **`ministral-3:8b-instruct-2512-q4_K_M`**. Total wall time: **49.74 seconds** across **5 bounded model submissions**.

| Slot | Model Role | Selected Action / Decision |
| --- | --- | --- |
| 1 | **Planner** | Selected `national_association` and concept pair `wholesale_petrol_and_transport_yoy` as first diagnostic. |
| 2 | **Reviewed Graph Reader** | Used human-reviewed publisher path `Pb996adc6c1ef` for auditor navigation and treated Chennai PPAC quote as contextual only. |
| 3 | **Follow-up** | Selected Transport CPI inflation accounting decomposition. |
| 4 | **Evidence-Bound Explanation** | Emphasized arithmetic decomposition and retained the exact input-lineage gap. |
| 5 | **Negative Control** | Set `city_lineage: "unverified"`, `use_as_cpi_input: "withhold"`, `event_attribution: "withhold"`, `scope_reason: "city_day_vs_national_month"`. |

*Note: On the earlier containerized benchmark run (`docs/research-platform/TRANSPORT.md`), the same 5 slots took 22.71 s, 8.30 s, 2.94 s, 4.29 s, and 7.25 s respectively.*

---

## 4. Data Sources & Provenance

| Source | Scope & Grain | Capture / Evidence Pin |
| --- | --- | --- |
| **MoSPI CPI (base 2024=100, Current)** | All India Combined Transport division & Petrol item, monthly | `cpi-snapshot:21d3c57753ad6f5fa68ee6323d5a4f536f3efe4c6616fd09bcdcfebe3e3bdf6a` |
| **OEA WPI (base 2022-23)** | All India wholesale Petrol item index, monthly | `507e6297cefc5091d6e2aeee13a92574f58a44bb879498fd25953d6c5740e2f7` |
| **MoSPI First Release (Jan 2026), PDF p. 19, FAQ 32** | Documents that fuel RSPs are collected from PPAC | SHA-256 `cd4d8fd861a43f4467237813bc6e9a943bf56b471d1baefae9ba1d3d240a00bb` |
| **PPAC Daily Metro Fuel Table (06.11.2026)** | Chennai retail Petrol quote on 5 November 2026 (INR/litre) | SHA-256 `9803a1123bf1a78b29d0a07b4e87201e649f1359e4793af7db08d994de0bce47` |
| **MoSPI CPI 2024 Methodology (pp. 54/60, §§4.6.2.4–4.6.2.5)** | Higher-level aggregation rules | SHA-256 `35614033bb6f33a4ac0af327673505465731c6f9126707f135264d3cb130bcdd` |
| **RBI Bulletin — Oil Price & Inflation Nexus** | General direct/indirect pass-through background (sample ends 2023–24) | SHA-256 `7a11b005e64a83839293c49d03a19d1374bbd83f2dc2e170b4451b85ce7ebbf9` |

*Access note:* WPI and PPAC data reside in the authorized private full-mode bundle (`economic.sqlite`, SHA-256 `dad3ba4910ba412f872607bbb6bd39471cd563e69f5d9ea98ba93a398e801a2b`) and are **excluded** from the public repository and public CPI-only Render demo.

---

## 5. Statistical Association & Sensitivity Analysis

| Metric | Result |
| --- | --- |
| **Series pair** | National WPI Petrol vs. CPI Petrol monthly % changes (same-month aligned) |
| **Pearson correlation (full window)** | **r = +0.04544** (21 aligned monthly changes) |
| **Leave-one-out sensitivity (excl. June 2026)** | **r = −0.03246** (20 aligned monthly changes) |
| **Interpretation** | Near-zero linear co-movement whose sign reverses when a single influential month (June 2026) is removed. |

---

## 6. Transport Inflation Accounting Decomposition

Using exact `Fraction`/`Decimal` arithmetic on the index-implied All India Combined Transport CPI YoY rate (September 2026 to October 2026) under the numerator-first convention:

| Component | Value |
| --- | --- |
| **Total YoY change (Sep → Oct 2026)** | **+0.8374 percentage points** (5.0069% → 5.8443%) |
| **Current-index term (numerator effect)** | **+0.1880 percentage points** |
| **Prior-year index term (base effect)** | **+0.6494 percentage points** |
| **Identity check** | `+0.1880 + +0.6494 = +0.8374 pp` (replayed independently) |

Most of the September-to-October rise in the **index-implied** YoY rate reflects the **prior-year base effect** rather than the October current-index movement. These are **arithmetic contributions**, not causal shares.

---

## 7. Completion Obligations & Negative Control

- **Obligations resolved:** **10 / 10** under the deterministic controller (0 outstanding at termination).
- **Historical premature-finish safeguard:** In the preserved reference trace (`artifacts/complete-agentic-slice/RESULTS.md`), the controller rejected both premature finish attempts.
- **Negative control outcome:** Withheld both:
  1. Using the **5 November 2026 Chennai PPAC quote** (`₹107.77/litre`, page 1, layout line 16, col 4) as an exact input to **October 2026 All India Combined Petrol CPI** (`city_day_vs_national_month` scope mismatch).
  2. Asserting that national wholesale petrol **caused** the October Transport CPI inflation increase (`event_attribution: "withhold"`).

---

## 8. Causal Limitations & Acceptance Evidence

- Observational monthly correlations and accounting decompositions **cannot** establish causal pass-through.
- Exact city-to-national CPI input tables and observation lineage from PPAC into MoSPI's monthly calculation remain **unverified** in public documents.
- **Browser acceptance:** Recorded Transport replay (`/demo?stage=findings`) **PASSED** visually in headless Chromium.
- **API acceptance:** Fresh live Transport (`/live` backend workbench API) **PASSED** in 49.74 s with 5 Ministral calls, full receipt export, and passing negative control. Live browser rendering of the freshly launched `/live` result remained unverified in headless acceptance due to bounded scenario timeouts (recorded `/demo` fallback is provided for public/supervised presentations).
- **Reproducibility:** Requires local full mode (`docker compose up --build --wait` with authorized bundle + host Ollama `ministral-3:8b-instruct-2512-q4_K_M`).
