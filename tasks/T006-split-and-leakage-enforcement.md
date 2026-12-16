# T006 Split and leakage enforcement

Status: in_progress
Owner: GPU3
Branch: agent/gpu/T006-splits
Dependencies: T001, T002

## Goal and deliverables

Implement three explicit protocols: phase-1 held-out observed edges for known molecules/AIDs; phase-2 molecule-identity/scaffold holdout for known AIDs; deferred phase-3 new-AID support/query split. Enforce label-access masks for each.

## Acceptance criteria

- Prove required split disjointness after standardization and duplicate grouping.
- Audit external-corpus overlaps and prevent hidden labels from re-entering evidence.
- Enforce vocabulary/IDF fit scope and query immutability.
- Represent phase-1 known-molecule/known-assay, phase-2 unseen-molecule/known-assay, and phase-3 new-assay task policies separately.
- In phase 1 hide every copy of the target outcome, including alternate SID/source mappings; in phase 2 hold out duplicate structures entirely.
- Distinguish a frozen unlabeled structural corpus from outcome-bearing evidence and document transductive structure access.
- Freeze split manifest hashes and test support/query label access.

## Evidence

- PR #4 training-view review fix by the local-notebook agent on `agent/local/T006-training-view-pr4`: `load_training_view(root, schema)` checks the completed split manifest, the split and label shard digests, and exact training edge membership before returning labels. The scoring truth shard can be absent.
- Implemented deterministic observed-edge, whole-identity and Murcko group splits with separate training/query/scoring views. Third-phase target support restriction is covered by a fixture.
- GPU3 bounded PCBA artifacts contain both classes for AID-504332 and AID-504339 for every train/query pair across the three primary split variants. Query positives are respectively 159/83 (edge), 155/84 (identity), and 160/86 (scaffold).
- Split tests cover shuffled input order, aliases/conflicts, scaffold disjointness, new-AID support, external structural overlap and training-view truth independence.
- Regression fixtures use a published split and cover missing or staging manifests, altered split metadata, and query labels mixed into the training shard even when its manifest digest is updated. The contract and integration suites passed locally (17 passed and 1 Windows symlink test skipped). `validate_scaffold.py` and `psp validate-config configs/datasets/pcba-bounded-v1.json` passed.
- Native-source SID/readout mapping remains pending in T002. Re-run the access audit on that snapshot before closing shared acceptance.
