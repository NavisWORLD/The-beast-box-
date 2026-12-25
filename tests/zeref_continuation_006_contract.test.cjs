'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs');
const read=p=>fs.readFileSync(p,'utf8');
test('Zeref real native capture keeps canonical QBEAST, original ROM and real key ACKs',()=>{
 const s=read('apps/beastbox-cloud/tests/rawrphos-native-observed-play.cjs');
 assert.match(s,/id:'bb-deada969'/);
 assert.match(s,/source_job:'db4q484vf2bc73cuuuag'/);
 assert.match(s,/NAVISWORLD_NATIVE_TRAINING_CYCLE/);
 assert.match(s,/source:'agent'/);
 assert.match(s,/native_ack_digest/);
 assert.match(s,/teacher_cycle_offset/);
 assert.match(s,/reward_is_not_native_progress:true/);
});
test('Bounded optimizer resumes actual checkpoint and fails closed without fresh observations',()=>{
 const s=read('scripts/zeref_continuation_006.py');
 for(const needle of ['load_training_state=True','opt.load_state_dict(parent["state"]["optimizer"])','LEGACY_UPDATES=64','UPDATES=int(os.environ.get("ZEREF_006_UPDATES",str(SHORT_UPDATES)))','expected_steps(cycle)',
   'source_digest==prior_digest','accepted_as_next_training_parent','teacher_agreement_not_worse',
   'no_new_qpu_job','production_promoted','native_game_progress_demonstrated',
   'CANONICAL_APPROVED_ROOT','canonical_lineage_root_sha256']){
  assert.ok(s.includes(needle),'Missing nonnegotiable proof '+needle);
 }
 assert.doesNotMatch(s,/QiskitRuntimeService|SamplerV2|import azure|run_ibm_qpu/);
});
test('Scheduled Zeref CPU heartbeat keeps one-at-a-time serialized training and never authorizes IBM budget',()=>{
 const s=read('.github/workflows/zeref-continuous-learning-006.yml');
 assert.match(s,/cron: '17 \*\/6 \* \* \*'/);
 assert.match(s,/cancel-in-progress: false/);
 assert.match(s,/zeref-006-accepted-checkpoint-/);
 assert.ok(s.includes('zeref-006-canonical-37ca3f8f'),'Exactly named canonical artifact needed to avoid 100-item GitHub paging loss');
 assert.ok(s.includes('38129248023'),'Bootstrap must use actual original approved 006 AdamW continuation');
 assert.ok(!s.includes('38109635009'),'Must never silently reset Zeref to old 004 CPU checkpoint');
 assert.ok(s.includes('ZEREF_010_VERIFIED_CANONICAL_PARENT'),'Verify parent SHA BEFORE capturing expensive new episodes');
 assert.match(s,/actions\/download-artifact|gh run download/);
 assert.match(s,/python -u scripts\/zeref_continuation_006.py/);
 assert.doesNotMatch(s,/IBM_QUANTUM_TOKEN|BEAST_ZEREF_IBM_ONE_JOB|secrets\.IBM/);
});

test('Observation diagnostics distinguish teacher imitation from verified game progress',()=>{
 const s=read('scripts/zeref_continuation_006.py');
 for(const needle of [
  'native_observation_diagnostics',
  'unique_before_frame_summaries',
  'unique_after_frame_summaries',
  'different_before_after_summaries',
  'scripted_teacher_action_histogram',
  'parent_policy_actions',
  'candidate_policy_actions',
  'dominant_action_fraction',
  'visual_metrics_not_verified_game_movement',
  'policy_diversity_not_quest_progress',
  'ZEREF_006_OBSERVATION_DIAGNOSTICS',
 ])assert.ok(s.includes(needle),'Missing observable policy/raster audit: '+needle);
 assert.match(s,/"native_game_progress_demonstrated":False/);
 assert.match(s,/"teacher_is_scripted_not_human":True/);
});

