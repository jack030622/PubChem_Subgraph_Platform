# T012 Assay-selection task and pilot decision brief

Status: done
Owner: local-notebook agent
Branch: `agent/local/T012-assay-selection`
Dependencies: T000

## Goal and deliverables

Create a reviewable decision brief for the first assay-selection virtual-screening experiment. Start from [the shared literature brief](../docs/research/assay-selection-brief.md) and the accepted ADR 0002. Keep the current phase-1/phase-2 contract intact while evaluating whether a low-label target-AID pilot should be added or prioritized. This is suitable for the local-notebook agent and can run independently of T001 implementation on the GPU server.

## Acceptance criteria

- Compare at least two concrete task definitions: current known-assay phase-1/phase-2 retrieval/GBA and a target-assay low-label source-selection pilot. State query, available labels, output, candidate pool, and decision value for each.
- Ground the comparison in AssayMatch, MetaHeta, and Assay2Mol with precise paper sections/figures/tables. Distinguish published results from inferences and project hypotheses.
- Draft a bounded PubChem AID eligibility and outcome policy, split/label-access diagram, required metadata, and failure modes without downloading the full corpus or launching training.
- Specify baseline selectors, fixed downstream predictor, matched budgets, primary metrics, and ablations that isolate assay selection from vocabulary, candidate retrieval, GBA, and graph effects.
- Write unresolved choices as explicit recommendations for the researcher/mentor. Do not mark a new scientific protocol accepted or edit ADR 0002 until a decision is made.

## Evidence

- Deliverable: [T012 decision brief](../docs/research/T012-assay-selection-decision-brief.md). It compares accepted phase 1/2, a proposed 32-label target-AID source-selection pilot, and a deferred protein-text task. It includes bounded eligibility/outcome rules, split and label-access diagram, selectors, matched predictor/budgets, metrics, ablations, failure gates and researcher/mentor decisions.
- Sources checked 2026-11-12: [AssayMatch](https://arxiv.org/html/2511.16087) §3, §4.2, Fig. 3, Table 1; [MetaHeta](https://arxiv.org/html/2610.07079) §5.1–5.3, Fig. 3, Table 2, Appendix A.2; [Assay2Mol](https://aclanthology.org/2025.emnlp-main.1390.pdf) §3.2–3.4, Fig. 1, Table 2, Appendix A.5 Fig. 9; [PubChem BioAssays](https://pubchem.ncbi.nlm.nih.gov/docs/bioassays) and [outcome tags](https://pubchem.ncbi.nlm.nih.gov/docs/bioassay-tag-names). Published results, inferences and project hypotheses are separately labeled in the brief.
- Branch: `agent/local/T012-assay-selection`; base `main`/`origin/main` `92d3954f04fc8e7bc78f0f6bba1c85448835799b`. T001 implementation files, ADR 0002 and evaluation specification were not edited.
- Checks: `git diff --check` passed. `PYTHONUTF8=1 python scripts/validate_scaffold.py` passed (JSON, Python syntax, local links, task DAG, baseline pin, CLI). Plain `python scripts/validate_scaffold.py` failed on Windows default cp949 while decoding UTF-8 Markdown; this is an environment encoding issue, not a scaffold/content failure.
- Data/feasibility: no PubChem data downloaded, no AID eligibility inspected, no training run. Pilot numbers are proposed caps, not observed counts; no artifact IDs or hashes exist. If six independent sources and three target campaigns with measured candidate pools do not qualify, report infeasibility rather than relaxing eligibility after seeing outcomes.
- Open decisions: priority relative to phase 1/2, actual AIDs/snapshot, target-label budget, binary outcome and conflict policy, same-protein versus homologous transfer, and criteria for a molecule/scaffold-disjoint claim. Next action: bounded metadata preflight and researcher/mentor review; a later ADR/spec update is required to adopt a new protocol.
- Deliverable commit: `d152bec31d13c68cca727837689e8d0cde5588b4` (`T012: frame assay-selection pilot decision`). This Evidence SHA is recorded in a separate follow-up handoff commit.
