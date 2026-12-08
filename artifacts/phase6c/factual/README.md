# Bounded factual correction

CPI names the statistical series. Explicit index and published inflation cues select the measure. The established bare-CPI index default is now labelled as defaulted. Unqualified rate wording and conflicting explicit cues require clarification. The question-to-plan verifier reparses the original wording and rejects a corrupted measure assignment without trusting model output or reconciliation evidence. It shares the lexical rules with reconciliation, so a shared interpretation error can still pass both stages.

Signed point comparisons now recognize explicit starting and endpoint roles. The geography guard excludes recognized points units from locative matching. The year guard and historical S02 rubric are unchanged.

One bounded run used the installed Qwen 2.5 7B Instruct Q4_K_M model (digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`) and Ollama 0.33.0. All nine turns had one local model call. P01 and the varied provisional inflation request returned 4.82% YoY. P02 and the varied final rate request returned 4.83% YoY. Both explicit index lookups returned 108.74 from distinct archived records. Provisional evidence binds to `2026-09-14|2026-08|All India|Combined|CPI (General)` and final evidence to `2026-10-12|2026-08|All India|Combined|CPI (General)`. S01 returned +10.27 index points, S04 returned −0.45 percentage points, and S02 asked for years. The full model output and evidence are in `traces.jsonl`.

The offline suite passed 62/62, including three added regression tests. This exposed-case replay does not change the frozen failed confirmation or establish independent natural-language acceptance. Unrecognized contextual rate constructions may still clarify.

Reproduce with `PYTHONPATH=. .venv313/bin/python artifacts/phase6c/factual/replay.py NEW_TRACE_PATH` and `.venv313/bin/python -m unittest discover -s tests`. The replay requires the frozen CPI data, archived releases, local review ledger and installed Ollama model.
