# Molecule–assay prediction and useful support-assay selection

Status: accepted as the high-level research priority by the researcher on 2026-12-12.
Method choices and performance advantages remain hypotheses. No new executable evaluation protocol is accepted here.

## Context

The researcher explicitly requested documentation of three priorities:
prediction of previously unobserved molecule-assay combinations; choosing useful,
related support assays using contextual text and measured activity; and testing
whether molecular structure/subgraph relations further improve prediction.

## Decision

1. Treat **molecule-assay relation prediction** as the primary research outcome.
   Missing database combinations are prediction candidates, not inactive labels.
2. Make the utility of **support-assay selection** a central hypothesis. Explore
   assay representations combining contextual text/metadata with permitted
   molecule-activity observations. Relatedness is a candidate signal; utility is
   established by held-out target prediction at controlled budgets.
3. Test molecular embeddings, structural similarity and shared subgraphs as a
   separate source of predictive evidence. Shared BRICS/SSM vocabularies,
   clustering, retrieval and GBA from ADR 0002 support this objective; none is a
   required final model or a presumed improvement over Morgan or other baselines.

The detailed Korean statement is [research goals and hypotheses](../research/research-goals-and-hypotheses.md).
[The literature map](../research/literature-map.md) distinguishes established
methods, publication status, transfer limits and proposed project contributions.

## Consequences and boundaries

This updates the framing and research priorities of [ADR 0002](0002-reusable-vocabulary-and-retrieval.md).
Its recorded history is retained. Its evaluation order and the
[evaluation specification](../specifications/evaluation.md) remain in effect:
phase-1 masked observed edges, phase-2 unseen molecules on known assays, and
separately declared/deferred phase-3 assay transfer.

The target-label budget, output endpoint, actual PubChem pilot AIDs, compatible
source domain, split, metrics, encoder, predictor and graph implementation are
unresolved. T012's low-label settings are proposals. Any change to an executable
protocol requires a further recorded decision and aligned specs/tasks before use.
GS-Meta remains a secondary transfer/structural-prior check.

Publication of the requested summaries is authorized by the 2026-12-12 request.
Only original prose and references are included; no third-party assets or upstream
implementation are imported. This decision does not select a project license or
authorize paper/code/model redistribution.
