# Loops and math audit, 2026-12-19

Plain rule: a loop is closed only when input, transform, receipt, and a
consumer all exist and a run has proven the chain. Anything else is named
open below. Heartbeat is never learning. Simulated is labelled simulated.
Recorded quantum outcomes are seeds, not a live quantum link.

## Closed loops, with receipts

| Loop | Input | Transform | Receipt | Consumer |
|---|---|---|---|---|
| Heartbeat and diary | clock, QVM simulator | hash chain tick | diary latest, tick and age | page chips, Onyxx |
| Appetite | confusion, novelty, failure penalty | score = confusion * (0.25 + 1.25 * novelty) / (1 + failure_penalty) | appetite state, consumed ids | self-study topic choice, HER54 slot 7 |
| Novelty | coverage gap, decaying familiarity | novelty = coverage_gap / (1 + familiarity) | novelty receipt per topic | Appetite, curiosity rank |
| Self-study | ranked topic, licensed source | teacher tutor, pinned narration, exact first-line PASS | study ledger, TAUGHT rows | training mix, Appetite exactly-once |
| Talk teacher | completed Talk turn | free local teacher, quality screen, PASS review | talk lesson ledger, Hebbian delta | landing PR, training mix |
| Idle teachers | scheduled prompts | cloud first, free local SmolLM2 fallback, screen, caps | teacher receipt with provider and license | Azure approved storage |
| Training gate | candidate, parent, pin | chat A, chat B, retention, actions, warmth, identity | scored report, accepted flag | promotion only through gate and owner veto |
| Growth lattice | novelty saturation, confusion, plateau | function-preserving depth, width, vocab expansion | manifest v2, rollback hash | candidate training under same gate |
| Self-repair | failed runs, door failures | bounded teacher proposals, screen | proposal PR, hash-chained cycle | human merge gate, never self-merge |
| Sensor inbox | opt-in device numbers | numbers-only validation, consent, exactly-once hash | inbox record with MEASURED or DERIVED label | Onyxx, senses |
| Onyxx | real backend records | bounded tail reads, stale labelling | console cards with ages | owner and visitor proof |
| Desktop local | user turn | DurableRuntime, provider adapter | checkpoint chain, inspect report | restart continuity, backup |

## Open loops, named honestly

1. Fresh self-study TAUGHT chain: source selection is fixed, narration by
   the pinned mouth still fails often. Proof owed: one fresh lesson with
   source validation, PASS, exactly-once Appetite event, nonzero Hebbian
   delta, and the same event visible in Onyxx.
2. Training promotion: gentle learning rates fixed retention, chat still
   regresses. The recipe lane now varies chat share, fresh-row weight,
   anchor, and eval cadence. Proof owed: candidate beats chat A, chat B,
   and retention bars in one scored report. Gate bars do not move.
3. Condition54 in the pinned mouth: the checkpoint does not declare it,
   so Talk receipts honestly show it absent. Proof owed: an export whose
   manifest declares cond54 and a Talk receipt that carries it.
4. Width and vocab growth in torch training: the lattice proves the math
   on fixtures and depth growth exists in training. Proof owed: width and
   vocab expansion wired into RawrphosLM under manifest v2, gate scored.
5. Ledger rotation: Spark chain rotation exists, Onyxx ledger rotation is
   still owed before its single-file limit. Proof owed: rotated archive,
   manifest, prev-hash chain, bounded tail read.
6. Any-size model streaming: chunked download and lean sessions exist, a
   monolithic ONNX session still holds the chosen quantization in worker
   memory. Proof owed: manifest v2 per-layer offsets, range chunks, and
   quantized parity receipts.
7. PyPI publish: the name cosmos-beast-box was free when checked and the
   wheel installs clean from Git. Publishing needs the owner account.
   Proof owed: published release, then pip install cosmos-beast-box in a
   clean environment.
8. Phone proof: page, voice, call, models, device compute, and sensor
   send are built and contract tested. Proof owed: owner device run.

## Math invariants that hold

- Bounded state: N(t+1) = sin(P N(t) + b_t), so |N| <= 1 always. At
  rho(P) = 1 the map sits at the edge of stability, never exploding and
  never still while sensing.
- Novelty is bounded: coverage_gap in [0, 1] and familiarity >= 0 give
  novelty in [0, 1]. Zero coverage gives zero novelty, so known ground
  cannot win curiosity by repetition.
- Failure penalty decays with a 7-day half-life, so a topic can return
  after the mouth improves. Rate limits slow the doors; no lifetime cap
  deletes lived turns.
- Growth is function-preserving at expansion: outputs match within
  1e-12 on fixtures, parameter count is recomputed from tensors, and
  max parameters, layers, width, and vocab are all None. Finite at any
  finite time, unbounded as a rule.
- Folded context: resident tokens are bounded by mode, older lines fold
  into a labelled extractive digest, dropped turns stay 0. Total history
  is unbounded, resident set is bounded. Incompressible content still
  costs full price; literal infinite computing at zero latency is false
  and is not claimed.
- Quantum honesty: recorded IBM outcomes are seeds bound to job ids,
  Rigetti QVM and muse-signal are simulated, hardware jobs submitted by
  the simulator lanes stay 0.

## Desktop and local download

Install from Git today, PyPI after the owner publishes:

    pip install git+https://github.com/NavisWORLD/The-beast-box-.git
    beastbox-desktop --smoke --data-dir ./my-beast
    beastbox-desktop --data-dir ./my-beast

The smoke run commits one reference-fixture turn, restarts the runtime,
and proves the same system id with turn advanced by one. Reference is a
deterministic fixture, not a trained model. For a local model, run Ollama
and pass --provider ollama --model <installed-model>. Data stays in the
directory you choose; re-running never overwrites genesis.
