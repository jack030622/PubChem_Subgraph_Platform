# T013 Research literature, priorities, and hypotheses

Status: done
Owner: local-notebook agent
Branch: `agent/local/T013-research-summary`
Dependencies: T000

## Goal and deliverables

Document the literature reviewed in the research conversation and the researcher's
2026-12-12 priorities: prediction of unobserved molecule-assay combinations,
selection of useful support assays using context and observed activities, and
testing molecular structure/subgraph relations. Publish compact original summaries
and citations to a GitHub task branch and retain the same documents locally.

## Acceptance criteria

- Record the user's high-level research direction without silently approving new
  splits, endpoints, label budgets, pilot AIDs, or claims of measured improvement.
- Give each reviewed paper its year/status, short method summary, relevance, and
  limit. Distinguish published results from project hypotheses and preprints.
- Publish original paraphrases and source links only; do not redistribute paper
  PDFs, figures, tables, publisher prose, upstream code, weights, or data.
- Preserve the GPU agent's implementation files and the original T012 checkout.
- Run scaffold/link checks and whitespace checks, record unresolved decisions,
  commit, and publish only the task branch under the user's current instruction.

## Evidence

- Claimed 2026-12-12 before substantive documentation work. Clean worktree created
  from fetched `origin/main` at `92d3954f04fc8e7bc78f0f6bba1c85448835799b`.
- Original T012 checkout remains clean at `25a257ba8260c8a50e7c544cc535886df090134f`.
  Its unpushed commits remain separate. No implementation task ownership is claimed here.
- Deliverables: [13-paper literature map](../docs/research/literature-map.md),
  [research goals and hypotheses](../docs/research/research-goals-and-hypotheses.md),
  and [ADR 0003](../docs/decisions/0003-molecule-assay-prediction-and-support-selection.md).
  README, workflow, historical-brief notice and source index link the new material.
- Source checks on 2026-12-12: official PMLR/ICLR/NeurIPS/ACL proceedings, ACS DOI
  records and indexed abstracts, Springer PCAM page, Nature/author ActFound sources,
  MetaHeta arXiv and MCML workshop listing, and CellGemma model card/report. The map
  records partial publisher full-text access rather than claiming a new full-paper
  replication. AssayMatch journal/preprint numbers and the earlier Task Hardness
  source-selection description are explicitly corrected.
- Validation: `git diff --check` passed; `python -X utf8 scripts/validate_scaffold.py`
  passed (JSON, Python syntax, local Markdown links, task DAG, baseline pin, CLI).
  The UTF-8 switch avoids the Windows cp949 failure previously recorded for T012.
- Content review: 13 core paper rows; original Korean paraphrases and direct
  citations only. No paper PDF, copied figures/tables/prose, code, data or weights
  added. Existing local paper files remain outside the repository. No runtime,
  schema, config, evaluation spec, T001, historical ADR or T012 task file changed.
- Open decisions: `k_target`, endpoint/output, actual AIDs, source compatibility,
  observation/candidate budgets, splits, metrics and method architecture. No new
  experiment or performance gain is claimed. The earlier conference discussion
  did not select a submission venue, so no venue/deadline is adopted here.
- Deliverable commit: `c018819a9d704e111820b2733b0490f1e205c812`
  (`T013: document reviewed literature and research hypotheses`). This Evidence
  update is a separate follow-up commit.
- Publication: task branch pushed and its remote SHA verified through the GitHub
  connector. [Draft PR #1](https://github.com/jack030622/PubChem_Subgraph_Platform/pull/1)
  provides a reviewable diff. Remote `main` remains at the recorded base; no merge.
- The first push was rejected by automated approval review based on the older
  no-push instruction. After presenting the user's newer explicit GitHub request
  and the nine-file Markdown-only scope, the same publication was approved.
  A per-command `safe.directory` list for the two project paths addressed the
  sandbox/user ownership mismatch; no global Git setting or file permission changed.
- Git identity was missing in this environment. Commits use the existing T012
  agent identity via per-command options, without changing user/global Git config.
- Next action: researcher/mentor review of the documented hypotheses and the open
  protocol choices; implementation ownership remains with the respective tasks.

## Integration evidence, 2026-12-16

- PR #1 was merged into main at d991f987f5f08b22fe6b16ee3ec1e506d898a0d6 under the researcher’s integration request. Earlier no-merge statements above describe the original publication.
- Merged main into agent/gpu/T015-edge-study, retaining T013, T014 and T015 in the task index. Only the task-index insertion conflicted. Both sides were preserved.
- Re-ran python3 -B -X utf8 scripts/validate_scaffold.py and git diff --cached --check successfully. Confirmed experiment code, results, configurations and T001–T012 task files match the pre-integration GPU commit.
- T012 recovery and platform implementation remain separate follow-up tasks.
