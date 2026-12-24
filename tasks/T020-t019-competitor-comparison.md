# T020 Matched competitor comparison on the T019 PCBA split

Status: done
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

- On GPU3, claimed `agent/gpu/T020-t019-competitor-comparison` at
  `e788999ecbe6e546ae2bd63c591ec7113bde8def` and executed
  `cd33f059b7218088a1865480b6081571ef4bf479` in the new archive `T020-20261224`.
  Verified the read-only `T019-20261217` split and prediction checksums, including
  3,419 T019 files, 10 T018 feature files and 12 T019 source files.
- Completed both Morgan baselines, CLAMP, MHNfs and the PCBA-local AssayMatch
  representation followed by matched Chemprop 2.0.4. The
  [results report](../docs/research/T020/Report.md) records applicability,
  fallbacks, paired AP and the three comparison panels. MHNfs could score 59/240
  episodes with both support classes. CLAMP is exploratory because of
  pretraining-catalogue overlap and unresolved exact training membership.
- [Run configuration](../docs/research/T020/run_config.json) and
  [replay script](../experiments/t020_replay.sh) record the commands, enabled
  models, split hashes, and environment. [Model provenance](../docs/research/T020/model-provenance.json)
  records checkpoints, context, model settings, and the TRAK adaptation.
- Prediction seal SHA-256
  `9f1c7d03435513be915f579463364c2e6f4340d1e2844058e369f3730e6aa75c`.
  [Scoring manifest](../docs/research/T020/scoring-manifest.json) records query
  truth hashes and output hashes. All 1,200 T019 control AP values matched
  the rescoring pass. See the [CID audit correction](../docs/research/T020/overlap-correction-manifest.json)
  for the post-seal metadata correction. Raw predictions, attribution artifacts,
  logs, and the execution-byte code snapshot are in the GPU archive.
