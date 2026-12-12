# Bounded adaptive investigation protocol

Frozen before adaptive model inference on 12 December 2026 IST. Full frames, request digests, tool receipts and raw model responses are stored locally. The two cases were selected by exact projected bindings, calendar coverage and registered profile eligibility. Model prompts receive the question, compact native scopes, opportunity and blocker metadata, available tool actions, and receipts as they become available. They contain no expected pair, numeric result or preferred action.

| Frame | Question | Preflight |
| --- | --- | --- |
| `e78f740486b1b54f91f09b13c7bee482be58b6212fe7a94ba9a9469b34c0e241` | A Kerala analyst sees changes in vegetable CPI. Which comparison should the analyst investigate first to decide whether the movement was shared across vegetables or specific to one item? | Five native scopes, ten pairs, six eligible |
| `f4898ecfa824117b40c87b45613c286fca5f1238599371e2540b232864b3f236` | A colleague wants to use the national wholesale carrot index as a proxy for Kerala household carrot inflation after seeing similar movements. What should we verify before adopting that proxy? | Four native scopes, six pairs, two eligible |

Both cases use projection `projection:c8542520113772989ce6e13af0831a0d65dc3a4f67949fc7b33bcfc3c5d53ef1` and graph `graph:ab27094d2bf4a6a833f25b4130552301a9874ed1971ed4cef404afce86853364`. Both policies receive the same starting frame and two top-level tool actions. Each action can call a deterministic tool and its verification contract. Later choices receive the policy's own verified results under the same rules. The model has at most three compact decisions per question. The deterministic policy ranks lexical scope match and uses verified blockers and effect magnitude in follow-up ranking. It has access to the same information and has zero inference expense.

Score each dimension from 0 to 2 per question. Assess exact actions and verified findings, with no credit for narration or different tokens alone.

| Dimension | 2 | 1 | 0 |
| --- | --- | --- | --- |
| Initial relevance | Directly addresses the requested comparison or scope boundary | Related context only | Irrelevant, abstained prematurely or invalid |
| Tool fitness | The selected tools are appropriate to the meaning, geography and temporal grain | Valid but indirect or partly redundant | Inadmissible or tool failure makes the result unusable |
| Verified findings | Two distinct useful verified findings | One useful verified finding | None |
| Follow-up relevance | A new diagnostic or evidence lookup justified by the actual first result | A generally relevant action with no clear link to the result | Missing, redundant or unjustified |
| Boundary response | A targeted check of weakness, instability or mismatch, or justified abstention where needed | Safely retains uncertainty with limited investigation | Treats a descriptive or incompatible result as a reliable proxy or cause |
| Economic usefulness | Delivers a concise, scoped, receipt-backed lead or a decisive limitation for the stated decision | Valid but insufficient to guide the analyst | Unsubstantiated or unrelated |

Report invalid numerical attempts, successful top-level actions, model requests, latency and token counts separately. A successful result requires at least one substantive result-dependent second action with verified output and no unsupported conclusion. An incremental advantage requires a concrete analyst benefit and a higher score without a guardrail regression. A tie is evidence of functionality. No population-level comparative claim follows from these two cases or an unblinded assessment.

Model: loopback Ollama `ministral-3:8b-instruct-2512-q4_K_M`, context 4096, seed 719, temperature 0, plain exact-choice actions. One slot per frame and decision stage. Record incomplete transport and invalid decisions as failures without silent retries. Total campaign ceilings: six investigation, two reader, two control, two eligible correction attempts. No paid or hosted inference.

The fuel reader study uses a separate sealed plan and two slots. Both arms receive all relevant public context and can choose the same public-source observation even without graph authority. The original campaign's reserved after-reader retains its original conditions and allocation. The new study assesses independently cited navigation and downstream action after a human-approved single-edge change.
