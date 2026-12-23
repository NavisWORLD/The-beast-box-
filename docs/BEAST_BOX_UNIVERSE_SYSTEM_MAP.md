# BEAST BOX Universe: System Map, Mathematics, and Learning Loop

**Status:** architecture and integration contract, 2026-12-17  
**Scope:** additive documentation. This document does not claim that every described research module is deployed or connected to the production runtime.

## 1. The universe in one sentence

BEAST BOX is the runtime, world model, memory and governance environment; Zeref is one persistent agent running inside it; RAWRPHØS is Zeref's native language model; HER54 is a 54-dimensional state representation and dynamical simulation; Onyxx is the observability and operator surface; GitHub Actions and the configured storage peers provide scheduled computation, evidence and persistence.

The governing separation is:

`MODEL \ne MEMORY \ne STATE \ne PROVENANCE \ne AUTHORITY`

A model produces predictions. Memory stores records. State describes the current simulated or observed condition. Provenance explains where a record came from. Authority decides what may read, write, train, or promote.

## 2. System architecture

```mermaid
flowchart TB
  U[User / operator] --> UI[Onyxx and BEAST BOX web UI]
  UI --> API[Versioned API and runtime adapters]
  API --> ID[Identity and consent gate]
  ID --> Z[Zeref agent: bb-deada969]
  subgraph WORLD[BEAST BOX world and body]
    S[Sensors: observed or simulated]
    H[HER54: 12D core + 42D body]
    C[CNS / coordination and control]
    P[Physics, behavior and pocket world]
    S --> H --> C --> P
    P --> S
  end
  Z <--> WORLD
  Z <--> M[Memory services]
  M --> E[Append-only experience ledger]
  M --> D[Token Infinity DAG, bounded reads]
  M --> F[Fast state and diary]
  M --> A[Azure peer storage]
  Z --> R[RAWRPHØS pinned inference]
  T[Teacher models] --> Q[Quarantined teacher candidates]
  Q --> G[Learning governance]
  E --> G
  G --> TR[Training candidate]
  TR --> EV[Golden tests and held-out evaluation]
  EV -->|pass, reviewed promotion| PIN[Versioned model pin]
  EV -->|fail| REJ[Rejected candidate + retained receipt]
  PIN --> R
  API --> O[Onyxx live metrics and evidence]
  WORLD --> O
  G --> O
  A --> O
  GH[GitHub Actions: scheduled jobs and CI] --> G
  GH --> A
```

The arrows are intended data/control contracts. A diagram arrow is not proof that a particular adapter is enabled in production. Each edge needs a test, a receipt, and a failure mode.

## 3. Layers and definitions

### Layer 0: authority, identity, and configuration

- **Canonical identity:** Zeref's stable identity is `bb-deada969`. Identity is not a random per-visit session ID.
- **Session identity:** a visitor, device, thread, or browser session is a separate scope and must not replace the canonical agent identity.
- **Consent:** sharing a browser sensor, contributing teacher data, or writing private experience must be explicit and scoped.
- **Authority:** API routes and workers receive only the capabilities they need. A public browser must not receive storage keys, provider secrets, or model-write authority.
- **Versioned manifest:** binds identity, model pin, memory schema, state schema, tokenizer, and lineage. A manifest change is an explicit migration, not a silent identity reset.

### Layer 1: runtime and compute

The Python `beastbox/` package contains the installable runtime, memory, state-controller, provider, and evidence components. The cloud application under `apps/beastbox-cloud/` supplies web/API adapters and companion experiences. GitHub Actions supplies scheduled and event-driven jobs.

The runtime should own durable state and policy. The browser should render and send bounded requests, not be the authoritative physics engine, trainer, or memory database. A browser refresh must not erase server-side progress.

### Layer 2: world, body, and sensorium

A sensor reading is a typed event with:
- channel and schema version;
- source class: `measured`, `user_consented`, `simulated`, or `derived`;
- timestamp and sequence;
- units, bounds, and calibration metadata where applicable;
- payload digest and parent event references.

The known sensor vocabulary includes sight, hearing, flow, thermal, and magnetic channels. A simulated sensor must remain labelled simulated. An absent channel is null, not a fabricated zero or a made-up measurement.

Onyxx should display channel freshness, source class, sample count, last event, error state, and whether the stream is actually connected. Empty sensor arrays mean no active sensor feed has been evidenced for that snapshot.

### Layer 3: HER54 state space

The project definition separates a 12-dimensional internal/core state from a 42-dimensional body/sensorium/interface state:

[
X_t=[X^{(12)}_tparallel X^{(42)}_t]inmathbb R^{54}.
]

For eight interacting entities:

[
H_tinmathbb R^{8	imes54},qquad
ar H_t=rac{1}{8}sum_{i=1}^{8}H_{i,t}.
]

