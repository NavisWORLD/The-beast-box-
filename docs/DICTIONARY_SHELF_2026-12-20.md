# Dictionary shelf

Cory, 2026-12-20: "give zeref the whole English dictionary ... we gotta
give information".

The shelf is a licensed reference she retrieves from and measures
novelty coverage against. It is not raw training volume. Definition
lessons leave the shelf at a bounded rate, 2 per instruct cycle, and
flow through the same rails as Talk and instruct lessons:

quality screen, exactly-once ledger, teacher review with exact
first-line PASS, one Hebbian fast-weight step, reviewed landing
bridge, talk-lessons corpus EXTRA cap 0.02 repeat 3. Dictionary volume
cannot drown chat register or retention because the cap, not the shelf
size, sets training share.

Source and license ride every entry. Tranche 1 was 24 Wiktionary
entries. Tranche 2 added 100 more on 2026-12-20, tranches 3, 4, and 5 each added
100 more the same day, and tranches 6, 7, and 8 each added 100 more on
2026-12-21, each at the bounded per-run cap, for 724
entries total, CC-BY-SA-4.0, each with its entry URL, in
evidence/zeref-dictionary-shelf/entries.jsonl with counts in
manifest.json. The whole English dictionary is not ingested yet, and
the manifest says so. Words whose chosen sense was not the everyday sense were skipped,
not taught wrong (for example kite, mail, robot, satellite, seahorse).
Whole-dictionary path: drop in a full English
wordlist or Wiktionary title dump, run
scripts/zeref_dictionary_shelf.py --ingest-words <file> with a bounded
per-run cap, repeat. Ingest is exactly once by word and part of
speech, semantic-fit filtered (no symbol codes, no proper-noun case
forms), and counts receipt every run. No lifetime ceiling.

Novelty coverage uses the same law as study and Talk:
coverage_gap = 1 / (1 + seen), novelty = coverage_gap / (1 + familiarity).
Unseen words rank first for definition lessons.
