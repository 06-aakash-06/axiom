# Kerala investigation through Ask

> Sensitivity of the correlation between CPI Carrot and DES #86 Carrot monthly changes in Kerala Combined Current from January 2025 to October 2026.

The generalized compiler selected MoSPI CPI Carrot for Kerala, Combined, Current, base 2024 and Kerala DES #86 statewide monthly Carrot prices in INR/kg. The captured series have different units and publisher measurement methods. The tool used same-month pairs of within-series percentage changes. It required complete positive levels and used no local inference for this deterministic investigation.

| Step | Evidence |
|---|---|
| Bind data and window | Two native series and captures, January 2025 through October 2026 |
| Retrieve and replay | 22 CPI index levels and 22 statewide price levels. Each source row, date and value was replayed against checked publisher bytes. |
| Transform and align | Apply `100 × (current / prior − 1)` within each series. Retain 21 pairs. |
| Compute and independently replay Pearson | r = 0.9728431334 |
| Hold out the most influential pair | June 2025 had the largest absolute centered paired product. The remaining 20 pairs gave r = 0.9696. |

The clean-container browser answer was:

> Pearson r = 0.9728 across 21 paired monthly percentage changes. This measures association. The source populations and measurement methods can differ. Excluding 2025-06, r = 0.9696.

![Browser chart of verified monthly Carrot price changes](kerala-chart.png)

The source checks and analysis took 1,376 ms of application time in the final clean-container run. This describes retrospective co-movement under a fixed timeframe and transformation. Causal effects and exact CPI input provenance remain unresolved.

For a separate model-assisted encounter, the evaluator browser submitted “What was the DES #86 Carrot price in Kerala in October 2026?” Qwen returned the same question after 6.049 seconds, with 129 input tokens and 28 output tokens. The proposed typed plan was visible and required confirmation. The confirmed deterministic execution returned ₹56.06/kg with a publisher source receipt.

The suite also found r = 0.9640 for Tomato and r = 0.8923 for Cabbage over the same monthly window. The prior evaluator's Carrot, Tomato, Brinjal and Cabbage evidence remains in its unchanged fallback archives. These runs use the generalized route and a separately frozen browser suite.

To reproduce, open **Ask**, submit the question above, and expand **Calculation**, **Source receipts and exact observations**, and **Technical execution trace**. Export the result to the private evidence folder. [MoSPI data](https://www.mospi.gov.in/consumer-price-index) · [Kerala DES #86](https://ecostat.kerala.gov.in/dataset/86)
