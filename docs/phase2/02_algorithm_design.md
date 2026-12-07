# 02 Algorithm design

Axiom starts from a structured target, dimension metadata and a finite grammar. The fixture builder resolves roles from the published CPI schema and category parent keys. The blinded experiments anonymise those roles while retaining their shapes. General schema induction remains outside this prototype.

```mermaid
flowchart LR
  A["Read-only data"] --> B["Generate typed candidates"]
  B --> C["Select and reveal a discovery case"]
  C --> D["Evaluate and check rounding interval"]
  D -->|Failure| E["Reject or expand grammar"]
  E --> C
  D -->|Unique survivor| F["Freeze candidate"]
  F --> G["Blocked holdout and method evidence"]
  G --> H["Versioned proposal awaiting review"]
```

The expression tree supports scalar fields, bounded constants, lagged observations, vector fields scoped to immediate children, arithmetic, percentage change, plain and weighted reductions, interval overlap and allowlisted conditions. Scalar and vector shapes are checked before execution. The read-only adapter aligns base, series, geography, sector, category and calendar months. Grouping is explicit in the adapter's hierarchy join. The conditional evaluator checks compatible release context and can enforce unique children and positive, closed weights. Missing operands, incompatible scopes and unstable divisors produce inapplicability.

The temporal grammar includes lags 1, 2, 3, 4, 6, 9 and 12 and forms with different denominators and scales. The hierarchy grammar includes sum, mean, min, max, weighted sum, normalised mean and squared-weight mean. All model proposals enter the same enumerated grammar. User or model code cannot invoke unrestricted Python or SQL.

## Selection and refinement

1. Start in a small grammar tier. Each paired run reveals the same first seeded random case.
2. For later targeted choices, sample up to 24 remaining cases uniformly. Rank them by count of competing predictions whose intervals stay disjoint after accounting for target precision, breaking ties by underrepresented stratum and prediction spread. The chooser reads operands and precision without reading targets. Random search simply samples an unseen case.
3. Reveal the target. A disjoint interval falsifies the candidate. Record source IDs, prediction interval, target, point residual and stratum. Missing operands supply no positive evidence.
4. If the tier is contradicted, expand to a predetermined tier and replay the revealed cases. Stop after at least three queried targets with a unique supported candidate or when the eight-label budget is exhausted. An unresolved tie abstains. Tier ordering provides a complexity bias. Applicability refinement uses documented scope and precision hypotheses.
5. Persist the selected expression before loading independent targets. Evaluate the frozen choice, retrieve pinned methodology spans and emit a versioned proposal awaiting review. Store prediction probes separately from revealed labels and labelled formula checks.

Higher-level precision is propagated from rounded child indices with fixed positive weights. Current inflation uses index and target envelopes appropriate to values printed with two decimals. Small floating-point tolerance is used only for numerical comparison. The reported point error uses central input values.
