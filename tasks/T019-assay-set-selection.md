# T019 Few-shot assay subset selection

Status: done for the registered PCBA pilot.
Owner: GPU3 / agent/gpu/T019-assay-set-selection.
Dependencies: T012, T013, T014, T015, T016, T018.

[Protocol](../docs/specifications/T019.md) · [Decision](../docs/decisions/T019.md) · [Results](../docs/research/T019-assay-set-selection-results.md) · [Replay](../experiments/t019_replay.sh)

## Completion evidence

- Freeze 11 independent source candidates, 7 meta campaigns, 4 development campaigns, 2 fresh evaluation campaigns and 22 previously evaluated campaigns. Source selection uses three campaign views of 512 observations each. Train with target support 32 and score the same queries across all five seeds. Audit complete connectivity, scaffold, role and label visibility.
- Finish 1,232 meta runs, 458 development runs, 2,802 distinct primary final fits and 178 distinct nested 8/16-shot fits. Archive 4,800 selector result rows and 2,400 graph result rows. Exclude undefined AP from paired macro estimates in the historical group.
- Fresh scaffold macro AP is 0.2327 with the proposed SSM set model, 0.2332 with random, 0.2381 with the development-fixed gradient baseline, and 0.2466 with target-only. Both primary comparisons miss the registered success criterion. SSM adds +0.00287 AP over BRICS-only in the two fresh campaigns and +0.00013 in the retrospective scaffold analysis. The source-set utility model remains close to its independent top-three control.
- With the same source and training rows, BRICS graph relations improve the fresh scaffold SSM-set arm from 0.2327 to 0.2571. Historical scaffold macro AP stays within 0.001 of the off condition. Treat the fresh result as descriptive for two campaigns.
- The complete BRAF keyset retry finds seven exact/clean assays with at least 128 observations and six documents at most. Two assays have at least 1,032 observations before scaffold splitting. The candidate pool is below the required eight independent source campaigns. CYP3A4 and EGFR cached snapshots have no assay of the required query size. Archive these eligibility findings separately. ChEMBL 0-shot and matched AssayMatch/TRAK remain unmeasured.
- Predictions, final truth checksums and CSV tables are complete in the GPU3 run artifact directory named T019-20261217. Verify COMPLETE.json, prediction-seal.json, nested-seal.json and code-sha256.txt. Execution configuration commit 4e772e5.
