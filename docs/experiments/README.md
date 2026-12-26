# Post-submission experiments

These experiments were performed after the evaluator release `1a63ac9`. Their candidates were developed in an isolated worktree and were not integrated into that release. This document presents a sanitized summary. The public repository does not contain the experimental implementation, private fixture references or raw evidence, so the results cannot be independently reproduced from the public repository alone.

## Semantic Intelligence V3

A correctly replayed calculation can still answer the wrong question if a plan omits a requested condition or reverses a comparison. The experimental intervention checks grounded plan intent against the request, strengthens quarterly-method extraction, and handles additional basket and threshold expressions. It preserves clarification where the existing plan cannot represent the request.

The experiment used frozen fixture proposals, deterministic binding and execution, and separate references. It did not use fresh model inference. Development intent correctness improved from 12/20 to 20/20, and numerical slots from 15/20 to 20/20. On a 10-case holdout frozen before candidate evaluation, intent correctness improved from 6/10 to 8/10, and numerical slots from 5/7 to 6/7. The candidate still accepted one incorrect plan and unnecessarily clarified one answerable case. Saved-plan replay preserved 12/12 benchmark results and 96/96 slots, conditional on the existing plans. The small holdout and remaining semantic errors prevented an integration recommendation.

## External Evidence V2

The historical hybrid questions often returned passages with missing or mismatched event periods, geography or publication information. The experimental intervention distinguishes verified support, contextual material and rejected material. Context can be displayed with limitations but cannot complete an evidence obligation. It also requires explicit coverage of each requested month.

On 20 synthetic development fixtures, classification improved from 11/20 to 20/20. A corrected 10-case replay improved from 5/10 to 10/10, but the initial holdout outputs were inspected before timestamp errors in the fixtures were corrected. The corrected replay is therefore non-blind diagnostic evidence. No fresh search or model inference was performed, and historical recordings did not retain sufficient source bodies to measure retrieval recall. A new untouched holdout and end-to-end validation are needed before integration.

The historical report marked one of 17 external claims as supported. The later stricter audit classified that passage as contextual and found zero fully verified obligations. The two hybrid questions remained partial.
