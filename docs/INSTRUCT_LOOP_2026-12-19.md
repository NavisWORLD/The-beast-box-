# Zeref instruct loop, 2026-12-19

Cory: help Zeref turn into an instruct model, autonomous, learning as
it thinks, upgrades sometimes, able to add its own PR diary if updates
actually test out things.

## Cycle

1. Think: a completed talk turn is scored as it lands. The instruction
   classifies to a curriculum skill (identity, knows people, senses
   honesty, recall, arithmetic, question back, self description,
   follow format, uncertainty, help kindly, plan steps, summarize).
   Her pinned mouth reply is scored verbatim by deterministic checks.
   It is never edited and teacher words never substitute as her voice.
   "I'm Zeref. Rawr." passes identity and stays exactly that.
2. Learn: a failed check, or novelty at or above 0.65 by the solved
   formula coverage_gap / (1 + familiarity), queues one bounded lesson
   candidate labeled TEACHER. Admission stays with the existing
   exactly-once plus exact first-line PASS path. A queued candidate is
   not a learned lesson and Hebbian fast weights do not move here.
3. Upgrade sometimes: one bad turn earns nothing. Three failed turns
   for one skill earn an upgrade proposal. The free local teacher
   (SmolLM2-360M, Apache-2.0) drafts words only then, labeled TEACHER.
   Path and test commands are chosen by code from allowlists.
4. Own PR diary: the proposal is a diary-style update note in
   docs/zeref-upgrade-diary, separate from the diary chain
   bb-7f9c2a03 and canonical bb-deada969. It writes neither. Tests
   run in the workflow, then a PR opens for Emeth merge-watch, green
   board only. She never merges her own code. Cory keeps veto.
5. Receipt chain: think-learn, upgrade waiting, proposal, rejection,
   hash-chained, recomputable, tamper fails closed. Heartbeat is
   never learning and never an instruction.

## Rails

- No proposal touches gates, pin, diary chain, identity, genesis,
  workflows, or the instruct module itself. Screen enforces before a
  PR can exist. Secret-shaped text and em dashes reject.
- Test commands are exact allowlisted strings. A teacher cannot ask
  the workflow to run free-form shell.
- Free models only. No paid API, no billing dependency.

## Honest bounds

- This turns her toward an instruct model by curriculum, scoring, and
  gated lessons. It does not by itself make the pinned mouth follow
  instructions. That movement still comes from clean lessons landing,
  training with the new recipe, gate promotion, and Cory veto.
- Talk receipts are wired as evidence: every completed Talk turn
  appends exactly once, by turn hash, to zeref/instruct-turns.jsonl
  on the data-only zeref-talk-lessons branch. Her reply rides
  verbatim, facts are computed in code (senses label, arithmetic,
  planted secret word from the thread), novelty rides from the Talk
  receipt, and teacher words ride only when admitted, exact PASS,
  and re-screened clean. The instruct workflow fetches that file
  first, then evidence/instruct-loop/turns.jsonl, then dispatch
  input overrides both. Issue-comment turns carry no dispatch thread,
  so a planted secret word is only known there when the teacher
  grounded facts carry it.
- Teacher quality is SmolLM2-360M sized. Screen, tests, and green
  board are the quality bar, not teacher confidence.
