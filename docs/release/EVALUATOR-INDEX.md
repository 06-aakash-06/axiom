# Axiom evaluator index

Start with the [hosted Overview](https://axiom-demo-20wr.onrender.com/). The evaluator token is supplied separately through the private handoff. This index links the live product, preserved engineering documentation, saved evaluation evidence and reproduction boundaries.

## Product experience

| Surface | Link | What to inspect |
| --- | --- | --- |
| Overview | [Open](https://axiom-demo-20wr.onrender.com/) | Platform layers and evidence-to-answer flow |
| Benchmark Explorer | [Open](https://axiom-demo-20wr.onrender.com/benchmark) | Twelve original questions and recorded stages |
| Semantic Intelligence | [Open](https://axiom-demo-20wr.onrender.com/intelligence) | CPI hierarchy, economic conventions and reviewed knowledge |
| Investigations | [Open](https://axiom-demo-20wr.onrender.com/investigations) | Recorded Transport and Kerala results |
| Live Workspace | [Open](https://axiom-demo-20wr.onrender.com/ask) | CPI questions and structured, zero-model-call scope selection |
| In-app Documentation | [Open](https://axiom-demo-20wr.onrender.com/documentation) | Product reference and implementation links |

## Evaluator questions, answered

1. **Where are the results and accuracy statistics?** See [benchmark methodology and results](../final/BENCHMARK-REPORT.md), the [saved Benchmark Explorer](https://axiom-demo-20wr.onrender.com/benchmark), and the [recorded evaluation walkthroughs](EVALUATOR-DEMO.md). Historical and fresh runs are attributed separately; numerical-slot accuracy is not overall answer success.
2. **Where is the final demo?** Open the [hosted product](https://axiom-demo-20wr.onrender.com/). Transport and Kerala walkthroughs are recorded investigations; live hosted analysis is CPI-only.
3. **Where is the source code?** Browse the [frozen evaluator release source](https://github.com/06-aakash-06/axiom/tree/axiom-evaluator-experience-v1/src/axiom) or the [release tag](https://github.com/06-aakash-06/axiom/releases/tag/axiom-evaluator-experience-v1).
4. **Where is the granular agent implementation?** Read [actual agent roles, files, contracts, controls and evidence](../final/AGENTS.md).
5. **How can the system be reproduced?** Follow the [quickstart](../research-platform/QUICKSTART.md), [deployment guide](../DEPLOYMENT.md) and [demo runbook](EVALUATOR-DEMO.md). Full-mode data requires authorized handoff.
6. **Where are the investigations?** See the [Transport technical report](../final/TRANSPORT-REPORT.md) and [Kerala technical report](../final/KERALA-REPORT.md), with saved hosted views linked above.
7. **What are the limitations?** The [benchmark report](../final/BENCHMARK-REPORT.md) and [data-access policy](../research-platform/DATA-ACCESS.md) describe external evidence coverage, unseen-question outcomes, release-vintage uncertainty, provider quotas and dataset boundaries.

## Release and evidence

- Frozen evaluator interface: [`axiom-evaluator-experience-v1`](https://github.com/06-aakash-06/axiom/releases/tag/axiom-evaluator-experience-v1), application commit `1a63ac9448e824e70780707edbddd608b11d6c56`.
- Earlier targeted analytical remediation: [`axiom-final-v1`](https://github.com/06-aakash-06/axiom/releases/tag/axiom-final-v1), commit `47a3d4ad6fa39ca9aee7102351e59e1f2ec57fea`.
- Fresh Qwen candidate `ab67a3f`: 96/96 numerical slots, 12/12 analytical executions, 8 answered and 4 partial, 226.60 seconds, 12 model calls, zero repairs, and 1/17 supported external claims.
- Historical Qwen candidate `04b1298`: 96/96 numerical slots, 12/12 executions, 8 answered and 4 partial, 96.17/100 on the historical internal rubric, and 1/17 supported external claims. The rubric was not rerun for the fresh candidate.

Saved walkthroughs contain questions, returned rows, actual typed plans, recorded SQL variants, representative parameters, coverage and sanitized receipt evidence. Raw prompts and proposal fields were unavailable in the trace. Public materials omit answer fixtures, private captures and credentials. For rights and access boundaries, see [Data Access](../research-platform/DATA-ACCESS.md).

## Local reproduction

The frozen GitHub release has no public CPI data asset. Use the hosted CPI-only experience for public evaluation, or request the authorized data bundle for local reproduction. The detailed quickstart distinguishes structured execution, provider-backed planning and authorized full mode. Do not use a different data snapshot and describe it as the recorded benchmark.
