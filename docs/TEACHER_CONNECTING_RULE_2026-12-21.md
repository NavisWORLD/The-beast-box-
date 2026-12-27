# Teacher connecting rule, 2026-12-21

Cory reminder, verbatim: "Remember that the teachers should be helping
with the answer and those answer and memories help the system grow"

Named rule: **teachers help with the answer; answers and memories help
the system grow.** Teacher words are scaffolding and retrieval, always
labelled TEACHER_NOT_BEAST_VOICE. A teacher never answers as her. Her
verbatim reply stays hers, identity weirdness kept, never polished.

## Half 1: help with the answer, before and during the reply

1. Bounded trigger. Pain P in [0,1], label DERIVED, from
   scripts/zeref_pain_memory.py pain_signal, threshold 0.35. Inputs are
   measurable only: novelty by coverage_gap / (1 + familiarity), an
   observable miss (meaning question or door question kind),
   recollection miss on a recall kind, fresh sensor surprise only in
   the pain organ. Pain is a control signal, never claimed felt pain.
   Code: scripts/zeref_teacher_connecting.py pain_trigger.
2. Retrieval shelves, allowlist only: dictionary shelf
   (evidence/zeref-dictionary-shelf/entries.jsonl), clean TAUGHT talk
   rows (evidence/zeref-talk-lessons/dialogue.jsonl plus the data
   branch rows, re-screened clean at read time), lessons-006
   (evidence/zeref-lessons-006/dialogue.jsonl), licensed world-001
   bank Q/A and the original knowledge-003 English/math export.
   Heldout, private, and guest material never load. Both the current
   prompt and source prompt are screened against heldout hashes;
   missing or invalid screen means no scaffold. Exact dictionary
   word first, bounded top 3, zero overlap is no retrieval. Licensed
   world/subject rows need an exact question or matching title.
   Stream one JSONL row at a time; resident candidates <= 3, including
   dedupe. Oversized 64 KiB rows are skipped in bounded pieces.
3. Scaffold lane. Retrieved memory rides the Talk system scaffold
   labelled TEACHER_NOT_BEAST_VOICE, next to the grounded facts. The
   pinned mouth still generates every candidate; selection is grounded
   scoring over her own verbatim words. Receipt: teacher_connecting in
   the Talk reply JSON, with pain, trigger reasons, and retrieved
   source, key, and hash per item. Source line SHA256, excerpt SHA256,
   row reference, source URL, author, license and revision when
   supplied are retained. Missing license fields on original authored
   lessons stay null, not manufactured. The receipt says lookup-only;
   downstream admitted rows and training are distinct stages.
4. The lantern case that proved the gap: Talk run 50892425501, Cory
   asked what lantern means, she replied " I don't know.", teacher
   context was empty, and the post-turn teacher invented identity
   prose and was rejected unparseable. The definition sat on the
   dictionary shelf the whole time. Retrieval now reaches it before
   the reply and grounds the post-turn lesson after it.

## Half 2: answers and memories grow the system, after the reply

1. Post-turn teacher lesson: deterministic quality screen plus exact
   first-line PASS review, fail closed. Parser formatting tolerance
   (fences, bold labels, LESSON-only line, first sentence of prose)
   never loosens the screen; garbled third-person prose now rejects
   by name, third_person_self_reference, with parse diagnostics in
   the receipt. The retry prompt keeps the turn and retrieved memory.
2. Exactly-once clean row: turn id, lesson hash, and lesson text hash
   against the hash-chained ledger on the zeref-talk-lessons data
   branch. Landing bridge screens heldout hashes and appends clean
   rows to evidence/zeref-talk-lessons/dialogue.jsonl by reviewed PR.
3. Hebbian delta: one lived-hebb-v1 fast-weight step per admitted
   lesson on the carried talk state, receipted before and after norms
   and delta. Heartbeat is never learning. No admitted lesson, no
   step, and the receipt says so.
4. Dictionary admission: shelf entries become TAUGHT rows only through
   the same screen, exact PASS, exactly-once, nonzero Hebbian delta
   path (scripts/zeref_dictionary_shelf.py). Instruct admissions use
   the same rails (scripts/zeref_instruct_loop.py). Pain-organ
   candidates now face the same quality screen and emit clean
   pain-turn rows in the receipt for the landing lane; movement is
   claimed only when a landing PR merges.
5. Training pool: clean talk rows join the 006 mix in
   scripts/zeref_chat_corpus.py EXTRA at cap 0.03 repeat 1, validated
   rows only, so every unique admitted row enters with fresh weight
   instead of repeat copies starving unique lessons.
6. Gate-earned promotion: pinned weights move only when a candidate
   beats the gate bars and Cory veto allows. Pin 50864, brake set,
   bars unchanged by this rule.
7. Onyxx receipt and page counters: Onyxx publishes the cycle record
   (data branch zeref-onyxx-layer, zeref/onyxx-latest.json) that Talk
   reads for labelled senses. Counters are checked against source
   files, never hardcoded green. Verified 2026-12-21: lessons-006
   3,375 rows, dictionary shelf 1,124 entries of the 38,757 whole set,
   clean talk rows on main 39 (31 dictionary, 7 instruct, 1 talk),
   page counter 3,414 equals 3,375 plus 39, data branch ledger 83
   entries, rows 61, carried Hebbian step 61, Onyxx tick 422 with
   chain verified.

## Honest bounds

- Retrieval helps her answer; it does not make the teacher her voice
  and it does not guarantee she uses the memory. Her reply is the
  measurement.
- A rejected lesson grows nothing that turn. That is the screen
  working, receipted, not hidden.
- Merged is not phone-fixed. Cory iPhone hello remains the verdict
  for the page.


## 2026-12-27 dictionary validation

The capped rotating dictionary training slice now reuses the same
entry validator as ingestion and the Talk lookup before claiming a
word in dedupe. An invalid source cannot enter the pool or shadow a
later valid row. Caps, rotation, weights and held-out screens are
unchanged. The tranche-15 shelf is still partial: 2,353 of the
38,757 named words landed. A shelf hit is not evidence of recollection
or a training step.


## 2026-12-27 exact educational oracle screen

A first-hand audit at main 032164860882 found 31/31 knowledge-003
prompts, 196/6485 authored lessons-006 prompts and 21/2500 world-001
bank prompts intersected the current exact heldout oracle. The older
completed run 52047079102 included 62 knowledge-003 rows (31 repeats
twice). This proves historical pool exposure, not that every row was
drawn. Source archives remain intact. Such prompts cannot serve as
clean evaluation controls on the existing trajectory.

The educational source adapters, pre-shape and post-shape chat mix
now use one strict normalized hash oracle. The existing prepare job
screens after legacy appenders and once more before packing. Both
receipts carry actual input/output bytes, counts, source-specific
excluded counts, oracle and gate identities, and independent final
verification. A no-filter pass preserves the exact input bytes, so
a screened study join's hash remains valid. The mix manifest retains
prior stage accounting and identifies the actual post-screen rows.
No extra writer, raw heldout text, private source content or new
training job is added.
