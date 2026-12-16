# T012: assay-selection virtual-screening decision brief

Status: proposal for researcher/mentor review (2026-11-12). This does not amend [ADR 0002](../decisions/0002-reusable-vocabulary-and-retrieval.md), the [evaluation specification](../specifications/evaluation.md), or T001's pilot. No PubChem AID or outcome policy is approved here.

## Recommendation and task choices

Complete the bounded known-AID phase-1/phase-2 pilot first. In parallel, do a metadata-only preflight for an additional **target-AID, 32-support-label source-selection** experiment. Proceed with that experiment only if independent source assays, a measured candidate pool, and campaign relationships can be audited. The shared BRICS/assay-specific SSM selector is a *project hypothesis*, not a reported advantage. Keep a `k=0` description-only analysis separate: target-label-fitted SSM is unavailable at zero labels.

| | A. Accepted phase 1/2 | B. Proposed low-label target-AID pilot | C. Later protein-text task |
| --- | --- | --- | --- |
| Query | Known AID plus molecule; mask an observed edge (phase 1), then hold out molecule identity/scaffold (phase 2) | Existing target AID with description/target metadata and 32 observed support molecules; rank source AIDs first | Protein/phenotype text, possibly no query AID |
| Allowed target labels | Other permitted AID observations, under the registered phase-specific mask | Exactly 32 support outcomes; candidate outcomes sealed until scoring | Zero; no target-specific supervised SSM |
| Output | Molecular retrieval evidence and GBA hit score | Selected source AIDs and fixed predictor's ranking of target-measured candidate molecules | Retrieved assay context and/or generated molecules, a different task |
| Candidate pool | Registered held-out observed edges | Up to 2,000 distinct measured target-AID molecules, fixed before selector runs | Requires a separate fixed-pool definition |
| Decision value | Feasibility and new-molecule generalization for the accepted direction | Incremental utility of source-assay selection at low target-label budget | Different discovery use case; defer |

B is new-assay transfer relative to A and must be reported separately. B does not establish new-molecule transfer unless candidate identities/scaffolds are also disjoint from source and support structures.

## Literature: result, inference, hypothesis

