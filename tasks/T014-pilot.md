# T014 Independent ChEMBL transfer pilot
Status: done
Owner: GPU3
Branch: agent/gpu/T014-assay-pilot
Dependencies: T000
Scope: isolated user-requested experiment. Preserve ADR 0002. Report eligibility, paired selection, Chemprop and BRICS, including missing comparisons and reasons.

## Acceptance criteria
Two bounded API pilots where eligible, source-only limited AssayMatch with matched Chemprop, shuffled and molecule controls, fixed-support BRICS, matched masks, measured effects and failure cases. No claim of an exact author replication or new-scaffold generalization.

## Evidence
- GPU branch agent/gpu/T014-assay-pilot from 92d3954. Implementation 31b0f66, evaluation 4a5a83e, EGFR preflight 80401eb, reports 02b0393. Files in experiments/, docs/specifications/T014*.md, docs/decisions/T014.md and reports/T014/. No pushes.
- Rerun per experiments/reproduce.md. Measured results and hashes in reports/T014/CYP3A4.md and EGFR.md. Artifact root GPU run T014-20261212. Snapshot and analysis package SHA256 7d61b63995596a6a271296d7c6dd0c748523caa9a02e2e2d1419c379e1debd27.
- python experiments/audit.py and evaluate.py for 340 and 203 passed (207 predictions per target), manifest.py checked 555 and 552 files. Masked replay passed. python scripts/validate_scaffold.py passed. node experiments/test_T014.js on generated offline viewer passed 52 states.
- Limits include skew and undefined AP, limited development data, protocol ambiguity, 10 checkpoints with source-only TF-IDF adaptation, no SSM or scaffold generalization. Follow-up should test independent assays with adequate positive and negative counts.
