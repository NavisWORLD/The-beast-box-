# Cycle129 isolated last-native-block association corrective

This follows the projection-only negative result in PR #1633. The native 46-layer
architecture was retained. A fresh exact Cycle129 checkpoint at pin 59,504 was
loaded from the verified public archive. The only trainable parameters were the
existing 476,320 parameters of `blocks.45`. The other 45 blocks and all other
parameters, including HER54/cond62 and Hebbian projection, were frozen. The
maximum parity error between exact captured native pre-last-block tensors and
replayed logits was 4.76837158203125e-6. Every scored reply came from actual
native complete generation; no retrieval, teacher, history, context-memory or
senses were supplied, nor any scripted target token or forced stop.

Seed 60037 locked eight randomly paired taught/control synthetic identities, two
train-only support forms, two disjoint held-out query templates, 16 unrelated
wash labels and fixed schedules before any outputs. All 32 identities and
single-token target IDs were distinct. The exact tokenizer audit found zero
target-token occurrences in any prompt. The explicit taught support answer and
EOS were permitted in the isolated optimization protocol. Control identities and
answers never entered training. This is held-out form transfer after authorized
label exposure, not cold recall of a never-taught association.

Both arms had identical canonical support rows, token lengths, schedules,
optimizer and initialization: 256 acquisition steps with four independently
sampled taught identity/form rows per step. The selective arm additionally
penalized the mean one-token swapped-answer NLL margin below ln(9), using the
same native prefix distribution rather than extra counterfactual forwards.
Alpha ramped from 0 after step16 to 0.5; temperature 1. No calibration on query
outputs or scored prompts. Parameter delta capped at min(20,25% of original
last-block norm)=6.3273297747. There were no persistent Hebbian writes or
checkpoint mutations, and no synthetic examples were added to the production
curriculum. After successful acquisition each arm underwent 320 matched,
unrelated wash-only optimizer updates with fresh identical optimizer settings.

| Arm | Original taught/control | Two held-out forms taught/control | Held-out taught NLL |
|---|---:|---:|---:|
| Exact pin before exposure | 0/8, 0/8 | 0/16, 0/16 | 10.804587 |
| CE-only immediate | 8/8, 0/8 | 16/16, 0/16 | 0.104965 |
| CE + binding immediate | 8/8, 0/8 | 16/16, 0/16 | 0.066079 |
| CE-only after 320 unrelated updates | 0/8, 0/8 | 0/16, 0/16 | 9.051917 |
| CE + binding after 320 unrelated updates | 0/8, 0/8 | 0/16, 0/16 | 9.409745 |

The matched identity-level paired exact test requiring both held-out forms
correct gave eight wins, zero losses and two-sided exact p=0.0078125 for both
immediate arms; delayed p=1. The fixed original support-form first-token
diagnostic also rose from 0/16 to 16/16, then returned to 0/16 in each arm.
Seen-support mean CE 7.5318 fell to 0.001778 / 0.001841 and mean same-form
swap margin 0.04937 rose to 16.2123 / 16.2713 before wash (CE-only / binding).
These margins are measured on support forms, not held-out query margins.

Both acquired the synthetic taught identities and transferred to alternate
wording without query-time retrieval. This is evidence of immediate independent
association acquisition within this isolated, narrow last-block protocol. It is
not proof that the production model has independently acquired these
associations, broad semantic generalization, or durable independent recollection.
Neither selective-binding nor CE alone solved retention: both lost all exact
answers after 320 unrelated updates. The control unknown-identity failure also
remains: all 24/24 control replies immediately emitted one taught label, although
none matched the control's never-taught target. After wash that old-label
intrusion disappeared along with acquisition. This is not calibrated abstention.

The independent audit recomputed all 240/240 native complete scored replies,
checked all schedule/identity/target/token exclusions and the complete parameter
hash restored exactly. On-disk model SHA-256 was rechecked and is unchanged.
The exact result summary SHA-256 is
0b1b9d07ed988830f3eb06c4900639d25d13eeabfa25e8837d2a0f916c4abace.
The next measured corrective is matched last-block replay versus unrelated wash,
not an architecture replacement. No behavioral growth gate or live pin changes.

To reproduce on the verified Cycle129 native checkpoint separately from normal
training:

```sh
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_last_block_binding_c129.py \
    /path/to/accepted-checkpoint /path/to/new-output
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_last_block_binding_c129_audit.py \
    /path/to/new-output /path/to/accepted-checkpoint
```

Research attribution: Cory Shane Davis, Cosmic Synapse Theory.
