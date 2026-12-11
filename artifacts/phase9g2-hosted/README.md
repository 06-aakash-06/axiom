# Original Phase 9G.2 Hosted Diagnostic (Historical)

This directory preserves the original two-call diagnostic and its initial access investigation. Its results are not the current hosted status; see the [runtime recovery report](../phase9g2-runtime-recovery/README.md).

The first runner's authenticated model-list request was blocked with HTTP 403 at a Cloudflare edge. The account owner's native curl check later returned HTTP 200, and the isolated recovery runner also listed `openai/gpt-oss-120b` with HTTP 200. The earlier 403 was therefore an execution-path issue, not evidence that Groq was unavailable to the account.

The original frozen diagnostic submitted exactly two inference requests. Both returned HTTP 400. The old runner did not retain provider error bodies or response headers, so their cause cannot be reconstructed. Those requests, hashes, results and the exhausted two-call ledger remain unchanged in this directory and `.axiom` local state. The later 16-call recovery allowance was separately authorized and tracked.

The original report's offline fixtures passed, and its Qwen baseline remains the recorded comparison: Qwen3 scored 2/2 on ontology boundary and 0/2 on evidence reconsideration; Qwen2.5 scored 0/2 and 2/2. Neither passed the matched gate. These are provisional engineering-run scores, not independent human acceptance. See [continuation results](../phase9g2-continuation/diagnostic_results.json).

The frozen source and this historical result are retained for audit. Current provider, schema and semantic outcomes, zero-spend accounting, and remaining call allowance are in the [runtime recovery report](../phase9g2-runtime-recovery/README.md).
