# Zeref live learning landing shelf

`dialogue.jsonl` in this directory is created by
`scripts/zeref_live_learning.py land-bundle` from an exported Zeref Git
memory bundle.

Owner Talk corrections land as `zeref-owner-talk` TAUGHT rows. Screened
autonomous study Q/A candidates land as `zeref-autonomous-study`
TAUGHT_CANDIDATE rows. Screened-out study, non-Q/A study, invalid rows, and
heldout prompts are skipped with receipt counts.

Browser queue alone is not pinned-core training. Rows here enter the corpus
through `evidence/zeref-live-learning/dialogue.jsonl` in
`scripts/zeref_chat_corpus.py`, then normal training, promotion, export,
brain placement, Pages deployment, live manifest parity, and guest
verification receipts decide live growth.

Landing now requires `--approved-head <64-hex>`, independently confirmed
from the owner's device export. The complete original canonical browser hash
chain, identity, sequence and exact head are checked before any row is
extracted. A hash alone does not authenticate Cory; the approved head must
come through the trusted owner workflow, not the submitted bundle itself.
Owner corrections must also carry the explicit TAUGHT source, queue status,
and source checkpoint step. Private exports remain local unless the owner
explicitly authorizes sharing. A verified chain does not itself confer
permission to publish or prove learned weights. Study rows remain candidates.

Each new correction also links the earlier native `zeref_turn` hash and
sequence and its exact source checkpoint SHA. The importer independently
reparses the explicit teaching instruction from the original turn before
accepting the trigger and answer. Legacy direct-parent records can still
land when the original native turn and taught text agree exactly; their
missing checkpoint SHA stays unknown rather than being inferred. Unlinked
or mismatched events remain in the archive and are counted as unverified,
not admitted as new training examples. This data linkage is not identity
authentication or permission to publish a private export.
