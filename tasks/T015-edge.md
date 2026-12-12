# T015 Observed edge masking and selective transfer
Status: done
Owner: GPU3
Branch: agent/gpu/T015-edge-study
Dependencies: T014
Goal: measure selection utility and shared structure on a bounded set of known assays. Freeze labels and test once.

## Evidence

[Report](../reports/T015/README.md) · [Protocol](../docs/specifications/T015.md) · [Replay](../experiments/edge_replay.sh)
Run T015-20261212 on GPU3. Code 576b85e878683c47672ced508f3da41df7221535, packaging 5af0aae.
Commands included python experiments/edge_audit.py, edge_freeze.py, edge_extra_freeze.py, edge_aux_freeze.py, edge_score.py, edge_summary.py, edge_view.py and python scripts/validate_scaffold.py.
120 matched audit folds, all four-value predictions checked against repeated implementations where available, 840 joint and 432 auxiliary jobs plus 60 optimized SSM folds. 3600 main, 10600 exploratory, 336 auxiliary rows. No excluded seed blocks.
Scores SHA-256 6a9e5dcfb8403408f3e5676d34777a094361de2700cad4041ca3858b3f3c553d. Frozen core 445bea718fec3e9f800cfe7fb54c243722e418e605b4f19cb4aa9afb01a54f40. Versioned input and output hashes in run manifest.json.
Open questions include campaign and scaffold separation, sparse anchors and per-assay measurement budgets. External SSM adapter files and supplied directed BRICS source remain private, outside the repository.
