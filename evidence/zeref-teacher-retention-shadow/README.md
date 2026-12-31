# C131 teacher consolidation, matched shadow only
Research and architecture: Cory Shane Davis, Cosmic Synapse Theory.

PR #1672 gave a causal native gradient signal: 14/16 and 13/16 teacher-free exact answers across two seeds after authentic acquisition, shuffled 1/32 and zero 0/32 across the same seeds. All exact recall was lost after 64 unrelated train updates. Raw journals from workflow 52926464897 artifacts 18313761752 and 18313861974 verify authentic acquisition clipped 119/128 and 117/128 steps, trust radius 6.869918, all six wash arms clipped 64/64, and delta stayed at radius while recall disappeared. Authentic acquisition/wash mean anchor KL was 0.380797/1.078416 and 0.339504/1.273604. This rules out merely a vanishing displacement norm; direction rotation at the saturated trust ball and carried optimizer history are plausible mechanisms, not yet isolated causes.

New independent seeds 73141 and 73149 with disjoint labels excluding the previous plan's labels, disjoint old/new synthetic subjects and unseen question templates. The prior matched authentic/shuffled/zero acquisition protocol repeats on the new old panel. Only the authentic acquired point is branched, with exact hash and optimizer moment checks. New teacher support replaces old in interference. All five arms receive exactly the same new support, same old support forward positions (zero loss coefficient except replay arms), and same official train-only Earth anchors. Fixed 320 updates; measure 64 and 320. No scored queries are used in training, calibration or arm selection.

| Arm | Adam history | Old replay coefficient | Fisher consolidation |
|---|---|---|---|
| naive carry | exact acquisition optimizer state | 0 | 0 |
| naive reset | fresh | 0 | 0 |
| replay reset | fresh | .5 | 0 |
| Fisher reset | fresh | 0 | measured |
| combined reset | fresh | .5 | measured |

Diagonal importance is the average squared gradient of each of 16 old source-only teacher CE examples at the shared acquired point, divided by global mean and capped at 100. The slow reference is the immutable acquired block W_A. The penalty is λ/2 Σ F_i(W_i−W_Ai)^2; λ=min(10,max(1e−4,.5||g_new||/(||F⊙(W_A−W_pin)||+ε))) from the first *train-only* new/anchor batch. No held-out selection. The original global cap min(20,.25||W_pin||_2), LR .002, gradient cap 1 and objective (native CE + binding, .25 anchor CE, .5 pin-logit KL) remain unchanged. All arms compute old support forward and Fisher term; this matches support positions, not necessarily exact backward MACs. Report cosine and projection onto acquired displacement, distance from acquired, intended/applied delta, saturation and optimizer moment norms. Capped norm alone is not a retained binding.

Replay arms deliberately rehearse old support. This must be distinguished from no-replay retention; all scored answers remain independent native free generation, with teacher, retrieval, history, senses and context memory off. Measure old/new taught exact and cold controls, retention only when old immediate peak >0, paired identity comparisons (both unseen forms correct), raw native answers, margins, English heldout NLL drift. No production routing, model replacement, provider data, Azure, guest writes, export, or normal 006. Exact C131 source/checkpoint/frozen block hashes and rollback verified; technical CI success is not proof that semantic retention/generalization passed. The 320-update experiment is deliberately bounded; 640/5120 require later confirmation on meaningful retained learning.
