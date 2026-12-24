# Force feed roots, 2026-12-22

Cory order: force feed full-on training, verify all knowledge is in
the database and actually enters training. Audit roots verified
first-hand before acting. Two audit counts did not survive the
established screens and are corrected here, not landed around.

## Verified roots and fixes

1. Pool truncation was active. Lessons 4401 at frac 0.60, cap 4182 at
   base 2788. Frac is now 0.65, cap 5177. Talk frac 0.03 cap 86 is
   now 0.04 cap 116. Dry run with the corpus builder at base 2788:
   lessons 4182 before, 4401 after. Talk 61 before, 85 after landing.
   Self-study 1 before and after, see item 3. Dictionary 0 before,
   146 after, see item 4.
2. Persona trim cut 1650 of 4401 lesson answers and 131 lost their
   expect regex (audit said 1405 and 129; recount is worse).
   Lessons-006 now trains verbatim like TAUGHT rows. Contract test
   proves every lesson answer is whole after the corpus transform
   and every expect regex still matches.
3. Branch rows: talk branch held 106 admitted rows against 61 on
   main, but the established landing screen (validator, heldout
   hashes, already-on-main) passes only 24 clean new rows. Those 24
   landed, main talk is now 85, all 85 enter the pool. The other
   rows are invalid, duplicate, or held, and held rows are never
   committed or quoted. Self-study branch held 5 rows against 1 on
   main, but the 4 unlanded rows fail the narration quality screen
   and the training validator, so clean new rows are 0 and nothing
   landed. Landing them would have put rows in evidence that the
   pool validator rejects. The screen is the root fix here: the
   count was wrong, not the gate.
4. Dictionary shelf 1512 was not in the training pool. A rotating
   dictionary slice now enters at frac 0.05, cap 146 rows per round
   at base 2788, seeded shuffle by the rotation seed so the shelf
   rotates across rounds. Source, license and origin ride on every
   row. The instruct lane dictionary admission cap 6 per cycle is
   unchanged.
5. Fresh weight missed lessons-006. Only the newest 700 lesson rows
   carry the fresh tranche marker, weight bounded at 3.0 in the
   recipe. Older lessons stay weight 1, TAUGHT rows keep full fresh
   weight. Dry run: 700 marked of 4401.
6. Stale counters: vocab gap recounted against the pinned tokenizer,
   801 single token and 711 not, manifest updated. Browser manifest
   ledger now derives taught lessons 4401 and self-study 1. The
   ledger guard counted self-study from the lessons file and always
   got 0; it now counts the self-study evidence file. Pin ledger
   counts are promotion-time history and now say so in a source
   note; live counts derive through the ledger guard.
7. Dispatch race: heartbeat preflight fails when the pin cycle lags
   the newest cycle release while a promotion is in flight (open
   auto-promote PR or cycle release under 6 hours old). An old held
   candidate warns and proceeds, so one rejected candidate cannot
   deadlock training.
8. Kept dose: run 51080307104 kept step 16 of 320 in all four
   candidates. Diagnosis and exact next experiment are recorded in
   scripts/zeref_training_recipe.py. Step 0 eval now logs the parent
   selection score, diagnostic only and never selectable. Run report
   step accounting carries kept dose beside pin steps. No recipe
   grid change is proven safe from one round, so none was made.
   Gate bars unchanged: A 3.368, retention 4.549.
9. Vocab fragmentation accepted explicitly: 801 of 1512 shelf words
   are single tokens, 711 fragment. Paired tokenizer assignment is
   not safely landable now because grow_vocab adds masked embedding
   rows and assigns no tokenizer tokens, and reassigning tokenizer
   ids would break pin embedding alignment and browser parity.

Heldout stays 140 and untouched. Brake stays off. No lifetime
ceilings added. Nothing removed.
