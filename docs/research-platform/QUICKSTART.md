# Evaluator Quickstart

## Public hosted experience

The hosted evaluator application is the available public CPI-only mode. Start at the [Overview](https://axiom-demo-20wr.onrender.com/) or open the [Live Workspace](https://axiom-demo-20wr.onrender.com/ask); use the evaluator token supplied separately. The [Benchmark Explorer](https://axiom-demo-20wr.onrender.com/benchmark) and [Investigations](https://axiom-demo-20wr.onrender.com/investigations) present saved benchmark, Transport and Kerala evidence.

On the Live Workspace, choose **Structured scope selection**, select MoSPI CPI, find and select a series, enter a period such as `2026-10`, then run the selected scope. Structured execution does not require a model call. Natural-language planning requires an available configured model provider. External research is separately bounded and may need provider credentials.

## Data availability and access

The frozen public GitHub release has **no public CPI bundle asset**, so there is no public download URL or public-bundle checksum to provide. The hosted application is the public CPI-only option. Local reproduction requires a matching snapshot supplied through the authorized evaluator handoff; request it from the bundle owner and follow [Data Access](DATA-ACCESS.md). The full bundle contains material with different redistribution conditions and must stay outside Git.

For the documented `axiom-research-data-v1.zip` handoff, the expected SHA-256 is `3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416`. Verify that the supplied file matches this exact bundle before installation. If the owner supplies a different approved bundle, use its accompanying verified digest and record identity instead of substituting this one.

## Authorized local reproduction

**Prerequisites:** Python 3.13, Poppler (`pdftotext`), and Docker with Compose. Save the authorized ZIP outside the repository. The installer validates its digest, manifest and member hashes before installation.

```sh
git clone https://github.com/06-aakash-06/axiom.git
cd axiom
python3 scripts/research_data.py install /path/to/axiom-research-data-v1.zip evaluator-data \
  --sha256 3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416
cp .env.example .env
```

For a public-equivalent CPI-only local surface, set `AXIOM_CPI_ONLY=1` in `.env`. For authorized full mode, set `AXIOM_CPI_ONLY=0`. Keep `.env` and the data bundle untracked. Set `GROQ_API_KEY` only when using live natural-language planning; `TAVILY_API_KEY` is optional for hybrid evidence retrieval. Structured CPI execution and recorded investigation replay need no model call.

Start the application:

```sh
docker compose up --build --wait
curl -sf http://127.0.0.1:8765/health
```

Open [http://127.0.0.1:8765/ask](http://127.0.0.1:8765/ask). Use structured scope selection for model-free CPI execution. Recorded Transport replay is at `/demo?stage=findings`; live Transport analysis at `/live` requires the pinned Ollama model `ministral-3:8b-instruct-2512-q4_K_M`. The Kerala comparison is available through `/ask` in authorized full mode.

## Saved evaluation and technical references

- [Twelve-question benchmark](https://axiom-demo-20wr.onrender.com/benchmark) and [benchmark report](../final/BENCHMARK-REPORT.md)
- [Transport report](../final/TRANSPORT-REPORT.md) and [recorded Transport walkthrough](https://axiom-demo-20wr.onrender.com/investigations#transport)
- [Kerala report](../final/KERALA-REPORT.md) and [recorded Kerala walkthrough](https://axiom-demo-20wr.onrender.com/investigations#kerala)
- [Granular agent implementation](../final/AGENTS.md)
- [Deployment and configuration](../DEPLOYMENT.md)