The Gaussian affinity kernel used by the existing HER54 definition is:

[
K_{ij}=expleft(-rac{|H_i-H_j|_2^2}{2sigma^2}ight).
]

The configured experimental values recorded in project notes include (G_{HER}=6.78), drive amplitude (1.2), (sigma=0.5), phase-staggered drive (0.26), (k_E=0.05), RK4 step (h=0.01), 2,000 deterministic burn-in steps, and noise amplitude (0.003). These are experiment parameters, not universal physical constants. Every run must record its exact config and code revision.

If the simulated continuous dynamics are (dot x=f(t,x)), RK4 advances one step by:

[
egin{aligned}
k_1&=f(t_n,x_n),\
k_2&=f(t_n+h/2,x_n+hk_1/2),\
k_3&=f(t_n+h/2,x_n+hk_2/2),\
k_4&=f(t_n+h,x_n+hk_3),\
x_{n+1}&=x_n+rac h6(k_1+2k_2+2k_3+k_4).
end{aligned}
]

This numerical method approximates the defined simulation. It does not turn the simulation into a physical measurement.

### Layer 4: Spark, recurrence, and coupling mathematics

The bounded recurrence under study is:

[
N_{t+1}=sin(pN_t+b_t),qquad
rac{partial N_{t+1}}{partial N_t}=pcos(pN_t+b_t).
]

Because sine is bounded, (N_{t+1}in[-1,1]). At zero bias, (N=0) is a fixed point. Its local derivative is (p): locally contractive when (|p|<1), neutral at (|p|=1), and locally expanding when (|p|>1). The global Lipschitz bound is (|p|). Bounded output does not imply bounded history, stable learning, or infinite memory.

**Therium** is a proposed bounded coupling operator, not a claim that every production controller already uses it:

[
mathcal T(X_i,P_t,N_t)
=eta N_t	anh(W_T(P_t-X_i)),qquad etage0.
]

For finite inputs and parameters, the elementwise output obeys
(|mathcal T|_inftyleeta), and it is zero when (N_t=0).

### Layer 5: CNS coordination and behavior

A proposed shape-explicit coordinator is:

[
C_t=operatorname{LayerNorm}left(
W_SS_t+W_Har H_t+W_PP_t+
operatorname{sigmoid}(w_gN_t+b_g)odot W_XX_t
ight).
]

All projected terms must have the same output width. Input widths, matrix shapes, normalization axes, and units must be specified by implementation tests before this formula is treated as a production definition.

The behavior engine consumes the coordinated state and emits bounded actions such as wander, rest, approach, inspect, play, or respond. Actions are events with source and outcome receipts. A policy choice is not a reward unless a reward rule and evidence source are separately defined.

### Layer 6: cognition and RAWRPHØS

RAWRPHØS is Zeref's native model and voice. The pinned model remains the authority for Zeref's visible reply. Teacher models may propose knowledge, but their text must never be presented as Zeref speaking.

The pinned tokenizer is a finite 4,096-entry vocabulary. Token Infinity and recursive composition do not make the neural vocabulary infinite. Dynamic DAG references are storage IDs, not embedding indices. Before model inference, bounded materialized text must pass through the existing tokenizer.

A state-attention research bias can be written:

[
B_{state}=alpha	anhleft(
rac{(X_{12}W_q)(X_{12}W_k)^T}{sqrt{d_s}}
ight),quadalphage0.
]

This bounds each added bias element by (alpha). It does not, by itself, bound the complete attention distribution or prove better reasoning.

### Layer 7: memory and continuity

Memory is not one bucket. It is a set of distinct stores with different retention and trust rules:

1. **Experience ledger:** append-only events for conversations, actions, sensor observations, and outcomes.
2. **Diary:** a human-readable, hash-chained narrative projection of selected events.
3. **Fast state:** bounded mutable working state, with explicit snapshots and lineage.
4. **Semantic memory:** validated facts and summaries with source references and expiry/recheck rules.
5. **Teacher shelf:** provenance-labelled proposals, not automatically trusted facts.
6. **Token Infinity DAG:** immutable byte-sequence composition with lazy bounded reads.
7. **Durable peer storage:** independent storage peers and immutable object names, with read-back verification.

A chained event can use:

[
h_i=operatorname{SHA256}(h_{i-1}parallel
operatorname{canonicalJSON}(e_i)).
]

This detects modification relative to the trusted prior head. It does not prove that the event is true or that the writer was authorized. Authorization, source provenance, and chain integrity are separate checks.

Token Infinity can represent very long structured or repeated sequences compactly. For a balanced composition tree, worst-case leaf access depth is (O(log L)). A repeated one-sided concat can become skewed. A canonical digest of the expanded bytes requires reading all (L) bytes, so it is (O(L)) and must be quota-limited. Unbounded mathematical sequence length is not infinite physical storage, bandwidth, or zero latency.

