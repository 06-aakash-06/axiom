# GitHub branch archive plan

Inventory verified with live `git ls-remote --heads origin` on 12 December 2026, before pushing the new candidate. This is a time-bounded plan only. No remote branch, permission, default branch, history or worktree was deleted or rewritten.

## Release and candidate branches

| Classification | Branch | Verified remote head | Action |
| --- | --- | --- | --- |
| Definitive candidate | `codex/axiom-definitive-submission` | Local integration candidate; push after final verification | Push this branch only. |
| Protected fallback | `codex/axiom-final-submission` | `4c72ba51b7d30f7170703e2fd87c2bf9c41f3271` | Keep unchanged and available for submission. |
| Economic mechanisms | `codex/axiom-economic-mechanisms` | `bbe9d28f2a54929c13da1bf64e267413f79abe27` | Keep as experiment provenance and comparison point. |
| Memory and orchestration | `codex/axiom-memory-orchestration` | `c83d8bef1dd5689c61f2792e1861fdd252ff8449` | Keep as feature provenance; its worktree has one separate uncommitted `TECHNICAL.md` edit. |
| Semantic completion | `codex/axiom-semantic-completion` | `72b788b5042b7e7777c44c9e9ed6d821b4d5e94c` | Keep negative experiment evidence; application changes are excluded. |
| Independent benchmark | `codex/axiom-independent-benchmark` | `995f971ebd7a16137a8554ea55bbec3d0ed99643` | Keep frozen case inventory, baseline and runner. |

The economic, orchestration, semantic and benchmark heads were each checked against their exact requested SHA before integration. The protected fallback remains the owner’s recovery point.

## Other remote branches

These remote refs remain intact. “Exclusive commits” counts commits reachable from that head and not from any other current remote head; those heads preserve distinct evidence or history even when an older commit is now also reachable elsewhere.

| Branch | Head | Exclusive commits |
| --- | --- | ---: |
| `codex/axiom-autonomous-final-proof` | `85ae95092dee509a200db5d890d00431db9a0310` | 7 |
| `codex/axiom-final-semantic-bridge` | `2e62f2a9120673b828ea471df89984368527cfc6` | 0 |
| `codex/axiom-investigative-intelligence` | `2ba2292757b4c6326bc8ad4b3ed87cae8afd2075` | 0 |
| `codex/final-architecture-research` | `925cbbde9de626e454185e3178b6e08eaad87451` | 1 |
| `codex/phase10-product-completion` | `c016bfc4ca3a3f1d9a826fd63aa7a812df2c39b4` | 0 |
| `codex/phase9b-economic-data` | `0d92bb62ae6c51921a040999ec45e2310a9e9bbf` | 0 |
| `codex/phase9c2-semantic` | `247c485c6fcea858a9379e0b2feb2b1f10e95151` | 0 |
| `codex/phase9d1-bidirectional` | `4f35a2cb58692dbef6d5e332b1a4ca1cd464cb96` | 0 |
| `codex/phase9d2a-design` | `f0e3fd560f6b5c23bcf36d16a1f7f27ffba91b4a` | 0 |
| `codex/phase9d2b-implementation` | `9c734e47da1e0778d462ff14458445343adecffb` | 0 |
| `codex/phase9e-integration` | `6c49154f07a79b4a87602600c46ddbc07d56bed8` | 0 |
| `codex/phase9g-integration` | `261bb2bdc860564d9616112ac87ea408b72cd07a` | 0 |
| `codex/phase9g1-platform-assessment` | `003986edb2d9ed67b83ae76970092b3f9de82841` | 0 |
| `codex/phase9g2-hosted-final` | `5883be3af7bdc16cce8388336f18da096d7e64ff` | 4 |
| `codex/phase9g2-ontology-reader` | `ce59784a02828eafe44b368d6bc6bdd1288ccf5e` | 0 |
| `codex/phase9g3-economic-discovery` | `e4276a53ca5e744c505a41da134b7cd7b8639cec` | 0 |
| `codex/research-phase9c1` | `de0eb932bf00736e2d7757441dabd6a5a8f25160` | 0 |
| `main` | `4bc67d80d8bec44a3277a7811342759f06911589` | 0 |

Other local-only refs observed: `codex/phase9c5-architecture-review` has no remote upstream and no commit absent from all current remote heads. Local `main` is three commits behind `origin/main`; neither is an integration base. The local definitive branch had four commits absent from remote heads before final documentation and artifact commits; it is the only branch to push for this task.

## Preservation and later review

- Keep each remote head, especially branches with exclusive commits, until submission review is complete and the owner separately approves a later archival action.
- Do not delete a clean worktree simply because it appears historical. The associated local inventory identifies large stores, capture copies, reviewer environments and uncommitted edits that need owner review.
- After submission, review the local-only branch and clean detached acceptance worktrees one by one. Confirm every report, capture hash, unique artifact, virtual environment and active dependency before any removal.
- Do not force-push, rewrite history, change visibility or permissions, change the default branch, or remove ignored private stores as part of this plan.
