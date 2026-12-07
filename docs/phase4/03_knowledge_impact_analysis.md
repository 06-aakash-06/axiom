# Knowledge impact and historical replay

A local, content-addressed investigation log stores verified claims and their originating questions. Its reverse index maps observations, vintages, publication families, concepts, series, data snapshots, documents, rule versions and review events to claims and investigations. It projects lightweight graph edges on demand over the existing SQLite fact store and rule ledger.

A rule event requires a distinct approved predecessor and an active replacement for the same operation. A publication event requires a source-verified edition present in the local archive. The CLI evaluates explicit events. It classifies claims as unaffected, requiring revalidation, revalidated unchanged, revalidated with a changed result, no longer supported, or historical and preserved. Revalidation does not rewrite the original record.

Current replay applies the active rule decision. Historical replay applies the pinned approval decision, snapshot and source evidence. On sandbox rollback to V2, the V3 linked-history answer still verifies historically and loses current support. A Current-series claim originally produced under V3 revalidates with the same number. The remaining 27 claims were unaffected by that rule event.

August's first published headline observation is 4.82% in the September 14 release. The October 12 release gives 4.83%. The sole follow-latest claim revalidated to 4.83%. The separately pinned 4.82% historical claim replayed unchanged. The other 27 claims were unaffected. A follow-latest investigation pins what was available at submission time and tracks later editions separately.

The prototype replays against the mounted December 4 store and its captured documents. Mounting more than one snapshot concurrently and automatically ingesting publication events remain future work. A dependency link and provenance digest are reproducibility controls, with local OS ownership as the trust boundary.
