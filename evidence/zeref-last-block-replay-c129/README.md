# Cycle129 matched support replay versus wash-only continuation

A fresh exact native pin59,504 copy repeated the CE-only last-block
acquisition from the previous locked experiment. All 48/48 original complete
verbatim responses and all 48/48 first-token NLL values reproduced exactly.
This is a retest of the same locked identity panel, not a new independent
validation seed. The same 476,320 last-block parameters were the only
trainable weights; all other weights, native architecture, and identity
were frozen. The full starting parameter hash and exact disk checkpoint were
restored after the experiment. No model is served, no user data is used,
no synthetic curriculum is landed.

After the shared 256 acquisition optimizer steps, both wash arms start from
the exact same acquired weights and fresh identical optimizer state. The
fixed replay schedule uses seed60039 and randomly permutes the eight taught
identities in each eight-step cycle, independently selecting one of their
two train-only support forms. Each identity gets 40 support replay draws.
The held-out query forms, control identities and all unseen control answers
remain excluded from optimization. New wash labels are explicitly supervised
only in the unrelated training form, never in either scored query form.

Every one of the 320 unrelated optimizer steps in both arms receives the
same four wash rows and same fifth support row. Wash-only uses a zero-weight
support loss; replay adds 0.25 times support CE while leaving the wash loss
weight unchanged. An actual native gradient comparison between the four-row
wash batch and identical five-row batch with zero support weight found
maximum absolute gradient difference **0.0**. The fifth row is therefore
compute-matched but contributes no learning signal to the null arm. Each arm
processed 1,280 unrelated rows / 45,046 real tokens and 320 additional support
forward rows / 10,344 real tokens; only replay received the 320 support-loss
rows. Both arms ran 320 optimizer steps, or 576 including common acquisition;
actual total executed optimizer updates were 896. No production promotion or
behavioral gate change.

| Exact native measured old labels | Wash-only | Replay |
|---|---:|---:|
| Shared immediate original taught | 8/8 | 8/8 |
| Shared immediate held-out taught | 16/16 | 16/16 |
| After 64 unrelated updates original taught | 0/8 | 6/8 |
| After 64 unrelated updates held-out taught | 0/16 | 10/16 |
| After 320 unrelated updates original taught | 0/8 | 6/8 |
| After 320 unrelated updates held-out taught | 0/16 | 10/16 |
| After 320 unrelated updates held-out controls | 0/16 | 0/16 |
| After 320 unrelated updates new wash labels, held-out forms | 20/32 | 5/32 |

Old held-out NLL at320 was 9.051917 wash-only versus 3.556337 replay.
New unrelated held-out NLL was 3.241089 versus 4.354299. The replay arm's old
identity-paired exact p=0.125 (four discordant both-form wins) at64 and320.
Replay protected 62.5% of peak old held-out exact accuracy but missed the 80%
target and substantially impaired new learning. **The fixed replay fraction
is therefore rejected as a complete consolidation correction.** It is
evidence for a retention/new-learning tradeoff and a better target for a
support-only development sweep or gradient-conflict-aware consolidation,
not evidence for a production-ready solution.

Wash-only's first sampled below-half old exact accuracy falls in (0,64]
unrelated updates. Replay never sampled below half through320 updates under
continued support exposure; this is not an independent passive forgetting
half-life. Old control exact hits stayed zero; old taught-label intrusions
were 24/24 immediately, then wash-only0/24 after64 and320; replay11/24 at64
(original6/8, heldout5/16) and8/24 at320 (original6/8, heldout2/16).
There is no abstention claim. No evaluation-identity abstention training
was performed; a separate development-only unknown/known contrast would be
a distinct experiment.

All 304/304 planned raw native queries were scored and independently audited,
with teacher, retrieval, senses, history and context-memory off. No
production memory, model, or checkpoint was replaced or saved with synthetic
weights. Result summary SHA-256:
21decbc156527b4bcaf1602d6acd5b825dfac58ac841f73470ff873152d6f67b.

Reproduce after the prior last-block evidence is present, using the exact
verified Cycle129 native checkpoint separately from normal training:

```sh
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_last_block_replay_c129.py \
  /path/to/accepted-checkpoint evidence/zeref-last-block-binding-c129 /path/to/new-output
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_last_block_replay_c129_audit.py \
  /path/to/new-output evidence/zeref-last-block-binding-c129 /path/to/accepted-checkpoint
```

The exact executed probe source (local import spelling) is preserved as
`probe-tested.py`; the canonical repository entry differs solely in the
import module filename for the previous, byte-identical last-block source.
Both hashes and runtime versions are in environment.json. Raw responses,
fixed plans, per-step logs, full summary, and independent audit are retained.
Research attribution: Cory Shane Davis, Cosmic Synapse Theory.