test('Static native screen no longer creates a RIGHT-only teacher distribution',()=>{
 const cap=read('apps/beastbox-cloud/tests/rawrphos-native-observed-play.cjs');
 const train=read('scripts/zeref_continuation_006.py');
 assert.match(cap,/if\(o\.frameChange<5\)return VISIBLE_KEYS\[\(o\.contrast\+o\.brightness\)%VISIBLE_KEYS\.length\]/);
 assert.doesNotMatch(cap,/episode\*3\+step\+cycle/);
 assert.doesNotMatch(cap,/if\(o\.frameChange<5\)return 'RIGHT'/);
 for(const needle of ['scripted_teacher_action_histogram',
                      'scripted_teacher_dominant_action_fraction',
                      'Object.keys(counts).length>=4','dominantShare<=0.65']){
  assert.ok(cap.includes(needle),'missing native teacher diversity safeguard: '+needle);
 }
 for(const needle of ['actual_actions=Counter(r["action"] for r in rows)',
                      'scripted_teacher_action_histogram',
                      'native_heldout_policy_not_single_action',
                      'candidate_action_diversity_not_navigation_progress']){
  assert.ok(train.includes(needle),'missing research-only action-diversity receipt/gate: '+needle);
 }
 assert.match(train,/"native_game_progress_demonstrated":False/);
 assert.match(train,/"teacher_is_scripted_not_human":True/);
});

test('2026-10-16 fixes: fresh order per attempt, anti-ratchet chat gate, calmer drift, boot-race wait',()=>{
 const t=read('scripts/zeref_continuation_006.py'),w=read('.github/workflows/zeref-continuous-learning-006.yml');
 const cap=read('apps/beastbox-cloud/tests/rawrphos-native-observed-play.cjs'),mix=read('scripts/zeref_chat_corpus.py');
 assert.ok(t.includes('rigetti_order_seed(cycle,source_digest,RUN_ID)'));
 assert.ok(t.includes('"label":"SIMULATED"'));
 assert.ok(t.includes('chat_bar=max(.01,original_chat)'),'fix 002: absolute chat bar vs the pin parent');
 assert.ok(t.includes('LR=float(os.environ.get("ZEREF_006_LR","0.00001"))'));assert.ok(t.includes('math.cos(math.pi*n/UPDATES)'));
 assert.ok(mix.includes('DAD_REPEAT=2'));
 assert.ok(w.includes('ZEREF_006_PUBLIC_REF_DIR: build/public-14k'));
 assert.ok(w.includes('scripts/rawrphos_chat_eval.py build/public-14k'),'14000 public chat test stays the promotion check');
 assert.ok(w.includes('scripts/zeref_teacher_distill.py'));
 assert.ok(cap.includes('await waitForGameplay()'));
});

test('2026-10-17 fix 002: pin parent, promotion bar, Dolly rotation, lessons, best-in-cycle, boot retries',()=>{
 const t=read('scripts/zeref_continuation_006.py'),w=read('.github/workflows/zeref-continuous-learning-006.yml');
 assert.ok(w.includes('RESUME_PUBLIC_PIN_RELEASE='),'parent = public pin release');
 assert.ok(w.includes("ZEREF_PROMOTION_DECISION="),'absolute promotion bar vs current pin');
 assert.ok(w.includes('ZEREF_CHAT_ROTATE_SEED='),'fresh Dolly sample per cycle');
 assert.ok(w.includes('for attempt in 1 2 3 4'),'boot-race retries');
 assert.ok(t.includes('best_in_cycle_step'));
 const d=read('scripts/zeref_teacher_distill.py');assert.ok(d.includes('"SHARED_TEACHER_AUTO"')&&d.includes('"shared-ollama"'));assert.ok(d.includes('MAX_FRACTION=0.15'));
 const c=read('apps/beastbox-cloud/scripts/zeref-cloud-sync.mjs');assert.ok(c.includes("ZEREF_DIR+'/lessons/'"));
});

