# T020 Matched competitor comparison on the T019 PCBA split

Status: in_progress
Owner: Codex (GPU3)
Branch: agent/gpu/T020-t019-competitor-comparison
Dependencies: T021

Required experiment input: the sealed `T019-20261217` GPU run described in the
[pinned T019 task evidence](https://github.com/jack030622/PubChem_Subgraph_Platform/blob/562ab81b3fe3fd02868449b375cac03f0ebfb41a/tasks/T019-assay-set-selection.md).
The run provides the existing splits, source candidate bank, support sets,
queries, and reference results.

## Goal and deliverables

Evaluate the selected comparators on the frozen T019 PCBA task. Follow the
[GPU-server execution prompt](../docs/specifications/T020.md) and the
[project competitor reference](../docs/specifications/competitor-baselines.md).
Publish a compact report with the comparison tables and exact replay references.
Keep episode-level predictions and experiment artifacts in the run archive.

| Comparison | Target observations | Matched conditions |
| --- | ---: | --- |
| CLAMP | 0 | Target description and query structure. Score the T019 query in a separate zero-shot panel. |
| MHNfs, Morgan logistic regression, Morgan/Tanimoto k-NN | 32 | Use the original target support IDs and the same query. Report MHNfs episode coverage and the paired comparison cohort. |
| AssayMatch → T019 Chemprop | 32 | Keep the original Chemprop, candidate bank, target support, query, and downstream budget of 3 source assays × 512 observations. |

## Acceptance criteria

- Verify T019 run provenance and reuse its identity and scaffold folds, fresh and
  historical cohorts, label masks, and five seeds. Preserve the original run.
- Check external checkpoint and context provenance. Record missing data,
  ineligible episodes, and unresolved overlap, and report their effect on
  coverage. Keep only development data available for model selection.
- Compare AssayMatch with the existing matched T019 selector controls at 96
  optimizer updates. Compare the target-only models on a common eligible cohort.
- Seal predictions before loading query outcomes. Use the T019 AP aggregation
  and report separate 0-shot, 32-shot, and matched-selector results.
- Record the experiment commit, split and artifact checksums, commands,
  environment, evaluation counts, and outstanding gaps.

## Evidence

- Registered as a follow-up to the completed T019 PCBA pilot. The comparison
  reference entered main in [PR #5](https://github.com/jack030622/PubChem_Subgraph_Platform/pull/5).
- The GPU-server agent records ownership and the experiment branch when claiming
  this task.
