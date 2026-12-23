# Axiom — Kerala Investigation Report

## 1. Research Objective

> *Sensitivity of the correlation between CPI Carrot and DES #86 Carrot monthly changes in Kerala Combined Current from January 2025 to October 2026.*

This investigation validates Axiom's **generalized cross-dataset analytical pipeline** (`/ask` → `ResearchEngine` → `SourceReplay` → deterministic correlation & leave-one-out sensitivity replay) with **zero LLM calls** on the structured/deterministic path.

---

## 2. Data Sources & Semantic Alignment

| Dataset | Publisher | Native Series Scope | Grain & Unit |
| --- | --- | --- | --- |
| **MoSPI CPI (base 2024=100, Current)** | MoSPI | Carrot, Kerala, Combined sector | Monthly, `index_point` |
| **Kerala DES #86 (Statewide Essential Prices)** | Dept. of Economics & Statistics, Govt. of Kerala | Carrot, Kerala statewide average | Monthly, `INR/kg` |

Because the two series measure different constructs in different units (`index_point` vs. `INR/kg`) under different publisher methodologies and populations, Axiom **does not compare levels directly**. Instead, `ResearchEngine.plan()` enforces transformation into **within-series monthly percentage changes** (`100 × (current / prior − 1)`) aligned to identical calendar months.

*Access note:* Kerala DES #86 captures lack blanket public redistribution rights and reside solely in the authorized private full-mode bundle (`economic.sqlite`). They are **excluded** from the public GitHub repository and public CPI-only Render demo.

---

## 3. Matched Observations & Methodology

1. **Binding:** Bound both native series and pinned captures over `2025-01` through `2026-10` (22 calendar months).
2. **Source replay:** Retrieved **44 verified publisher observations** (22 CPI index levels + 22 DES #86 price levels). Every row, period, and value was replayed against checked publisher bytes by `SourceReplay.verify()`.
3. **Transformation:** Computed within-series monthly percentage changes, yielding **21 aligned monthly change pairs** (`2025-02` through `2026-10`).
4. **Independent replay:** Pearson correlation was computed with `statistics.correlation` and independently re-verified via `_pearson_independent()` (`|Δ| <= 1e-10`).
5. **Leave-one-out sensitivity:** Identified the single month with the largest absolute centered paired product (**June 2025** / `2025-06`), removed it, and recomputed Pearson `r` across the remaining **20 pairs**.

---

## 4. Correlation & Sensitivity Results

| Metric | Result |
| --- | --- |
| **Verified source observations** | **44** (22 MoSPI CPI + 22 Kerala DES #86) |
| **Aligned monthly change pairs** | **21** (`2025-02`–`2026-10`) |
| **Pearson correlation (full window)** | **r = 0.9728** (exact replay `0.9728431334`) |
| **Most influential month held out** | **June 2025 (`2025-06`)** |
| **Sensitivity correlation (20 pairs, excl. June 2025)** | **r = 0.9696** |
| **Model calls** | **0** (deterministic execution & replay) |

**Related cross-commodity checks (historical generalized suite, same window):**
- **Tomato:** `r = 0.9640`
- **Cabbage:** `r = 0.8923`

**Separate model-assisted lookup check (historical):**
- Prompt: *"What was the DES #86 Carrot price in Kerala in October 2026?"*
- Result: Qwen proposed a confirmation-gated restatement (6.049 s, 129 input / 28 output tokens); deterministic execution returned **₹56.06/kg** with a publisher source receipt.

---

## 5. Browser Acceptance Evidence

During the independent final acceptance review of `04b1298`:
- **First headless browser attempt:** Timed out on the 8-second client action wait while the server job finished normally (`kerala-first-job.json` preserved).
- **Single bounded retry (`browser-retry/`):** **PASS.** Rendered the verified chart, table, calculation disclosure, and receipts in headless Chromium with:
  - **44** verified publisher observations
  - **21** paired monthly changes
  - **r = 0.9728**
  - Sensitivity **r = 0.9696** excluding June 2025
  - **0** model calls

![Verified Kerala Carrot correlation chart from the Research Workspace](../research-platform/kerala-chart.png)

---

## 6. Interpretation & Limitations

- **Correlation ≠ causation:** A high Pearson correlation (`r = 0.9728`) between two monthly price series measures **retrospective linear co-movement** over a specific 21-month sample. It does **not** prove that DES #86 prices are the exact microdata inputs used by MoSPI, nor does it establish a causal mechanism.
- **Methodology differences:** Underlying retail outlets, weights, quality adjustments, and population scopes can differ between MoSPI CPI and Kerala DES #86.
- **Single-window scope:** Results apply strictly to `2025-01`–`2026-10` under the pinned captures; sensitivity only tested removing the single largest centered product month (`2025-06`).
- **Reproducibility:** Requires local full mode with the authorized private bundle (`docker compose up --build --wait`, then submit the objective above at `http://127.0.0.1:8765/ask`).
