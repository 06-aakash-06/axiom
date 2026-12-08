# Phase 6B.2 diagnosis and decisions

## Root causes

- **I14.** Phase 6B.1 generally assigned the first date to the reference slot. “Subtract April from May” assigns April to the baseline and May to the reference. Reconciliation overwrote the proposal's correct April baseline. Semantic verification checked the accepted plan against the same assigned slots. Source and arithmetic replay then correctly reproduced **−12.47** for the wrong expression.
- **I21.** The date binder set the operation to subtraction when it saw “from May to June.” That construction determines direction. Both subtracting index levels and computing relative change remain plausible.
- **I24–I27.** The category recognizer interpreted “for the same series” as an explicit unknown commodity. The pending constraint then blocked the state and measure changes. I27 supplied an explicit potato category and cleared the phantom constraint, but the rejected intermediate turns had lost their expected continuity.
- **I36.** The short override recognizer left “now” as an unmatched token and deferred to a generic model clarification with no conflicting scope evidence.

## Statistical contract

The reference and baseline are bound by the links between date mentions. In subtraction, the object of “subtract” is the baseline and the complement of “from” is the reference. For infix “minus,” the left operand is the reference. With “from A to B,” B is the reference. The complement of “compared with” or “than” is the baseline when the construction identifies the reference. “Since A” can use the verified reference in context. Explicitly reversed chronological subtraction is valid. Unordered or unrecognized pairings prompt for the roles. The existing year-resolution rules still require clarification for a potentially cross-year December/January comparison with an omitted year.

The accepted-plan trace records reference month, baseline month, mathematical operator, input measure and output unit. Each observation uses the same verified scope except for its role's period. The pre-retrieval verifier reparses the original text against the applicable session and pending constraints and checks both date roles and the operation. It reads neither the model's slots nor the reconciler's assigned evidence slots. The text parser is shared, so systematic parser errors remain possible. The deliberate plan-swap test corrupts the accepted plan and the reconciler's slots and checks that retrieval never runs.

Operand claims are checked in role order and each source is independently verified. Rendering computes the accepted operator on published values. A separate fractional replay from the retrieved centi-units checks observation order, scope, unit and displayed value.

| User evidence | Contract |
| --- | --- |
| Index points or explicit subtraction of index levels | Signed reference index minus baseline index, in index points |
| Percentage points or a clearly directed comparison of published inflation rates | Signed reference rate minus baseline rate, in percentage points |
| Month-on-month wording or the supported immediately preceding month construction | 100 × (reference index − prior index) ÷ prior index, rounded to four places. The baseline is the preceding calendar month and must be positive. |
| Index movement or relative comparison with omitted units | Ask for index points or percentage change, including when the date direction is clear or the model confidently proposes subtraction. |
| Explicit subtraction via “subtract,” “minus” or “difference” | Use subtraction when the measure and roles are established. An omitted or ambiguous input measure still requires clarification. |
| Standalone percent-change wording without a month-on-month convention | Ask the user to specify month-on-month change or a point difference. General relative-change and arbitrary-baseline percentage operations remain outside this phase. |

Higher and lower comparisons with a point unit return a signed reference-minus-baseline result. A nominally reversed month-on-month request whose baseline is later than its reference is rejected under the existing month-on-month definition. The test independently calculates both possible relative differences and confirms that exchanging the denominator does not merely change the sign.

## Conversation

Recognized references to the same, previous or established series, statistic, commodity or scope are treated as references during scope scanning. A short, recognized override preserves unspecified dimensions from verified context. A generic model clarification can be overruled when the turn's explicit evidence and residual wording qualify. The parser continues checking the rest of the turn for unknown entities and explicit constraints, and a contextual reference requires prior verified scope.

Failed turns preserve the last verified scope and claims. Pending fields block dependent requests until explicitly corrected, abandoned or superseded by a fully specified independent request. In particular, the rejected Suburban override remains unresolved through the next dependent month request, and Rural resolves the sector while retaining that pending month. Each replay session has its own state.

## Historical conventions

The frozen 36-turn H13 expectation accepts an index-point subtraction for an unspecified “change … compared with” request. This phase requires clarification, and the unchanged historical scorer counts that outcome as a rejection. The 48-turn I21 frozen label already required clarification for analogous wording.

Two predecessor unit-test expectations changed prospectively in the active suite. The cross-year direction test now explicitly requests index points. The test that accepted a grounded model's choice of units now asserts that the same ambiguous text produces no claims. The predecessor file and its original hash remain available from the baseline commit. The first offline log preserves both predecessor assertion failures. The first focused log preserves a regression assertion that expected a particular synonym and was tightened to check the actual directional clarification.