test('2026-10-17 Alien Injection 001: capped filtered TALK-006 slice in the chat mix; quantum run only seeded/tagged',()=>{
 const mix=read('scripts/zeref_chat_corpus.py');assert.ok(mix.includes('ALIEN_MAX_FRACTION=0.06'));assert.ok(mix.includes('persona_style(a)!=a'));assert.ok(mix.includes('r.get("split")!="train"'));
 const w=read('.github/workflows/zeref-alien-injection-001.yml');assert.ok(w.includes("CHSH_QPU_CAP: '67'"));assert.ok(w.includes('cannot learn text'));assert.ok(w.includes('YES_ONE_FREE_SIMULATOR'));
});
test('fix 003: same chat yardstick as the public pin, character check, warm slice',()=>{
 const t=read('scripts/zeref_continuation_006.py'),mix=read('scripts/zeref_chat_corpus.py'),c=read('scripts/zeref_character_check.py');
 assert.ok(t.includes('original_chat=pair_nll(bar_model,chat_t)'),'pin re-measured with the public-pin formula');
 assert.ok(t.includes('ce=lambda m:selection_score(pair_nll(m,chat_t),nll(m,retention),retention_bar_actual)'),'best-in-cycle on A plus retention excess over actual bar, B never selects');
 assert.ok(t.includes('fresh_tranche_guard(chat_pool,20.0)'),'fresh tranche guard fails closed before training');
 assert.ok(t.includes('chat_pool.append(M12.pool_entry(example))'),'one pool builder both lanes preserves fresh_tranche');
 assert.ok(t.includes('chat_bar=max(.01,original_chat)'),'no hidden margin');
 assert.ok(t.includes('"character_no_rude_or_unsafe_regression"'));
 assert.ok(c.includes('candidate["rude_or_unsafe"]<=parent["rude_or_unsafe"]'));
 assert.ok(mix.includes('WARM_MAX_FRACTION=0.05')&&mix.includes('CHARACTER_PROMPTS'),'warm slice capped; check prompts held out');
});

test('spark boot wait uses the configured gameplay wait and keeps 120s as the floor',()=>{
 const cap=read('apps/beastbox-cloud/tests/rawrphos-native-observed-play.cjs');
 assert.match(cap,/function sparkBootWaitMs\(\)/);
 assert.match(cap,/ZEREF_GAMEPLAY_WAIT_MS/);
 assert.match(cap,/configured>120000\)return configured/);
 assert.match(cap,/return 120000/);
 assert.match(cap,/timeout:sparkBootWaitMs\(\)/);
 assert.doesNotMatch(cap,/dataset\.creatureId,null,\{timeout:120000\}/);
 assert.match(cap,/\{timeout:45000\}/);
 assert.match(cap,/ZEREF_GAMEPLAY_WAIT_MS\|\|75000/);
 assert.match(cap,/NATIVE_CAPTURE_TIMEOUT/);
 assert.match(cap,/page_url:pageUrl,waiting_on:waitingOn,readiness,last_console:consoleLines\.slice\(-12\)/);
});

