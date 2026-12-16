# T016 · Assay-selection and budget pilot results

GPU3 completed the bounded PCBA run on 2026-12-16 in 26 minutes 57 seconds. Ten held-out AIDs were evaluated on identical sets of 16,384 query molecules per AID. Each Morgan+LR comparison used five seeds and nested target training sets of 512, 4,096 and 32,768 binary labels. See [protocol](../specifications/T016.md) for label access, assay grouping and replay.

| Condition | Macro AP at 512 | At 4,096 | At 32,768 |
| --- | ---: | ---: | ---: |
| A · Shrunk absolute phi, four observations | .08123 | .18763 | .27287 |
| B · Learned activity embedding, four observations | .06833 | .15059 | .23243 |
| C · Phi, adaptive with mean cap four | .07511 | .17535 | .26199 |
| D · Learned embedding, adaptive with mean cap four | .06656 | .14395 | .23170 |
| Phi, eight observations | .08254 | .18784 | .28534 |
| All observed responses | .07749 | .18516 | .28488 |

- At the primary label count, A improved over random by .06169 [95% CI .03077, .09419] and pooled by .07221 [.04096, .10690], with a positive mean over seeds for each held-out AID. B−A was −.04044 [−.06942, −.01617] with Holm p=.00391. Both neural checkpoints were selected at epoch one. The lower-capacity activity representation reached .27274.
- C−A was −.01088 [−.02532, .00045], Holm p=.20312. Same-budget reassignment did not favor C over its permuted-k reference. A cap-six phi policy used mean k=5.96 and missed the AP retention criterion compared with fixed eight. Fixed eight was close to the all-source reference, which used 12.51 observed query responses per molecule.
- The correlation penalty left the top four unchanged in the main setting. Partial-correlation selection improved on B by .03242 [.01208, .05576] and had AP .26485, compared with .27287 for A.
- At 4,096 target labels with 10% of overlaps available to the selector, a fixed 25% text mixture increased AP from .16182 to .17071. The improvement over pure activity was .00889 [.00299, .01524]. Its gain exceeded the full-overlap gain by .00785 [.00208, .01493]. At 512 target labels, the development-weighted mixture at 10% gave +.01774 [.00548, .03098]. The main label count did not replicate the interaction.
- The single-seed Chemprop repeat produced A/B/C/D macro APs of .25798/.21934/.24753/.21020. With structure-only inference, adding training-only supervision from selected source assays moved AP from .12873 to .14813, a gain of .01940 [.00928, .03510].
- These are masked edges in a selected PCBA panel with existing responses available in source assays. Independent scaffold or prospective assessment should use a separate split. Development query compounds can recur in final query compounds across distinct assays.

## Reproducibility evidence

The execution code revision was 452ed4d4739879e18c6355bb2c19825049b51f78. The run is archived on GPU3 under the experiment ID T016-20261216. The evaluation lock SHA-256 is 99708667da9c83361b4820a4b5761fdd5aac1594f19eb08513c993d7cf13e1af. The completion manifest SHA-256 is 1b56295b4b2a05864b719f6047a25928326c711140a98c399fd6cebb5c3b516a. It checksums 10 tables covering 6,210 scored rows. The run produced 150 final core prediction bundles, 150 supplementary bundles, 10 single-source diagnostics and 48 distinct GPU models. Prepared data, frozen dev settings, immutable prediction/policy checksums and train logs share the run ID. Use the completion manifest and the replay commands in the protocol to verify the run.
