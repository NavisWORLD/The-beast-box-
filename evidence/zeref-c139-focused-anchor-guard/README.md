# C139 focused native acquisition stability tradeoff

Actual hosted CPU run [53335347133](https://github.com/NavisWORLD/The-beast-box-/actions/runs/53335347133), job 165175198543, verified artifact18480438250 SHA-256 `2a78b05d31a2ffe2d70118cd82a11cfd0158e2fb94fc68c5c0a5d86d48371113`. Exact locked plan `7c37a4a22bbcd697dfa334056b0cbc843224a7ef1db648b8a67e3cd8c554f063`, C139 pin62704, original full disk and restored parameter hash unchanged, 1,049,341 final-block parameters temporarily adapted. Public approved source, 24 general TRAIN anchors and 6 real archived native game train anchors, no teacher/retrieval/production routing. A/B and 14 game-heldout observations are measured only.

| Arm | Fresh old exact | Attempts committed | General A NLL | General B NLL | Mean train-anchor KL |
|---|---:|---:|---:|---:|---:|
| baseline | 0/6 | 0 | 3.45175 | 3.61062 | ~0 |
| plain focused acquisition | 6/6 | 192/192 | 4.44398 | 4.59226 | 0.436761 |
| finite guarded acquisition | 0/6 | 3/192 | 3.52260 | 3.68969 | 0.0240148 |

All exact controls 0/6. The hard finite mean KL cap .025 accepted scales .5/.125/.0625 on the first three steps, then rejected every one of 189 later steps despite 956 total checks; optimizer state was restored on rejection. Neither arm satisfies simultaneous acquisition and stability. The focused dose can acquire exact facts, but its unconstrained form causes broad language drift; rejecting outward Adam proposals alone stalls learning. No interference stage was run after guarded acquisition failed. Next experiment must preserve actual constraint geometry while continuing along a feasible direction, not merely loosen the gate or select a favorable heldout checkpoint. Research and architecture: Cory Shane Davis / CST.
