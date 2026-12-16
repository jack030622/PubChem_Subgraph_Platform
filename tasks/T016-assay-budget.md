# T016 Activity embedding and per-assay source budget

Status: done
Owner: GPU3
Branch: agent/gpu/T016-assay-budget
Dependencies: T015

## Deliverables

Evaluate activity embeddings and target-specific selection budgets on new PCBA targets at matched inputs. Add the shared-observation sparsity test, freeze settings and score once.


## Evidence

The T016-20261216 experiment completed on GPU3 with ten new test AIDs, all five target split seeds and three label budgets. Predictions and train-only allocation policies were hashed before the single final scoring pass. The completion manifest accounts for 6,210 result rows. Optional Chemprop confirmation, training-only auxiliary supervision, supplementary controls and the single-source rank diagnostic completed. The main learned ranking and adaptive budget did not meet the improvement criteria.

- [Evaluation rules and replay](../docs/specifications/T016.md)
- [Decision](../docs/decisions/T016.md)
- [Results and completion checksum](../docs/research/T016-results.md)
- The experimental code revision is 452ed4d4739879e18c6355bb2c19825049b51f78. Validation covered AST parsing, scaffold consistency, all fixed query and matching observation masks, integer-allocation parity with exhaustive enumeration, and all ten result table checksums.