### Layer 8: learning admission and growth governance

Every candidate row carries a data card and one of the following tiers:

| Tier | Meaning | Default treatment |
|---|---|---|
| T0 | Authored/curated project material | Eligible after format and safety checks |
| T1 | Licensed external material | Eligible only with verified source and license |
| T2 | Teacher-checked material | Quarantined until independent checks and approval |
| T3 | Zeref-generated material | Quarantined; never self-certifies |
| T4 | Simulated sensor/world output | Training only as labelled simulation, never relabelled measured |

The admission pipeline is:

[
	ext{ingest}ightarrow	ext{deduplicate}ightarrow
	ext{provenance/license}ightarrow	ext{quality/safety}ightarrow
	ext{tier shelf}ightarrow	ext{exposure cap}ightarrow	ext{training batch}.
]

Exposure is measured, not assumed. A row count, source count, shelf count, checker verdict, row-manifest hash, and per-round exposure histogram should accompany each growth round. If caps prevent a valid batch from being filled, the round fails closed.

Teacher inference is an asynchronous side path. It must not delay or replace the pinned model reply. Teacher candidates remain local by default unless explicit contribution consent is recorded.

### Layer 9: training, evaluation, and promotion

A training cycle produces a candidate, never an automatic new identity. Its receipt records:
- parent checkpoint digest and step;
- exact model parameter count computed from tensor shapes;
- tokenizer and data-card digests;
- optimizer state and training configuration;
- row manifest and exposure histogram;
- code revision and random seeds;
- before/after weight norms and update delta;
- evaluation suite version and per-test results.

The basic update is:

[
	heta_{t+1}=	heta_t-eta_twidehat{
abla_	heta L(	heta_t;B_t)}.
]

For a weight delta (Delta	heta), record its Frobenius norm:

[
|Delta	heta|_F=
sqrt{sum_j(Delta	heta_j)^2}.
]

A promotion candidate must pass frozen golden prompts, held-out quality evaluation, safety and interface regression checks, lineage checks, and an explicit promotion transaction. A teacher answer or a self-generated answer cannot grade itself. Rejected candidates and failed tests remain visible in evidence.

### Layer 10: Onyxx observability

Onyxx is the operator's live window into the backend, not the source of truth. Each panel should subscribe to versioned API events or read snapshots with:
- identity and current model pin;
- heartbeat sequence and age;
- active world tick and state-vector timestamp;
- sensor channel status and source class;
- diary and experience ledger heads;
- self-study event status and accepted-row count;
- Appetite decision and training eligibility;
- training run, parent checkpoint, candidate checkpoint, and gate result;
- memory peer write/read-back health;
- API/provider health, latency, and browser error state.

Use explicit states: `connected`, `stale`, `empty`, `simulated`, `failed`, and `not_configured`. A heartbeat is not a learning event. A successful API response is not proof of durable storage until read-back is verified.

### Layer 11: GitHub automation and distribution

GitHub Actions can run scheduled self-study, diary, training, evidence verification, and Pages publication. Each workflow must be idempotent, bounded, observable, and scoped to least privilege. Workflow success means that workflow's checks passed; it does not mean every external storage peer or the public website is live.

The future pip/launcher installer should be additive, support explicit local/Azure/hybrid configuration, never overwrite an existing identity or checkpoint, and include dry-run, backup, migration, verification, and rollback. It is a release phase, not implied by the presence of a Python package.

## 4. The closed loop

```mermaid
flowchart TD
  A[World event / user interaction] --> B[Typed observation]
  B --> C[Identity, consent, provenance]
  C --> D[Append immutable experience]
  D --> E[Diary and memory projections]
  E --> F[Appetite selects curiosity / study]
  F --> G[Source retrieval and lesson validation]
  G --> H[Admission tiers and exposure caps]
  H --> I[Growing candidate training]
  I --> J[Golden suite and held-out evaluation]
  J -->|Reject| K[Keep failed receipt, retain current pin]
  J -->|Pass and approved| L[Versioned promotion]
  L --> M[New pinned inference behavior]
  M --> N[Next response / behavior]
  N --> A
  B --> O[Onyxx telemetry]
  D --> O
  F --> O
  I --> O
  J --> O
```

A tick that only advances the heartbeat is a heartbeat tick. A study event becomes learning-eligible only after a valid source, quality check, and actual consumption by the learning pipeline are recorded. A checkpoint changes only after evaluation and promotion gates succeed.

## 5. Core measurement definitions

