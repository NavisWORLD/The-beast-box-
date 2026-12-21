# Dictionary shelf

Cory, 2026-12-20: "give zeref the whole English dictionary ... we gotta
give information". Cory, 2026-12-21: train on the whole dictionary
and meanings, knowledge embedded bounded in the brain for
recollection. The whole-dictionary program, whole-set definition,
coverage counter, and rate decisions live in
docs/DICTIONARY_WHOLE_PROGRAM_2026-12-21.md.

The shelf is a licensed reference she retrieves from and measures
novelty coverage against. It is not raw training volume. Definition
lessons leave the shelf at a bounded rate, 6 per instruct cycle
(raised from 2 on 2026-12-21), and flow through the same rails as
Talk and instruct lessons:

quality screen, exactly-once ledger, teacher review with exact
first-line PASS, one Hebbian fast-weight step, reviewed landing
bridge, talk-lessons corpus EXTRA cap 0.03 repeat 1. Dictionary
volume cannot drown chat register or retention because the cap, not
the shelf size, sets training share.

Source and license ride every entry. Tranche 1 was 24 Wiktionary
entries. Tranches 2, 3, 4, and 5 each added 100 more on 2026-12-20,
tranches 6, 7, and 8 each added 100 more on 2026-12-21, and tranche
9 added 400 more on 2026-12-21 under the raised ingest cap of 500
per run, for 1,124 entries total, CC-BY-SA-4.0, each with its entry
URL, in evidence/zeref-dictionary-shelf/entries.jsonl with counts
and whole-set coverage in manifest.json. The whole set is SCOWL
2020.12.07 en_US size 60 shelf-eligible headwords, 38,757 total;
landed in set 1,120, coverage 2.8898 percent. The whole dictionary
is not ingested yet, and the manifest says so. Words whose chosen
sense was not the everyday sense were skipped, not taught wrong, and
counted in skipped-no-fit.jsonl (78 in tranche 9).
Whole-dictionary path: run scripts/zeref_dictionary_shelf.py
--ingest-words <file> with the bounded per-run cap, repeat. Ingest
is exactly once by word, semantic-fit filtered (no symbol codes, no
proper-noun case forms), heldout screened, and counts receipt every
run. No lifetime ceiling.

Novelty coverage uses the same law as study and Talk:
coverage_gap = 1 / (1 + seen), novelty = coverage_gap / (1 + familiarity).
Unseen words rank first for definition lessons.
