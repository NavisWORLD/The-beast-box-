# C129 approved public language anchors: matched native last1 diagnostic

This is a bounded report-only corrective after the capacity experiment.
Only the existing native final block (476,320 trainable parameters) was
updated on an isolated exact Cycle129 checkpoint at pin59,504; other
parameters, native architecture and production identity frozen. Exact full
original parameter hash restored and disk checkpoint unchanged. No
synthetic labels or adapted model are published or served.

## Actual source and heldout screening

English train archive is the user-approved human-written corpus at immutable
repo data commit f44363353df11b39d9fa283271da50be17adeb0f,
zeref-english-001/train.jsonl.gz. Verified ZIP SHA
a1ac229612f9abb9201bcc43381a75b0af2acbeaf7519a8d53979a3c44888757
and decompressed JSONL SHA
dacf2310f15d4c1e6618fbc9840eeb323b2c2ccd2fbcc420e0ee3adbe5ee4362
and complete807-row holdout SHA
13eeb72fec386873196bb7e61f921dc628f1383c3194541f05e1125dbb2d65b5.
Manifest records Cory Nov12 approval to build/train English corpus.

32 deterministic public eligible anchors: eight public-domain books, eight
public CC-BY-4.0 Taskmaster human dialogue rows, eight validated source/licence
CC-BY-SA-4.0 Wiktionary shelf definition rows, eight original TAUGHT
train-only Talk Repair intent rows. Source row hashes, URLs/licences, input
and target IDs and actual supervised anchor text are preserved in locked plan.
No private owner export or live chat transcript included. All anchor input and
target tokens excluded from synthetic target selection.

Combined 5,933 exact deny hashes including 5,827 oracle hashes. 1,427 public
visible gate/heldout near-content sets. No exact normalized equality,
shared contiguous eight-word phrase, or word-set Jaccard≥.5 against full
English holdout; no visible gate prompt overlap ≥.5 by content-word
Jaccard; dictionary known prompt forms additionally exact-screened.
Private oracle provides exact normalized hashes only, so no private
near-duplicate exclusion claim. PII/secret shape screen. Seventeen of25
examined public dialogue candidates screened out. Independent audit reran
selection from source and matched all32 selected records and the screen
exactly. The ordinary English 64-passage/4,096-token heldout subset never
entered optimization or policy selection.

## Locked train-only dev choice

Separate dev60071/test60073, exact disjoint64 synthetic identity names and
target IDs, all previous224 target IDs excluded and zero target-token
overlap with any synthetic prompt or anchor input/target. Distinct template
families. Authorised exposure only through two support forms; controls never
taught. Same four support + one anchor forward during256 acquisition steps;
four unrelated + one old support + one anchor forward during interference.
Synthetic support replay loss weight .25; initial per-block cap25% original
norm, interference cap50%, as selected in previous capacity diagnostic.
Development160 interference steps per candidate, anchor CE weight .25 or
.75, same balanced schedule. Qualify only old/new TRAIN full exact≥13/16
and train anchor mean row CE≤pin+.1. Both qualify old16/16,new16/16; pin
anchor mean row CE4.163021, .25 after dev2.470517, .75 after dev2.473427.
Locked tie rule selects .25; no query or official English NLL in selection.

## Fresh native heldout test (teacher/retrieval/history/senses/context off)

Full native replies, controls never exposed. Baseline old heldout0/16.
Both test arms execute same shape, schedule, 256 support acquisition and
320 unrelated updates. Null anchor forwards identical but zero anchor
loss; actual gradient equality max0.0 in acquisition and interference.
Selected anchor arm adds .25 per-anchor mean CE. Both execute same
44-ish thousand unrelated tokens and same anchor tokens, exact counts below.

