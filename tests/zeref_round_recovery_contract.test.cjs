const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const w=fs.readFileSync('.github/workflows/zeref-continuous-learning-006.yml','utf8');
const t=fs.readFileSync('scripts/zeref_continuation_006.py','utf8');
test('bounded multi-variant work has independent interruption scoring and CI headroom',()=>{
 // 2026-12-24 parallel round (deliberate, Cory: "You decide :)"): setup once in
 // prepare-zeref, control and candidates as parallel matrix legs, aggregation
 // and final scoring in train-zeref. No 340-minute sequential job remains.
 assert.doesNotMatch(w,/timeout-minutes: 340/);
 assert.doesNotMatch(w,/timeout-minutes: 300/);
 assert.match(w,/prepare-zeref:[\s\S]*?timeout-minutes: 150/);
 assert.match(w,/train-variant:[\s\S]*?timeout-minutes: 180/);
 assert.match(w,/train-zeref:[\s\S]*?timeout-minutes: 150/);
 assert.match(w,/fail-fast: false/);
 for(const v of ['control','candidate-0','candidate-1','candidate-2','candidate-3'])
  assert.ok(w.includes('variant: '+v),'missing matrix leg '+v);
 // Candidate 3 keeps its job-clock skip: same dose, same selection pool.
 assert.ok(w.includes("variant: candidate-3, phase: candidate, candidate: '3', job_deadline_s: '5900'"));
 assert.equal((w.match(/job_deadline_s: '20400'/g)||[]).length,4);
 // Legs never continue on error into selection; aggregation fails closed.
 assert.doesNotMatch(w,/continue-on-error: true\n        timeout-minutes: 150/);
 assert.match(w,/timeout-minutes: 150\n        env:\n          CANDIDATE: \$\{\{ matrix\.candidate \}\}/);
 assert.ok(w.includes('build/zeref-006/run-phase.sh candidate "$CANDIDATE"'));
 assert.ok(w.includes('build/zeref-006/run-phase.sh control'));
 assert.ok(w.includes('scripts/zeref_parallel_aggregate.py --legs build/legs'));
 assert.match(w,/id: continuation\n[\s\S]*?build\/zeref-006\/run-phase\.sh final/);
 assert.match(w,/ZEREF_006_JOB_DEADLINE_S: '20400'/);
 assert.match(w,/scripts\/zeref_round_heartbeat\.py/);
 assert.match(w,/ZEREF_006_CANDIDATES: '4'/);
 assert.match(w,/ZEREF_006_CANDIDATE_BUDGET_S: '15000'/);
 // 2026-11-19 EPYC budget (deliberate, owner-delegated): per-variant cap 3600 -> 4400, final reserve 2700 -> 900.
 assert.match(w,/ZEREF_006_TIME_BUDGET_S: '4400'/);
 assert.match(w,/ZEREF_006_FINAL_RESERVE_S: '900'/);
 assert.match(w,/score-interrupted:/);
 assert.match(w,/needs: train-zeref/);
 assert.match(w,/always\(\).*needs.train-zeref.result/);
 assert.match(w,/--score-recovery/);
 assert.match(w,/zeref-006-recovery-/);
 assert.match(w,/Persist final scored evidence/);
 // Shared inputs travel encrypted with 1-day retention; the chat mix is
 // never a plaintext artifact on this public repo.
 assert.ok(w.includes('zeref-006-prep.tar.gz.enc'));
 assert.ok(w.includes('openssl enc -aes-256-cbc'));
 assert.equal((w.match(/retention-days: 1/g)||[]).length,2);
});
test('split round: each workload resumes the same parent, best-in-cycle persisted across steps, same selection rule',()=>{
 for(const needle of ['PHASE=os.environ.get("ZEREF_006_PHASE","all")','def split_candidate_step(','def split_final_state(',
   'train_variant(PARENT,tokenizer,pool,cseed,chat_pool,ce,lr=LR*mult,min_frac=floor,recovery_candidate=ci,anchor_mult=amult,chat_per_batch=chat_pb',
   'if best is None or challenger_replaces(best,rec,selection_bars_actual):','tmp.replace(CYCLE_DIR/"best-state.pt")','ZEREF_006_CANDIDATE_MISSING=',
   'best-in-cycle disagrees with the pairwise selection rule over candidate receipts'])assert.ok(t.includes(needle),'missing '+needle);
 assert.equal((t.match(/print\("ZEREF_006_CANDIDATE="/g)||[]).length,2);
});
test('recovery reuses unchanged scoring, never trains or publishes partial checkpoints',()=>{
 assert.match(t,/def main\(recovery=False\)/);
 assert.match(t,/load_snapshot\(ROOT\)/);
 assert.match(t,/recovery_candidate=ci/);
 assert.match(t,/if accepted and not recovery:/);
 assert.match(t,/recovery-score.json/);
});
test('only training owns the global lineage lock; contract and recovery scoring are independent',()=>{
 // 2026-12-24: the lock covers the whole parallel round at workflow level.
 // Plain pull request contract runs get a per-run group and never wait
 // behind a training round; training-eligible pull requests keep the
 // lineage group the old job-level lock gave them.
 assert.match(w,/^concurrency:\n  group: .*zeref-006-single-approved-learning-lineage.*zeref-006-contract-/m);
 assert.match(w,/cancel-in-progress: false/);
 assert.doesNotMatch(w,/^    concurrency:/m);
});
test('browser verification runs on a Playwright-supported pinned runner',()=>{
 const ci=fs.readFileSync('.github/workflows/product-ci.yml','utf8');
 assert.match(ci,/  cosmic-browser:\n    runs-on: ubuntu-24.04/);
});
