# Axiom evaluator delivery

Start with the [hosted Overview](https://axiom-demo-20wr.onrender.com/). Use the evaluator token supplied through the private handoff. The site opens the platform introduction after sign-in.

| Surface | Link | What to inspect |
| --- | --- | --- |
| Overview | [Open](https://axiom-demo-20wr.onrender.com/) | The path from publisher evidence through semantic grounding to verified analytics |
| Benchmark Explorer | [Open](https://axiom-demo-20wr.onrender.com/benchmark) | Twelve original questions with recorded execution and direct stage links |
| Semantic Intelligence | [Open](https://axiom-demo-20wr.onrender.com/intelligence) | Native hierarchy, curated economic conventions, typed plans and reviewed knowledge |
| Investigations | [Open](https://axiom-demo-20wr.onrender.com/investigations) | Published Transport and Kerala findings and their evidence limits |
| Live Workspace | [Open](https://axiom-demo-20wr.onrender.com/ask) | Independent CPI questions and structured scope |
| Documentation | [Open](https://axiom-demo-20wr.onrender.com/documentation) | Agent implementation, benchmark methodology and source code |

## Release and records

- Evaluator interface tag: [`axiom-evaluator-experience-v1`](https://github.com/06-aakash-06/axiom/releases/tag/axiom-evaluator-experience-v1).
- Rollback tag: [`axiom-final-v1`](https://github.com/06-aakash-06/axiom/releases/tag/axiom-final-v1), public commit `47a3d4ad6fa39ca9aee7102351e59e1f2ec57fea`.
- Fresh `ab67a3f` Qwen run: 96/96 scored numerical slots, 100% numerical accuracy and coverage, 12/12 completed analytical executions, 8 answered, 4 partial and 1/17 supported external claims.
- Historical `04b1298` Qwen run: 96.17/100 on the internal audit rubric. See the [benchmark report](../final/BENCHMARK-REPORT.md) for historical, fresh and unseen question outcomes.

The walkthroughs retain original questions, exact returned rows, normalized model-call evidence, actual PlanV1, recorded SQL variants, representative bound parameters, coverage and sanitized receipt evidence. Raw prompts and proposal fields were unavailable in the trace. Public records omit source bodies, private dataset files, answer fixtures and credentials. The public interface presents Transport and Kerala aggregate findings and makes recorded and live routes explicit. See the [data access policy](../research-platform/DATA-ACCESS.md).

## Reproduce

Use the existing [deployment guide](../DEPLOYMENT.md) or [demo runbook](EVALUATOR-DEMO.md) for local launch and authorized full mode. With the frozen private evidence available, run:

```sh
python scripts/evaluator_recordings.py /path/to/qwen-12-ab67a3f /path/to/cpi.sqlite --url http://127.0.0.1:8765
```

The validator checks the manifest and input hashes, public projections, reported benchmark outcomes, stage coverage, direct question routes and common private-data markers. Add `--write` to deliberately regenerate the presentation records. Run the HTTP checks against a local instance without a demo token.