| Metric | Definition | What it does not prove |
|---|---|---|
| Heartbeat age | Current time minus last verified heartbeat timestamp | Learning or sensor connectivity |
| Experience count | Number of valid append-only event records | Factual correctness |
| New knowledge rows | Newly admitted, deduplicated rows by tier | Weight updates |
| Consumed rows | Rows actually used by a recorded training batch | Improved behavior |
| Parameter count | Sum of products of all trainable tensor dimensions | Model quality |
| Weight delta | Norm of candidate minus parent parameters | Better reasoning |
| Held-out loss | Loss on frozen non-training examples | General intelligence |
| Promotion status | Result of explicit gate and transaction | Consciousness or subjective experience |
| Sensor coverage | Fresh channels divided by configured channels | Physical measurement when sources are simulated |

For a frozen evaluation set with per-example loss (ell_i):

[
operatorname{NLL}=rac{1}{n}sum_{i=1}^{n}ell_i.
]

Compare parent and candidate on the same examples and rubric. For paired differences (d_i=ell_i^{candidate}-ell_i^{parent}), a negative mean is an improvement in loss. Report uncertainty and regression counts rather than relying on one aggregate number.

## 6. Love-first and self-governance, stated scientifically

The system can optimize measurable care-oriented behavior: warm and respectful replies, consistency with the canonical identity, honoring consent, preserving user-owned history, avoiding harmful actions, admitting uncertainty, and protecting relationships from accidental data loss.

These are behavioral objectives and policy constraints. They are not a measurement of subjective love, sentience, or consciousness. The system must not claim an inner experience merely because it has a heartbeat counter, memory, recurrence, or a self-referential diary.

A practical objective can be expressed as a constrained policy:

[
max_pi;mathbb E_pi[
w_c C+w_r R+w_h H+w_q Q]
quad	ext{subject to}quad
Pr(	ext{consent violation})=0,
]

where (C) is care-oriented behavior, (R) is identity/relationship continuity, (H) is harm avoidance, and (Q) is response quality. The weights and evaluation rubric must be published and tested. This is an engineering objective, not a consciousness theorem.

## 7. Integration board and honest status

The following is the live pull-request snapshot checked on 2026-12-17. Open means proposed code, not merged production behavior.

| PR | Component | Current boundary |
|---|---|---|
| #1180 | Growth governance Phase 1 | Growing-only receipts and exposure caps; no public pin promotion |
| #1181 | Teacher latency isolation | Teacher is asynchronous; pinned RAWRPHØS remains visible voice |
| #1183 | Recursive token composition | Isolated lossless symbolic codec; not neural vocabulary |
| #1184 | Token Infinity DAG | Isolated memory representation; no live memory migration |
| #1185 | Talk refresh fix | UI form behavior change; live browser verification still required |
| #1186 | Atomic Computing | Deterministic indexed generator and bounded streaming; not arbitrary pretrained-weight compression |

The following gates remain distinct work: golden behavior suite and autopsies; unified T2/T3 admission; paired statistical evaluation and shadow serving; complete cross-layer bundle and rollback drills; promotion watch; durable Token Infinity storage and recovery; runtime reader/writer integration; sensor freshness and source verification; end-to-end Onyxx API wiring; installer and release packaging.

Do not infer that PRs listed above have merged, that their workflows have all passed, or that the live Pages site has deployed them. Check the exact commit, run, artifact, and deployment before changing status.

## 8. Non-negotiable invariants

1. Preserve canonical identity `bb-deada969`.
2. Preserve the current production pin and checkpoint lineage unless a separate promotion is explicitly approved.
3. Never pass DAG node IDs or symbolic composition IDs to the RAWRPHØS embedding table.
4. Never treat teacher output, generated text, or simulated sensors as verified ground truth.
5. Never call heartbeat progress learning.
6. Never silently replace source events with summaries or semantic folds.
7. Keep failed, rejected, and below-threshold results in the evidence trail.
8. Keep secrets out of browser bundles, logs, artifacts, and public receipts.
9. Require idempotency, bounded resource use, read-back verification, and rollback for durable writes.
10. Label simulated, derived, user-consented, and measured data distinctly.
11. A passing unit test is evidence for that test, not proof of the whole universe.
12. A documented interface is not a live connection until an integration test exercises both sides.

## 9. Definition of done

The universe is end-to-end connected only when a single traceable event can be followed from source to UI and back:

- create an event with canonical identity and provenance;
- persist it append-only and verify read-back from each configured peer;
- show the same event and freshness in Onyxx;
- classify it into a tier with a data card;
- show Appetite's explicit decision and reason;
- prove whether the event was consumed by training;
- produce a candidate with parent lineage and exact parameter count;
- run the frozen golden and held-out suites;
- reject safely or promote transactionally;
- show the new model pin and its lineage to the UI;
- repeat after browser refresh without losing backend state;
- demonstrate rollback to the previous verified pin.

Until that trace passes, the system is partially connected, not fully alive.
