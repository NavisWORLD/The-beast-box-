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

## Actual measured run 52928162328 (2026-12-31)

Both exact C131 jobs completed successfully. The native package tree, all experiment and imported helper file hashes, pinned checkpoint/archive hashes, per-seed artifact ZIP/file hashes, full per-form metrics and journal heads are in [actual-receipt.json](actual-receipt.json). Original raw outputs: [run 52928162328](https://github.com/NavisWORLD/The-beast-box-/actions/runs/52928162328), artifacts 18315365644 (seed 73141) and 18313489615 (seed 73149). Both ZIP SHA-256 digests and all three files per seed were independently checked, alongside 832 raw native query rows and 1984 matched optimizer updates per seed, the hash chains, cap, exact rollback, and zero durable writes. This is evidence from the original completed experiment, not evidence of fresh training in the subsequent artifact-recheck CI.

Acquisition: authentic old exact 6/16 (seed 73141) and 12/16 (73149), 18/32 combined. Shuffled and zero old arms each 0/32. Authentic old unseen forms 12/16 first, 6/16 alternate. New unrehearsed baseline 0/32. Cold controls throughout 0/32 per panel/arm/time.

| Arm | Old at 64 | New at 64 | Old at 320 | New at 320 | Mean heldout English NLL drift at 320 |
|---|---:|---:|---:|---:|---:|
| naive carry | 0/32 | 13/32 | 0/32 | 15/32 | +0.06945 |
| naive reset | 0/32 | 16/32 | 0/32 | 12/32 | +0.05567 |
| replay reset | 8/32 | 11/32 | 1/32 | 6/32 | +0.08159 |
| Fisher reset | 0/32 | 11/32 | 0/32 | 3/32 | +0.04879 |
| combined reset | 9/32 | 10/32 | 9/32 | 10/32 | +0.06708 |

Combined old at 320 is 5/16 and 4/16 across the seeds; new 6/16 and 4/16. Old alternate forms **0/16 at 64, 1/16 at 320**; new alternate 2/16 and 3/16. Combined old exact after interference is half the aggregate immediate 18/32, but old support was deliberately rehearsed. This is **rehearsal-assisted retention and concurrent acquisition**, not independent long-term recollection with rehearsal off. Fisher-only and both naive arms old exact 0/32. Combined mean old target-minus-foil margin 5.289 at 64 and 5.083 at 320; naive-reset −0.168 and 0.132. Combined old-vs-naive reset paired identity both-forms exact p=1 per seed at 64 and 320; the alternate-form weakness and small sample prevent a convincing semantic mastery claim. English NLL baseline 5.1431, combined drift +0.07612/+0.05805 in seeds at 320. Combined displacement cosine 0.388/0.468 at 320 versus naive reset 0.191/0.205, consistent with less rotation but not proof of a general retention mechanism. No 640/5120 evidence, no production model or live route change.

### Main-branch technical recheck

The initial PR event targeted the dependent #1672 branch, so main-only CI, repository security and portable checks did not start. After #1672 green merge and #1674 retarget, an atomic evidence/workflow-only commit starts the missing main-target checks. For this one PR, the matrix's retention jobs download both original artifacts, compare their file SHA-256 and source manifest against the immutable original commit and actual merge-tree scientific dependencies, then execute the independent raw audit. They do not perform optimizer steps or claim fresh native training. The native experiment remains unchanged and future PRs run the normal exact checkpoint research workflow. Any science/source/digest mismatch fails closed rather than rerunning or silently passing.
