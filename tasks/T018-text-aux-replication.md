# T018 · Text at low overlap and training-only source supervision

Status: done
Owner: GPU3
Branch: agent/gpu/T018-text-aux-replication
Dependencies: T016

## Deliverables

Audit eligible campaigns and freeze data partitions before evaluation. Run the two
registered replication hypotheses with five seeds and an independent scaffold
partition. Preserve predictions, resource records, seal and score once.

## Evidence

All registered predictions and paired controls completed. The fixed truth was scored after prediction locking. Graph packing parity, molecular identity and scaffold leakage checks, grouped role separation, and matched auxiliary-label counts passed.

- [Protocol and replay](../docs/specifications/T018.md)
- [Results and completion evidence](../docs/research/T018-results.md)
