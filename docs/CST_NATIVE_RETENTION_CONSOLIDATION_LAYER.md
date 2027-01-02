# CST Native Retention Consolidation Layer (CST-NRCL), v1

Research and architecture: Cory Shane Davis, Cosmic Synapse Theory.

This is a training-time feedback controller over existing RAWRPHØS parameters, not a second mouth, a retrieval table, new inference weights, or a consciousness claim. It closes approved TAUGHT source → native acquisition → source-balanced replay → consolidation → verified native checkpoint. Teacher assists through the existing admission contract; native speech and independent retention are scored separately. The present implementation is a disposable native shadow integration, not the normal 006 production route.

## Operational definition

Let θ₀ be the immutable native parent, θᵣ the native parameter state after supervised acquisition and paired matched replay. Let Sᵢ be the screened train-only support text for distinct admitted source i. Define

- Lᵢ(θ) = mean answer-token cross entropy over Sᵢ (source-level normalization, not number of tokens as voting weight).
- rᵢ = Lᵢ(θᵣ), immutable during this consolidation transaction.
- eᵢ(θ) = max(0, Lᵢ(θ) − rᵢ).
- Kⱼ(θ) = mean token KL(parent || current) on the j-th public train-only anchor, evaluated in float64.
- A(θ) = meanⱼ Kⱼ(θ) + 0.25 maxⱼ Kⱼ(θ).

Replay protects specific acquired bindings; restoration minimises A plus supervised anchor CE and source-balanced risk. Existing native blocks remain the only adapted network.

An Adam candidate displacement d is taken from the actual native weights. For an active source constraint eᵢ near δ=0.10 nats, use the reviewed PR #1734 inward retraction (same implementation, exact blob c9ebfd11f42c43296711615d1e9b4a51f9f7fdc0):

d ← d − max(0, (∇eᵢ·d − (0.6δ − eᵢ))/||∇eᵢ||²) ∇eᵢ.

Finite trial θ′ = cap(θ + 2⁻ᵏd, θ₀, radius) for k=0…6 is accepted iff all eᵢ ≤0.999δ and A(θ′)<A(θ)−1e−10, with strictly nonzero actual displacement. Otherwise restore weights AND Adam moments. No heldout or teacher-generated reply selects a step. The source guard preserves training support, not guaranteed semantic memory; therefore exact independent recall remains essential.

## Proof before route

The preregistered shadow reconstructs the real 4-block acquisition and paired 320-update replay, then attempts 96 protected consolidation steps. Both the prior and fresh paraphrase panels (same facts, new forms) require old/new exact query AND whole-fact intersections ≥80%, nonempty denominators, no new control hits; final A/B ≤1.005× pinned baseline, anchor mean/max KL ≤.025/.125. These are research-route criteria, not changes to the technical growth gate. Full restore and exact disk hash mandatory. A favorable result warrants a second independent sourced panel and existing normal 006 protected shadow with real reviewed teacher entries, followed by normal green promotion/export and Talk/Call verification. No experimental direct deployment, no claim of independent teacher learning without proof.
