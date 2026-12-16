# T018 · Replication results

The registered cohort has 42 new PCBA evaluation AIDs in 25 metadata-defined campaigns. Both identity and strictly disjoint scaffold query strata completed with five seeds. Thirty-three AIDs met the 32,768-label repeat budget. The run evaluated 585 text prediction bundles and 2,970 separate Chemprop fits. The primary contrasts use 4,096 labels and campaign-level paired uncertainty.

| Comparison | Identity ΔAP [95% CI] | Scaffold ΔAP [95% CI] | Identity Holm p |
| --- | ---: | ---: | ---: |
| A · overlap interaction | -0.00246 [-0.00636, +0.00021] | +0.00013 [-0.00137, +0.00161] | 0.14110 |
| Text gain at 10% overlap | -0.00165 [-0.00395, -0.00007] | -0.00047 [-0.00142, +0.00048] | — |
| B · selected auxiliary vs target-only | +0.00668 [+0.00368, +0.01097] | +0.00421 [+0.00183, +0.00705] | 0.00002 |
| Selected vs random auxiliary | -0.00132 [-0.00345, +0.00069] | +0.00149 [-0.00047, +0.00380] | — |
| Correctly paired vs shuffled labels | +0.00022 [-0.00257, +0.00264] | +0.00181 [-0.00075, +0.00432] | — |

The text contrast perturbs what training overlap the selector may read. The registered PCBA candidate set contained zero naturally sparse evaluation AIDs at the overlap threshold. A separate ChEMBL LSC eligibility audit found insufficient co-observed responses for the registered query and training requirements in the remaining independent assay candidates. No naturally sparse external cohort was admitted.

Run identifier: T018-20261216. Evaluation rows: 36450. Prediction lock SHA-256: 6811599963be7de758a18376df18b40442398a6084a1921ff89bccbd92886c64. Execution code revision: 34e075cce56fe635256c30a8d2b82be1de4ed9bf.

See [protocol and replay](../specifications/T018.md). Cohort, matched feature counts, assay/campaign effects and immutable outcome access are documented in the run directory.
