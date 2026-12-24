# Competitor models and controls for assay prediction

Use this reference when planning or reporting an experiment that predicts
molecule–assay activity. Select the comparator by the input available at
prediction time, the target label budget, and the output being scored.
Register the exact datasets, splits, budgets, and metrics in each task under
the [evaluation protocol](evaluation.md). [T013's literature map](../research/literature-map.md)
provides research context.

## Literature comparators

| Model | Use in this project | Inputs and evaluation constraints | Sources |
| --- | --- | --- | --- |
| **CLAMP** | Zero-shot binary activity ranking for a new assay | Use the target assay description and query molecular structures with zero target support labels. Record the checkpoint and pretraining snapshot. Screen out sample-specific outcomes in assay text. | [ICML paper](https://proceedings.mlr.press/v202/seidl23a.html) · [Author implementation](https://github.com/ml-jku/clamp) |
| **MHNfs** | Few-shot binary ranking against a published end-to-end predictor | Use the same labeled target support and query molecules. Give the model no experimental outcomes from the candidate source assays. Audit its pretrained checkpoint and molecular context set separately. The published setup uses known actives and inactives. Record applicability and use the same eligible episodes for paired comparisons. | [ICLR paper](https://openreview.net/forum?id=XrMWUuEevr) · [Author implementation](https://github.com/ml-jku/MHNfs) |
| **AssayMatch** | Test whether our source assay selector improves on a published selector | Rank the same source candidates by assay description using a TRAK-trained representation. Hold the downstream predictor, source data bank, selection size, number of predictor training rows, target support, and query fixed. Report the selector's training data and cost separately. | [Journal article](https://doi.org/10.1021/acs.jcim.5c02858) · [Author implementation](https://github.com/Ozymandias314/AssayMatch) |
| **BaSH** | Additional comparator for masked-edge experiments with observed source responses for the query molecule | Combine a structural fingerprint with the allowed historical activity profile of the query molecule. Mask held-out outcomes and match the available assay responses to the experiment's information and input-budget rules. | [BaSH paper](https://doi.org/10.1186/s13321-019-0376-1) |

Name adaptations where they appear in tables. Use **AssayMatch-local** for the
[T014 subset comparison](https://github.com/jack030622/PubChem_Subgraph_Platform/blob/6c3cf8b26d31b3e776d06cd3b747ac1e6149f3bb/docs/specifications/T014.md)
and **AssayMatch → T019 Chemprop** for the selector evaluated inside the T019
prediction setup. Report a plain description-similarity selector under its
own name.

## Simple baselines and matched controls

| Research question | Comparison |
| --- | --- |
| What can a simple target-only model predict from molecular structure? | **Morgan + logistic regression** fitted on the permitted target labels. For a single-class support set, use a constant score based on the support positive rate and count the fallback. |
| Does the proposed molecular representation improve retrieval or prediction? | **Morgan/Tanimoto k-nearest neighbors** using the permitted labeled training molecules. Freeze the neighbor count, weighting, tie-breaking, and fallback before final evaluation. Hold the neighbor corpus and scoring rule fixed when substituting BRICS or SSM. |
| Does selecting source assays improve the downstream model? | **Same Chemprop** with target-only, random source selection, pooled source rows, the development-fixed selector, and the proposed selector. Match the source observation budget across source-using arms. Include a text selector or activity association such as shrunk absolute φ when the task makes the corresponding information available. |
| Do query-time source responses help predict a missing relation? | Run the structure-only baseline and **Morgan + source responses + logistic regression** under the task's observation mask. Compare random, pooled, text- or activity-selected responses at the same per-molecule budget. List unrestricted all-source results with their larger realized budget. |

Keep the role of the Morgan **fingerprint predictor**, Morgan/Tanimoto **neighbor
ranking**, and Morgan **source assay selector** explicit in tables.

## Worked example for the T019 follow-up

Reuse the sealed PCBA AIDs, source bank, target support and query IDs, molecule
identity/scaffold partitions, and five seeds from the
[T019 specification](https://github.com/jack030622/PubChem_Subgraph_Platform/blob/562ab81b3fe3fd02868449b375cac03f0ebfb41a/docs/specifications/T019.md).

| Comparison | Target support | Source information |
| --- | ---: | --- |
| CLAMP | 0 | Frozen model, target description and query structure. Report in the 0-shot panel. |
| MHNfs, Morgan + logistic regression, Morgan/Tanimoto k-NN | 32 | Reuse the same support IDs and labels. The two Morgan predictors fit or retrieve from target support only. MHNfs uses its audited pretrained model and context. |
| AssayMatch → T019 Chemprop and the T019 selector baselines | 32 | Reuse the same fixed source candidate bank. Train Chemprop with three sources × 512 observations for selected-source arms, the same total observation count for pooled, and the registered updates and settings. Inference uses the query molecular graph. |

Use the existing target-only, random, pooled, development-fixed, and proposed
T019 arms as anchors after confirming query IDs, configuration and aggregation.
Keep fresh and historical campaign summaries separate. The fresh scaffold
cohort has two campaigns, so report its estimates as exploratory. The
[T019 results](https://github.com/jack030622/PubChem_Subgraph_Platform/blob/562ab81b3fe3fd02868449b375cac03f0ebfb41a/docs/research/T019-assay-set-selection-results.md)
document the completed comparisons and the remaining matched AssayMatch/TRAK
comparison.

## What to record in future task reports

1. **Protocol.** Record the endpoint, label mapping, snapshot and split IDs or
   hashes, support and query definitions, seeds, and train-time and query-time
   evidence. State the number of target labels, number of selected source
   assays, observed rows per source or per query molecule, and candidate pool.
2. **Comparator and fit.** Pick an applicable literature comparator and simple
   baseline. Record upstream code revision, checkpoint/version, dataset and
   fit scope, model settings, and any adaptation. Check external training and
   context material for overlap with evaluation assay IDs, campaigns, and
   molecular identities or scaffolds relevant to the split. Label results with
   unresolved provenance as exploratory and give the reason.
3. **Results.** Report each comparator on the same held-out query and support
   budget within its evaluation condition. For binary ranking report assay or
   campaign macro AP as defined by the task, paired ΔAP, uncertainty where
   supported, and coverage and exclusion counts. Compute paired results on
   the common eligible episodes. List unavailable comparisons and the reason,
   and identify any training-only fallback used for full-cohort scoring.
4. **Evidence.** Freeze model choices before scoring final outcomes and retain
   seeds, config hashes, predictions, and the scoring manifest. Where a
   selector is the contribution, record its source-data access and compute
   separately from downstream training and inference.

A publication's reported score is a literature reference. Project result
tables use scores from the registered project data and evaluation protocol.
