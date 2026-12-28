# Whole dictionary program

Cory, 2026-12-21: "You have to feed the brain the knowledge" and
"Let's do further and use more words let's train it on the whole
dictionary and meanings etc the knowledge should be imbedded bounded
in the brain for recollection".

## What whole means here

Whole is a named, countable set, not all English ever:

- Set: SCOWL 2020.12.07 en_US size 60, as shipped in the LibreOffice
  hunspell en_US.dic.
- Source entries: 49,568, the count on the first line of en_US.dic,
  fetched 2026-12-21 from the LibreOffice dictionaries repository.
- Whole-set total: 38,757. That is every shelf-eligible headword of
  the named list: unique lowercase forms matching the shelf shape
  [a-z][a-z'-]{1,30}. Proper nouns, numbers, and case forms are
  excluded by shelf shape; 49,568 minus 38,757 is that excluded
  remainder, counted, not hidden.
- The counted wordlist lives in
  evidence/zeref-dictionary-shelf/whole-set-wordlist.txt, sorted, one
  word per line, sha256 in the shelf manifest. Tests recount it.
- Wordlist license: SCOWL word lists. Copyright 2000-2018 by Kevin
  Atkinson. Permission to use, copy, modify, distribute and sell
  these word lists, the associated scripts, the output created from
  the scripts, and its documentation for any purpose is hereby
  granted without fee, provided that the above copyright notice
  appears in all copies and that both that copyright notice and this
  permission notice appear in supporting documentation.
- Definitions: Wiktionary, CC-BY-SA-4.0, source URL and license on
  every entry. Example sentences, when present, come from the same
  licensed sense and pass the same clean-shape screens.

Beyond the whole set the shelf keeps growing with no lifetime
ceiling. Shelf words outside the set are counted in the manifest
coverage block as extra growth, never folded into the denominator.

## Bounded resident embedding

The dictionary is unbounded total, bounded resident:

1. Shelf: every landed entry is a licensed reference row she can
   retrieve from. Talk prompt shelves read dictionary definitions as
   TAUGHT library rows (knowledge wiring, PR 1353).
2. Lessons: definition lessons leave the shelf at a bounded rate,
   6 per instruct cycle (raised from 2 on 2026-12-21), through
   quality screen, exact first-line PASS, exactly-once ledger, one
   Hebbian fast-weight step, reviewed landing, and the capped corpus
   EXTRA slice (talk-lessons 0.03 repeat 1). Fresh admitted rows
   train at fresh weight; the cap bounds training share so dictionary
   volume cannot drown chat register or retention.
3. Lesson shape: word, meaning, example sentence when the source
   gives a clean one, and related words derived deterministically
   from the licensed definition. The admitted lesson text stays the
   short definition sentence in her voice shape; example and related
   words ride the candidate and the admission provenance.
4. Sense law: everyday sense first. Semantic-fit markers choose the
   everyday sense or skip the word. Skipped no-fit words are counted
   in evidence/zeref-dictionary-shelf/skipped-no-fit.jsonl and stay
   in the whole-set denominator. Heldout meaning words are screened
   out of new tranches. No duplicates: ingest is exactly once by
   word.
5. Vocab: pinned byte BPE vocab is 4096. At 1,242 shelf words, 627
   are single space-prefixed tokens and 615 are not. Not-single-token
   words are the grow_vocab queue; grow_vocab adds masked rows and
   assigns no tokenizer tokens by itself, so vocab growth is its own
   gated round, not a shelf side effect.

## Rate limits, no lifetime ceiling

- Ingest cap: 500 new entries per run (raised from 100, 2026-12-21,
  inside the standing teach-everything delegation; recorded here and
  in the manifest).
- Lesson cap: 6 admitted definition lessons per instruct cycle
  (raised from 2, same decision).
- Lifetime ceiling: null. Rate limits yes, lifetime caps no.
- whole_dictionary_ingested stays false until all 38,757 entries are
  actually landed. A separate whole_set_accounted receipt covers
  landed entries plus accounted skips and exclusions; accounting is
  not ingestion or learned recall.

## Coverage receipt at tranche 10

- Shelf entries: 1,242 (tranche 9 added 400 on 2026-12-21; tranche 10
  added 118 hand-audited everyday entries on 2026-12-21 night).
- Landed in whole set: 1,238. Outside whole set: 4.
- Coverage: 1,238 / 38,757 = 3.1943 percent.
- Skipped no-fit accounted: 136 total (78 in tranche 9, 58 in
  tranche 10; tranche 10 audited 176 candidates, kept 118, skipped
  wrong first senses such as fridge, pilot, pen, and kite rather
  than teaching them wrong).
- Remaining unaccounted: 37,383.
- At 500 ingest per landing, shelf coverage needs about 75 more
  landings if every candidate fits, more with skips. At 6 admitted
  lessons per instruct cycle, full lesson admission of the whole set
  is about 6,460 cycles; admission is novelty-ranked, so the words
  she meets first are admitted first, and the shelf plus Talk prompt
  library carry recollection for the rest until their turn. That gap
  is stated plainly, not rounded away.

## Recollection probe

scripts/zeref_dictionary_recollection_probe.py asks trained words
(admitted dictionary lessons on the data branch) against control
words (shelf only, no admitted lesson), one Talk to Zeref dispatch
per word on pin 50,864, teacher off and senses off so the probe
teaches nothing. A hit is the exact lesson sentence or at least two
content words from the shelf definition in the verbatim reply.
Embedding claims come only from this probe plus admission and
training pool receipts, never from shelf counts.
