# Evaluator release manifest

| Asset | Distribution | Identity |
|---|---|---|
| Application source and setup | Public Git branch `main` | Current workspace; immutable reproducibility tag [`research-platform-v0.1.0`](https://github.com/06-aakash-06/axiom/tree/research-platform-v0.1.0) |
| Axiom research data v1 | Separate approved private delivery; no public asset | SHA-256 `3adf7b02bf847a84063ef09351ce6ca993ee44dfd3fcb11a7c8c03ef8da3c416`, 554 files in the internal manifest; see [data access review](DATA-ACCESS.md) |
| Frozen acceptance questions | Public repository | SHA-256 `ab88a917d5225c56f2b0beb41f519c16a7be3fb30cdfe4c4c841ad8c2b72556a` |
| Supplemental acceptance questions | Public repository | SHA-256 `bc39671e84a58796fcf80aa14ad12509e7972e03f5618cfcf5e9b3c3eb294272` |
| Fresh Transport execution receipt | Evaluator evidence handoff | SHA-256 `807d2a74443c37a4743b9c4492a93405eecf9ca87094927dbbb26fba6573c02d` |
| Qwen and Ministral model files | Host Ollama or optional model volume | See exact tags and digests in [Portability](PORTABILITY.md) |

The clean release branch starts at the already published original submission. It carries the reusable workbench and evaluator code in new reviewed commits. The original submission `1d398e0`, specialized workbench `baf4add`, and fallback branch checkpoint `7e99521930e1b993cdd08adbd2ffe70c9625dd11` remain available. The two fallback ZIP checksums and all 28 entries in the protected-evidence manifest matched.

This is a local single-user release. Independent evaluator-machine validation and transfer of the frozen capture bundle use the approved evaluator channel. The archive is below GitHub's individual asset size limit, but it is not published because complete redistribution permission is unclear and a captured publisher HTML file contains a third-party telemetry client key.
