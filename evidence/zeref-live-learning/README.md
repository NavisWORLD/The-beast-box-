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
