# T003 BRICS and Morgan fingerprints

Status: in_progress
Owner: GPU3
Branch: agent/gpu/T003-shared-features
Dependencies: T001, T002, T006

## Goal and deliverables

Implement a shared, label-free BRICS structural vocabulary and a Morgan comparator with immutable binary encodings. State whether its structural fit corpus is strictly inductive or a frozen external/transductive snapshot.

## Acceptance criteria

- Freeze component IDs, vocabulary ordering, toolkit and representation policy.
- Test attachment labels, empty/all-OOV molecules and canonical reparse behavior.
- Separate fit/transform; queries cannot append columns. Global features and any cluster-ready encoding use no assay outcomes.
- Record Morgan parameters/collision semantics separately from interpretable BRICS component IDs.
- Measure vocabulary size, nonzeros per molecule and OOV/coverage on frozen pilot splits.

## Evidence

- Bounded pipeline implementation trained BRICS vocabularies on 9,997, 7,998 and 8,061 allowed structures for edge, molecule and scaffold splits. Vocabulary sizes are 1,795, 1,524 and 1,530.
- Immutable transform preserves attachment labels, sorted component IDs, explicit empty/OOV behavior and fixed Morgan parameters. Sparse Parquet rows are hash- and count-verified.
- Tests cover canonical reparse, OOV, empty decomposition, policy identity and deterministic ordering. A scaffold rerun with no observation or truth files reproduced the exact feature artifacts.
- [Bounded execution evidence](../reports/platform-core/README.md). Full acceptance remains tied to T002 native source provenance and T006 checks on that snapshot.
