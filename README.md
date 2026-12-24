# PubChem Subgraph Platform

Research infrastructure for molecule-assay relation prediction, useful support-assay selection from contextual and activity evidence, and molecular structure/subgraph relations. Reusable BRICS/SSM vocabularies, clustering, retrieval/GBA, and secondary GS-Meta ablations are candidate supporting methods.

## Current state

A bounded CPU pipeline now validates artifact contracts, ingests the pinned PCBA snapshot, creates restricted split views and publishes sparse Morgan/BRICS features. See [execution results and commands](reports/platform-core/README.md). Native PubChem ingestion, exact retrieval and GBA remain separate implementation work.

## Start here

Current research notes (Korean, updated 2026-12-12):

- [Research goals and hypotheses](docs/research/research-goals-and-hypotheses.md): unobserved molecule-assay combinations, context/activity-based support selection, and molecular structure/subgraph evidence.
- [Reviewed literature and relevance](docs/research/literature-map.md): 13 core papers, publication status, method summaries, applicability, and source-use boundaries.
- [Research-priority decision, ADR 0003](docs/decisions/0003-molecule-assay-prediction-and-support-selection.md): records the researcher's current priorities; endpoints, label budgets, and new-assay protocols remain open.

1. Read [agent rules](AGENTS.md), the [two-agent workflow](docs/agent-workflow.md), [architecture](docs/architecture.md), [ADR 0002](docs/decisions/0002-reusable-vocabulary-and-retrieval.md), and the [current research-priority decision](docs/decisions/0003-molecule-assay-prediction-and-support-selection.md).
2. Review [data contracts](docs/specifications/data_contracts.md), [pipeline specifications](docs/specifications/pipelines.md), and [evaluation protocol](docs/specifications/evaluation.md). Use the [competitor models and controls](docs/specifications/competitor-baselines.md) when planning or reporting prediction experiments.
3. Select a ready task from the [backlog](tasks/README.md).
4. Preserve [baseline identities](manifests/baselines/pcba_handoff.json).

The [assay-selection meeting brief](docs/research/assay-selection-brief.md) compares AssayMatch, MetaHeta, and Assay2Mol and records questions still open for discussion. It is not an adopted change to the evaluation protocol. The local-notebook agent can take [T012](tasks/T012-assay-selection-task-framing.md) independently while the GPU-server agent continues implementation work on its own branch.

## Development

Create a new Python >=3.10 environment. Do not install into baseline environments.

```sh
python3.10 -m venv .venv
.venv/bin/python -m pip install -e .
psp --help
psp --version
.venv/bin/python scripts/validate_scaffold.py
```

The CLI exposes config, record and artifact validation, bounded ingestion, splits and feature generation. The tested Python 3.11 scientific environment is pinned in `requirements-platform.lock`. The CLI takes explicit runtime paths.

## Layout

- `src/pubchem_subgraph_platform/`: shared platform modules, including clustering, and CLI.
- `integrations/`: isolated SSM and GS-Meta adapters.
- `configs/`: versioned design templates, not runnable pipelines yet.
- `schemas/` and `manifests/`: artifact contracts and compact provenance.
- `experiments/`: retrieval, GBA, and structural-prior protocols.
- `tasks/`: task dependencies, acceptance criteria, and evidence.
- `tests/`: bounded fixtures, contract tests, and integration tests added with implementation.
- `reports/`: compact measured summaries only.

The first milestone is a fixed small PubChem assay pilot: Morgan/BRICS baselines, label-free structural clustering, exact retrieval, and GBA on held-out observed molecule-assay edges. Next, test new molecules on known assays and compare assay-specific SSM/BRICS reranking with the same baselines. New-assay transfer, large-scale deployment, and GS-Meta prior ablations remain later or parallel work. Expansion requires measured time, memory, storage, and retrieval quality. See [sources](docs/sources.md) for historical results and limitations.

No project license has been selected. Review licensing and preserve attribution before importing upstream code. Large data, indices, matrices, and checkpoints belong outside Git and outside baseline directories.
