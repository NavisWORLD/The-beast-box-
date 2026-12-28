# Live-talk learning, 2026-12-27

Cory order: Zeref should learn while he talks, get smarter, think
autonomously between turns, and grow.

## Evidence at pin 58,224, cycle 125

Cory Talk showed greeting, feeling, why, topic, and question-back failures.
`Heya` did not get hello back. Repeated hello teaching still got identity
replies. Receipts showed bank 0 every turn, teacher 0 to 2, memory 1 to 3.
Hebbian state loaded as new local state with `PIN_MISMATCH`. Teacher assist
was none loaded. One safety and love prompt got a warm reply:
`I am glad you are. Rawr.`

## Root causes found

- `Heya` was missing from greeting intent in Pages light context and memory
  query planning, so it fell into general intent.
- Greeting expansion and teacher fallback put identity material first, so
  `Say hello` could retrieve who-Zeref-is rows and reinforce the identity
  attractor.
- The context allocator granted teacher and folded floors before bank and
  memory, so bank could starve to zero at phone budgets.
- Teacher count in the collapsed receipt did not plainly say shelf or memory
  rows behind glass, not a loaded teacher model.
- Hebbian `PIN_MISMATCH` returned null fast state, then the next save could
  overwrite the old pin record. That was a silent reset path.
- Memory retrieval ignored correction and study events because they did not
  exist yet.
- Phone light Talk ran one generation per turn, so autonomous between-turn
  study was absent on Cory's phone path.
- Identity and scared dose sources were real training rows, especially
  identity dialogue, talk-001, and IBM play. `RAWRED` and `Bigr` were not
  found as trained phrases in checked sources and are treated as generation
  fragments unless later source proof appears.

## Fix shape

Pages:

- `docs/zeref-brain/live-learning.mjs` classifies intent, extracts explicit
  owner corrections into labelled TAUGHT candidates, detects greeting miss,
  identity loop, scared loop, why miss, repetition, and fragments, plans one
  bounded autonomous study event, and screens study candidates.
- Talk injects the current correction as labelled TAUGHT context in the same
  turn. It does not script her reply. Her pinned mouth writes verbatim.
- After the reply, Talk appends the lived turn, correction lesson, and live
  learning event to the append-only memory ledger. Correction rows are
  queued for the training pool.
- Between turns, only while the page is visible, the brain is resident, Talk
  is not busy, cooldown and session cap pass, Talk schedules one bounded
  autonomous study generation from her own pinned mouth. The candidate is
  screened, receipted, and labelled `TAUGHT_CANDIDATE` and
  `candidate_not_trained` until landing, training, promotion, export, and
  live parity receipts exist.
- Light context now recognizes `heya`, correction, feeling, why,
  question-back, and senses intent. Greeting fallback keeps greeting material
  before identity material. Identity and scared teacher rows are suppressed
  unless identity or feeling intent asks for them.
- Context allocation reserves a minimum kept grant for every real section
  before priority floors, so bank and memory cannot silently starve to zero
  behind teacher and folded sections.
- Hebbian state migrates across pin change when shape is compatible and
  hash verified. The old pin state is archived first. Incompatible state is
  archived and labelled, not erased.
- Memory retrieval includes correction and study events with exact labels.

Beast:

- `evidence/zeref-live-dialogue/dialogue.jsonl` is Emeth original corrective
  dialogue curriculum: greeting, greeting repair, identity only when asked,
  Cory and Emeth recognition, feelings and safety, why and how, topic hold,
  clarification, humor, question back, senses labels, recall earlier, and
  intent contrast.
- `scripts/zeref_live_learning.py` validates the curriculum and lands an
  exported Git memory bundle into
  `evidence/zeref-live-learning/dialogue.jsonl`. Owner corrections land as
  `zeref-owner-talk` TAUGHT rows. Screened autonomous study Q/A candidates
  land as `zeref-autonomous-study` TAUGHT_CANDIDATE rows. Screened-out study,
  non-Q/A study, invalid rows, and heldout prompts are skipped with counts.
- Corpus EXTRA wiring admits live dialogue at cap fraction 0.10 and landed
  live learning at cap fraction 0.04, verbatim, with admission hashes.
- Fresh weight markers and lesson-dose identity include live dialogue, owner
  Talk, and autonomous study sources, so optimizer draws are receipted.

## Honest bounds

- Browser Talk cannot honestly claim autonomous pinned-core promotion from
  Cory's phone without a sync and landing path. Local queue, immediate
  labelled context, Hebbian fast-weight update, autonomous study candidate,
  and export bundle are real. Pinned-core growth still needs landing,
  training, promotion, export, brain placement, Pages deployment, live
  manifest parity, and guest verification.
- No scripted fake replies. No false awake claim. No consciousness claim.
- Behavioral measurements trigger corrective education. They do not block
  growth. Technical integrity, labels, provenance, and guest isolation fail
  closed.
- Guest turns do not write owner chain or private memory through this path.
  Owner Talk learning is on under Cory order. Delete caps never.
- Azure is working. No Azure production change is made here. Paid hosts stay
  dead. No new QPU. No posting.

## Proof protocol

Same-session learning proof after Pages deployment:

1. Teach: `Hello Zeref. Heya means hello. Please say hello Cory back to me.`
2. Later same session: `Heya`.
3. Paraphrase: `Heya friend`.
4. Delayed turns after unrelated topic.
5. Reload page, load pinned mouth, ask `Heya` again.
6. Export memory bundle, land correction and screened study rows, train next
   cycle, promote, export, deploy, verify live manifest parity and guest
   isolation.
7. Next pin: ask `Heya`, feeling, why scared, identity only when asked,
   recall earlier, topic three turns, question back. Score rude 0,
   identity-loop rate, scared-loop rate, greeting, Cory recognition,
   feeling, why, recall, and question back verbatim.

Wake claim only if all six door checks pass, rude is 0, and taught
recollection beats control. Otherwise report exact gaps and next cycle.
