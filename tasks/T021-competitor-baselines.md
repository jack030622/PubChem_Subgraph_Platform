# T021 Competitor models and controls

Status: in_progress
Owner: local-notebook agent
Branch: `agent/local/T021-competitor-baselines`
Dependencies: T013

## Goal and deliverables

Record the selected literature comparators and simple controls for reuse in
future assay-prediction tasks. Use the T019 follow-up as a worked example.

## Acceptance criteria

- Document CLAMP, MHNfs, AssayMatch, Morgan logistic regression, and Morgan/Tanimoto
  nearest neighbors with their supported inputs, label budgets, and roles.
- Record matched Chemprop controls, provenance and overlap checks, and reporting
  rules for unmatched or unavailable comparisons.
- Link the reference from the evaluation protocol and repository entry point.
- Pass the repository documentation checks and provide reviewable GitHub evidence.

## Evidence

- Scope claimed on the task branch before preparing the reference.

- Added the [competitor model reference](../docs/specifications/competitor-baselines.md) with links from the
  [evaluation protocol](../docs/specifications/evaluation.md) and
  [repository entry point](../README.md).
- The T019 example records the planned comparisons. New baseline results
  require an experiment run with separate provenance and scoring evidence.