| Paper and location | Published method/result | Boundary for our claim |
| --- | --- | --- |
| [AssayMatch §3, §4.2, Fig. 3, Table 1](https://arxiv.org/html/2511.16087) | A new assay **description** selects training assays using embeddings tuned on per-assay TRAK attribution; held-out assay labels and molecular contents do not drive selection (§3). ChEMBL IC50 descriptions were split within six selected targets; activity threshold was IC50 < 1 µM and metric micro-AUROC. Its AULC beat the plain embedding selector in 9/12 model–target comparisons (Table 1). | Strong text/assay-selection precedent, but no PubChem fixed-pool BRICS/SSM result or general new-protein test. Full TRAK-tuned replication is distinct from a plain-text baseline. |
| [MetaHeta §5.1 Fig. 3, §5.2 Table 2, §5.3, Appendix A.2](https://arxiv.org/html/2610.07079) | Controlled assay heterogeneity hurt meta-learning; its controlled auxiliary ordering used molecular Tanimoto (§5.1). FS-Mol used 4/8/16/32 target observations and up to five description-related auxiliary assays of up to 512 records each; MetaHeta led 7/8 metric–context combinations. BindingDB retrospective optimization uses continuous affinity. | Motivates related-assay evidence and a Morgan comparator in a **few-shot** setting. It does not establish zero-shot or binary PubChem hit-ranking gains for our selector. Retrospective optimization is not prospective experimental validation. |
| [Assay2Mol §3.2–3.4, Fig. 1, Table 2, Appendix A.5 Fig. 9](https://aclanthology.org/2025.emnlp-main.1390.pdf) | Protein/phenotype text retrieves and filters PubChem AIDs, considers counterscreens, and then **generates SMILES**. Table 2 and Appendix A.5 analyze relevance using docking; the four-protein context swap had modest mean high-versus-low relevance effects. | Supports assay-role/relevance review. Its output and docking metric are not measured hit ranking in a fixed pool. Its direct-query-protein exclusion fits its task, not automatically ours. Counterscreen activity must not become primary-assay inactivity. |

**Inference:** heterogeneous/irrelevant context may hurt prediction, so judge selection by hidden target outcomes, not semantic or fingerprint agreement. **Unproven hypothesis:** shared BRICS and source/target SSM contain selection signal beyond text, target metadata, and Morgan at matched budgets.

## Bounded PubChem preflight and draft policy

T012 downloaded no corpus and inspected no actual AID. The following are proposed eligibility rules, not verified AID properties. [PubChem BioAssay documentation](https://pubchem.ncbi.nlm.nih.gov/docs/bioassays) distinguishes AID, tested SID, and available CID/structure mappings and exposes per-AID description/data routes. [PubChem outcome tags](https://pubchem.ncbi.nlm.nih.gov/docs/bioassay-tag-names) distinguish active, inactive, inconclusive, unspecified, and probe.

1. Search at most two target/family terms, review at most 30 AID descriptions, and manually assess at most 10 AIDs for assay role and endpoint. Record query, retrieval date, snapshot/revision, selected/excluded AIDs and reasons. Target-name similarity alone is insufficient.
2. Target AID eligibility: small-molecule screen; documented endpoint, protocol/outcome rule and target; SID-to-structure mapping; at least 1,032 unique usable structures after exclusions (32 support plus at least 1,000 evaluation candidates); both binary classes in evaluation. Random support samples with no active remain reportable, not resampled until favorable.
3. Source eligibility: same target or documented related family, compatible activity direction/endpoint, at least six independent source AIDs per target so choosing three is a real selection task, no target campaign or target-AID copies. Review primary, confirmatory, and counterscreen links manually. Cap feasibility inspection at 5,000 raw rows per source AID. Exclude same-campaign confirmatory retests from the primary source pool; analyze them only as a marked sensitivity case.
4. Freeze up to three target AIDs from distinct campaigns, the source shortlist, sampled record IDs, snapshot and SHA-256 hashes before fitting. If fewer qualify, report feasibility failure instead of post-hoc relaxation. Caps are planning budgets, not observed counts or power estimates.

Compare two pilot layouts in the preflight: **independent same-protein assays** (preferred first choice, tests assay-condition compatibility) and **documented homologous-target assays** (tests protein transfer). Report them separately. Reject a layout if sources are target-hit follow-ups or assay directions are incompatible.

**Draft binary view:** preserve each AID–SID raw outcome, readout, unit/qualifier, condition, revision and CID mapping. Standardize structures under one versioned rule and group identical structures before splitting. For a manually reviewed single endpoint, `active=1`, `inactive=0`; keep `inconclusive`, `unspecified` and `probe` separate and out of primary binary scoring. Missing is unmeasured, never 0. Retain conflicting repeated molecule–AID observations and exclude them from primary binary scoring until a versioned aggregation rule is approved. Never merge primary, confirmatory and counterscreen labels or average IC50/AC50 without a separate endpoint policy.

**Split and label access** (one target held out by campaign/AID; repeat on other target campaigns):

```text
Frozen snapshot and raw AID/SID/CID mappings
  development campaigns → fit selector, predictor, hyperparameters, budget on
                          inner validation only
  held-out target campaign → description/metadata visible
      32 random observed support labels → few-shot adaptation only
      fixed measured candidate IDs → structures visible as declared;
                                     outcomes SEALED until one-time scoring
  eligible independent source AIDs → training outcomes visible after campaign,
                                      identity and duplicate-result exclusions
```

Fit strict-inductive vocabulary/IDF/clusters on permitted training structures and transform support/candidates without extension. A separately labeled transductive structural run may include unlabeled candidate structures; neither setting may use candidate outcomes. Target SSM fits only the 32 support labels. Mask duplicate hidden results across SIDs, CIDs, AIDs, retests and graph edges. If too few development AIDs exist to train a selector, restrict the experiment to fixed heuristics and report learned-selector infeasibility.

## Matched comparison and measures

Primary comparison fixes the **same candidate IDs**, 32 support observations, at most **three source AIDs**, at most **512 source observations per AID** (1,536 total), source-sampling seed and downstream predictor for every selector. The 512 cap is a practical starting budget inspired by MetaHeta, not an optimized setting. Record effective counts if a source is smaller; use a common eligible budget or stratified analysis. Report a full-all-data reference separately as budget-unmatched.

Selectors: seeded random; budget-matched pooled eligible sources; exact target/homology/endpoint metadata; plain description embeddings; Morgan support-to-source similarity; BRICS similarity; source-assay SSM mapped to frozen BRICS; and text+metadata+BRICS/SSM hybrid. For `k=0`, only source SSM and unsupervised/metadata target features are allowed. Plain text is **not** a full AssayMatch reproduction; TRAK-tuned AssayMatch is a later comparator if attribution compute and licensing permit.

Fix one Morgan-fingerprint logistic classifier (feature size, regularization, class weighting, code and validation-selected hyperparameters) across selectors. Train on selected source rows plus the identical target support rows, with a fixed assay-origin weighting/indicator policy; verify endpoint comparability first. Include support-only and budget-matched pooled-source controls. Test exact candidate retrieval, GBA, and graph propagation only in separately labeled on/off factorial arms with identical candidate and label budgets, not as hidden selector changes.

Primary metric: per-target **average precision (AP)** on hidden observed binary outcomes and macro AP, with prevalence, counts, undefined cases and descriptive uncertainty across AIDs/seeds. Also report hit count/enrichment at frozen top 50, ROC-AUC where defined, coverage/abstention, scaffold diversity, selector feature/OOV coverage, and runtime. Three target AIDs permit a feasibility comparison, not a general population claim. Ablate metadata/text, Morgan, BRICS, SSM, mapped SSM+BRICS and hybrid while holding predictor/budget fixed. Remove support structure, text and target identity separately. Any candidate restriction must report exact-search recall and lost actives. Select weights/cutoffs in development validation only.

## Failure gates and decisions for the researcher/mentor

| Risk | Required gate |
| --- | --- |
| Campaign or structure leakage | Audit campaign, follow-up/retest links, SID/CID/standardized duplicates and graph evidence; reject unresolved target. |
| Sparse support or source-size bias | Draw 32 support rows before outcomes; retain zero-positive draws. Cap source AIDs/rows and report effective class counts. |
| Endpoint mismatch | Manual assay-direction review; exclude incompatible sources, never invert counterscreen labels into primary labels. |
| Hidden outcome in descriptions/features | Snapshot text; inspect outcome-bearing summaries; prohibit target candidate labels in SSM, transforms, tuning and graph. |
| Too few candidates/actives/AIDs | Stop at preflight or report descriptive feasibility; do not invent AIDs or relax criteria after seeing results. |

Decide explicitly: (1) keep A before B (recommended) or record a new ADR/spec change; (2) approve target AID and `k=32` versus a separate zero-shot question; (3) choose actual AIDs and approve endpoint/duplicate policy after preflight; (4) pick same-protein versus homologous transfer as primary; (5) require a molecule/scaffold-disjoint variant before claiming both new assay and new molecule transfer. Next action is a bounded metadata preflight and review. This brief reports no model result or PubChem eligibility count.