test('2026-10-25 multi-candidate rounds keep Gate v2 unchanged and select on set A only',()=>{
 const t=read('scripts/zeref_continuation_006.py'),w=read('.github/workflows/zeref-continuous-learning-006.yml');
 for(const needle of['CAND_SPECS','ZEREF_006_CANDIDATE=','ZEREF_006_CANDIDATE_SELECTED=','chat_fresh_heldout_b_not_worse_than_pin',
   'new_chat_b<=chat_bar_b','CHAT_A_TOLERANCE=0.005','CHAT_B_TOLERANCE=0.005','set B never used to select','WIDE_FROM_CYCLE=45;WIDE_UPDATES=320'])
  assert.ok(t.includes(needle),'missing '+needle);
 assert.ok(!t.includes('64-cycle training budget cap'),'64-cycle cap must stay removed');
 assert.match(w,/ZEREF_006_CANDIDATES: '4'/);
 assert.match(w,/cron: '17 \*\/6 \* \* \*'/);
 assert.ok(w.includes("ZEREF_GROW_WIDTH: ${{ inputs.grow_width || '0' }}"),'width growth flag reaches trainer, default off');
 assert.ok(w.includes("ZEREF_GROW_VOCAB: ${{ inputs.grow_vocab || '0' }}"),'vocab growth flag reaches trainer, default off');
 assert.ok(w.includes("ZEREF_GROW_BODY: ${{ inputs.grow_body || '0' }}"),'body growth flag reaches trainer, default off');
 assert.ok(w.includes('ZEREF_GROW_WIDTH ZEREF_GROW_VOCAB ZEREF_GROW_BODY ZEREF_GROWTH_WIP_IN'),'growth flags exported to every phase');
 assert.ok(t.includes('GROW_BODY=int(os.environ.get("ZEREF_GROW_BODY","0"))'),'grow_body env flag, default 0 preserves old behavior');
 assert.ok(t.includes('"fresh_rows":sum(1 for r in chat_pool if is_fresh_row'),'fresh row count in candidate and report receipts');
 assert.ok(t.includes('row_fresh_weight(r,fresh_weight)'),'bounded fresh tranche weight in sampling');
 assert.ok(t.includes('ZEREF_006_STEP0_EVAL='),'step 0 parent eval diagnostic');
 assert.ok(w.includes('zeref_pin_preflight.py'),'pin preflight before resume');
});

test('006 training threads are 4 and reply eval outside the trainer stays at 2',()=>{
 const t=read('scripts/zeref_continuation_006.py'),w=read('.github/workflows/zeref-continuous-learning-006.yml');
 assert.equal((w.match(/OMP_NUM_THREADS: '4'/g)||[]).length,2);
 assert.equal((w.match(/MKL_NUM_THREADS: '4'/g)||[]).length,2);
 assert.doesNotMatch(w,/OMP_NUM_THREADS: '2'/);
 assert.doesNotMatch(w,/MKL_NUM_THREADS: '2'/);
 assert.ok(t.includes('return min(4, os.cpu_count() or 2)'));
 assert.ok(t.includes('torch.set_num_threads(training_threads())'));
 assert.ok(t.includes('threads=training_threads()'));
 const ev=read('scripts/rawrphos_chat_eval.py');
 assert.ok(ev.includes('threads=2'));
});

