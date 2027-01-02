# C139 public full 006 trainer acquisition result (negative)

Actual CPU run [53332411657](https://github.com/NavisWORLD/The-beast-box-/actions/runs/53332411657), job 165165801118, artifact 18481055399 SHA-256 `1cb2ebcf6d33ec844d89a67a6e71876ff29a1c345b70174e789af9a70f9ddccd`. Exact C139 pin 62704, full 49,994,832 parameters, resumed stock 006 candidate-2 AdamW, 320 attempts/320 committed, normal 15 chat plus one genuine archived native game sample. Public-only matched support source; no private mixed inputs or archive/tick synapse. Kept EMA restored weights and matching optimizer/data RNG through step16, not the terminal raw step320. No experimental checkpoint promoted; original disk hash unchanged.

| Arm | Exact fresh old | Exact new | Untaught control | General chat A NLL | General chat B NLL | Game heldout NLL |
|---|---:|---:|---:|---:|---:|---:|
| original | 0/6 | 0/16 | 0/6 | 3.451749 | 3.610616 | 0.003091 |
| terminal raw 320 | 0/6 | 0/16 | 0/6 | 3.802153 | 4.027582 | 0.006731 |
| kept EMA 16 | 0/6 | 0/16 | 0/6 | 3.465537 | 3.628985 | 0.003113 |

Training loss fell from 1.439 at step16 to 0.612 at step320, but new recall forms scored zero exact and keyword matches; the normal broad selection score regressed, so neither stronger passive retention nor the checkpoint-selection rule alone explains the failure. No second-stage retention/interference comparison was run because the necessary learned old facts were absent. This is a controlled public assay, not the confidential production corpus. Next test focused last-native-block acquisition with matched old/new source replay plus broad public support distillation/regularization, measure general A/B separately without training on their prompts. Research and architecture: Cory Shane Davis / CST.
