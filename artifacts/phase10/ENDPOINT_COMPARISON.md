# Endpoint-balanced economic discovery

The legacy catalogue survey concentrated repeated attempts on a small number of native source endpoints. Phase 10 added a deterministic policy that interleaves source-pair families and prefers exact native endpoints with lower exposure, after the existing stratum coverage constraints.

The offline comparison froze the source projection, candidate frame, opportunity universe, and budgets before measuring either policy. Each policy received 24 descriptor attempts, 12 evaluated pairs, 8 initial screens, and the same 36-cell maximum lag budget. The actual legacy run spent 32 lag cells and the endpoint-balanced run spent 24. All 12 displayed results from each policy passed independent replay, and neither changed the semantic graph version.

| Measure | Legacy | Endpoint-balanced |
|---|---:|---:|
| Unique evaluated native endpoints | 14 | 22 |
| Maximum selected pair exposure per endpoint | 10 | 2 |
| Maximum attempt exposure per endpoint | 11 | 3 |
| CPI × CPI evaluations | 1 | 5 |
| CPI × Kerala DES evaluations | 1 | 1 |
| Kerala DES × Kerala DES evaluations | 10 | 6 |
| Cross-source evaluations | 1 | 1 |
| Results independently replayed | 12/12 | 12/12 |

The balanced set included moderate negative and positive, strong positive, and weak positive associations. Stability checks recorded unqualified/unstable cases, short-history sensitivity-consistent cases, and magnitude instability. Values remain descriptive; selection did not maximize correlation magnitude.

The predeclared gate passed. This is a retrospective comparison on one captured Kerala frame. It does not test held-out generalization, model agency, semantic entailment, causality, or catalogue-wide coverage. Frozen input digest: `74998b7ba47fa2345ce6dc03c581b44a70c5c9cad962d372ec8428032f6e92b2`.