test('resume parent must chain to the pin; the gate bar stays the pin re-score',()=>{
 const t=read('scripts/zeref_continuation_006.py'),w=read('.github/workflows/zeref-continuous-learning-006.yml');
 const pick=read('scripts/zeref_resume_parent.py');
 assert.ok(w.includes('RESUME_PUBLIC_PIN_RELEASE='));
 assert.ok(w.includes('RESUME_ACCEPTED_TRAINING_PARENT='));
 assert.ok(w.includes('RESUME_TRAINING_PARENT_IS_PIN=1'));
 assert.ok(w.includes('scripts/zeref_resume_parent.py'));
 assert.ok(w.includes('ZEREF_006_PIN_DIR='));
 assert.ok(w.includes("pin_actual==pin['checkpoint_sha256']"));
 assert.ok(!w.includes("assert actual==pin['checkpoint_sha256']"),'the training parent is a lineage descendant, not a copy of the pin sha');
 assert.ok(pick.includes('def select_training_parent'));
 assert.ok(pick.includes('def chain_reaches_pin'));
 assert.ok(pick.includes('accepted_as_next_training_parent'));
 // 2026-11-19 no-promotion fix: resume only a descendant not worse than the pin on its own recorded A and B.
 assert.ok(pick.includes('def not_worse_than_pin')&&pick.includes('chat_b_after_nll'));
 assert.ok(w.includes('--pin-report "$(dirname "$PIN")/report.json"'));
 // 2026-11-20 (deliberate, restores #1005 lost in the #1004 merge): an unreadable pin report fails closed to the pin.
 assert.ok(pick.includes('pin report has no set A/B scores'));
 assert.ok(t.includes('original_chat=pair_nll(bar_model,chat_t)'));
 assert.ok(t.includes('original_held=nll(bar_model,held_t)'));
 assert.ok(t.includes('chat_bar=max(.01,original_chat)'));
 assert.ok(t.includes('CHAT_A_TOLERANCE=0.005')&&t.includes('CHAT_B_TOLERANCE=0.005'));
 assert.match(w,/ZEREF_006_CANDIDATES: '4'/);
 assert.match(w,/ZEREF_006_CANDIDATE_BUDGET_S: '15000'/);
 // 2026-11-19 EPYC budget (deliberate, owner-delegated): per-variant cap 3600 -> 4400, final reserve 2700 -> 900.
 assert.match(w,/ZEREF_006_TIME_BUDGET_S: '4400'/);
 assert.match(w,/ZEREF_006_FINAL_RESERVE_S: '900'/);
 // 2026-11-19 no-promotion fix (deliberate, PR #1005): row-weighted loss ON in the round, carried into train-env.sh; default in code stays token.
 assert.match(w,/ZEREF_006_LOSS_WEIGHTING: 'row'/);
 assert.match(w,/ZEREF_006_GROUP_MAX_TOKENS ZEREF_006_LOSS_WEIGHTING/);
 assert.ok(t.includes('LOSS_WEIGHTING=os.environ.get("ZEREF_006_LOSS_WEIGHTING","token")'));
 assert.doesNotMatch(w, />\s*apps\/beastbox-cloud\/lib\/rawrphos-public-pin\.json/);
});

test('2026-11-20 12D direct path ON in the 006 round (Cory yes 9:23 PM CT); code default stays off',()=>{
 const w=read('.github/workflows/zeref-continuous-learning-006.yml');
 const t=read('scripts/zeref_continuation_006.py');
 assert.match(w,/ZEREF_12D_DIRECT: '1'/);
 assert.match(w,/ZEREF_12D_MOUTH ZEREF_12D_DIRECT /);
 assert.ok(t.includes('DIRECT12=os.environ.get("ZEREF_12D_DIRECT","0")=="1"'));
});

test('2026-12-24 parallel legs keep the same round semantics and fail closed',()=>{
 const w=read('.github/workflows/zeref-continuous-learning-006.yml');
 const agg=read('scripts/zeref_parallel_aggregate.py');
 assert.match(w,/prepare-zeref:/);
 assert.match(w,/train-variant:/);
 assert.match(w,/needs: \[prepare-zeref, train-variant\]/);
 assert.match(w,/fail-fast: false/);
 assert.equal((w.match(/runs-on: ubuntu-24\.04/g)||[]).length,5);
 assert.doesNotMatch(w,/runs-on: (?!ubuntu-24\.04)/);
 // Same variant budget, candidate count and step clock in every leg.
 assert.match(w,/ZEREF_006_TIME_BUDGET_S: '4400'/);
 assert.match(w,/ZEREF_006_CANDIDATES: '4'/);
 assert.ok(w.includes("variant: candidate-3, phase: candidate, candidate: '3', job_deadline_s: '5900'"),'candidate 3 skip preserved');
 // Aggregation is the only fold and it refuses partial rounds.
 assert.ok(agg.includes('challenger_replaces'));
 assert.ok(agg.includes('candidate 3 trained; dose and selection pool would change'));
 assert.ok(agg.includes('Never leave a selectable state behind on a partial round'));
 assert.ok(w.includes('Aggregate the legs fail-closed (no partial selection, ever)'));
});
