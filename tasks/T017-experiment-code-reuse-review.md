# T017 Experiment code reuse review

Status: done
Owner: GPU3
Branch: agent/gpu/T017-code-reuse-review
Dependencies: T012, T013

## Goal and deliverables

Review the T014/T015 experiment source at commit 637761e42b141dfe8344008dcf192e5b15ab76a6 and map reusable behavior, required changes, and pilot-only code to T001, T002, T006, T003 and later tasks. Preserve historical experiments.

## Acceptance criteria

- Pin source identities and inspect experiment files and shared contracts.
- Record reusable functions, destination modules, compatibility gaps and evidence.
- Run bounded offline probes for material edge cases without training or data downloads.
- Define an ordered extraction and verification plan without claiming platform tasks complete.

## Evidence

- Report: [T014/T015 reuse review](../reports/T017/README.md).
- Pinned source: 637761e42b141dfe8344008dcf192e5b15ab76a6 from the GPU experiment branch. Review branch is based on main c4ee291a12e9a796a809cfa96863fd04926cbcca.
- Inventory: 38 experiment Python/Bash/JavaScript files, SHA-256 and function ranges in source_inventory.json. The report covers every listed file.
- Ran python -B scripts/review_experiment_reuse.py with the original checkout as read-only source. Four reusable behaviors and ten adaptation cases were reproduced on bounded synthetic inputs. No pilot data, query outcomes, network downloads or training were used. CPU allocation shim is documented for neighbor probes.
- python -B -X utf8 scripts/validate_scaffold.py and git diff --check passed. Python syntax and inventory/probe coverage checks passed. NumPy 1.26.4, SciPy 1.13.1, scikit-learn 1.5.2, RDKit 2023.09.6 and Torch 2.2.2+cu118 are recorded.
- T001, T002, T006 and T003 remain todo. No src/config/schema implementation or historical experiment files changed. The T016 research proposal remains separate.
- Next: implement T001 contracts, input identities, output-root protection and complete-artifact validation, then T002 standardization, T006 label views/splits and T003 shared structural features.