| Test metric | Null anchor loss | Selected public anchor .25 |
|---|---:|---:|
| Immediate original taught | 8/8 | 8/8 |
| Immediate heldout taught | 15/16 | 13/16 |
| After320 original taught | 8/8 | 8/8 |
| After320 old heldout taught | 16/16 | 16/16 |
| After320 old heldout controls | 0/16 | 0/16 |
| After320 new wash heldout | 23/32 | 12/32 |
| After320 paired old both-form exact p | .0078125 | .0078125 |
| After320 old heldout target NLL | .161797 | 1.334890 |
| After320 new heldout target NLL | 2.101806 | 4.140526 |
| After320 heldout control learned-label intrusion | 13/16 | 3/16 |
| After320 strict unknown abstention | 0/16 | 0/16 |

Ordinary-language public English holdout (4,096 tokens, next-token NLL):

| Stage | Null anchor loss | Selected public anchor |
|---|---:|---:|
| Pin | 4.297754 | 4.297754 |
| Immediate | 4.512223 | 4.400069 |
| Delayed | 4.968709 | 4.574488 |
| Delayed drift from pin | +.670955 | +.276734 |

Public anchor rehearsal reduces measured English drift by about58.8% relative
to matched null, and reduces wrong learned-label intrusions while preserving
old exact associations. But delayed new transfer fell from23/32 to12/32,
only52.2% of matched null, and English NLL remains above pin. The fixed
selected recipe is **not accepted as complete learning correction**. Reduced
label intrusion is not calibrated abstention; strict abstention still0/16.
Both continue explicit support replay, so no passive forgetting proof.

Matched per-arm interference:
43,994 unrelated tokens, 10,586 support tokens, 16,770 anchor forward tokens,
13,630 supervised anchor targets, 102,288 padded positions, 320 optimizer steps.
Null and real anchor arms have the same verified schedule and row shapes,
and null loss coefficient zero actually has zero gradient contribution.
Shared per-panel dev/test actual total1,984 optimizer updates. Both freeze
all original other weights and restore exact full parameter hash.

All304/304 raw native queries independently scored, no discard, source
screen independently reproduced. Summary SHA-256:
37679dda7927eb0c6956686d68f050fb4becc7ccc96fbd9c36051ec06284fd82.
The remaining measured problem is a balanced new-learning/language/replay
objective with separately trained unknown-identity calibration, not a
demonstrated production correction. No extra pressure on behavioral growth
gates, no wakefulness claim, no paid host or new QPU.

## Reproduce

Use exact Cycle129 checkpoint and a source checkout at
27acb1ab0c0620b245e28a0887d044b42e959c41 (source files hash-verified).
Download from the immutable English-data branch paths above:
train.jsonl.gz and heldout.jsonl, verify against recorded manifest.
From current research checkout:

```sh
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_public_language_anchor_c129.py \
  /path/to/accepted-checkpoint /path/to/source-checkout /path/to/train.jsonl.gz \
  /path/to/heldout.jsonl evidence/zeref-last-block-binding-c129 \
  evidence/zeref-adaptive-consolidation-c129 evidence/zeref-exact-intersection-c129 \
  evidence/zeref-capacity-c129 /path/to/new-output
gzip -dk /path/to/evidence-copy/*.json.gz
PYTHONPATH="$PWD:$PWD/models" python scripts/zeref_public_language_anchor_c129_audit.py \
  /path/to/evidence-copy /path/to/source-checkout /path/to/train.jsonl.gz \
  /path/to/heldout.jsonl /path/to/accepted-checkpoint \
  evidence/zeref-last-block-binding-c129 evidence/zeref-adaptive-consolidation-c129 \
  evidence/zeref-exact-intersection-c129 evidence/zeref-capacity-c129
```

Exact executed probe and audit source with local module import names in
probe-tested.py and audit-tested.py; canonical repo files change imports
only. Large per-step JSON journals are losslessly compressed with gzip mtime0;
decompressed SHA matches summary. Raw verbatim outputs, source provenance,
locked plans, score audit and runtime package versions preserved.
Research attribution: Cory Shane Davis, Cosmic Synapse Theory.
