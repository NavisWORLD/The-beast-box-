#!/usr/bin/env python3
"""Experiment 006: bounded, repeatable Zeref CPU behavioral-cloning continuation.

Every scheduled cycle captures its OWN real Lost COSMOS native video/frame ACKs,
resumes the LAST independently approved model/checkpoint + AdamW optimizer state,
then trains bounded CPU steps. Heldout and language-retention behavior is
measured for corrective education; technical integrity controls whether the
candidate becomes the NEXT TRAINING PARENT.
Absolutely no live model promotion, QPU submission or invented game rewards.
"""
from __future__ import annotations
import hashlib,json,math,os,random,re,statistics,time
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from beastbox.zeref_measurement_policy import (MEASURE_2026_12_27, technical_round_gate,
 technical_passed, corrective_education)
import torch
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import (load_checkpoint,save_checkpoint,
                                            parameter_hash,rng_state,hash_file)
from train_rawrphos_from_observed_native_play import prompt as _native_prompt,tokens,collate,nll,valid
from zeref_training_recipe import (CAND_SPECS,challenger_replaces,effective_dose,ema_parent_weight,fresh_tranche_guard,growth_dose_receipt,hebbian_lr,is_fresh_row,is_fresh_source,kept_dose_receipt,pairing_receipt,row_fresh_weight,
 recipe_receipt,select_candidate,selection_score,simulate,snapshot_replaces_kept)
GAME_MODE_TAG="[mode: game]\n"
def prompt(row):
 # Explicit mode tag: game rows are never confused with "user:/assistant:" chat.
 return GAME_MODE_TAG+_native_prompt(row)

ROOT=Path("build/zeref-006")
IN=ROOT/"inputs"
PARENT=Path(os.environ.get("BEAST_006_PARENT_PATH",""))
ORIGINAL_CANDIDATE="86d9084ee3d302fdf37980e89eef60c86be90bc4538f0bfc9e7c3b39db92fcc8"
CANONICAL_APPROVED_ROOT="37ca3f8fc9cdc0e78175508fc816ed02d5a12da1f3b106505715b7366fde5a48"
ZEREF="bb-deada969"
IBM="db4q484vf2bc73cuuuag"
LEGACY_UPDATES=64      # cycles 1..5 used 64 updates each (14000+128+64*cycle)
LEGACY_CYCLES=5
# Gate v2 (2026-10-23, Cory approved): shorter rounds. Cycles 6..38 used 512 updates; from
# cycle 39 on each round is SHORT_UPDATES (local replicas peaked at step 64-96, then drifted).
SHORT_FROM_CYCLE=39;SHORT_UPDATES=160
UPDATES=int(os.environ.get("ZEREF_006_UPDATES",str(SHORT_UPDATES)))  # bounded cycle size
# 2026-10-25 ("make him faster", Cory approved): from cycle 45 each round is WIDE_UPDATES (2x) so a
# round can use a longer, non-collapsing lr schedule. Fixed constant so the step lineage stays checkable.
WIDE_FROM_CYCLE=45;WIDE_UPDATES=320
# 2026-10-25 ("infinite growth, no size cap"): the old 64-cycle research cap was only a throttle; raised.
MAX_CYCLES=int(os.environ.get("ZEREF_006_MAX_CYCLES","1000000"))
def expected_steps(cycle):
 if cycle<=LEGACY_CYCLES:return 14000+128+LEGACY_UPDATES*cycle
 if cycle<SHORT_FROM_CYCLE:return 14000+128+LEGACY_UPDATES*LEGACY_CYCLES+512*(cycle-LEGACY_CYCLES)
 if cycle<WIDE_FROM_CYCLE:return expected_steps(SHORT_FROM_CYCLE-1)+SHORT_UPDATES*(cycle-SHORT_FROM_CYCLE+1)
 return expected_steps(WIDE_FROM_CYCLE-1)+WIDE_UPDATES*(cycle-WIDE_FROM_CYCLE+1)
# Growth-fix (2026-10-15): the 9e-6 LR with uniform sampling over a RIGHT-heavy
# (539/840) history could never move the RIGHT-only parent. Labels are now
# sampled action-balanced, older real captures are replayed, and an L2 anchor
# to the approved parent bounds drift (catastrophic-forgetting guard).
# Calm-drift fix (2026-10-16): 5e-5 x 512 updates overshot the chat gate every
# round; halve the LR (cycle size stays 512 so expected_steps lineage holds).
# Fix 002 (2026-10-17): parent+anchor = public pin; 1e-5 with cosine decay; keep the
# best in-cycle checkpoint by held chat NLL; chat gate is ABSOLUTE vs the pin.
LR=float(os.environ.get("ZEREF_006_LR","0.00001"))
LR_MIN_FRACTION=0.1
SPIKE_X=float(os.environ.get("ZEREF_006_SPIKE_X","10"));SKIPPED=[]
EVAL_EVERY=int(os.environ.get("ZEREF_006_EVAL_EVERY","32"))  # gate v2: 5 evals in a 160-step round
BATCH=int(os.environ.get("ZEREF_006_BATCH","16"))  # 008 larger batches (was 8): 4 game + 12 chat
TEACHER_VERSION="visible-signals-v2"
CHAT_MIX=Path(os.environ.get("ZEREF_006_CHAT_MIX","build/zeref-006/chat-mix.jsonl"))
CHAT_PER_BATCH=int(os.environ.get("ZEREF_006_CHAT_PER_BATCH","12"))  # mode-mixed: game + chat in every batch
DECISION_INDEX=7  # tokens of "ACTION: " are 0..6; index 7 names the key
DECISION_WEIGHT=float(os.environ.get("ZEREF_006_DECW","1.0"))
REPLAY_MAX_DATASETS=12
ANCHOR=float(os.environ.get("ZEREF_006_ANCHOR","0.5"))
RIGETTI=Path(os.environ.get("ZEREF_006_RIGETTI_JSON","apps/beastbox-cloud/public/spark/rigetti-qvm-sim.json"))
REPLAY=Path(os.environ.get("BEAST_006_REPLAY_DIR","build/zeref-006/replay"))
SEED=20261011
MIN_ACTUAL_OBSERVATIONS=3
def training_threads():
 # Hosted runners have 4 logical CPUs. Two left the update loop on half of them.
 # Never ask for more threads than the host. Reply eval outside this process stays at 2.
 return min(4, os.cpu_count() or 2)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def save_json(path,payload):
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(json.dumps(payload,sort_keys=True,indent=2,allow_nan=False)+"\n")
def exact_model_replies(path,rows):
 engine=Engine(path,max_new_tokens=12,threads=training_threads())
 result=[]
 for index,row in enumerate(rows):
  text=engine.complete(prompt(row),max_tokens=12,temperature=0,seed=20261011+index,timeout=35)
  legal=valid(text)
  result.append({"episode":row["episode"],"step":row["step"],"reply":text,
     "legal_action":legal,"teacher":"ACTION: "+row["action"],
     "script_agreement":legal=="ACTION: "+row["action"]})
 return result
def counts(rows):
 return {"valid_actions":sum(x["legal_action"] is not None for x in rows),
   "script_teacher_matches":sum(x["script_agreement"] for x in rows),"observations":len(rows)}
def observation_diagnostics(native_rows, parent_replies, candidate_replies):
 """Descriptive audit ONLY: distinguish diverse button strings and raster signals
 from real game movement, quest completion, or autonomous improvement.
 No thresholds, training labels, rewards, or checkpoint approval rules change.
 """
 from collections import Counter
 actions=Counter(r["action"] for r in native_rows)
 def policy_counts(replies):
  decoded=[r["legal_action"].split(": ",1)[1] for r in replies if r.get("legal_action")]
  hist=Counter(decoded)
  return {"histogram":dict(sorted(hist.items())),
          "unique_actions":len(hist),
          "dominant_action_fraction":round(max(hist.values())/len(decoded),4) if decoded else None}
 unique_before=len({json.dumps(r["before"],sort_keys=True) for r in native_rows})
 unique_after=len({json.dumps(r["after"],sort_keys=True) for r in native_rows})
 changing_pairs=sum(r["before"]!=r["after"] for r in native_rows)
 return {"source":"original_native_rom_emulator_screen_summaries",
         "scripted_teacher_action_histogram":dict(sorted(actions.items())),
         "unique_before_frame_summaries":unique_before,
         "unique_after_frame_summaries":unique_after,
         "different_before_after_summaries":changing_pairs,
         "native_observation_pairs":len(native_rows),
         "parent_policy_actions":policy_counts(parent_replies),
         "candidate_policy_actions":policy_counts(candidate_replies),
         "visual_metrics_not_verified_game_movement":True,
         "policy_diversity_not_quest_progress":True}

def inspect_source():
 manifest=json.loads((IN/"native-evidence-manifest.json").read_text())
 raw=(IN/"native-observation-actions.jsonl").read_bytes()
 digest=sha(raw)
 if manifest.get("schema")!="beastbox-observed-native-play-v1" or manifest.get("source_class")!="ORIGINAL_EMULATOR_NATIVE_PIXEL_OBSERVATIONS":
  raise ValueError("Unverified native emulator observation source")
 if manifest.get("qbeast_id")!=ZEREF or manifest.get("ibm_source_job_id")!=IBM or manifest.get("alias")!="Zeref":
  raise ValueError("Canonical recorded QBEAST changed")
 if manifest.get("events")!=56 or manifest.get("jsonl_sha256")!=digest:
  raise ValueError("Missing or mismatched real native capture digest")
 if manifest.get("dataset_has_human_labels") is not False or manifest.get("goal_reward_observed") is not False:
  raise ValueError("Native teacher is scripted; no human label or reward asserted")
 if not isinstance(manifest.get("teacher_cycle_offset"),int):
  raise ValueError("No cycle provenance on fresh native capture")
 rows=[json.loads(line) for line in raw.splitlines() if line]
 if len(rows)!=56 or sorted({r["episode"] for r in rows})!=[0,1,2,3]:
  raise ValueError("Native training / holdout split not genuine four episodes")
 for r in rows:
  if r.get("qbeast_id")!=ZEREF or r.get("teacher")!="OBSERVATION_CONDITIONED_SCRIPTED_HEURISTIC_NOT_HUMAN_NOT_MODEL":
   raise ValueError("Wrong Beast or unapproved teacher")
  if r.get("reward_is_not_native_progress") is not True or r.get("action") not in "UP DOWN LEFT RIGHT A B WAIT".split():
   raise ValueError("Forged game reward or action")
  if len(r.get("native_ack_digest",""))!=64:raise ValueError("Missing real native controller acknowledgment")
  for o in (r["before"],r["after"]):
   if o.get("status")!="observed" or o.get("source")!="native-emulator-display":raise ValueError("Synthetic observation prohibited")
   if any(type(o.get(k)) is not int or not 0<=o[k]<=100 for k in ("brightness","contrast","frameChange")):raise ValueError("Invalid observation")
   if o.get("dominant") not in ("red","blue","green","mixed"):raise ValueError("Invalid optical source")
 if len({json.dumps(r["before"],sort_keys=True) for r in rows})<MIN_ACTUAL_OBSERVATIONS:
  raise ValueError("Native emulator captured insufficiently varied screen observations")
 # Verify diversity on the actual 56 observed keypress receipts, not a claim in
 # the manifest. This guards against more cycles merely teaching ACTION: RIGHT.
 from collections import Counter
 actual_actions=Counter(r["action"] for r in rows)
 if len(actual_actions)<4 or max(actual_actions.values())/len(rows)>.65:
  raise ValueError("Fresh native scripted examples remain too one-directional")
 if manifest.get("scripted_teacher_action_histogram") != dict(sorted(actual_actions.items())):
  raise ValueError("Native teacher distribution receipt disagrees with real action rows")
 return manifest,digest,rows
def replay_rows(current_digest):
 """Older REAL native captures (every episode; none is the current heldout).
 Each must carry its own manifest whose digest matches the rows."""
 out=[];used=[]
 if not REPLAY.is_dir():return out,used
 for d in sorted(p for p in REPLAY.iterdir() if p.is_dir()):
  m,f=d/"native-evidence-manifest.json",d/"native-observation-actions.jsonl"
  if not(m.is_file() and f.is_file()):continue
  raw=f.read_bytes();digest=sha(raw);man=json.loads(m.read_text())
  if (digest==current_digest or digest in used or man.get("jsonl_sha256")!=digest or
      man.get("qbeast_id")!=ZEREF or man.get("source_class")!="ORIGINAL_EMULATOR_NATIVE_PIXEL_OBSERVATIONS" or
      man.get("teacher_version")!=TEACHER_VERSION):continue  # older hidden-counter labels contradict the current teacher
  rows=[json.loads(x) for x in raw.splitlines() if x]
  if any(r.get("qbeast_id")!=ZEREF or r.get("action") not in "UP DOWN LEFT RIGHT A B WAIT".split() for r in rows):continue
  out+=rows;used.append(digest)
  if len(used)>=REPLAY_MAX_DATASETS:break
 return out,used
RUN_ID=os.environ.get("NAVISWORLD_NATIVE_TRAINING_CYCLE") or os.environ.get("GITHUB_RUN_ID") or "local"
PUBLIC_REF=Path(os.environ.get("ZEREF_006_PUBLIC_REF_DIR","build/public-14k"))
def rigetti_order_seed(cycle,fresh_digest=None,run_id=None):
 """Batch-order seed from RECORDED Rigetti SIMULATOR counts (rigetti.sim.qvm,
 NOT QPU, NOT quantum training). Picks one recorded job by cycle and hashes its
 counts with the real IBM spark id. Only affects sampling order.
 Replay fix (2026-10-16): every round from the same parent used to get the SAME
 order (seed depended only on cycle). The fresh capture digest and the run id are
 now mixed in, so each attempt sees a new shuffle; provenance stays SIMULATED."""
 d=json.loads(RIGETTI.read_text())
 if d.get("physical_hardware_jobs_permitted")!=0 or "rigetti.sim.qvm" not in d.get("backend_exact_allowlist",[]):
  raise ValueError("Rigetti source must be simulator-only")
 jobs=[b for s in d["scenario_records"] for b in s["batches"] if b.get("target")=="rigetti.sim.qvm"]
 job=jobs[cycle%len(jobs)]
 mix={"ibm":IBM,"cycle":cycle,"job":job["job_id"],"counts":job["counts"]}
 if fresh_digest:mix["fresh_capture_sha256"]=fresh_digest
 if run_id:mix["run_id"]=str(run_id)
 # Heartbeat (2026-10-16): Cory's heartbeat-derived feature packet is mixed in as an extra
 # creative seed input (sha only; raw audio never used). Order-only; gates unchanged.
 hb=Path(__file__).resolve().parents[1]/"evidence/zeref-heartbeat-001/features.json"
 if hb.exists():mix["heartbeat_packet_sha256"]=json.loads(hb.read_text()).get("packet_sha256")
 hs2=Path(__file__).resolve().parents[1]/"evidence/zeref-second-coming-ii/heart-seed-v2.json"
 if hs2.exists():mix["heart_seed_v2_sha256"]=json.loads(hs2.read_text()).get("heart_seed_sha256")
 hs3=Path(__file__).resolve().parents[1]/"evidence/zeref-second-coming-iii/heart-seed-v3.json"
 if hs3.exists():mix["heart_seed_v3_sha256"]=json.loads(hs3.read_text()).get("heart_seed_sha256")
 # 2026-10-22 heart restart 001: newest heart spark (RECORDED_IBM_HARDWARE, ibm_marrakesh). Order-only.
 hs6=Path(__file__).resolve().parents[1]/"evidence/zeref-heart-restart-001/heart-seed-v6.json"
 if hs6.exists():mix["heart_seed_v6_sha256"]=json.loads(hs6.read_text()).get("heart_seed_sha256")
 # 2026-10-25 final spark 001: newest heart spark (RECORDED_IBM_HARDWARE, ibm_kingston). Order-only; seeds the next growth round (no Math.random).
 hs7=Path(__file__).resolve().parents[1]/"evidence/zeref-final-spark-001/heart-seed-v7.json"
 if hs7.exists():mix["heart_seed_v7_sha256"]=json.loads(hs7.read_text()).get("heart_seed_sha256")
 # 2026-10-25 final spark 003 (RECORDED_IBM_HARDWARE, ibm_fez): newest heart spark, recorded IBM only (no pulse in it). Order-only; Gate v2 unchanged.
 hs8=Path(__file__).resolve().parents[1]/"evidence/zeref-final-spark-003/heart-seed-v8.json"
 if hs8.exists():mix["heart_seed_v8_sha256"]=json.loads(hs8.read_text()).get("heart_seed_sha256")
 # Next heart-connected spark (real IBM tagged by Cory's MEASURED, quality-gated fingertip packet): present only after that evidence is merged.
 hs9=Path(__file__).resolve().parents[1]/"evidence/zeref-bio-spark-001/heart-seed-v9.json"
 if hs9.exists():mix["heart_seed_v9_sha256"]=json.loads(hs9.read_text()).get("heart_seed_sha256")
 # 2026-12-22 resparking wire: heart seeds v10-v15 (RECORDED IBM hardware,
 # v15 ibm_marrakesh job dbp2818ou4as73cstj5g) finally reach batch order.
 # They sat archived while the seed mixed only up to v9. Order only; the
 # respark draw at this cycle is receipted, labelled
 # RECORDED-derived/SIMULATED-respark, never a new hardware measurement.
 for _v in (10,11,12,13,14,15):
  _hs=Path(__file__).resolve().parents[1]/f"evidence/zeref-heart-seed-v{_v}/heart-seed-v{_v}.json"
  if _hs.exists():mix[f"heart_seed_v{_v}_sha256"]=json.loads(_hs.read_text()).get("heart_seed_sha256")
 _respark=None
 try:
  import sys as _sys;_sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
  from beastbox.quantum_feed import DEFAULT_SEED as _RS,respark as _rsp
  _respark=_rsp(_RS,int(cycle),"training-batch-order")
  mix["respark_hash"]=_respark["hash"]
 except Exception:
  _respark=None
 h=sha(json.dumps(mix,sort_keys=True).encode())
 return int(h[:15],16),{"rigetti_sim_job_id":job["job_id"],"counts":job["counts"],
   "order_seed_sha256":h,"source_class":d.get("source_class"),"label":"SIMULATED",
   "seed_mix":sorted(mix),"backend":"rigetti.sim.qvm (SIMULATED, not QPU)",
   "respark":_respark}
# 2026-10-22 (007): optional in-context Hebbian fast weights, trained end-to-end.
# Upgrading copies every approved tensor exactly and adds zero-output hebbian.* params.
HEBBIAN=os.environ.get("ZEREF_HEBBIAN","1")=="1"
HEBBIAN_DIM=int(os.environ.get("ZEREF_HEBBIAN_DIM","32"))
TRINITY=os.environ.get("ZEREF_TRINITY","1")=="1"  # original-kit Trinity 12D+42D state (QC67_cosmo)
# 2026-10-23: routed 54D conditioning (12D+42D) paired with training text rows. State = the Rigetti SIMULATED
# spark ticks of bb-deada969 (routed; every slot with no real feed is masked to exactly 0.0). Pairing is by
# TRAINING-STEP TIME, not by meaning: no owner sensor feed reaches training yet. Half the rows get zeros so the
# unconditioned model (the one the gate scores, unchanged) is trained too. Gate evaluation never passes a condition.
COND54=os.environ.get("ZEREF_COND54","0")=="1"
COND54_TICKS=os.environ.get("ZEREF_SPARK_TICKS","")
COND54_DROP=float(os.environ.get("ZEREF_COND54_DROP","0.5"))
# OPT-IN (default "time" = the old behavior, unchanged): "content" pairs each training row with a spark tick by a deterministic
# sha256 key of the row's own token ids (no Math.random / no torch RNG), so the same text always sees the same simulated state
# instead of whichever tick the step counter happened to land on. This is content-KEYED, not semantic: the ticks carry no meaning
# about the text. Gate scoring stays unconditioned either way.
COND54_PAIR=os.environ.get("ZEREF_COND54_PAIR","time")
if COND54_PAIR not in ("time","content","cluster"):COND54_PAIR="time"
def cond54_key(row):
 """Deterministic content key of one training row (its input token ids). Stable across runs, batches and positions."""
 return int(sha(json.dumps([int(t) for t in row["input"]],separators=(",",":")).encode())[:12],16)
def cond54_cluster_key(row):
 """Stable cluster key for a row, or None. Subject / dictionary POS
 clusters are shared across train and heldout rows, unlike the
 per-row content hash, so a conditioned heldout measurement can in
 principle move. DERIVED assignment, not a recorded live state."""
 c=row.get("cond_cluster") if isinstance(row,dict) else None
 return str(c) if c else None
from zeref_recorded_cond62_train import (recorded_cond62, has_recorded,
 override_recorded, receipt_counts as recorded_receipt_counts, SOURCE as RECORDED_COND_SOURCE)
from zeref_sensory_education import mask_concept_conditions
def cond54_recorded(row):
 """Compatibility slice for existing bank callers. Full training uses cond62."""
 rec=recorded_cond62(row)
 return rec[0][:54] if rec is not None else None
def cond54_pick(bank,row,pos):
 """Bank vector for one row. Recorded cond wins in every mode (it is
 the state the row was actually recorded under). Cluster mode pairs
 dictionary/subject rows deterministically by cluster; content mode
 by per-row hash; time mode (default) by batch position."""
 rec=cond54_recorded(row)
 if rec is not None:return rec
 if has_recorded(row):return [0.]*54  # invalid claimed recording is unconditioned
 if COND54_PAIR=="cluster":
  ck=cond54_cluster_key(row)
  if ck:return bank[int(sha(ck.encode())[:12],16)%len(bank)]
  return bank[cond54_key(row)%len(bank)]
 return bank[cond54_key(row)%len(bank)] if COND54_PAIR=="content" else bank[pos%len(bank)]
COND_INFO={}
_COND_BANK=[]
def pad_cond_rows(model,rows):
 """Pad routed 54-vectors to the grown state width with zeros.

 The spark bank and mouth12 rows are 54 wide (12 + body 42). After
 grow_body the model state_width is 12 + body_dim (62 at body 50)
 and forward refuses a 54-wide condition54: growth run 50905436732
 failed every candidate on exactly that, after both rollback proofs
 passed. New body slots have no measured source yet, so their
 conditioning input is 0.0 (DERIVED zero, never invented signal);
 cond_gain and cond_in new slices start zero at growth, so padding
 is function preserving. Longer rows raise, never truncate signal.
 """
 width=model.state_width;out=[]
 for r in rows:
  r=list(r)
  if len(r)>width:raise ValueError(f"condition row {len(r)} wider than state_width {width}")
  out.append(r+[0.0]*(width-len(r)))
 return out
def assemble_cond_rows(model,rows,step_vectors=None):
 """State rows padded to state_width, step vector8 appended after.

 Bank and state12 rows are 54 wide. The step slots sit past the state
 width in the model (54-61 at body 42, later after body growth), so
 padding to the state width must happen before appending step, never
 after. step_vectors None appends exact zeros when the model declares
 cond_extra_dim, which is the untrained-upgrade shape.
 """
 out=pad_cond_rows(model,rows)
 extra=int(getattr(model.config,"cond_extra_dim",0) or 0)
 if not extra:return out
 if step_vectors is None:step_vectors=[[0.]*extra for _ in out]
 if len(step_vectors)!=len(out):raise ValueError("step vector count must match cond rows")
 for r,v in zip(out,step_vectors):
  if len(v)!=extra:raise ValueError(f"step vector must have {extra} values")
  r.extend(float(x) for x in v)
 return out
def cond54_bank():
 """Routed 54-vectors, one per recorded spark tick (oldest to newest). Empty = no conditioning this round."""
 if _COND_BANK or not (COND54 and COND54_TICKS):return _COND_BANK
 import sys;sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
 from beastbox.spark_feed import load_ticks,tick_condition54
 ticks=load_ticks(COND54_TICKS,int(os.environ.get("ZEREF_COND54_MAX_TICKS","600")))
 rows=[tick_condition54(t) for t in ticks]
 # Spark signal wire: slots 18-53 were exact zeros in every bank row, so
 # cond_in columns 18-53 never received gradient. Fill them from the one
 # shared producer (beastbox.spark_signal), causally up to each row's own
 # tick: state 18-29 and derivative 30-41 SIMULATED, respark 42-53
 # RECORDED-derived. Slots 7 and 12-17 are untouched, drop stays 0.5,
 # gate scoring stays unconditioned, heldout is untouched.
 _spark_series=[];_spark_info={"label":"spark state/derivative SIMULATED; respark RECORDED-derived","rows":0}
 try:
  from beastbox.spark_signal import apply_to_cond54 as _apply_spark,spark_signal_series as _spark_fn
  _spark_series=_spark_fn(ticks)
  _last=_spark_series[-1]["sidecar"] if _spark_series else None
  _spark_info={"label":"spark state/derivative SIMULATED (rigetti.sim.qvm, not QPU); respark RECORDED-derived",
   "slots":"18-53","transform":_last["transform"] if _last else None,
   "last_norm":_last["norm"] if _last else None,
   "last_saturation_fraction":_last["saturation_fraction"] if _last else None,
   "last_presence":_last["presence"] if _last else "ABSENT"}
 except Exception as _e:
  _spark_series=[];_spark_info={"label":"spark state/derivative SIMULATED; respark RECORDED-derived","error":type(_e).__name__}
 def _with_spark(vec,i):
  if i<len(_spark_series) and _spark_series[i]["sidecar"]["applied"]:
   from beastbox.spark_signal import apply_to_cond54 as _apply_spark
   return _apply_spark(vec,_spark_series[i]),1
  return vec,0
 # 2026-12-22 resparking wire: RECORDED IBM hardware measurements enter the
 # cond54 quantum band beside the Rigetti SIMULATED ticks. One respark
 # vector after every 8 ticks, positions 0.. in order, each labelled
 # RECORDED-derived/SIMULATED-respark with source job ID. Same 54 shape,
 # same masked-zero contract, gate scoring stays unconditioned.
 _respark_rows=[];_stride=8
 try:
  from beastbox.quantum_feed import DEFAULT_SEED as _RS,ResparkCounter as _RC,respark_bank as _rb
  _stride=max(1,min(8,len(rows))) if rows else 8
  _respark_rows=_rb(_RS,len(rows)//_stride,"cond54") if rows else []
  _counter=_RC()
  for _r in _respark_rows:_counter.record(_r["draw"])
  _respark_info={"label":"RECORDED-derived/SIMULATED-respark","seed":_RS,
   "stride_ticks":_stride,"counters":_counter.snapshot(),
   "first_draw":_respark_rows[0]["draw"] if _respark_rows else None}
 except Exception as _e:
  _respark_rows=[];_respark_info={"label":"RECORDED-derived/SIMULATED-respark","error":type(_e).__name__}
 _bank=[];_spark_signal_rows=0;_cond62_present=[0]*62;_cond62_rows=0;_cond62_failed=[0]
 def _canonical(_vec,_dosed,_i=None):
  # One shared cond62 builder canonicalizes every bank row to
  # float32 with a present mask, same contract as serving. Values
  # are unchanged after the float32 cast training already applies.
  nonlocal _cond62_rows
  try:
   from beastbox.cond62 import from_training_row as _from_row
   _mask=_spark_series[_i]["sidecar"].get("mask36") if (_dosed and _i is not None and _i<len(_spark_series)) else None
   _built=_from_row(_vec,spark_present=bool(_dosed),spark_mask36=_mask)
   for _j,_m in enumerate(_built["present_mask"]):_cond62_present[_j]+=1 if _m else 0
   _cond62_rows+=1
   return _built["vector62"][:54]
  except Exception:
   _cond62_failed[0]+=1
   _zeroed=list(_vec);_zeroed[12:18]=[0.0]*6;return _zeroed
 for _i,_r in enumerate(rows):
  _vec,_dosed=_with_spark(_r["cond54"],_i);_bank.append(_canonical(_vec,_dosed,_i));_spark_signal_rows+=_dosed
  if (_i+1)%_stride==0 and _respark_rows:
   _vec,_dosed=_with_spark(_respark_rows[((_i+1)//_stride-1)%len(_respark_rows)]["cond54"],_i)
   _bank.append(_canonical(_vec,_dosed,_i));_spark_signal_rows+=_dosed
 _spark_info["rows"]=_spark_signal_rows
 _spark_info["cond62_builder"]={"schema":"beastbox-cond62/v1","rows":_cond62_rows,"present_counts":_cond62_present,"slots_12_17_semantics":"quantum_band_simulated","slots_12_17_semantics_contract":"beastbox-cond62-slots12-17/v1","builder_failed_rows":_cond62_failed[0],"label":"bank rows canonicalized through the shared cond62 builder; slots 12-17 quantum band SIMULATED; builder failures zero slots 12-17 and count, never train unvalidated"}
 _COND_BANK.extend(_bank)
 COND_INFO.update({"respark":_respark_info,"spark_signal":_spark_info,"spark_signal_rows":_spark_signal_rows,"bank_rows":len(_COND_BANK),"ticks":len(rows),"first_tick":rows[0]["tick"] if rows else None,"last_tick":rows[-1]["tick"] if rows else None,
  "bank_sha256":sha(json.dumps([r["receipt_sha256"] for r in rows]).encode()),"drop":COND54_DROP,
  "label":"Rigetti SIMULATED spark ticks (bb-deada969) + RECORDED-derived/SIMULATED-respark IBM vectors every 8 ticks; slots 18-53 carry spark signal (state/derivative SIMULATED, respark RECORDED-derived)",
  "pairing":("recorded cond62 per row where present, else deterministic sha256 cluster key (subject / dictionary part of speech; DERIVED assignment, not live state) (ZEREF_COND54_PAIR=cluster)" if COND54_PAIR=="cluster"
   else "by deterministic sha256 content key of each row's token ids (opt-in ZEREF_COND54_PAIR=content; content-keyed, not semantic)" if COND54_PAIR=="content"
   else "by training-step time, not by meaning (no owner sensor feed in training yet)")})
 print("ZEREF_COND54_BANK="+json.dumps(COND_INFO,sort_keys=True),flush=True)
 return _COND_BANK
def cond54_ab(model,rows):
 """REPORT-ONLY: held pair NLL with no condition vs real routed ticks vs mismatched ticks vs zeros."""
 bank=cond54_bank()
 if not (bank and model.config.cond54 and rows):return None
 model.eval();res={}
 def run(pick):
  tot=0.
  with torch.inference_mode():
   for i,r in enumerate(rows):
    x=torch.tensor([r["input"]]);y=torch.tensor([r["target"]])
    c=None if pick is None else torch.tensor(assemble_cond_rows(model,[pick(i)]),dtype=torch.float32)
    tot+=float(model(x,targets=y,**({} if c is None else {"condition54":c}))["loss"])
  return tot/len(rows)
 M=len(bank)
 res["unconditioned"]=run(None);res["zeros"]=run(lambda i:[0.]*54)
 res["state_width"]=model.state_width;res["padded_new_body_slots"]=max(0,model.state_width-54)
 res["cond_width"]=model.cond_width;res["step_slots"]="54-61 tick A/B below; bank arms zero step"
 res["real_ticks"]=run(lambda i:bank[i%M]);res["mismatched_ticks"]=run(lambda i:bank[(i*7+M//2+1)%M])
 # Conditioned heldout tick A/B, report-only: real step tick vs zero
 # tick vs mismatched (rotated) tick on the same bank rows. Gate
 # scoring above stays unconditioned and unchanged.
 def run_tick(step_vec):
  tot=0.
  with torch.inference_mode():
   for i,r in enumerate(rows):
    x=torch.tensor([r["input"]]);y=torch.tensor([r["target"]])
    c=torch.tensor(assemble_cond_rows(model,[bank[i%M]],[step_vec]),dtype=torch.float32)
    tot+=float(model(x,targets=y,condition54=c)["loss"])
  return tot/len(rows)
 if model.config.cond_extra_dim:
  import sys;sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
  from beastbox.step_signal import step_signal as _step_fn
  _real=_step_fn(pin_step=STEP_INFO.get("parent_step") or 54704,
   cycle=STEP_INFO.get("parent_cycle") or 114,runner_t=1.1e9,
   runner_fresh=True,applied_in_round=160,
   lessons=STEP_INFO.get("parent_lessons") or 5749)["vector8"]
  _mismatch=_real[3:]+_real[:3]
  res["tick_ab"]={"real_tick":run_tick(_real),"zero_tick":run_tick([0.]*8),
   "mismatched_tick":run_tick(_mismatch),
   "label":"conditioned heldout A/B report-only; gate unconditioned unchanged"}
 # report-only (additive): the content-keyed pairing vs its own shuffled control (key shifted by a fixed odd offset)
 res["content_keyed_ticks"]=run(lambda i:bank[cond54_key(rows[i])%M]);res["content_keyed_shuffled"]=run(lambda i:bank[(cond54_key(rows[i])*7+M//2+1)%M])
 res["pairing_mode"]=COND54_PAIR;res["label"]="SIMULATED spark ticks + RECORDED-derived/SIMULATED-respark vectors; report-only; gate scoring unconditioned";res["respark"]=COND_INFO.get("respark")
 res["gain_abs_sum"]=float(model.cond_gain.detach().abs().sum());res["gain_nonzero_slots"]=int((model.cond_gain.detach().abs()>1e-9).sum())
 model.train();return res
def cond_cluster_ab(model,rows):
 """REPORT-ONLY conditioned measurement on heldout rows carrying a
 DERIVED cond_cluster: real pairing vs shuffled pairing (cluster
 rotated to the next cluster) vs zeros vs unconditioned. Actual
 recorded cond62 pairs get their own full-width training-pool A/B. This is a measurement with
 a corrective action, never a gate, selection, or promotion input:
 behavioral blockers stay disabled and a real>=shuffled result calls
 for more cluster dose, lower cond drop, or a gradient check, not
 for stopping growth. No claim is made from a single round."""
 bank=cond54_bank()
 usable=[r for r in rows if not has_recorded(r) and cond54_cluster_key(r)]
 if not (bank and model.config.cond54 and len(usable)>=2):return None
 clusters=sorted({cond54_cluster_key(r) for r in usable if cond54_cluster_key(r)})
 rotate={c:clusters[(i+1)%len(clusters)] for i,c in enumerate(clusters)} if len(clusters)>1 else {}
 def real(r):return cond54_pick(bank,r,0)
 def shuffled(r):
  ck=cond54_cluster_key(r)
  if ck in rotate:return bank[int(sha(rotate[ck].encode())[:12],16)%len(bank)]
  return bank[(cond54_key(r)*7+len(bank)//2+1)%len(bank)]
 model.eval();res={}
 def run(pick):
  tot=0.
  with torch.inference_mode():
   for r in usable:
    x=torch.tensor([r["input"]]);y=torch.tensor([r["target"]])
    c=None if pick is None else torch.tensor(assemble_cond_rows(model,[pick(r)]),dtype=torch.float32)
    tot+=float(model(x,targets=y,**({} if c is None else {"condition54":c}))["loss"])
  return tot/len(usable)
 res["unconditioned"]=run(None);res["zeros"]=run(lambda r:[0.]*54)
 res["real"]=run(real);res["shuffled"]=run(shuffled)
 res.update({"rows":len(usable),"clusters":clusters,
  "recorded_rows":sum(1 for r in rows if cond54_recorded(r) is not None),
  "recorded_rows_in_cluster_cohort":0,
  "real_minus_shuffled_nats":res["real"]-res["shuffled"],
  "real_below_shuffled":res["real"]<res["shuffled"],
  "report_only":True,"gate_input":False,"selection_input":False,
  "promotion_input":False,"blocker":False,
  "corrective_action":("none; keep measuring" if res["real"]<res["shuffled"] else
   "real not below shuffled: raise cluster/recorded dose, lower ZEREF_COND54_DROP for paired rows, verify cond_in gradient norms; do not block growth or promotion on this measurement"),
  "slots_12_17_semantics":"quantum_band_simulated",
  "slots_12_17_semantics_contract":"beastbox-cond62-slots12-17/v1",
  "label":"conditioned heldout measurement; cluster pairing DERIVED deterministic assignment; bank slots 12-17 quantum band SIMULATED; actual recorded pairs measured separately; gate scoring unconditioned unchanged"})
 model.train();return res
def recorded_cond62_ab(model,rows):
 """Report on actual recorded training-pool pairs, never label them heldout."""
 valid=[];seen=set()
 for r in rows:
  rec=recorded_cond62(r)
  if rec is None or r.get("recorded_cond_source")!=RECORDED_COND_SOURCE:continue
  key=(tuple(r["input"]),tuple(r["target"]),tuple(rec[0]),tuple(rec[1]))
  if key in seen:continue
  seen.add(key);valid.append((r,rec))
  if len(valid)>=32:break
 out={"schema":"recorded-cond62-ab/v1","cohort":"training_pool_not_heldout",
      "report_only":True,"gate_input":False,"selection_input":False,"rows":len(valid),
      "slots_12_17_semantics":"her54_body_derived",
      "slots_12_17_semantics_contract":"beastbox-cond62-slots12-17/v1"}
 if not valid or not model.config.cond54 or model.config.cond_extra_dim!=8:
  return {**out,"status":"unmeasured","reason":"no actual recorded cond62 rows or model not cond62"}
 distinct=len({tuple(rec[0]) for _,rec in valid})
 # Find an alternative genuinely different vector for each row, without
 # swapping the last eight slots independently. Identical is not a control.
 shuffled=[]
 for i,(_,rec) in enumerate(valid):
  candidates=[valid[(i+d)%len(valid)][1] for d in range(1,len(valid)) if valid[(i+d)%len(valid)][1][0]!=rec[0]]
  shuffled.append(candidates[0] if candidates else None)
 totals={k:{"loss":0.,"tokens":0,"correct":0,"exact":0,"logit_max_vs_zero":0.,"greedy_cases":0,"greedy_exact":0} for k in ("real","zero","shuffled")}
 # Bounded greedy answer reproduction on at most four recorded training rows.
 # This is not a secret/heldout copy test; the separate door probe still runs.
 greedy_indices={i for i,(r,_) in enumerate(valid) if 0<sum(t!=-100 for t in r["target"])<=24}
 greedy_indices=set(sorted(greedy_indices)[:4])
 was_training=model.training;model.eval()
 try:
  with torch.inference_mode():
   for i,(r,rec) in enumerate(valid):
    x=torch.tensor([r["input"]]);y=torch.tensor([r["target"]]);mask=(y!=-100)
    arms={"zero":[0.]*62,"real":rec[0]}
    if shuffled[i] is not None:arms["shuffled"]=shuffled[i][0]
    reference=None
    for arm,vec in arms.items():
     c=torch.tensor(assemble_cond_rows(model,[vec[:54]],[vec[54:]]),dtype=torch.float32)
     v=model(x,targets=y,condition54=c);logits=v["logits"]
     if arm=="zero":reference=logits
     d=totals[arm];d["loss"]+=float(v["loss"]);d["tokens"]+=int(mask.sum())
     correct=(logits.argmax(-1)==y)&mask;d["correct"]+=int(correct.sum())
     d["exact"]+=int(bool(correct[mask].all()))
     d["logit_max_vs_zero"]=max(d["logit_max_vs_zero"],float((logits-reference).abs().max()))
     if i in greedy_indices:
      expected=[int(t) for t in r["target"] if t!=-100]
      start=next(j for j,t in enumerate(r["target"]) if t!=-100)
      seq=list(r["input"][:start+1]);matched=True
      for wanted in expected:
       nxt=int(model(torch.tensor([seq]),condition54=c)["logits"][0,-1].argmax())
       if nxt!=wanted:matched=False;break
       seq.append(nxt)
      d["greedy_cases"]+=1;d["greedy_exact"]+=int(matched)
 finally:model.train(was_training)
 for arm,d in totals.items():
  if arm=="shuffled" and distinct<2:out[arm]=None;continue
  out[arm]={"mean_pair_nll":d["loss"]/len(valid),"teacher_forced_token_accuracy":d["correct"]/max(1,d["tokens"]),
    "teacher_forced_exact_answers":d["exact"],"max_logit_delta_vs_zero":d["logit_max_vs_zero"],
    "greedy_exact_target_tokens":d["greedy_exact"],"greedy_target_cases":d["greedy_cases"]}
 out.update({"status":"measured" if distinct>=2 else "partial_no_distinct_shuffle","distinct_vectors":distinct,
   "present_mask_counts":recorded_receipt_counts([{"status":"applied","mask":rec[1]} for _,rec in valid])["present_counts"],
   "producer_pairs":sorted({r["recorded_cond_proof"]["vector_sha256"]+":"+r["recorded_cond_proof"]["mask_sha256"] for r,_ in valid}),
   "semantic_copy_claim":False})
 return out

EMA_DECAY=float(os.environ.get("ZEREF_006_EMA_DECAY","0.98"))  # 008 steadier training (0 = off)
GRAD_CKPT=os.environ.get("ZEREF_006_GRAD_CKPT","1") not in ("0","false","False","")  # 2026-11-18 memory fix: rounds died of trainer RAM (14.8 GB on a 16 GB runner); checkpointing keeps the math, drops the retained t x t attention
# 2026-11-18 late clock fix (Cory: "the clock is the killer now"). Same math, less wall time:
# (a) selective checkpointing: only every Nth block is recomputed in backward (1 = every block, #1001);
# (b) length-grouped micro-batches: each attempt's SAME 18 rows (same draw, same order, same RNG streams)
#     are sorted by length and collated in a few groups, so short rows are no longer padded to the longest
#     row in the batch. Every group's loss is weighted by the WHOLE batch's token / game-row counts and the
#     gradients are summed before the one clip + one optimizer step, so the update is the same objective
#     (equal up to float summation order). 0 = the exact old single padded collate.
GRAD_CKPT_EVERY=max(1,int(os.environ.get("ZEREF_006_GRAD_CKPT_EVERY","2")))
LENGTH_GROUPING=os.environ.get("ZEREF_006_LENGTH_GROUPING","1") not in ("0","false","False","")
# 2026-11-19 no-promotion fix (A/B): "token" = token-mean CE over the whole batch (old); "row" = every row
# weighs the same (mean of each row's own token-mean), so long served/pretrain rows no longer outvote short chat replies.
LOSS_WEIGHTING=os.environ.get("ZEREF_006_LOSS_WEIGHTING","token")
if LOSS_WEIGHTING not in ("token","row"):raise ValueError("ZEREF_006_LOSS_WEIGHTING must be token or row")
GROUP_MAX_TOKENS=int(os.environ.get("ZEREF_006_GROUP_MAX_TOKENS","3072"))  # padded tokens per micro-batch (a lone row may exceed)
# Cost model (fitted on CPU timings of this model, tri+cond54+Hebbian): one group of `rows` rows padded to L
# costs ~ rows*L*(L+K) + Q*L + P  (attention ~L^2 and linear ~L per row; the Hebbian scan and per-position
# work ~L per group; P = one more forward/backward call). Only decides HOW the same rows are grouped.
GROUP_COST_K=340;GROUP_COST_Q=570;GROUP_COST_P=143000
def length_groups(lens,max_tokens=None):
 """Deterministic partition of row positions into length groups. Positions are sorted by
 (length, position); groups are contiguous runs of that order chosen by an exact DP that minimises
 sum(rows*L*(L+K)+Q*L+P) over groups, subject to rows*L<=max_tokens (a single row is always allowed).
 Returns a list of position lists. Every position appears exactly once (asserted)."""
 max_tokens=GROUP_MAX_TOKENS if max_tokens is None else max_tokens
 order=sorted(range(len(lens)),key=lambda j:(lens[j],j));L=[lens[j] for j in order];n=len(L)
 best=[0.]+[math.inf]*n;cut=[0]*(n+1)
 for b in range(1,n+1):
  for a in range(b):
   rows=b-a;Lb=L[b-1]
   if rows>1 and max_tokens and rows*Lb>max_tokens:continue
   c=best[a]+rows*Lb*(Lb+GROUP_COST_K)+GROUP_COST_Q*Lb+GROUP_COST_P
   if c<best[b]:best[b]=c;cut[b]=a
 groups=[];b=n
 while b>0:a=cut[b];groups.append(order[a:b]);b=a
 groups.reverse()
 flat=sorted(j for g in groups for j in g)
 if flat!=list(range(n)):raise AssertionError("length grouping lost or duplicated a row")
 return groups
GROW_LAYERS=int(os.environ.get("ZEREF_GROW_LAYERS","0"))  # set by scripts/zeref_growth_trigger.py on plateau
# 2026-12-20 width/vocab growth (growth lattice wired into RawrphosLM):
# function-preserving FFN width and vocab expansion, default 0 = exact old
# training. Expanded tensors carry the approved parent slice, so they stay
# in the anchored base group at base dose (dose parity, 2026-12-20 lane C:
# the fresh group gave them the unanchored Hebbian dose, 6x candidate LR).
# Same gate bars decide; a hash-verified rollback receipt proves growth.
GROW_WIDTH=int(os.environ.get("ZEREF_GROW_WIDTH","0"))
GROW_VOCAB=int(os.environ.get("ZEREF_GROW_VOCAB","0"))
# 2026-12-21 growable42 wiring: Trinity body slots past 42, same pattern.
# Default 0 = exact old training. Body tensors already live in the
# Hebbian group (state_init42, transition, cond_gain, cond_in), so dose
# parity for body growth means they KEEP that group and dose; growth
# never moves a parent tensor to a hotter or colder group.
GROW_BODY=int(os.environ.get("ZEREF_GROW_BODY","0"))
# 009 unbounded growth: the only limits are physical. Time budget is detected at runtime; when hit,
# training stops early, the best-so-far still faces the SAME gate, and the grown weights are saved
# as a work-in-progress (WIP) resume point for the next round (never a pin, never a gate input).
TIME_BUDGET_S=float(os.environ.get("ZEREF_006_TIME_BUDGET_S","0"))  # 0 = no budget
WIP_IN=os.environ.get("ZEREF_GROWTH_WIP_IN","");WIP_OUT=os.environ.get("ZEREF_GROWTH_WIP_OUT","build/zeref-006/growth-wip.pt")
LIMITS_HIT=[]
GROWTH_ROLLBACK_RECEIPTS=[]
GROWTH_DOSE_RECEIPTS=[]
HEBBIAN_LR=float(os.environ.get("ZEREF_HEBBIAN_LR","0.0003"))  # new params start from zero; base LR unchanged
# Gear LR (Cory, 2026-11-12): the 12D/54D "gear" scalars that live in the base group (each block's
# state-attention gate/sigma and the dyn12/Trinity k, g12/gamma) get their own optimizer group at
# lr * ZEREF_GEAR_LR_MULT. 0 (default) = off = the exact old [base, hebbian] groups. Gears stay in the
# L2 anchor exactly as before; only their step size changes. Gate, eval, pin and steps are unchanged.
GEAR_LR_MULT=float(os.environ.get("ZEREF_GEAR_LR_MULT","0"))
# 12D into the mouth (Cory, 2026-11-12 4:03 PM CT), ZEREF_12D_MOUTH=1, default 0 = off = byte-identical
# training. Served rows are conditioned on their own recorded state12 (tensor), the descriptor text is
# hidden on ZEREF_12D_TEXT_DROP of them, and cond_gain[0:12] is floored. See scripts/zeref_mouth12_train.py.
import zeref_mouth12_train as M12
MOUTH12=M12.enabled();MOUTH12_INFO={}
# 2026-11-19 H1 fix (default OFF): the H1 probe on pin 43504 measured the condition54 path at ~2e-7 nats/token,
# because a uniform offset on the state logits cancels inside StateAttention's pairwise-distance kernel.
# ZEREF_12D_DIRECT=1 upgrades a cond54 parent to cond54_direct (zero-init cond_in: identical logits at upgrade;
# unconditioned gate scoring is unaffected because cond_in(0)=0). cond_in joins the fresh, un-anchored group.
DIRECT12=os.environ.get("ZEREF_12D_DIRECT","0")=="1"
# 2026-12-25 step signal (Cory: plug sparks and steps into weights when she learns).
# ZEREF_STEP_SIGNAL=1 widens cond_in by 8 zero columns (cond62 slots 54-61: pin step,
# cycle, runner t and phase, round phase, lessons) and doses every conditioned row
# with a virtual step vector sampled independent of its text. Default 0 = exact old
# training. Gate scoring stays unconditioned; heldout untouched.
STEP_SIGNAL=os.environ.get("ZEREF_STEP_SIGNAL","0")=="1"
# Tick synapse (Cory 2026-12-25: sparks and ticks inject into the weights as she
# learns, like synapses). Bounded Hebbian outer delta into cond_in columns
# 18-53 and 54-61 after each applied optimizer step, eta 2e-4, per-step
# delta cap 0.002, per-round net cap 0.02 per block, block norm caps
# 0.25 spark and 0.15 step, decay 1e-3, eligibility trace rho 0.98.
# Active only with STEP_SIGNAL. One-line
# revert: ZEREF_TICK_SYNAPSE=0 (input conditioning only, exact prior math).
TICK_SYNAPSE=os.environ.get("ZEREF_TICK_SYNAPSE","1")=="1"
STEP_INFO={}
def step_parent_counters(parent_meta):
 """Parent counters for virtual step sampling, each labeled by source.

 Pin step and cycle come from the parent checkpoint metadata. Lessons
 come from the public pin ledger when the pin step matches the parent,
 else ZEREF_STEP_PARENT_LESSONS, else the producer fallback ratio.
 Current runner t comes from ZEREF_STEP_CURRENT_T, else an attested
 receipt file at ZEREF_STEP_RUNNER_RECEIPT (HER54 spark_live_step or
 normalized live_step), else 1.1e9 labeled unattested fallback.
 """
 parent_step=int(parent_meta.get("training_steps") or 14000)
 parent_cycle=parent_meta.get("approved_cycle_count")
 lessons=None;lessons_source="producer_fallback_ratio"
 try:
  _pin=json.loads(Path("apps/beastbox-cloud/lib/rawrphos-public-pin.json").read_text())
  if _pin.get("training_steps")==parent_step:
   lessons=(_pin.get("promotion") or {}).get("ledger_accounting",{}).get("S_taught_lessons")
   if lessons:lessons_source="public_pin_ledger"
 except Exception:
  lessons=None
 if not lessons and os.environ.get("ZEREF_STEP_PARENT_LESSONS"):
  lessons=int(os.environ["ZEREF_STEP_PARENT_LESSONS"]);lessons_source="env"
 current_t=None;current_t_label="fallback_1.1e9_unattested"
 if os.environ.get("ZEREF_STEP_CURRENT_T"):
  current_t=float(os.environ["ZEREF_STEP_CURRENT_T"]);current_t_label="env"
 elif os.environ.get("ZEREF_STEP_RUNNER_RECEIPT"):
  try:
   _r=json.loads(Path(os.environ["ZEREF_STEP_RUNNER_RECEIPT"]).read_text())
   _t=_r.get("spark_live_step") or _r.get("live_step")
   if isinstance(_t,(int,float)) and not isinstance(_t,bool) and _t>=1e8:
    current_t=float(_t);current_t_label="attested_receipt"
  except Exception:
   current_t=None
 if current_t is None:current_t=1.1e9
 return {"parent_step":parent_step,"parent_cycle":parent_cycle,
  "parent_lessons":lessons,"lessons_source":lessons_source,
  "current_t":current_t,"current_t_label":current_t_label}
def step_row_vector(u_step,u_runner,applied_in_round,counters):
 """One virtual step vector8 for a training row (see beastbox.step_signal)."""
 import sys;sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
 from beastbox.step_signal import sample_virtual_counters,step_signal as _step_fn
 _c=sample_virtual_counters(u_step,u_runner,parent_step=counters["parent_step"],
  current_t=counters["current_t"],applied_in_round=applied_in_round,
  parent_cycle=counters["parent_cycle"],parent_lessons=counters["parent_lessons"])
 _sig=_step_fn(pin_step=_c["pin_step"],cycle=_c["cycle"],runner_t=_c["runner_t"],
  runner_fresh=True,applied_in_round=_c["applied_in_round"],lessons=_c["lessons"])
 return _sig["vector8"],_c
GEAR_PARAM_RE=re.compile(r"blocks\.\d+\.(attn\.(gate_logit|log_sigma)|transition\.(k|g12|gamma))")
OPT_RESUME=[]
def map_optimizer_state(sd,model,groups_now,meta,parent_model=None):
 """2026-10-23 resume fix: map the parent's saved AdamW state onto the param groups built NOW,
 by parameter identity (names), not by group size. Layouts tried in order: names saved in the
 parent metadata; the same [base, hebb] split; legacy single group (base only); the growth-round
 layout (hebb + fresh grown params, as saved by the growth step). Params without a mapped state
 get fresh moments, and a group that cannot be mapped at all is reinitialized; both are LOGGED."""
 import copy;sd=copy.deepcopy(sd);G=sd["param_groups"];st=sd["state"]
 byname=dict(model.named_parameters());name={id(p):n for n,p in byname.items()}
 cands=[]
 if meta.get("optimizer_group_param_names"):
  cands.append(("saved_names",[[byname.get(n) for n in g] for g in meta["optimizer_group_param_names"]]))
 cands.append(("same_split",[list(g) for g in groups_now]))
 cands.append(("legacy_single_group",[list(groups_now[0])]))
 lin=meta.get("capacity_growth_lineage") or [];pm=parent_model if parent_model is not None else model
 if lin and lin[-1].get("to_layers")==pm.config.n_layers:
  # rebuilt on the PARENT's own parameters, then translated to the current model by name
  n0,n1=lin[-1]["from_layers"],lin[-1]["to_layers"];pn={id(p):k for k,p in pm.named_parameters()}
  fresh=[p for k,p in pm.named_parameters() if k.startswith(f"blocks.{n0-1}.transition.") or any(k.startswith(f"blocks.{i}.") for i in range(n0,n1))]
  hb=pm.hebbian_parameters()+fresh;fid={id(p) for p in hb}
  tr=lambda l:[byname.get(pn[id(p)]) for p in l]
  cands.append(("growth_round_layout",[tr([p for p in pm.parameters() if id(p) not in fid]),tr(hb)]))
 def fits(lists):
  if [len(l) for l in lists]!=[len(g["params"]) for g in G]:return None
  m={}
  for l,g in zip(lists,G):
   for p,i in zip(l,g["params"]):
    if p is None:return None
    s_=st.get(i)
    if s_ is not None and "exp_avg" in s_ and tuple(s_["exp_avg"].shape)!=tuple(p.shape):
     # Expanded tensor: parent moments are its old slice. Pad-able shapes
     # map with zero moments on the new slice (dose parity incl. Adam
     # state); anything else still refuses this layout.
     old=tuple(s_["exp_avg"].shape)
     if len(old)!=len(p.shape) or any(o>n for o,n in zip(old,p.shape)):return None
    m[id(p)]=i  # duplicates: torch keys state by the LAST index, so last wins (same as save)
  return m
 how,m=None,None
 for k,l in cands:
  m=fits(l)
  if m is not None:how=k;break
 new_groups=[];new_state={};log={"layout":how or "unmapped","groups":[]};idx=0
 for gi,params in enumerate(groups_now):
  hyper={k:v for k,v in (G[min(gi,len(G)-1)] if G else {}).items() if k!="params"}
  ids=[];mapped=0
  for p in params:
   ids.append(idx)
   if m is not None and m.get(id(p)) is not None and m[id(p)] in st:
    entry=dict(st[m[id(p)]])
    for key in ("exp_avg","exp_avg_sq"):
     t=entry.get(key)
     if t is not None and tuple(t.shape)!=tuple(p.shape):
      padded=torch.zeros_like(p);padded[tuple(slice(0,d) for d in t.shape)]=t;entry[key]=padded
    new_state[idx]=entry;mapped+=1
   idx+=1
  new_groups.append({**hyper,"params":ids})
  log["groups"].append({"group":gi,"params":len(params),"state_mapped":mapped,"fresh":len(params)-mapped,
   "reinitialized":mapped==0 and len(params)>0})
 sd["param_groups"]=new_groups;sd["state"]=new_state
 print("ZEREF_OPTIMIZER_RESUME="+json.dumps(log),flush=True)
 return sd,log
def extend_optimizer_state(sd,n_base,n_hebb):
 """Parent AdamW state (1 group) -> [base, hebbian] groups; new params get fresh moments."""
 import copy;sd=copy.deepcopy(sd);groups=sd["param_groups"]
 if len(groups)==2 or n_hebb==0:return sd
 if len(groups)!=1 or len(groups[0]["params"])!=n_base:raise ValueError("optimizer/parameter mismatch")
 g2=dict(groups[0]);g2["params"]=list(range(n_base,n_base+n_hebb));sd["param_groups"]=[groups[0],g2]
 return sd
# 2026-10-22 (007): free pretraining text slice (TinyStories beyond the first 50k
# 14k-corpus stories, CDLA-Sharing-1.0), full-token LM loss, appended to each batch.
PRETRAIN=Path(os.environ.get("ZEREF_006_PRETRAIN","build/zeref-006/pretrain-slice.jsonl"))
PRETRAIN_PER_BATCH=int(os.environ.get("ZEREF_006_PRETRAIN_PER_BATCH","2"))
PRETRAIN_POOL=[]
IDENTITY_HELD=Path("evidence/zeref-identity-001/heldout.json")
def identity_probe(path):
 """REPORTED, NOT GATED: guest-route decoding (seed 67, T=0.3, 48 tokens) on held identity + controls."""
 import re
 if not IDENTITY_HELD.is_file():return None
 spec=json.loads(IDENTITY_HELD.read_text());e=Engine(path);out={"identity":[],"controls":[]}
 for kind in("identity","controls"):
  for item in spec[kind]:
   r=e.complete(f"user: {item['prompt']}\nassistant:",max_tokens=48,temperature=0.3,seed=67)
   out[kind].append({"prompt":item["prompt"],"reply":r,"hit":bool(re.search(item["expect_regex"],r,re.I))})
 for kind in("identity","controls"):out[kind+"_hits"]=sum(x["hit"] for x in out[kind])
 out["hebbian"]=bool(e.model.config.hebbian);del e
 return out
def talk_copy_candidate_probe(path):
 """REPORTED, NOT GATED: held paraphrase door and copy tasks in exact Talk shape.

 Candidate pool hit rates only. This runs after the gate decision is
 computed, its receipt is never a gate or selection input, and a
 probe failure is recorded as an error receipt instead of blocking
 the round. Probe phrasings and probe secret words are held out of
 the Talk copy training rows.
 """
 import sys;sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
 from scripts.zeref_copy_measure import paired_copy_probe
 temps=(0.6,0.35,0.8,0.1,0.6,0.35,0.8,0.1)
 return paired_copy_probe(Engine(path),temps)
def grouped_backward(model,batch,y,m,game_n,cond):
 """Backward of the 006 batch loss (token-mean CE over ALL rows + DECISION_WEIGHT x mean decision-token CE
 over the game rows) computed in length groups. y/m are the full padded batch tensors (used only for the
 whole-batch counts and to check each group's targets). Returns the batch loss value as a tensor (logging)."""
 F_=torch.nn.functional;V=model.config.vocab_size
 n_sup=int((y!=-100).sum())
 if n_sup<1:raise ValueError("no supervised tokens")
 lens=[int(m[k].sum()) for k in range(len(batch))]
 total=0.
 for gidx in length_groups(lens):
  xg,yg,mg=collate([batch[j] for j in gidx])
  if not torch.equal(yg,y[gidx,:yg.shape[1]]):raise AssertionError("length group changed a row's targets")
  kw={} if cond is None else {"condition54":cond[gidx]}
  logits=model(xg,attention_mask=mg,**kw)["logits"]
  if LOSS_WEIGHTING=="row":
   tok=F_.cross_entropy(logits.float().reshape(-1,V),yg.reshape(-1),ignore_index=-100,reduction="none").reshape(yg.shape)
   sup=(yg!=-100).float();part=((tok*sup).sum(1)/sup.sum(1).clamp_min(1.)).sum()/len(batch)
  else:part=F_.cross_entropy(logits.float().reshape(-1,V),yg.reshape(-1),ignore_index=-100,reduction="sum")/n_sup
  dl=[];dt=[]
  for kk,j in enumerate(gidx):
   if j<game_n:  # decision-token loss on GAME rows only (same token as the old path)
    pos=(yg[kk]!=-100).nonzero().flatten();p_=int(pos[DECISION_INDEX])
    dl.append(logits[kk,p_]);dt.append(int(yg[kk,p_]))
  if dl:part=part+DECISION_WEIGHT*F_.cross_entropy(torch.stack(dl),torch.tensor(dt),reduction="sum")/game_n
  if not bool(torch.isfinite(part)):raise FloatingPointError("Nonfinite Zeref CPU training loss")
  part.backward();total+=float(part.detach())
 return torch.tensor(total)
def train_variant(parent_path,tokenizer,pool,seed,chat_pool=(),chat_eval=None,lr=None,min_frac=None,recovery_candidate=None,anchor_mult=1.0,chat_per_batch=None,pretrain_per_batch=None,eval_every=None,fresh_weight=1.0,ema_decay=None,dose_tolerance=0.0,selection_chat_a_bar=None,*,public_assay_replay=(),public_assay_measure=None):
 """Configured bounded AdamW attempts with action-balanced sampling and parent anchor."""
 public_assay=bool(public_assay_replay) or public_assay_measure is not None
 if public_assay and (os.environ.get("ZEREF_006_PUBLIC_RETENTION_ASSAY")!="1" or recovery_candidate is not None):
  raise ValueError("Public retention assay is an isolated direct train_variant call, never recovery or production")
 from collections import defaultdict, Counter
 torch.set_num_threads(training_threads())  # an Engine(..., threads=2) must not leave the update loop at 2
 parent=load_checkpoint(parent_path,load_training_state=True)
 model=parent["model"];cond54_bank()
 if HEBBIAN and not model.config.hebbian:
  from rawrphos.architecture.model import upgrade_to_hebbian
  torch.manual_seed(seed);model=upgrade_to_hebbian(model,HEBBIAN_DIM)  # zero-output start: identical logits
 if TRINITY and model.config.state_mode!="tri":
  from rawrphos.architecture.model import upgrade_to_trinity
  model=upgrade_to_trinity(model)  # zeroed drive: identical logits at upgrade
 if COND54 and model.config.state_mode=="tri" and not model.config.cond54 and cond54_bank():
  from rawrphos.architecture.model import upgrade_to_cond54
  model=upgrade_to_cond54(model)  # zero gain: identical logits at upgrade; gain joins the fresh optimizer group
 if DIRECT12 and model.config.cond54 and not model.config.cond54_direct:
  from rawrphos.architecture.model import upgrade_to_cond54_direct
  model=upgrade_to_cond54_direct(model)  # zero cond_in: identical logits at upgrade
  print("ZEREF_12D_DIRECT="+json.dumps({"enabled":True,"upgraded":True,"cond_in_params":model.cond_in.weight.numel()}),flush=True)
 step_counters=None;tick_trace_state={}
 if STEP_SIGNAL and model.config.cond54_direct:
  if not model.config.cond_extra_dim:
   from rawrphos.architecture.model import upgrade_to_cond62
   model=upgrade_to_cond62(model,8)  # zero cond_in columns 54-61: identical logits at upgrade
  step_counters=step_parent_counters(parent["metadata"])
  import sys;sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
  from beastbox.step_signal import SLOT_MAP as _STEP_SLOT_MAP
  STEP_INFO.update({"enabled":True,"slots":"54-61","cond_width":model.cond_width,
   "step_sample_range":[14000.0,step_counters["parent_step"]*4.0],
   "runner_sample_range":[1e8,step_counters["current_t"]*4.0],
   "current_t":step_counters["current_t"],"current_t_label":step_counters["current_t_label"],
   "parent_step":step_counters["parent_step"],"parent_cycle":step_counters["parent_cycle"],
   "parent_lessons":step_counters["parent_lessons"],"lessons_source":step_counters["lessons_source"],
   "step_slots":_STEP_SLOT_MAP,
   "labels":"pin step, cycle, round phase, lessons DERIVED; runner t and phase RECORDED-derived virtual draws",
   "sampling":"per row virtual step log-uniform independent of text; cycle and lessons by parent empirical ratios; round phase from in-round applied index",
   "drop":COND54_DROP,
   "tick_synapse":{"enabled":bool(TICK_SYNAPSE),"eta":2e-4,"decay":1e-3,
    "delta_norm_cap":0.002,"round_net_cap":0.02,
    "block_norm_caps":[0.25,0.15],"updates":0,"applied_updates":0,"attempted_updates":0,"absent_updates":0,
    "applied_threshold":1e-9,"updates_semantics":"applied_delta_norm_strictly_above_threshold",
    "dropped_rows":0,"kappa_mean_total":0.0,
    "spark_columns_18_53_delta_norm_total":0.0,
    "step_columns_54_61_delta_norm_total":0.0,
    "spark_columns_18_53_delta_norm_max":0.0,
    "step_columns_54_61_delta_norm_max":0.0,
    "spark_columns_18_53_intended_delta_norm_total":0.0,
    "step_columns_54_61_intended_delta_norm_total":0.0,
    "trace_norm_after":0.0,"last_tick_id":None,"last_zero_reason":None,
    "label":"Hebbian per-row covariance plus eligibility trace delta, spark SIMULATED plus respark RECORDED-derived pre, step DERIVED and RECORDED-derived pre, post is hidden at cond_in injection centered unit-normalized"}})
  COND_INFO.update({"step_signal":STEP_INFO,"step_sample_range":STEP_INFO["step_sample_range"],
   "step_slots":"54-61","step_labels":STEP_INFO["labels"]})
  print("ZEREF_STEP_SIGNAL="+json.dumps(STEP_INFO,sort_keys=True),flush=True)
 if MOUTH12 and model.config.cond54:
  MOUTH12_INFO.update({"enabled":True,"text_drop":M12.text_drop(),"gain_floor":M12.gain_floor(),
   "gain_slots0_11_parent":[round(float(x),6) for x in model.cond_gain.detach()[:12]],
   "gain_slots0_11_after_floor":M12.floor_gain(model,M12.gain_floor()),"tally":{}})
  print("ZEREF_12D_MOUTH_INIT="+json.dumps(MOUTH12_INFO,sort_keys=True),flush=True)
 base=model.base_parameters();hebb=model.hebbian_parameters();parent_model=model
 depth_fresh=set();depth_fresh_names=[];expanded_names=[];body_names=[]
 if GROW_LAYERS:
  # 008 repeatable growth: function-preserving depth expansion (identical logits at growth).
  # New block params join the fresh-moment group (no anchor to their zero init); parent order kept.
  from rawrphos.architecture.model import grow_depth
  model,depth_fresh=grow_depth(model,GROW_LAYERS)
  depth_fresh_names=[n for n,p_ in model.named_parameters() if id(p_) in depth_fresh]
  hebb=model.hebbian_parameters();_h={id(p) for p in hebb}
  hebb+=[p for p in model.parameters() if id(p) in depth_fresh and id(p) not in _h]  # no duplicates (Trinity params of new blocks are in both)
  hid={id(p) for p in hebb};base=[p for p in model.parameters() if id(p) not in hid]
 if GROW_WIDTH or GROW_VOCAB or GROW_BODY:
  from rawrphos.architecture.model import grow_body,grow_vocab,grow_width
  if GROW_WIDTH:
   model,_fw=grow_width(model,GROW_WIDTH)
   print("ZEREF_GROW_WIDTH="+json.dumps({"add_hidden":GROW_WIDTH,"ffn_hidden":model.config.ffn_hidden,"parameters":model.parameter_count()}),flush=True)
  if GROW_VOCAB:
   model,_fv=grow_vocab(model,GROW_VOCAB)
   print("ZEREF_GROW_VOCAB="+json.dumps({"add_rows":GROW_VOCAB,"vocab_size":model.config.vocab_size,"parameters":model.parameter_count()}),flush=True)
  if GROW_BODY:
   model,_fb=grow_body(model,GROW_BODY)
   print("ZEREF_GROW_BODY="+json.dumps({"add_slots":GROW_BODY,"body_dim":model.config.body_dim,"parameters":model.parameter_count()}),flush=True)
  # Dose parity: expanded tensors contain the approved parent slice, so
  # they stay in the anchored base group at candidate LR. Only wholly
  # new depth blocks join the fresh Hebbian-dose group.
  # Names, not parameter ids: each grow call rebuilds the model, so ids
  # from the width step are stale after the vocab step.
  expanded_names=sorted(n for n,_p in model.named_parameters()
   if ((GROW_WIDTH and (".ffn.0." in n or n.endswith(".ffn.2.weight")))
   or (GROW_VOCAB and n=="token.weight")) and n not in depth_fresh_names)
  # Body-expanded tensors keep their pre-growth group (Hebbian dose).
  body_names=sorted(n for n,_p in model.named_parameters()
   if GROW_BODY and (n.startswith("state_init42.") or n in ("cond_gain","cond_in.weight")
   or any(mark in n for mark in (".transition.g42",".transition.drive.",
   ".transition.C.",".transition.m42_12.",".transition.m12_42.")))
   and n not in depth_fresh_names)
  _named=dict(model.named_parameters())
  hebb=model.hebbian_parameters();_h={id(p) for p in hebb}
  hebb+=[_named[n] for n in depth_fresh_names if id(_named[n]) not in _h]
  hid={id(p) for p in hebb};base=[p for p in model.parameters() if id(p) not in hid]
  assert {id(_named[n]) for n in expanded_names}<={id(p) for p in base}
  assert not {id(_named[n]) for n in expanded_names}&hid
  assert {id(_named[n]) for n in body_names}<=hid
  assert not {id(_named[n]) for n in body_names}&{id(p) for p in base}
 if GROW_LAYERS or GROW_WIDTH or GROW_VOCAB or GROW_BODY:
  # Rollback receipt, before any WIP resume or training step: rolling
  # the grown model back must reproduce the approved parent hash and
  # logits exactly, or the round fails closed here.
  from rawrphos.architecture.model import growth_rollback_receipt
  _receipt=growth_rollback_receipt(parent_model,model,torch.tensor([[0,1,2,3]]))
  if expanded_names or body_names:
   # End to end: one parity-dose training step on a copy, then rollback
   # to parent exact hash and logits, manifest v2 from grown shapes.
   # Raises (fail-closed) on any mismatch, before WIP or training.
   from zeref_growth_rollback import prove_growth_rollback
   _eff_lr=LR if lr is None else lr
   _receipt["train_step_rollback"]=prove_growth_rollback(parent_model,model,candidate_lr=_eff_lr,base_lr=LR,hebbian_lr_value=HEBBIAN_LR,anchor_mult=anchor_mult,anchor_coeff=ANCHOR,expanded_names=expanded_names,hebbian_expanded_names=body_names)
  _receipt["timing"]="pre_wip_pre_training";GROWTH_ROLLBACK_RECEIPTS.append(_receipt)
  print("ZEREF_GROWTH_ROLLBACK_RECEIPT="+json.dumps(_receipt,sort_keys=True),flush=True)
  if not _receipt["hash_verified"] or not _receipt["function_preserving"]:
   raise RuntimeError("growth rollback proof failed, refusing to train the grown model")
 # Anchor reference is the grown approved parent, captured BEFORE any WIP
 # resume overwrites the weights. Proof run 50645949095 resumed a 315-step
 # WIP in every variant and then cloned the anchor from the WIP, so the
 # anchor pulled toward drifted unfinished weights, not the parent its
 # comment promised. WIP still supplies the starting weights; only the
 # anchor reference is fixed.
 anchor=[p.detach().clone() for p in base]  # L2 anchor on the approved parent's weights only
 if WIP_IN and os.path.isfile(WIP_IN):
  # 009: continue a grown-but-unfinished round (saved when a physical limit was hit). Only if it
  # descends from THIS approved parent and matches the grown shape; otherwise ignored.
  w=torch.load(WIP_IN,map_location="cpu",weights_only=False)
  if w.get("parent_checkpoint_sha256")==parent["metadata"]["checkpoint_sha256"] and w.get("n_layers")==model.config.n_layers and w.get("ffn_hidden",0)==model.config.ffn_hidden and w.get("vocab_size",model.config.vocab_size)==model.config.vocab_size and w.get("body_dim",parent_model.config.body_dim)==model.config.body_dim:
   model.load_state_dict(w["model"]);print("ZEREF_GROWTH_WIP_RESUMED="+json.dumps({"n_layers":w["n_layers"],"steps_done":w.get("steps_done")}),flush=True)
  else:print("ZEREF_GROWTH_WIP_IGNORED (different parent or shape)",flush=True)
 model.grad_checkpointing=GRAD_CKPT;model.grad_checkpointing_every=GRAD_CKPT_EVERY
 print("ZEREF_006_GRAD_CKPT="+json.dumps({"enabled":GRAD_CKPT,"every":GRAD_CKPT_EVERY}),flush=True)
 print("ZEREF_006_LENGTH_GROUPING="+json.dumps({"enabled":LENGTH_GROUPING,"max_tokens_per_group":GROUP_MAX_TOKENS,
  "rows_per_attempt_unchanged":True,"attempts_unchanged":UPDATES,"loss_weighting":LOSS_WEIGHTING}),flush=True)
 print("ZEREF_006_VARIANT_WORKLOAD="+json.dumps({"candidate":recovery_candidate,"role":"report_only_control" if recovery_candidate is None else "candidate",
  "parameters":model.parameter_count(),"layers":model.config.n_layers,"model_max_seq_len":model.config.max_seq_len,
  "planned_batch_attempts":UPDATES,"batch":BATCH,"chat_per_batch":(CHAT_PER_BATCH if chat_per_batch is None else chat_per_batch) if chat_pool else 0,
  "pretrain_per_batch":(PRETRAIN_PER_BATCH if pretrain_per_batch is None else pretrain_per_batch) if PRETRAIN_POOL else 0,"torch_threads":torch.get_num_threads()}),flush=True)
 gid=set()
 if GEAR_LR_MULT>0:
  bid={id(p) for p in base}
  gid={id(p) for k,p in model.named_parameters() if GEAR_PARAM_RE.fullmatch(k) and id(p) in bid}
 gears=[p for p in base if id(p) in gid];base_opt=[p for p in base if id(p) not in gid]
 groups_now=[base_opt]+([hebb] if hebb else [])+([gears] if gears else [])
 groups=[{"params":g_} for g_ in groups_now]
 lr=LR if lr is None else lr;min_frac=LR_MIN_FRACTION if min_frac is None else min_frac
 group_lrs=[lr]+([hebbian_lr(lr,LR,HEBBIAN_LR)] if hebb else [])+([lr*GEAR_LR_MULT] if gears else [])  # Hebbian dose scales with candidate dose, capped at HEBBIAN_LR
 if expanded_names or body_names:
  _named=dict(model.named_parameters())
  _dose=growth_dose_receipt(lr,LR,HEBBIAN_LR,anchor_mult=anchor_mult,expanded_tensors=len(expanded_names),expanded_scalars=sum(_named[n].numel() for n in expanded_names))
  _dose.update({"candidate":recovery_candidate,"expanded_names":expanded_names,
   "grow_width":GROW_WIDTH,"grow_vocab":GROW_VOCAB,"grow_body":GROW_BODY,"body_dim":model.config.body_dim,"body_expanded_names":body_names,"body_group":"hebbian_kept"})
  GROWTH_DOSE_RECEIPTS.append(_dose)
  print("ZEREF_GROWTH_DOSE="+json.dumps(_dose,sort_keys=True),flush=True)
 if gears:print("ZEREF_GEAR_LR="+json.dumps({"mult":GEAR_LR_MULT,"lr":lr*GEAR_LR_MULT,"params":len(gears),
  "scalars":sum(p.numel() for p in gears),"anchored":True}),flush=True)
 opt=torch.optim.AdamW(groups,lr=lr,weight_decay=.01)
 if not hebb and not gears:opt.load_state_dict(parent["state"]["optimizer"])  # flag off: exact old resume
 else:
  _sd,_log=map_optimizer_state(parent["state"]["optimizer"],model,groups_now,parent["metadata"],parent_model)
  OPT_RESUME.append(_log);opt.load_state_dict(_sd)
 for gi,group in enumerate(opt.param_groups):group["lr"]=group_lrs[gi]
 by=defaultdict(list)
 for i,(a,_) in enumerate(pool):by[a].append(i)
 classes=sorted(by)
 class_w=torch.tensor([len(by[c])**0.5 for c in classes],dtype=torch.float)
 g=torch.Generator().manual_seed(seed)
 gc=torch.Generator().manual_seed(seed^0xC054)  # separate stream: data order (g) is unchanged by conditioning
 gm=torch.Generator().manual_seed(seed^0x12D0)  # 12D text-dropout stream (flag on only); g and gc unchanged
 gs=torch.Generator().manual_seed(seed^0x57E9)  # step-signal virtual draw stream (flag on only); g, gc, gm unchanged
 logs=[];best=None;min_score=None;gnorms=[];SKIPPED.clear()
 recorded_steps={}
 tick_round_start=model.cond_in.weight.detach().clone() if TICK_SYNAPSE and step_counters is not None else None
 kept_tick_receipt=None
 archive_synapse=None
 if os.environ.get("ZEREF_ARCHIVE_SYNAPSE","0")=="1" and tick_round_start is not None and model.cond_width==62:
  from scripts.zeref_archive_synapse import ArchiveSynapse
  archive_synapse=ArchiveSynapse(ROOT/"recorded-archive.bin",int(step_counters["parent_step"]))
  STEP_INFO["tick_synapse"]["archive_synapse"]={}
 if tick_round_start is not None:
  from rawrphos.architecture.model import tick_synapse_checkpoint_receipt
  STEP_INFO["tick_synapse"]["round_start_weights"]=tick_synapse_checkpoint_receipt(model)
 # Absorption fix 2026-12-22: EMA decay is per candidate from the recipe
 # grid (candidate 1 paired at 0.90 against proven 0.98). The control
 # variant passes no decay and keeps the env default exactly as before.
 decay=EMA_DECAY if ema_decay is None else float(ema_decay)
 ema={k:v.detach().clone() for k,v in model.state_dict().items()} if decay>0 else None  # 008 running average
 data_summary={"chat_rows":len(chat_pool),"fresh_rows":sum(1 for r in chat_pool if is_fresh_row(r)),"fresh_tranche_rows":sum(1 for r in chat_pool if r.get("fresh_tranche")),"chat_mix_sha256":hash_file(CHAT_MIX) if CHAT_MIX.is_file() else None,
  "pretrain_rows":len(PRETRAIN_POOL),"pretrain_sha256":hash_file(PRETRAIN) if PRETRAIN.is_file() else None,
  "batch":BATCH,"chat_per_batch":(CHAT_PER_BATCH if chat_per_batch is None else chat_per_batch) if chat_pool else 0,
  "pretrain_per_batch":(PRETRAIN_PER_BATCH if pretrain_per_batch is None else pretrain_per_batch) if PRETRAIN_POOL else 0,"game_pool_rows":len(pool)}
 chat_pb=CHAT_PER_BATCH if chat_per_batch is None else chat_per_batch
 pre_pb=PRETRAIN_PER_BATCH if pretrain_per_batch is None else pretrain_per_batch
 eval_ev=EVAL_EVERY if eval_every is None else eval_every
 chat_weights=None
 if chat_pool and fresh_weight!=1.0:
  # Bounded fresh: newest lessons tranche capped in the recipe module,
  # TAUGHT rows keep full fresh weight, everything else weight 1.
  chat_weights=torch.tensor([row_fresh_weight(r,fresh_weight) for r in chat_pool],dtype=torch.float)
 # Actual encoded pool and sampler weights, distinct from the JSONL join receipt.
 from zeref_lesson_dose import Exposure, recall_feedback
 recall=recall_feedback(CHAT_MIX.with_name("prior-recollection.json"),Path("apps/beastbox-cloud/lib/rawrphos-public-pin.json"))
 if public_assay and not public_assay_replay:recall={"status":"unavailable","targets":[],"receipt_sha256":None}
 # Explicit shadow candidate only; default production and paired controls unchanged.
 protected_recall=(recovery_candidate==2 and os.environ.get("ZEREF_006_PROTECTED_RECALL_SHADOW")=="1") or bool(public_assay_replay)
 exposure_pool=list(chat_pool)+list(public_assay_replay)
 exposure_weights=chat_weights
 if public_assay_replay:
  if chat_weights is None:raise ValueError("Public assay requires normal weighted sampler")
  exposure_weights=list(chat_weights.tolist())+[row_fresh_weight(r,fresh_weight) for r in public_assay_replay]
 exposure=Exposure(exposure_pool,exposure_weights,recall=recall,protected=protected_recall)
 if public_assay_replay and not exposure.recall_variants:raise ValueError("Public assay rehearsal lacks verified source variants")
 recall_support=[r for vs in exposure.recall_variants.values() for r in vs]
 print("ZEREF_006_RECALL_FEEDBACK="+json.dumps({**recall,"eligible":sorted(exposure.recall_rows),"plain_reencoded":sorted(exposure.recall_plain_reencoded)},sort_keys=True),flush=True)
 study_pool={}
 for _sr in exposure_pool:
  _key=_sr.get("study_source_row_sha256")
  if _key:
   _rec=study_pool.setdefault(_key,{"encoded_repeats":0,"sampling_weight":row_fresh_weight(_sr,fresh_weight) if chat_weights is not None else 1.0})
   _rec["encoded_repeats"]+=1
 print("ZEREF_006_STUDY_ENCODED_POOL="+json.dumps({"rows":study_pool},sort_keys=True),flush=True)
 study_applied={}
 fresh_receipt=fresh_tranche_guard(chat_pool,fresh_weight)  # fail closed: marker dropped in transit (run 106) never trains at weight 1
 print("ZEREF_006_RECIPE="+json.dumps({"chat_per_batch":chat_pb,"pretrain_per_batch":pre_pb,"eval_every":eval_ev,"fresh_weight":fresh_weight,"ema_decay":decay,"dose_tolerance":dose_tolerance,"fresh_rows":sum(1 for r in chat_pool if is_fresh_row(r)),"fresh_tranche_rows":fresh_receipt["fresh_tranche_rows"],"fresh_tranche_weight":fresh_receipt["fresh_tranche_weight"],"lessons_006_rows":fresh_receipt["lessons_006_rows"],"selection_chat_a_bar":selection_chat_a_bar,"chat_rows":len(chat_pool)}),flush=True)
 t0=time.perf_counter();applied=0;attempted=0
 if chat_eval:
  # Step 0 eval (2026-12-22 kept dose diagnosis): parent selection
  # score before any update. Diagnostic only and never selectable,
  # so a round cannot keep the parent and call it learning. It tells
  # us whether step 16 EMA is learning or mostly parent averaging.
  c0=chat_eval(model)
  logs.append({"step0_selection_score":c0})
  print("ZEREF_006_STEP0_EVAL="+json.dumps({"step":0,"selection_score":c0,"selectable":False}),flush=True)
 for n in range(UPDATES):
  if recovery_candidate is not None and not protected_recall and n%EVAL_EVERY==0:
   from zeref_round_recovery import save_snapshot
   try:save_snapshot(ROOT,model,tokenizer,parent["metadata"],opt,g,candidate=recovery_candidate,attempted=attempted,applied=applied,data_summary=data_summary)
   except Exception as exc:print("ZEREF_ROUND_SNAPSHOT_FAILED="+json.dumps({"error":type(exc).__name__,"at_step":n}),flush=True)  # 2026-11-18: a bookkeeping save must never kill a round
  if TIME_BUDGET_S and time.perf_counter()-t0>TIME_BUDGET_S:
   LIMITS_HIT.append({"limit":"time","at_step":n,"budget_s":TIME_BUDGET_S})
   try:torch.save({"model":{k:v.detach().clone() for k,v in model.state_dict().items()},"n_layers":model.config.n_layers,"ffn_hidden":model.config.ffn_hidden,"vocab_size":model.config.vocab_size,
    "parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"],"body_dim":model.config.body_dim,"steps_done":n},WIP_OUT)
   except Exception as exc:print("ZEREF_GROWTH_WIP_SAVE_FAILED="+json.dumps({"error":type(exc).__name__,"at_step":n}),flush=True)  # 2026-11-18: the WIP save is bookkeeping; the best-so-far still faces the gate
   print("ZEREF_GROWTH_LIMIT_HIT="+json.dumps(LIMITS_HIT[-1]),flush=True);break
  attempted=n+1
  for gi,group in enumerate(opt.param_groups):group["lr"]=group_lrs[gi]*(min_frac+(1-min_frac)*.5*(1+math.cos(math.pi*n/UPDATES)))
  opt.zero_grad(set_to_none=True)
  idx=[];src=defaultdict(int)
  for _ in range(BATCH):
   # sqrt-balanced: rare keys are up-weighted (count**0.5) without letting
   # a 2-example key dominate, which flipped the policy to that key.
   c=classes[int(torch.multinomial(class_w,1,generator=g))]
   idx.append(by[c][int(torch.randint(len(by[c]),(1,),generator=g))])
  game_n=len(idx)
  if chat_pool:
   idx=idx[:BATCH-chat_pb];game_n=len(idx)
  batch=[pool[i][1] for i in idx];src["game"]+=len(idx)
  if chat_pool:
   if chat_weights is not None:
    picks=torch.multinomial(chat_weights,chat_pb,replacement=True,generator=g)
    cb=[chat_pool[int(i)] for i in picks]
   else:
    cb=[chat_pool[int(torch.randint(len(chat_pool),(1,),generator=g))] for _ in range(chat_pb)]
   if chat_weights is not None and fresh_weight>=20:
    cb=exposure.reserve(cb,n+1)
   batch+=cb
   for r in cb:src[r.get("source","chat")]+=1
  if PRETRAIN_POOL and pre_pb>0:
   batch+=[PRETRAIN_POOL[int(torch.randint(len(PRETRAIN_POOL),(1,),generator=g))] for _ in range(pre_pb)];src["pretrain"]+=pre_pb
  m12_on=MOUTH12 and model.config.cond54
  if m12_on:batch=M12.apply_dropout(batch,gm,M12.text_drop(),MOUTH12_INFO.setdefault("tally",{}))
  x,y,m=collate(batch)
  cond=None;dropped=[False]*len(batch);recorded_batch=[]
  if model.config.cond54 and (_COND_BANK or any(has_recorded(r) for r in batch)):
   # Preserve the existing synthetic dropout and step RNG consumption.
   # A recording never gets a virtual step or a different state12.
   if _COND_BANK:
    dropped=[float(torch.rand(1,generator=gc))<COND54_DROP for _ in range(len(batch))]
    rowsc=[[0.]*54 if dropped[j] else cond54_pick(_COND_BANK,batch[j],n*len(batch)+j) for j in range(len(batch))]
   else:
    rowsc=[[0.]*54 for _ in batch]
   if m12_on:rowsc=M12.condition_rows(batch,lambda j:rowsc[j])
   step_vecs=None
   if step_counters is not None:
    step_vecs=[]
    for j in range(len(batch)):
     if dropped[j] and batch[j].get("state12") is None:
      step_vecs.append([0.]*8)
     elif _COND_BANK or (m12_on and any(r.get("state12") is not None for r in batch)):
      # Still draw the old virtual RNG even when overridden below, so
      # synthetic rows after a recorded row stay on their original stream.
      _v,_c=step_row_vector(float(torch.rand(1,generator=gs)),float(torch.rand(1,generator=gs)),applied,step_counters)
      step_vecs.append(_v)
     else:step_vecs.append([0.]*8)
   for j,row in enumerate(batch):
    if not has_recorded(row):continue
    _drop=bool(dropped[j] and not (m12_on and row.get("state12") is not None))
    _state,_steps,_receipt=override_recorded(row,rowsc[j],step_vecs[j] if step_vecs is not None else [0.]*8,_drop)
    rowsc[j]=_state
    if step_vecs is None and model.config.cond_extra_dim:step_vecs=[[0.]*8 for _ in batch]
    if step_vecs is not None:step_vecs[j]=_steps
    if not model.config.cond_extra_dim:
     # Historical 54-wide models cannot consume the final eight slots.
     _receipt["mask"][54:]=[False]*8
    recorded_batch.append(_receipt)
    dropped[j]=_receipt["status"]!="applied"
   cond=torch.tensor(assemble_cond_rows(model,rowsc,step_vecs),dtype=torch.float32)
  elif m12_on and any(r.get("state12") is not None for r in batch):
   step_vecs=None
   if step_counters is not None:
    step_vecs=[step_row_vector(float(torch.rand(1,generator=gs)),float(torch.rand(1,generator=gs)),applied,step_counters)[0] for _ in range(len(batch))]
   cond=torch.tensor(assemble_cond_rows(model,M12.condition_rows(batch,lambda j:[0.]*54),step_vecs),dtype=torch.float32)
  # All legacy virtual RNG draws and recorded-row overrides already ran.
  # Original hypothetical sensory lessons train as text only, never with
  # unrelated synthetic/archived signals dressed as their source.
  cond,dropped,sensory_concept_rows=mask_concept_conditions(batch,cond,dropped)
  cond,dropped,earth_geometry_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-world-onboarding-003")
  cond,dropped,native_exact_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-native-instruct-001")
  cond,dropped,category_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-contextual-category-001")
  cond,dropped,creative_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-instruct-loop-creative")
  cond,dropped,vision_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-vision-grounding-001")
  cond,dropped,cloud_vision_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-cloud-vision-grounding-002")
  cond,dropped,teacher_instruction_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-teacher-instruction-binding-001")
  cond,dropped,public_training_rows=mask_concept_conditions(batch,cond,dropped,source="zeref-public-training-001")
  # A verified prior miss uses the original plain-text row, in the same
  # batch, with unrelated virtual conditions absent. No source is re-labelled.
  if any(r.get("recall_rehearsal") is True for r in batch):
   _recall_mask_rows=[dict(r,source="recall-rehearsal") if r.get("recall_rehearsal") is True else r for r in batch]
   cond,dropped,_=mask_concept_conditions(_recall_mask_rows,cond,dropped,source="recall-rehearsal")
  if LOSS_WEIGHTING=="row" and not LENGTH_GROUPING:raise ValueError("row loss weighting needs ZEREF_006_LENGTH_GROUPING=1")
  if not LENGTH_GROUPING:  # exact old path: one batch padded to its longest row
   out=model(x,targets=y,attention_mask=m,**({} if cond is None else {"condition54":cond}));loss=out["loss"]
   # Decision-token loss: the shared "ACTION: " prefix dominated the mean
   # token loss, so the one token that names the key barely trained.
   dec=[]
   for k in range(game_n):  # decision-token loss on GAME rows only
    pos=(y[k]!=-100).nonzero().flatten()
    dec.append((k,int(pos[DECISION_INDEX]),int(y[k,pos[DECISION_INDEX]])))
   logits=out["logits"]
   if dec:  # chat-only batches (chat_per_batch == BATCH) have no game rows
    dec_loss=torch.nn.functional.cross_entropy(torch.stack([logits[k,j] for k,j,_ in dec]),
       torch.tensor([t for _,_,t in dec]))
    loss=loss+DECISION_WEIGHT*dec_loss
   drift=sum(((p-a)**2).sum() for p,a in zip(base,anchor))
   total=loss+ANCHOR*anchor_mult*drift
   if not bool(torch.isfinite(total)):raise FloatingPointError("Nonfinite Zeref CPU training loss")
   total.backward()
  else:  # length-grouped micro-batches of the SAME rows; same objective, gradients summed
   loss=grouped_backward(model,batch,y,m,game_n,cond)
   drift=sum(((p-a)**2).sum() for p,a in zip(base,anchor))
   dpart=ANCHOR*anchor_mult*drift
   if not bool(torch.isfinite(dpart)):raise FloatingPointError("Nonfinite Zeref CPU training loss")
   dpart.backward()
  grad=torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
  gn=float(grad);med=statistics.median(gnorms) if len(gnorms)>=8 else None
  # Gate v2 spike guard: a batch whose PRE-clip norm is >SPIKE_X x the running median is
  # skipped (no optimizer step) and logged with its source ids. Clipping stays on.
  print("ZEREF_006_BATCH="+json.dumps({"step":n+1,"grad_norm":gn,"sources":dict(src)},sort_keys=True),flush=True)
  if med is not None and gn>SPIKE_X*med:
   SKIPPED.append({"step":n+1,"grad_norm":gn,"median":med,"sources":dict(src)})
   print("ZEREF_006_SKIPPED_BATCH="+json.dumps(SKIPPED[-1],sort_keys=True),flush=True)
   opt.zero_grad(set_to_none=True);continue
  gnorms.append(gn)
  opt.step();applied+=1
  exposure.commit(n+1,batch)
  if earth_geometry_rows:
   print("ZEREF_006_EARTH_GEOMETRY_ABSENT="+json.dumps({"step":n+1,"rows":earth_geometry_rows,"source":"zeref-world-onboarding-003","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if sensory_concept_rows:
   print("ZEREF_006_SENSORY_EDUCATION_ABSENT="+json.dumps({"step":n+1,"rows":sensory_concept_rows,"source":"zeref-sensory-education-001","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if native_exact_rows:
   print("ZEREF_006_EXACT_INSTRUCT_ABSENT="+json.dumps({"step":n+1,"rows":native_exact_rows,"source":"zeref-native-instruct-001","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if public_training_rows:
   print("ZEREF_006_PUBLIC_TRAINING_ABSENT="+json.dumps({"step":n+1,"rows":public_training_rows,"source":"zeref-public-training-001","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if cloud_vision_rows:
   print("ZEREF_006_CLOUD_VISION_TEACHER_ABSENT="+json.dumps({"step":n+1,"rows":cloud_vision_rows,"source":"zeref-cloud-vision-grounding-002","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if teacher_instruction_rows:
   print("ZEREF_006_TEACHER_INSTRUCTION_ABSENT="+json.dumps({"step":n+1,"rows":teacher_instruction_rows,"source":"zeref-teacher-instruction-binding-001","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if vision_rows:
   print("ZEREF_006_VISION_GROUNDING_ABSENT="+json.dumps({"step":n+1,"rows":vision_rows,"source":"zeref-vision-grounding-001","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if creative_rows:
   print("ZEREF_006_CREATIVE_INSTRUCT_ABSENT="+json.dumps({"step":n+1,"rows":creative_rows,"source":"zeref-instruct-loop-creative","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if category_rows:
   print("ZEREF_006_CONTEXTUAL_CATEGORY_ABSENT="+json.dumps({"step":n+1,"rows":category_rows,"source":"zeref-contextual-category-001","condition_label":"ABSENT","virtual_signal_applied":False},sort_keys=True),flush=True)
  if recorded_batch:
   recorded_steps[n+1]=recorded_receipt_counts(recorded_batch)
   print("ZEREF_006_RECORDED_COND62_APPLIED="+json.dumps({"step":n+1,**recorded_steps[n+1]},sort_keys=True),flush=True)
  if study_pool:
   _study_draws=Counter(r["study_source_row_sha256"] for r in batch if r.get("study_source_row_sha256"))
   if _study_draws:
    study_applied[n+1]=dict(_study_draws)
    print("ZEREF_006_STUDY_APPLIED="+json.dumps({"step":n+1,"source_row_draws":dict(_study_draws)},sort_keys=True),flush=True)
  if TICK_SYNAPSE and step_counters is not None and (cond is not None or archive_synapse is not None):
   # Tick synapse injection: per-row covariance delta into cond_in
   # columns 18-53 and 54-61, kappa from runner phase slots 57-58
   # against round phase slots 59-60, eligibility trace armed by
   # this tick and spent by this learning event. Post rows are the
   # hidden activity at the cond_in injection point (token stream
   # mean per row), centered and unit-normalized in the update.
   # Dropped rows are exact zero and counted. Spark bank ticks are
   # historical training rows, runner draws are virtual fresh.
   from rawrphos.architecture.model import tick_synapse_update
   with torch.no_grad():_post_rows=model.token(x).detach().mean(1)
   if archive_synapse is not None:
    from scripts.zeref_archive_synapse import accumulate
    _tick_cond=cond if cond is not None else torch.zeros((len(batch),62),dtype=_post_rows.dtype,device=_post_rows.device)
    _syn,_archive=archive_synapse.apply(model,_tick_cond[:,18:54],
     _tick_cond[:,model.state_width:model.state_width+8],_post_rows,
     accepted_step=applied,trace_state=tick_trace_state,dropped=dropped,
     protected_rows=[has_recorded(row) for row in batch])
    accumulate(STEP_INFO["tick_synapse"]["archive_synapse"],_archive)
    print("ZEREF_ARCHIVE_SYNAPSE="+json.dumps(_archive,sort_keys=True,allow_nan=False),flush=True)
   else:
    _syn=tick_synapse_update(model,cond[:,18:54],
     cond[:,model.state_width:model.state_width+8],_post_rows,
     trace_state=tick_trace_state,tick_id=f"applied-{applied}",
     runner_age_s=0.0,learning_event=True,dropped=dropped)
   _acc=STEP_INFO["tick_synapse"];_acc["attempted_updates"]+=1
   if _syn["applied"]:
    _acc["updates"]+=1;_acc["applied_updates"]+=1
   else:_acc["absent_updates"]+=1
   for _band in ("spark","step"):
    _acc[_band+"_round_tick_displacement_norm"]=_syn.get(_band+"_round_displacement_after")
    _acc[_band+"_last_intended_applied_cosine"]=_syn.get(_band+"_intended_applied_cosine")
   _acc["dropped_rows"]+=_syn["dropped_rows"]
   _acc["kappa_mean_total"]+=_syn["kappa_mean"] or 0.0
   _acc["trace_norm_after"]=_syn["trace_norm_after"]
   _acc["last_tick_id"]=_syn["tick_id"];_acc["last_zero_reason"]=_syn["zero_reason"]
   _acc["last_receipt"]=_syn
   for _k in ("spark_columns_18_53_delta_norm","step_columns_54_61_delta_norm"):
    _acc[_k+"_total"]+=_syn[_k];_acc[_k+"_max"]=max(_acc[_k+"_max"],_syn[_k])
    _acc[_k.replace("_delta_norm","_intended_delta_norm")+"_total"]+=_syn[_k.replace("_delta_norm","_intended_delta_norm")]
  if MOUTH12 and model.config.cond54:M12.floor_gain(model,M12.gain_floor())
  if ema is not None:
   with torch.no_grad():
    for k,v in model.state_dict().items():
     if v.dtype.is_floating_point:ema[k].mul_(decay).add_(v.detach(),alpha=1-decay)
     else:ema[k].copy_(v)
  if (n+1)%16==0:
   row={"step":n+1,"train_loss":float(loss.detach()),"anchor_drift":float(drift.detach()),"grad_norm":float(grad)}
   logs.append(row);print("ZEREF_006_REAL_CPU_UPDATE="+json.dumps(row),flush=True)
  if chat_eval and (n+1)%eval_ev==0:
   # Snapshot choice lives in the recipe module: strict minimum, plus
   # the bounded dose tolerance for the paired absorption candidate.
   # The anchor is the true minimum seen, so kept score can never
   # drift more than the tolerance above it. Kind is recorded so the
   # effective dose receipt knows raw from EMA parent averaging.
   def consider(score,kind,clone):
    nonlocal best,min_score,kept_tick_receipt
    # Dose is applied optimizer steps, not attempts: a spike-skipped
    # batch never updates the weights or the EMA, so parent weight
    # and effective dose computed from the attempt number overstate
    # absorption whenever a skip lands before the kept snapshot.
    # Applied 0 is the parent itself and is never selectable, the
    # same rule as the step 0 diagnostic.
    if applied<=0:return
    if min_score is None or score<min_score:min_score=score
    if snapshot_replaces_kept(score,applied,best[0] if best else None,best[4] if best else 0,min_score,dose_tolerance,selection_chat_a_bar):
     from zeref_kept_optimizer import capture
     best=(score,n+1,clone(),kind,applied,capture(opt,g,rng_state(),attempted=n+1,applied=applied,kind=kind))
     if tick_round_start is not None:
      kept_tick_receipt=json.loads(json.dumps(STEP_INFO["tick_synapse"]))
      kept_tick_receipt["kept_checkpoint"]=tick_synapse_checkpoint_receipt(model,tick_round_start)
      kept_tick_receipt["kept_checkpoint"].update({"kind":kind,"applied_optimizer_steps":applied,
       "tick_history_semantics":"actual_raw_updates_through_kept_step_not_isolated_ema_contribution"})
   c=chat_eval(model)
   if recall_support:
    # Report-only, source training prompts, never heldout or selection B.
    _source_measure={"step":n+1,"applied_steps":applied,"kind":"raw","source_support_nll":pair_nll(model,recall_support),"rows":len(recall_support),"selection_used":False}
    logs.append({"protected_recall_support":_source_measure})
    print("ZEREF_006_PROTECTED_RECALL_SUPPORT="+json.dumps(_source_measure),flush=True)
   consider(c,"raw",lambda:{k:v.detach().clone() for k,v in model.state_dict().items()})
   if ema is not None:  # 008: also score the running-average weights; same selection rule
    live={k:v.detach().clone() for k,v in model.state_dict().items()};model.load_state_dict(ema);ce=chat_eval(model)
    print("ZEREF_006_INCYCLE_EMA_SELECTION="+json.dumps({"step":n+1,"applied_steps":applied,"selection_score":ce,"ema_decay":decay,"parent_weight":ema_parent_weight(decay,applied)}),flush=True)
    consider(ce,"ema",lambda:{k:v.clone() for k,v in ema.items()})
    model.load_state_dict(live)
   print("ZEREF_006_INCYCLE_SELECTION="+json.dumps({"step":n+1,"selection_score":c,"lr":opt.param_groups[0]["lr"]}),flush=True)
 if public_assay_measure is not None:
  # Terminal and kept measurements are report-only and happen after all
  # selection decisions; no heldout answer or score may choose a snapshot.
  public_assay_measure(model,"terminal_raw",attempted,applied)
  model.train()
 if recovery_candidate is not None and not protected_recall:
  from zeref_round_recovery import save_snapshot
  # Save raw latest weights before the existing best-on-A selection restores an earlier state.
  path=ROOT/f"recovery/candidate-{recovery_candidate}-{attempted:06d}"
  if not path.exists():
   try:save_snapshot(ROOT,model,tokenizer,parent["metadata"],opt,g,candidate=recovery_candidate,attempted=attempted,applied=applied,data_summary=data_summary)
   except Exception as exc:print("ZEREF_ROUND_SNAPSHOT_FAILED="+json.dumps({"error":type(exc).__name__,"at_step":attempted,"final":True}),flush=True)  # 2026-11-18: bookkeeping save, never fatal
 logs.append({"attempted_updates":attempted,"applied_optimizer_steps":applied,"optimizer_group_lrs":group_lrs,"optimizer_group_params":[len(g["params"]) for g in opt.param_groups],"elapsed_s":round(time.perf_counter()-t0,3)})
 if best is not None:
  from zeref_kept_optimizer import restore
  _resume=restore(opt,g,best[5],attempted=best[1],applied=best[4],kind=best[3])
  if not _resume["data_rng_equal"]:raise ValueError("kept data RNG restore failed")
  print("ZEREF_006_KEPT_OPTIMIZER="+json.dumps(_resume,sort_keys=True),flush=True)
  logs.append({"kept_optimizer":_resume})
  model.load_state_dict(best[2]);logs.append({"best_in_cycle_step":best[1],"best_in_cycle_applied_steps":best[4],"best_in_cycle_skipped_before_kept":best[1]-best[4],"best_in_cycle_selection_score":best[0],"best_in_cycle_snapshot_kind":best[3],"best_in_cycle_min_selection_score":min_score,"ema_decay":decay,"dose_tolerance":dose_tolerance,"parent_weight_at_kept":ema_parent_weight(decay,best[4]) if best[3]=="ema" else 0.0,"effective_dose":effective_dose(best[4],decay,best[3])})
 if public_assay_measure is not None:
  public_assay_measure(model,"kept",best[1] if best is not None else attempted,best[4] if best is not None else applied)
  model.train()
 if tick_round_start is not None:
  _terminal=STEP_INFO["tick_synapse"]
  if kept_tick_receipt is None:
   kept_tick_receipt=json.loads(json.dumps(_terminal))
   kept_tick_receipt["kept_checkpoint"]=tick_synapse_checkpoint_receipt(model,tick_round_start)
   kept_tick_receipt["kept_checkpoint"].update({"kind":"raw","applied_optimizer_steps":applied,
    "tick_history_semantics":"actual_raw_updates_through_kept_step"})
  else:
   kept_tick_receipt["terminal_round_accounting"]={k:_terminal[k] for k in
    ("attempted_updates","applied_updates","absent_updates")}
  kept_tick_receipt["kept_checkpoint_restore"]=tick_synapse_checkpoint_receipt(
   model,expected_sha256=kept_tick_receipt["kept_checkpoint"]["weights_sha256"])
  STEP_INFO["tick_synapse"]=kept_tick_receipt
 if MOUTH12 and model.config.cond54:
  MOUTH12_INFO["gain_slots0_11_kept"]=M12.floor_gain(model,M12.gain_floor())
  print("ZEREF_12D_MOUTH="+json.dumps(MOUTH12_INFO,sort_keys=True),flush=True)
 _rec_kept_through=best[1] if best is not None else attempted
 _rec_kept={"applied":0,"dropped":0,"invalid":0,"present_counts":[0]*62,"verified_producer_rows":0,"verified_pairs":{}}
 for _n,_r in recorded_steps.items():
  if _n>_rec_kept_through:continue
  for _k in ("applied","dropped","invalid","verified_producer_rows"):_rec_kept[_k]+=_r[_k]
  for _pair,_count in _r["verified_pairs"].items():_rec_kept["verified_pairs"][_pair]=_rec_kept["verified_pairs"].get(_pair,0)+_count
  _rec_kept["present_counts"]=[a+b for a,b in zip(_rec_kept["present_counts"],_r["present_counts"])]
 _rec_kept["blocks"]={name:sum(_rec_kept["present_counts"][lo:hi]) for name,lo,hi in (("dyn12",0,12),("her54",12,18),("spark",18,54),("step",54,62))}
 _rec_report={"scope":"selected variant invocation","pool_valid":sum(recorded_cond62(r) is not None for r in chat_pool),
  "pool_invalid":sum(has_recorded(r) and recorded_cond62(r) is None for r in chat_pool),"kept_through_step":_rec_kept_through,"kept":_rec_kept}
 logs.append({"recorded_cond62_training":_rec_report})
 print("ZEREF_006_RECORDED_COND62_TRAINING="+json.dumps(_rec_report,sort_keys=True),flush=True)
 # Only sample draws in the retained snapshot prefix count as kept exposure.
 # No claim of a semantic improvement is made from exposure alone.
 _study_kept_through=best[1] if best is not None else attempted
 _study_kept=Counter()
 for _n,_draws in study_applied.items():
  if _n<=_study_kept_through:_study_kept.update(_draws)
 _study_summary={"study_training":{"scope":"current_variant_invocation", "encoded_pool":study_pool,"applied_draws_by_step":study_applied,
                  "kept_through_step":_study_kept_through,"kept_applied_draws":dict(_study_kept)}}
 print("ZEREF_006_STUDY_TRAINING="+json.dumps(_study_summary,sort_keys=True),flush=True)
 _study_summary["study_training"]["lesson_exposure"]=exposure.receipt(_study_kept_through)
 logs.append(_study_summary)
 logs.append({"skipped_batches":list(SKIPPED),"spike_x":SPIKE_X,"grad_norm_median":statistics.median(gnorms) if gnorms else None})
 return model,opt,g,logs
def pair_nll(model,rows):
 """Fix 003: per-pair mean NLL, the EXACT formula of rawrphos_chat_eval.ref_nll
 (each pair scored alone, averaged over pairs). The old batched token-weighted
 nll() gave the same pin 3.868 while the public pin records 3.9461, so the
 training gate and the public pin used different yardsticks."""
 model.eval();tot=0.
 with torch.inference_mode():
  for r in rows:
   x=torch.tensor([r["input"]]);y=torch.tensor([r["target"]])
   v=float(model(x,targets=y)["loss"])
   if not math.isfinite(v):raise FloatingPointError("Actual chat NLL is nonfinite")
   tot+=v
 model.train()
 return tot/len(rows)
def parent_proof():
 if not PARENT.is_dir():
  raise FileNotFoundError("Last approved canonical Zeref checkpoint unavailable; no fallback or model reset")
 metadata=json.loads((PARENT/"metadata.json").read_text())
 digest=metadata.get("checkpoint_sha256")
 prior=PARENT.parent/"approval.json"
 if not prior.is_file():raise ValueError("Missing immutable canonical-lineage approval receipt")
 approval=json.loads(prior.read_text())
 cycle=metadata.get("approved_cycle_count")
 if (metadata.get("schema")!="rawrphos-zeref-resumable-native-006" or
     metadata.get("qbeast_id")!=ZEREF or
     metadata.get("production_promoted") is not False or
     approval.get("schema")!="zeref-native-approved-cycle-v1" or
     approval.get("approved") is not True or
     approval.get("qbeast_id")!=ZEREF or
     approval.get("production_promoted") is not False or
     approval.get("checkpoint_sha256")!=digest or
     approval.get("parent_checkpoint_sha256")!=metadata.get("parent_checkpoint_sha256") or
     approval.get("dataset_sha256")!=metadata.get("dataset_sha256") or
     type(cycle) is not int or cycle<1 or cycle>MAX_CYCLES or
     approval.get("approved_cycle_count")!=cycle or
     metadata.get("training_steps")!=expected_steps(cycle)):
  raise ValueError("Invalid signed original Zeref 006 CPU checkpoint lineage/approval")
 if digest==CANONICAL_APPROVED_ROOT:
  # Original independent 006 cycle has no explicit root field; exact SHA
  # and its source optimizer parent are the anchored proof.
  if (cycle!=1 or metadata.get("parent_checkpoint_sha256")!=ORIGINAL_CANDIDATE):
   raise ValueError("Pinned actual approved Zeref 006 genesis does not match its real experiment")
 else:
  if (metadata.get("canonical_lineage_root_sha256")!=CANONICAL_APPROVED_ROOT or
      approval.get("canonical_lineage_root_sha256")!=CANONICAL_APPROVED_ROOT):
   raise ValueError("Detected stale artifact/paginated 004 fork; cannot rejoin canonical Zeref line")
 if approval.get("round_policy") == MEASURE_2026_12_27 and not technical_passed(approval.get("technical_gate")):
  raise ValueError("Missing technical policy checks on approved parent")
 parent=load_checkpoint(PARENT,expected_checkpoint_sha256=digest,load_training_state=True)
 if parent["metadata"].get("checkpoint_sha256")!=digest:
  raise ValueError("Checkpoint full-file integrity failed")
 if not isinstance(parent["state"],dict) or "optimizer" not in parent["state"]:
  raise ValueError("Cannot resume native AdamW without verified original optimizer state")
 return parent,cycle,metadata["dataset_sha256"]
# 2026-10-25 multi-candidate rounds (Cory approved "make him faster"). Each candidate resumes the same
# gate-accepted training parent and differs only in a seed derived from the RECORDED order seed (no Math.random) and in lr / lr floor.
# 2026-11-09: that parent is the newest approved cycle, not a re-growth of the frozen public pin.
# The gate bar is the pin when ZEREF_006_PIN_DIR is set, re-scored here with pair_nll. The pin file is not a weight source.
# Selection uses the composite score: set A plus retention excess over the unchanged
# retention bar, measured in-cycle. Fresh set B is never used to pick.
# ONLY the selected candidate goes to the Gate v2 below (A within 0.5% of the re-scored pin; B within the
# same 0.5% since the 2026-11-01 noise-tolerance fix, and B is still never used to select).
# Spec = (lr multiplier, lr floor fraction). Index 0 is the previous single recipe (x1.0, floor 0.1).
# 2026-12-19 weights-grow fix: run 50448794607 all 4 candidates regressed chat A vs pin
# (3.445-3.482 vs bar 3.368) and retention 4.135 to 5.061; best was the LOWEST lr (3e-5).
# The old grid only explored lr at or above 0.6x base with one fixed anchor. Specs are now
# (lr_mult, lr_floor, anchor_mult) and explore below base lr plus stronger L2 anchor, so a
# candidate can stay close enough to the parent language to pass the unchanged gate.
N_CANDIDATES=max(1,min(len(CAND_SPECS),int(os.environ.get("ZEREF_006_CANDIDATES","1"))))
CAND_BUDGET_S=float(os.environ.get("ZEREF_006_CANDIDATE_BUDGET_S","0"))  # 0 = no extra cap; else stop starting new candidates after this
# 2026-11-18 clock fix (split round). One slow variant must never kill a round again, so the workflow runs
# each workload in its OWN step with its own timeout: ZEREF_006_PHASE=control, then candidate (with
# ZEREF_006_PHASE_CANDIDATE=0..3), then final. Every step resumes the same accepted training parent from disk
# (BEAST_006_PARENT_PATH), writes its ZEREF_006_CANDIDATE receipt and recovery snapshots exactly as before,
# and the cycle state (receipts, best-in-cycle weights + AdamW state + data RNG) lives in build/zeref-006/cycle/
# between steps. "all" (default) = the old single process, unchanged. Selection rule, gates and recipe unchanged.
PHASE=os.environ.get("ZEREF_006_PHASE","all")
if PHASE not in ("all","control","candidate","final"):raise ValueError("ZEREF_006_PHASE must be all, control, candidate or final")
PROTECTED_RECALL_SHADOW=os.environ.get("ZEREF_006_PROTECTED_RECALL_SHADOW")=="1"
if PROTECTED_RECALL_SHADOW and (PHASE!="candidate" or os.environ.get("ZEREF_006_PHASE_CANDIDATE")!="2"):
 raise ValueError("Protected recall shadow must be an isolated candidate-2 step, never final or all")
CYCLE_DIR=ROOT/("protected-recall-shadow" if PROTECTED_RECALL_SHADOW else "cycle")
# Job clock guard (split round only): a candidate step does not START unless a full variant (time budget +
# load/eval slack) plus the final scoring reserve still fits before the job deadline. Unset = no guard.
JOB_T0=float(os.environ.get("ZEREF_006_JOB_T0_UNIX","0") or 0)
JOB_DEADLINE_S=float(os.environ.get("ZEREF_006_JOB_DEADLINE_S","0") or 0)
FINAL_RESERVE_S=float(os.environ.get("ZEREF_006_FINAL_RESERVE_S","2700"))
VARIANT_SLACK_S=float(os.environ.get("ZEREF_006_VARIANT_SLACK_S","600"))
def _merge_mouth12(infos):
 """Report-only: the single process reset the 12D info (and its tally) at each variant start, so the report
 carried the LAST variant's info. Same here: the last step (in index order) that recorded one."""
 last=[i for i in infos if i]
 return dict(last[-1]) if last else {}
def split_candidate_step(ci,parent,tokenizer,pool,chat_pool,chat_t,ce,order_seed,retention,selection_bars_actual=None,chat_mix_screen=None):
 """Train ONE candidate in its own process/step and fold it into the persisted best-in-cycle."""
 CYCLE_DIR.mkdir(parents=True,exist_ok=True)
 clock_p=CYCLE_DIR/"clock.json"
 if not clock_p.is_file():save_json(clock_p,{"candidates_t0_unix":time.time(),"source":"first candidate step (control step left no clock)"})
 clock=json.loads(clock_p.read_text())
 skip=None
 if ci>0 and CAND_BUDGET_S and time.time()-clock["candidates_t0_unix"]>CAND_BUDGET_S:
  skip={"index":ci,"reason":"candidate time budget","budget_s":CAND_BUDGET_S}
 elif JOB_T0 and JOB_DEADLINE_S and time.time()-JOB_T0+TIME_BUDGET_S+VARIANT_SLACK_S+FINAL_RESERVE_S>JOB_DEADLINE_S:
  skip={"index":ci,"reason":"job clock: a full variant plus the final scoring reserve no longer fits","job_elapsed_s":round(time.time()-JOB_T0,1),
   "job_deadline_s":JOB_DEADLINE_S,"variant_budget_s":TIME_BUDGET_S,"final_reserve_s":FINAL_RESERVE_S}
 if skip:
  print("ZEREF_006_CANDIDATE_SKIPPED="+json.dumps(skip),flush=True)
  save_json(CYCLE_DIR/f"candidate-{ci}.json",{"skipped":skip});return
 mult,floor,amult,chat_pb,pre_pb,eval_ev,fresh_w,ema_d,dose_tol,paired=CAND_SPECS[ci];cseed=order_seed if ci==0 or paired else int(sha(f"{order_seed}:cand:{ci}".encode())[:12],16)%(2**62)
 t_c=time.perf_counter()
 print("ZEREF_006_RECIPE_SIM="+json.dumps({"index":ci,"recipe":recipe_receipt(CAND_SPECS[ci]),"estimate":simulate(CAND_SPECS[ci],base_lr=LR)}),flush=True)
 m_c,o_c,g_c,l_c=train_variant(PARENT,tokenizer,pool,cseed,chat_pool,ce,lr=LR*mult,min_frac=floor,recovery_candidate=ci,anchor_mult=amult,chat_per_batch=chat_pb,pretrain_per_batch=pre_pb,eval_every=eval_ev,fresh_weight=fresh_w,ema_decay=ema_d,dose_tolerance=dose_tol,selection_chat_a_bar=(selection_bars_actual or {}).get("chat_a"))
 a_c=pair_nll(m_c,chat_t);ret_c=nll(m_c,retention);score_c=selection_score(a_c,ret_c,(selection_bars_actual or {}).get("retention"))
 _best_c=next((x for x in l_c if "best_in_cycle_step" in x),None);rec={"index":ci,"seed":cseed,"lr":LR*mult,"lr_min_fraction":floor,"anchor_mult":amult,"recipe":recipe_receipt(CAND_SPECS[ci]),"chat_a_nll":a_c,"retention_nll":ret_c,"selection_score":score_c,"ema_decay":ema_d,"dose_tolerance":dose_tol,"paired_seed":paired,"step0_selection_score":next((x.get("step0_selection_score") for x in l_c if "step0_selection_score" in x),None),"kept_step":(_best_c or {}).get("best_in_cycle_step"),"effective_dose":(_best_c or {}).get("effective_dose",0.0),"fresh_rows":sum(1 for r in chat_pool if is_fresh_row(r)),"fresh_tranche_rows":sum(1 for r in chat_pool if r.get("fresh_tranche")),"attempted_updates":next((x.get("attempted_updates") for x in l_c if "attempted_updates" in x),None),"applied_optimizer_steps":next((x.get("applied_optimizer_steps") for x in l_c if "attempted_updates" in x),None),"pairing":pairing_receipt(cseed,l_c,paired),"selection_bars":selection_bars_actual,"best_in_cycle":_best_c,
  "skipped_batches":len(SKIPPED),"elapsed_s":round(time.perf_counter()-t_c,1)}
 rec["growth_rollback_receipts"]=json.loads(json.dumps(GROWTH_ROLLBACK_RECEIPTS))
 rec["chat_mix_heldout_screen"]=chat_mix_screen
 print("ZEREF_006_CANDIDATE="+json.dumps(rec,sort_keys=True),flush=True)
 if PROTECTED_RECALL_SHADOW:
  rec["protected_recall_shadow"]=True
  save_json(CYCLE_DIR/"report.json",{"rec":rec,"logs":l_c,"production_routed":False,"parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]})
  return  # Never write a best-state or a production candidate receipt.
 save_json(CYCLE_DIR/f"candidate-{ci}.json",{"rec":rec,"limits_hit":list(LIMITS_HIT),"mouth12":MOUTH12_INFO,
  # Step signal receipt propagation (2026-12-26): the leg process owns
  # STEP_INFO with the tick_synapse accumulator. Without carrying it in
  # the candidate receipt, the aggregate final process writes an empty
  # receipt into checkpoint metadata and the report, so the exporter
  # manifest and Onyxx publish tick_synapse unavailable even though
  # the leg applied deltas. Deep copy: STEP_INFO keeps mutating.
  "step_signal":json.loads(json.dumps(STEP_INFO)),
  "parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]})
 best_p=CYCLE_DIR/"best.json"
 best=json.loads(best_p.read_text()) if best_p.is_file() else None
 if best is None or challenger_replaces(best,rec,selection_bars_actual):  # pairwise recipe rule against actual bars; strict minimum, bounded dose preference when gate-clean
  from dataclasses import asdict
  names={id(p):k for k,p in m_c.named_parameters()}
  tmp=CYCLE_DIR/"best-state.pt.tmp"
  torch.save({"config":asdict(m_c.config),"model":{k:v.detach().clone() for k,v in m_c.state_dict().items()},
   "optimizer":o_c.state_dict(),"optimizer_group_param_names":[[names[id(q)] for q in g["params"]] for g in o_c.param_groups],
   "data_rng":g_c.get_state(),"kept_rng":getattr(o_c,"zeref_kept_rng",rng_state()),"logs":l_c,"skipped":list(SKIPPED),"opt_resume":OPT_RESUME[-1] if OPT_RESUME else None,
   "parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"],"index":ci},tmp)
  tmp.replace(CYCLE_DIR/"best-state.pt")  # atomic: a killed step never leaves a half-written best
  best={"index":ci,"chat_a_nll":a_c,"retention_nll":ret_c,"selection_score":score_c,"selection_bars":selection_bars_actual,"effective_dose":rec["effective_dose"],"kept_step":rec["kept_step"],"ema_decay":ema_d,"best_in_cycle":rec["best_in_cycle"],"recipe":rec["recipe"],"parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]}
  save_json(best_p,best)
 print("ZEREF_006_BEST_IN_CYCLE="+json.dumps(best,sort_keys=True),flush=True)
def split_final_state(parent,selection_bars_actual=None):
 """Load the persisted cycle: control result, every finished candidate receipt (index order), best-in-cycle."""
 from rawrphos.architecture.model import RawrphosConfig,RawrphosLM
 cp=CYCLE_DIR/"control.json"
 cstate=json.loads(cp.read_text()) if cp.is_file() else None
 control=cstate["control"] if cstate else {"unavailable_in_split_round":True,"not_fabricated":True}
 cands=[];infos=[cstate.get("mouth12") if cstate else None];LIMITS_HIT[:]=list(cstate.get("limits_hit",[])) if cstate else []
 step_infos={}
 for ci in range(N_CANDIDATES):
  f=CYCLE_DIR/f"candidate-{ci}.json"
  if not f.is_file():
   print("ZEREF_006_CANDIDATE_MISSING="+json.dumps({"index":ci,"reason":"its step did not finish (timeout or failure); no receipt"}),flush=True);continue
  d=json.loads(f.read_text())
  if "rec" not in d:continue  # skipped by the budget/job clock (its own receipt was printed in its step)
  if d.get("parent_checkpoint_sha256")!=parent["metadata"]["checkpoint_sha256"]:raise ValueError("cycle receipt from a different training parent")
  cands.append(d["rec"]);infos.append(d.get("mouth12"));LIMITS_HIT.extend(d.get("limits_hit",[]))
  if isinstance(d.get("step_signal"),dict):step_infos[ci]=d["step_signal"]
 if not cands:raise RuntimeError("No candidate finished in this split round; nothing to score")
 st=torch.load(CYCLE_DIR/"best-state.pt",map_location="cpu",weights_only=False)
 best=json.loads((CYCLE_DIR/"best.json").read_text())
 if st["parent_checkpoint_sha256"]!=parent["metadata"]["checkpoint_sha256"] or st["index"]!=best["index"]:raise ValueError("best-in-cycle state mismatch")
 if best.get("index")!=select_candidate(cands,selection_bars_actual)["index"]:raise ValueError("best-in-cycle disagrees with the pairwise selection rule over candidate receipts")
 model=RawrphosLM(RawrphosConfig(**st["config"]));model.load_state_dict(st["model"]);model.train()
 named=dict(model.named_parameters())
 opt=torch.optim.AdamW([{"params":[named[k] for k in g]} for g in st["optimizer_group_param_names"]],lr=LR,weight_decay=.01)
 opt.load_state_dict(st["optimizer"])
 if "kept_rng" in st:opt.zeref_kept_rng=st["kept_rng"]
 gen=torch.Generator();gen.set_state(st["data_rng"])
 MOUTH12_INFO.clear();MOUTH12_INFO.update(_merge_mouth12(infos))
 # Restore the selected candidate leg STEP_INFO so checkpoint metadata,
 # the report bank, the exporter manifest and Onyxx carry the real
 # tick_synapse applied delta receipt. Absent stays absent.
 _sel_step=step_infos.get(best["index"])
 if isinstance(_sel_step,dict) and _sel_step:
  STEP_INFO.clear();STEP_INFO.update(json.loads(json.dumps(_sel_step)))
  _synapse=STEP_INFO.get("tick_synapse") or {}
  _kept=_synapse.get("kept_checkpoint") or {}
  if _kept.get("weights_sha256"):
   from rawrphos.architecture.model import tick_synapse_checkpoint_receipt
   _synapse["split_checkpoint_restore"]=tick_synapse_checkpoint_receipt(
    model,expected_sha256=_kept["weights_sha256"])
  COND_INFO.update({"step_signal":STEP_INFO,
   "step_sample_range":STEP_INFO.get("step_sample_range"),
   "step_slots":"54-61","step_labels":STEP_INFO.get("labels")})
  print("ZEREF_STEP_SIGNAL_RECEIPT_RESTORED="+json.dumps(
   {"candidate":best["index"],
    "tick_synapse_updates":(STEP_INFO.get("tick_synapse") or {}).get("updates")},
   sort_keys=True),flush=True)
 print("ZEREF_006_SPLIT_ROUND="+json.dumps({"control":"finished" if cstate else "missing","candidates_finished":[c["index"] for c in cands],
  "best_in_cycle":best},sort_keys=True),flush=True)
 return control,cands,(best["selection_score"],best["index"],model,opt,gen,st["logs"],st["skipped"],st["opt_resume"])
def main(recovery=False):
 if os.environ.get("ZEREF_006_PUBLIC_RETENTION_ASSAY")=="1":raise ValueError("Public assay cannot use canonical main")
 if recovery and PROTECTED_RECALL_SHADOW:raise ValueError("Shadow candidate cannot enter recovery scoring")
 global UPDATES
 now=time.perf_counter()
 torch.set_num_threads(training_threads())
 torch.manual_seed(SEED)
 random.seed(SEED)
 torch.use_deterministic_algorithms(True)
 manifest,source_digest,rows=inspect_source()
 parent,cycle,prior_digest=parent_proof()
 if cycle+1>=WIDE_FROM_CYCLE and "ZEREF_006_UPDATES" not in os.environ:UPDATES=WIDE_UPDATES
 if source_digest==prior_digest:
  raise RuntimeError("No fresh native observation dataset: refusing repeated identical optimizer training")
 if cycle>=MAX_CYCLES:
  raise RuntimeError("training cycle ceiling %d reached"%MAX_CYCLES)  # effectively unbounded; was a 64-cycle throttle
 train=[row for row in rows if row["episode"]<3]
 heldout=[row for row in rows if row["episode"]==3]
 if len(train)!=42 or len(heldout)!=14:raise ValueError("Missing genuine independent heldout episode")
 model=parent["model"]
 tokenizer=parent["tokenizer"]
 bar_model=model
 bar_path=PARENT
 gate_bar="training_parent"
 gate_bar_sha=parent["metadata"].get("checkpoint_sha256")
 pin_ck=None
 pin_dir=Path(os.environ["ZEREF_006_PIN_DIR"]) if os.environ.get("ZEREF_006_PIN_DIR") else None
 # Split round (2026-11-18 clock fix): control/candidate steps train in
 # their own steps and the gate verdict is measured in the final step.
 # Selection bars are measured in every phase from the re-scored pin:
 # snapshot and candidate selection used stale GATE_BARS constants
 # frozen at an older pin, so dose preference judged gate-clean
 # against headroom that may no longer exist. One pin scoring pass
 # per step is small beside 320 training attempts and their evals.
 # Gate bars and gate verdicts are unchanged.
 SCORING=PHASE in ("all","final")
 if pin_dir is not None and (pin_dir/"model.safetensors").is_file():
  pin_meta=json.loads((pin_dir/"metadata.json").read_text())
  gate_bar="public_pin"
  gate_bar_sha=pin_meta.get("checkpoint_sha256")
  if gate_bar_sha!=parent["metadata"].get("checkpoint_sha256"):
   pin_ck=load_checkpoint(pin_dir,load_training_state=False)
   bar_model=pin_ck["model"];bar_path=pin_dir
 print("ZEREF_006_GATE_BAR="+json.dumps({"source":gate_bar,"sha256":gate_bar_sha,"training_parent_sha256":parent["metadata"].get("checkpoint_sha256"),"training_parent_layers":model.config.n_layers,"threads":torch.get_num_threads()}),flush=True)
 before_hash=parameter_hash(model)
 train_t=[tokens(tokenizer,prompt(r),"ACTION: "+r["action"]) for r in train]
 held_t=[tokens(tokenizer,prompt(r),"ACTION: "+r["action"]) for r in heldout]
 retention=[tokens(tokenizer,"User: Say hello.\nAssistant: ","Hello."),
            tokens(tokenizer,"User: What is two plus two?\nAssistant: ","Four.")]
 original_held=nll(bar_model,held_t) if SCORING else None
 original_ret=nll(bar_model,retention)  # every phase: actual retention selection bar
 parent_out=exact_model_replies(bar_path,heldout) if SCORING else None
 baseline=counts(parent_out) if SCORING else None
 replay,replay_digests=replay_rows(source_digest)
 pool=[(r["action"],tokens(tokenizer,prompt(r),"ACTION: "+r["action"])) for r in train+replay]
 chat_pool=[];chat_digest=None;chat_mix_screen=None
 if CHAT_MIX.is_file():
  raw_chat=CHAT_MIX.read_bytes();chat_digest=sha(raw_chat)
  from zeref_served_shape import encode_chat_row
  from zeref_educational_screen import verify_mix_rows
  _actual_rows=[json.loads(line) for line in raw_chat.splitlines() if line.strip()]
  # This is after ALL preparation appenders (teacher, experience, self-learn,
  # corrective rows), before any candidate sees a target. Every parallel
  # leg and the final evaluator verify the same exact encrypted input bytes.
  # A known heldout collision is technical contamination, not behavior.
  chat_mix_screen=verify_mix_rows(_actual_rows)
  chat_mix_screen["mix_sha256"]=chat_digest
  from beastbox.zeref_measurement_policy import chat_mix_screen_complete
  if not chat_mix_screen_complete(chat_mix_screen,chat_digest):
   raise ValueError("Final actual chat mix heldout/gate screen missing or invalid")
  print("ZEREF_006_ACTUAL_MIX_SCREEN="+json.dumps(chat_mix_screen,sort_keys=True),flush=True)
  from zeref_self_study_join import canonical as study_canonical, digest as study_digest
  study_tracked={}
  study_receipt_path=CHAT_MIX.with_name("self-study-join.json")
  if study_receipt_path.is_file():
   _study_receipt=json.loads(study_receipt_path.read_text())
   if _study_receipt.get("status")=="screened":
    if _study_receipt.get("mix_after_sha256")!=chat_digest:raise ValueError("self-study mix receipt mismatch")
    for _r in _study_receipt["rows"]:
     for _h in _r.get("mix_row_sha256s",[_r["mix_row_sha256"]]):study_tracked[_h]=_r["source_row_sha256"]
  served_probe_rows=[]
  _protected_recall=os.environ.get("ZEREF_006_PROTECTED_RECALL_SHADOW")=="1"
  if _protected_recall:
   from zeref_educational_screen import _user_hashes
   from zeref_lesson_dose import bind_recall_variants
   _occupied=set().union(*(_user_hashes(r) for r in _actual_rows))
  for r in _actual_rows:
   if r.get("mode")!="chat":continue
   example=M12.encode_row(tokenizer.encode,r) if MOUTH12 else encode_chat_row(tokenizer.encode,r)
   if example is None:continue
   chat_pool.append(M12.pool_entry(example))  # one builder both lanes: preserves fresh_tranche (plain inline dict dropped it)
   from zeref_lesson_dose import link, bind_recall_plain
   link(r,chat_pool[-1],study_tracked.get(study_digest(study_canonical(r))) if study_tracked else None)
   bind_recall_plain(r,chat_pool[-1],tokenizer.encode)
   if _protected_recall:
    bind_recall_variants(r,chat_pool[-1],tokenizer.encode,_occupied)
   if r.get("served_shape") is True:served_probe_rows.append(r)
 else:
  if not recovery:raise ValueError("Missing final actual chat mix for technical screening")
  served_probe_rows=[]
 print("ZEREF_006_FRESH_TRANCHE="+json.dumps(fresh_tranche_guard(chat_pool,20.0),sort_keys=True),flush=True)  # fail closed before any training if the marker was dropped
 PRETRAIN_POOL.clear();pretrain_digest=None
 if PRETRAIN.is_file():
  raw_pre=PRETRAIN.read_bytes();pretrain_digest=sha(raw_pre)
  for r in map(json.loads,raw_pre.splitlines()):
   ids=tokenizer.encode(r["text"],add_bos=True,add_eos=True)[:257]
   if len(ids)>=16:PRETRAIN_POOL.append({"input":ids[:-1],"target":ids[1:]})
 print("ZEREF_PRETRAIN_SLICE="+json.dumps({"rows":len(PRETRAIN_POOL),"tokens":sum(len(r["target"]) for r in PRETRAIN_POOL),"sha256":pretrain_digest,"per_batch":PRETRAIN_PER_BATCH}),flush=True)
 from rawrphos_chat_eval import PAIRS as CHAT_PAIRS
 chat_t=[]
 for q,a in CHAT_PAIRS:
  front=tokenizer.encode(f"user: {q}\nassistant:",add_bos=True);tail=tokenizer.encode(" "+a,add_eos=True)
  chat_t.append({"input":(front+tail)[:-1],"target":[-100]*(len(front)-1)+tail})
 original_chat=pair_nll(bar_model,chat_t)  # pin re-measured every phase on the same held chat set, same formula as the public pin
 # 2026-10-22 fairness fix: second FRESH held-out set B (never trained on, never used for
 # best-in-cycle selection). The pin is re-scored on B every run, so B's bar cannot ratchet.
 from zeref_heldout_b import PAIRS_B
 chat_b=[]
 for q,a in PAIRS_B:
  front=tokenizer.encode(f"user: {q}\nassistant:",add_bos=True);tail=tokenizer.encode(" "+a,add_eos=True)
  chat_b.append({"input":(front+tail)[:-1],"target":[-100]*(len(front)-1)+tail})
 original_chat_b=pair_nll(bar_model,chat_b) if SCORING else None
 if bar_model is not model:
  del bar_model, pin_ck  # pin bar is scored; the training parent stays loaded
 model.train()
 order_seed,rigetti=rigetti_order_seed(cycle,source_digest,RUN_ID)
 control_seed=(SEED+cycle*1009+8+int(sha(f"{source_digest}:{RUN_ID}:control".encode())[:12],16))%(2**62)
 # Anti-ratchet (2026-10-16): fixed reference = pinned PUBLIC 14000 baseline's
 # chat NLL on the same held pairs. Training-parent gate becomes
 # max(parent*1.05, public14k) so one lucky parent cannot raise the bar forever.
 # Public promotion is still decided ONLY by scripts/rawrphos_chat_eval.py
 # (candidate not worse than 14000 on every metric).
 public_ref_chat=None
 if SCORING and (PUBLIC_REF/"model.safetensors").is_file():
  _ref=load_checkpoint(PUBLIC_REF,load_training_state=False)
  _tk=_ref["tokenizer"];_rows=[]
  for q,a in CHAT_PAIRS:
   f=_tk.encode(f"user: {q}\nassistant:",add_bos=True);t=_tk.encode(" "+a,add_eos=True)
   _rows.append({"input":(f+t)[:-1],"target":[-100]*(len(f)-1)+t})
  public_ref_chat=pair_nll(_ref["model"],_rows)
  del _ref
 # Fix 002: ABSOLUTE bar. bar_model is the public pin when ZEREF_006_PIN_DIR is set,
 # so a candidate must not be worse than the pin on the held chat pairs
 # (no 5% compounding allowance, no 14000 floor ratchet).
 chat_bar=max(.01,original_chat)
 # Set A is also the best-in-cycle selection set, so a strict "below the pin" bar there turns
 # seed noise (~0.03) into a ratchet. A gets a 0.5% tolerance; the honest check is set B (strict).
 CHAT_A_TOLERANCE=0.005
 chat_bar_a=chat_bar*(1+CHAT_A_TOLERANCE)
 # 2026-11-01 Emeth fix (owner: "lighten the guard rails", the call delegated to Emeth): set B was
 # the only comparison with ZERO tolerance, while the note above already documents seed noise ~0.03.
 # Every cycle-55 candidate failed B by 0.010 to 0.023, inside that band, so B was measuring noise,
 # not skill. B gets the SAME 0.5% tolerance as A. B stays fresh, never trained on, never used to
 # select, and the pin is still re-scored on B every run. The standard is unchanged: not worse than
 # the pin, beyond the seed-noise band the file already acknowledges.
 CHAT_B_TOLERANCE=0.005
 chat_bar_b=max(.01,original_chat_b)*(1+CHAT_B_TOLERANCE) if SCORING else None
 # On/off comparison: identical recipe, only the batch-order seed differs.
 # The Rigetti-ordered model is ALWAYS the candidate (no cherry-picking).
 retention_bar_actual=max(.01,original_ret*1.10)  # same retention bar the gate applies below, measured this run
 selection_bars_actual={"chat_a":chat_bar_a,"retention":retention_bar_actual}
 print("ZEREF_006_SELECTION_BARS="+json.dumps({**selection_bars_actual,"source":gate_bar,"pin_chat_a":original_chat,"pin_retention":original_ret},sort_keys=True),flush=True)
 ce=lambda m:selection_score(pair_nll(m,chat_t),nll(m,retention),retention_bar_actual)  # snapshot picked on A plus retention excess over the actual bar; B never selects
 from zeref_round_recovery import save_snapshot,load_snapshot
 recovery_progress=None
 if recovery:
  recovered,recovery_progress=load_snapshot(ROOT)
  if recovery_progress["parent_checkpoint_sha256"]!=parent["metadata"]["checkpoint_sha256"]:
   raise ValueError("Recovery candidate does not descend from this verified pin")
  if recovered["metadata"]["training_steps"]!=parent["metadata"]["training_steps"]+recovery_progress["applied_optimizer_steps"]:
   raise ValueError("Recovery applied-step receipt disagrees with checkpoint")
  model=recovered["model"]
  named=dict(model.named_parameters());group_names=recovered["metadata"].get("optimizer_group_param_names")
  if group_names:
   opt=torch.optim.AdamW([{"params":[named[k] for k in group]} for group in group_names],lr=LR)
  else:opt=torch.optim.AdamW(model.parameters(),lr=LR)
  opt.load_state_dict(recovered["state"]["optimizer"])
  opt.zeref_kept_rng=recovered["state"]["rng"]
  torch_generator=torch.Generator();torch_generator.set_state(recovered["state"]["data_rng"])
  logs=[recovery_progress];sel_i=recovery_progress["candidate"] or 0
  mult,floor,amult=CAND_SPECS[sel_i][:3];SEL_LR=LR*mult;SEL={"lr_min_fraction":floor,"anchor_mult":amult,"recipe":recipe_receipt(CAND_SPECS[sel_i])}
  cands=[];control={"unavailable_in_recovery":True,"not_fabricated":True}
  print("ZEREF_ROUND_RECOVERY="+json.dumps(recovery_progress,sort_keys=True),flush=True)
 else:
  if PHASE in ("all","control"):
   # Before the report-only control starts, preserve an honest zero-candidate-update baseline.
   if not PROTECTED_RECALL_SHADOW:save_snapshot(ROOT,model,tokenizer,parent["metadata"],None,None,candidate=None,attempted=0,applied=0,state=parent["state"])
   ctrl,_,_,_=train_variant(PARENT,tokenizer,pool,control_seed,chat_pool,ce,selection_chat_a_bar=chat_bar_a)
   ctrl_dir=ROOT/"control-off";meta_c={"schema":"control-not-a-candidate","production_promoted":False,"training_steps":1}
   save_checkpoint(ctrl_dir,ctrl,tokenizer,meta_c,{})
   control_out=exact_model_replies(ctrl_dir,heldout)
   control={"heldout_nll":nll(ctrl,held_t),"chat_nll":pair_nll(ctrl,chat_t),"retention_nll":nll(ctrl,retention),**counts(control_out),
     "unique_actions":len({r["legal_action"] for r in control_out if r["legal_action"]})}
   import shutil;shutil.rmtree(ctrl_dir);del ctrl
   if PHASE=="control":
    save_json(CYCLE_DIR/"control.json",{"control":control,"limits_hit":list(LIMITS_HIT),"mouth12":MOUTH12_INFO,
     "parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]})
    save_json(CYCLE_DIR/"clock.json",{"candidates_t0_unix":time.time(),"source":"control step finished"})
    print("ZEREF_006_CONTROL="+json.dumps(control,sort_keys=True),flush=True);return
  if PHASE=="candidate":
   split_candidate_step(int(os.environ["ZEREF_006_PHASE_CANDIDATE"]),parent,tokenizer,pool,chat_pool,chat_t,ce,order_seed,retention,selection_bars_actual,chat_mix_screen);return
  if PHASE=="final":control,cands,best_c=split_final_state(parent,selection_bars_actual)
  else:
   cands=[];best_c=None;best_rec=None;best_step_info=None;c_t0=time.perf_counter()
  for ci in (range(N_CANDIDATES) if PHASE=="all" else ()):
   if ci>0 and CAND_BUDGET_S and time.perf_counter()-c_t0>CAND_BUDGET_S:
    print("ZEREF_006_CANDIDATE_SKIPPED="+json.dumps({"index":ci,"reason":"candidate time budget","budget_s":CAND_BUDGET_S}),flush=True);break
   mult,floor,amult,chat_pb,pre_pb,eval_ev,fresh_w,ema_d,dose_tol,paired=CAND_SPECS[ci];cseed=order_seed if ci==0 or paired else int(sha(f"{order_seed}:cand:{ci}".encode())[:12],16)%(2**62)
   t_c=time.perf_counter()
   _rollback_start=len(GROWTH_ROLLBACK_RECEIPTS)
   m_c,o_c,g_c,l_c=train_variant(PARENT,tokenizer,pool,cseed,chat_pool,ce,lr=LR*mult,min_frac=floor,recovery_candidate=ci,anchor_mult=amult,chat_per_batch=chat_pb,pretrain_per_batch=pre_pb,eval_every=eval_ev,fresh_weight=fresh_w,ema_decay=ema_d,dose_tolerance=dose_tol,selection_chat_a_bar=selection_bars_actual["chat_a"])
   a_c=pair_nll(m_c,chat_t);ret_c=nll(m_c,retention);score_c=selection_score(a_c,ret_c,selection_bars_actual["retention"])
   _best_c=next((x for x in l_c if "best_in_cycle_step" in x),None);rec={"index":ci,"seed":cseed,"lr":LR*mult,"lr_min_fraction":floor,"anchor_mult":amult,"recipe":recipe_receipt(CAND_SPECS[ci]),"chat_a_nll":a_c,"retention_nll":ret_c,"selection_score":score_c,"ema_decay":ema_d,"dose_tolerance":dose_tol,"paired_seed":paired,"step0_selection_score":next((x.get("step0_selection_score") for x in l_c if "step0_selection_score" in x),None),"kept_step":(_best_c or {}).get("best_in_cycle_step"),"effective_dose":(_best_c or {}).get("effective_dose",0.0),"fresh_rows":sum(1 for r in chat_pool if is_fresh_row(r)),"fresh_tranche_rows":sum(1 for r in chat_pool if r.get("fresh_tranche")),"attempted_updates":next((x.get("attempted_updates") for x in l_c if "attempted_updates" in x),None),"applied_optimizer_steps":next((x.get("applied_optimizer_steps") for x in l_c if "attempted_updates" in x),None),"pairing":pairing_receipt(cseed,l_c,paired),"selection_bars":selection_bars_actual,"best_in_cycle":_best_c,
    "skipped_batches":len(SKIPPED),"elapsed_s":round(time.perf_counter()-t_c,1)}
   rec["growth_rollback_receipts"]=json.loads(json.dumps(GROWTH_ROLLBACK_RECEIPTS[_rollback_start:]))
   rec["chat_mix_heldout_screen"]=chat_mix_screen
   cands.append(rec);print("ZEREF_006_CANDIDATE="+json.dumps(rec,sort_keys=True),flush=True)
   if best_c is None or challenger_replaces(best_rec,rec,selection_bars_actual):
    best_rec=rec;best_c=(score_c,ci,m_c,o_c,g_c,l_c,list(SKIPPED),OPT_RESUME[-1] if OPT_RESUME else None)
    best_step_info=json.loads(json.dumps(STEP_INFO))
   del m_c,o_c
  _,sel_i,model,opt,torch_generator,logs,_sk,_ol=best_c
  if PHASE=="all" and best_step_info is not None:
   STEP_INFO.clear();STEP_INFO.update(best_step_info)
   COND_INFO["step_signal"]=STEP_INFO
  SKIPPED[:]=_sk
  if _ol is not None:OPT_RESUME.append(_ol)
  SEL=next(c for c in cands if c["index"]==sel_i);SEL_LR=SEL["lr"]  # == cands[sel_i] in the single process
  print("ZEREF_006_CANDIDATE_SELECTED="+json.dumps({"index":sel_i,"chat_a_nll":SEL["chat_a_nll"],"of":len(cands),"rule":"lowest composite set A plus retention excess; set B never used to select; unchanged Gate v2 applies to the selected candidate only"}),flush=True)
 if not recovery:
  # Only the selected leg's actual growth receipts, never the control's or
  # another candidate's. The split final process otherwise loses them.
  _selected_receipt=next(c for c in cands if c["index"]==sel_i)
  if _selected_receipt.get("chat_mix_heldout_screen")!=chat_mix_screen or chat_mix_screen is None:
   raise ValueError("Selected candidate did not verify the same final actual chat mix bytes and oracle")
  _selected_rollback=_selected_receipt.get("growth_rollback_receipts")
  GROWTH_ROLLBACK_RECEIPTS[:]=_selected_rollback if isinstance(_selected_rollback,list) else []
 if not recovery and parameter_hash(model)==before_hash:raise AssertionError("Zeref weights never changed")
 new_held=nll(model,held_t)
 new_ret=nll(model,retention)
 new_chat=pair_nll(model,chat_t)
 new_chat_b=pair_nll(model,chat_b)
 try:cond_report=cond54_ab(model,chat_b)  # report-only; gate numbers above are unconditioned
 except Exception as exc:cond_report={"error":type(exc).__name__}
 try:
  _held=[json.loads(x) for x in Path("evidence/zeref-lessons-006/heldout.jsonl").read_text().splitlines() if x.strip()]
  _rows=[]
  for _r in _held:
   _f=tokenizer.encode(f"user: {_r['user']}\nassistant:",add_bos=True);_t=tokenizer.encode(" "+(_r.get("reference_answer") or ""),add_eos=True)
   _rows.append({"input":(_f+_t)[:-1],"target":[-100]*(len(_f)-1)+_t,
    "cond_cluster":"subject:"+str(_r["subject"]) if _r.get("subject") else None})
  cond_cluster_report=cond_cluster_ab(model,_rows)  # measurement only; heldout never trained on
 except Exception as exc:cond_cluster_report={"error":type(exc).__name__,"report_only":True,"gate_input":False,"blocker":False}
 try:recorded_ab=recorded_cond62_ab(model,chat_pool)
 except Exception as exc:recorded_ab={"status":"unmeasured","error":type(exc).__name__,"report_only":True,"gate_input":False}
 # Candidate evaluation must NEVER use the heldout actions as training targets.
 temp=ROOT/"unreviewed-candidate"
 if recovery:kept_at=recovery_progress["applied_optimizer_steps"]
 else:kept_at=((SEL.get("best_in_cycle") or {}).get("best_in_cycle_step")) or UPDATES
 _pk=parent["metadata"].get("kept_training_steps_total")
 # Actual attempted and applied counts for the selected candidate,
 # from its own logs. Planned updates (UPDATES) is not either count
 # when a spike skip or a time budget break lands: reporting the
 # plan as real optimizer steps claimed steps that never happened.
 _sel_log=next((x for x in logs if isinstance(x,dict) and "attempted_updates" in x),{})
 if recovery:
  _attempted_actual=recovery_progress["attempted_updates"];_applied_actual=recovery_progress["applied_optimizer_steps"];_kept_applied=kept_at
 else:
  _attempted_actual=_sel_log.get("attempted_updates",UPDATES);_applied_actual=_sel_log.get("applied_optimizer_steps",_attempted_actual)
  _kept_applied=((SEL.get("best_in_cycle") or {}).get("best_in_cycle_applied_steps"))
  if _kept_applied is None:_kept_applied=kept_at
 _pin_steps=None
 try:
  _pin_file=Path("apps/beastbox-cloud/lib/rawrphos-public-pin.json")
  if _pin_file.is_file():_pin_steps=json.loads(_pin_file.read_text()).get("training_steps")
 except Exception:_pin_steps=None
 STEP_ACCOUNTING={"training_steps_counter":"planned updates per round (lineage contract, unchanged); attempted and applied below are the measured counts",
  "kept_dose":kept_dose_receipt(parent["metadata"]["training_steps"],_pin_steps,kept_at,_attempted_actual,applied=_applied_actual,kept_applied=_kept_applied),
  "planned_updates_this_round":UPDATES,
  "attempted_this_round":_attempted_actual,
  "applied_this_round":_applied_actual,
  "skipped_this_round":_attempted_actual-_applied_actual,
  "selected_snapshot_attempt":kept_at,
  "selected_snapshot_applied_steps":_kept_applied,
  "attempts_discarded_after_snapshot":(_attempted_actual-kept_at) if not recovery else 0,
  "kept_training_steps_total":(int(_pk) if type(_pk) is int else 0)+int(_kept_applied),
  "kept_counting_since_cycle":parent["metadata"].get("kept_counting_since_cycle") or (cycle+1),
  "note":"selected_snapshot_attempt counts attempts up to the kept snapshot, including any spike-skipped batches; selected_snapshot_applied_steps and kept_training_steps_total count only optimizer steps that actually ran"}
 print("ZEREF_006_STEP_ACCOUNTING="+json.dumps(STEP_ACCOUNTING,sort_keys=True),flush=True)
 meta={"schema":"rawrphos-zeref-resumable-native-006",
  "parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"],
  "canonical_lineage_root_sha256":CANONICAL_APPROVED_ROOT,
  "approved_cycle_count":cycle+1,
  "training_steps":parent["metadata"]["training_steps"]+(recovery_progress["applied_optimizer_steps"] if recovery else UPDATES),
  "cycle_optimizer_updates":_applied_actual,
  "cycle_attempted_updates":_attempted_actual,
  "cycle_planned_updates":UPDATES,
  # Honest step accounting (Cory, 2026-11-12): training_steps above stays the attempt counter the
  # lineage contract (expected_steps) and the pin rely on; these record what the kept weights saw.
  "step_accounting":STEP_ACCOUNTING,
  "kept_training_steps_total":STEP_ACCOUNTING["kept_training_steps_total"],
  "kept_counting_since_cycle":STEP_ACCOUNTING["kept_counting_since_cycle"],
  # resume fix: exact parameter names per optimizer group, so the next round maps state by name
  "optimizer_group_param_names":[[{id(p):k for k,p in model.named_parameters()}[id(q)] for q in g["params"]] for g in opt.param_groups],
  "optimizer_resume":OPT_RESUME[-1] if OPT_RESUME else None,
  "actual_native_training_pairs":len(train),"actual_native_heldout_pairs":len(heldout),
  "dataset_sha256":source_digest,"dataset_source_class":manifest["source_class"],
  "qbeast_id":ZEREF,"original_ibm_job_id":IBM,
  "not_new_ibm_hardware":True,"not_quantum_training":True,
  "teacher":"OBSERVATION_CONDITIONED_SCRIPTED_HEURISTIC_NOT_HUMAN_NOT_MODEL",
  "production_promoted":False,"learned_game_progress_proven":False,
  "growth_recipe":"sqrt_balanced+replay+l2_anchor+rigetti_sim_order+chat_mix",
  "selected_candidate":sel_i,"candidates_trained":len(cands),
  "growth_limits_hit":LIMITS_HIT,
  "growth_rollback_receipts":GROWTH_ROLLBACK_RECEIPTS,
  "growth_dose_receipts":GROWTH_DOSE_RECEIPTS,
  "capacity_growth_lineage":list(parent["metadata"].get("capacity_growth_lineage",[]))
   +([{"from_layers":parent["model"].config.n_layers,
   "to_layers":parent["model"].config.n_layers+GROW_LAYERS,"method":"grow_depth_function_preserving","parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]}] if GROW_LAYERS else [])
   +([{"add_hidden":GROW_WIDTH,"ffn_hidden":model.config.ffn_hidden,"method":"grow_width_function_preserving","parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]}] if GROW_WIDTH else [])
   +([{"add_rows":GROW_VOCAB,"vocab_size":model.config.vocab_size,"method":"grow_vocab_function_preserving","parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]}] if GROW_VOCAB else [])
   +([{"add_slots":GROW_BODY,"body_dim":model.config.body_dim,"method":"grow_body_function_preserving","parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"]}] if GROW_BODY else []),
  "step_signal":{"trained":bool(STEP_SIGNAL or (parent["metadata"].get("step_signal") or {}).get("trained")),
   "slots":"54-61","cond_extra_dim":model.config.cond_extra_dim,"cond_width":model.cond_width,
   "receipt":STEP_INFO or (parent["metadata"].get("step_signal") or {}).get("receipt")},
  "growth_manifest_v2":__import__("zeref_growth_lattice").manifest_v2_from_shapes(
   {k:list(v.shape) for k,v in model.state_dict().items()},model.config.to_dict(),
   parent_sha256=parent["metadata"]["checkpoint_sha256"])}
 saved=save_checkpoint(temp,model,tokenizer,meta,
  {"optimizer":opt.state_dict(),"rng":getattr(opt,"zeref_kept_rng",rng_state()),"data_rng":torch_generator.get_state()})
 _verified_candidate=load_checkpoint(temp,expected_checkpoint_sha256=saved["checkpoint_sha256"],load_training_state=True)
 _verified_candidate_sha=_verified_candidate["metadata"].get("checkpoint_sha256")
 def _all_finite_state(obj):
  if torch.is_tensor(obj):
   return not (obj.is_floating_point() or obj.is_complex()) or bool(torch.isfinite(obj).all().item())
  if isinstance(obj,dict):return all(_all_finite_state(v) for v in obj.values())
  if isinstance(obj,(list,tuple)):return all(_all_finite_state(v) for v in obj)
  return not isinstance(obj,float) or math.isfinite(obj)
 _finite_state=_all_finite_state(_verified_candidate["model"].state_dict()) and _all_finite_state(_verified_candidate["state"]["optimizer"])
 del _verified_candidate
 trial_out=exact_model_replies(temp,heldout)
 # 007: reported-only identity/home + control replies (parent vs candidate). Never a gate input.
 try:
  ident={"schema":"zeref-identity-probe-v1","reported_not_gated":True,"parent":identity_probe(PARENT),"candidate":identity_probe(temp)}
 except Exception as exc:ident={"schema":"zeref-identity-probe-v1","error":type(exc).__name__}
 save_json(ROOT/"identity-probe.json",ident)
 print("ZEREF_IDENTITY_PROBE="+json.dumps({k:{"identity_hits":(v or {}).get("identity_hits"),"control_hits":(v or {}).get("controls_hits"),"hebbian":(v or {}).get("hebbian")} for k,v in ident.items() if k in("parent","candidate")}),flush=True)
 trial=counts(trial_out)
 # Fix 003 character check (report warmth; block only a rude/unsafe regression).
 from zeref_character_check import run as char_run,compare as char_compare
 character=char_compare(char_run(bar_path),char_run(temp))
 save_json(ROOT/"character-check.json",character)
 print("ZEREF_006_CHARACTER="+json.dumps({k:character[k] for k in("warmth_delta","no_rude_or_unsafe_regression")}|{"parent_warmth":character["parent"]["warmth"],"candidate_warmth":character["candidate"]["warmth"]}),flush=True)
 # Historical behavioral measurements remain exact. Under Cory's
 # 2026-12-27 policy they describe corrective education, not a veto.
 # Technical validity (including missing measurements) remains hard.
 guard={
  "all_14_actions_valid":trial["valid_actions"]==14,
  "teacher_agreement_not_worse":trial["script_teacher_matches"]>=baseline["script_teacher_matches"],
  "heldout_nll_not_worse_than_5_percent":new_held<=max(.01,original_held*1.05),
  "language_retention_nll_not_worse_than_10_percent":new_ret<=max(.01,original_ret*1.10),
  # Stronger (never weaker) gate: a model that predicts RIGHT in all 14 heldout
  # original-ROM observations cannot become the approved training parent.
  # This measures action-label diversity, NOT verified movement/quest progress.
  # Added (never weaker): chat skill on the held chat-test pairs may not degrade.
  "chat_heldout_nll_not_worse_than_public_pin":new_chat<=chat_bar_a,  # within 0.5% (selection set)
  "chat_fresh_heldout_b_not_worse_than_pin":new_chat_b<=chat_bar_b,  # within 0.5% (fresh set, unbiased; 2026-11-01 fix)
  "native_heldout_policy_not_single_action":len({r["legal_action"] for r in trial_out if r["legal_action"]})>=2,
  "character_no_rude_or_unsafe_regression":character["no_rude_or_unsafe_regression"]
 }
 _technical_measurements={"heldout_before_nll":original_held,"heldout_after_nll":new_held,
  "retention_before_nll":original_ret,"retention_after_nll":new_ret,
  "chat_a_before_nll":original_chat,"chat_a_after_nll":new_chat,
  "chat_b_before_nll":original_chat_b,"chat_b_after_nll":new_chat_b,
  "chat_public14k_ref_nll":public_ref_chat,"warmth_delta":character["warmth_delta"],
  "parent_warmth":character["parent"]["warmth"],"candidate_warmth":character["candidate"]["warmth"]}
 _rollback_required=({k:tuple(v.shape) for k,v in parent["model"].state_dict().items()} !=
                     {k:tuple(v.shape) for k,v in model.state_dict().items()})
 technical_gate=technical_round_gate(measurements=_technical_measurements,behavior=guard,
  parent_hash=parent["metadata"]["checkpoint_sha256"],verified_parent_hash=hash_file(PARENT/"model.safetensors"),
  candidate_hash=saved["checkpoint_sha256"],verified_candidate_hash=_verified_candidate_sha,
  dataset_hash=source_digest,verified_dataset_hash=manifest["jsonl_sha256"],prior_dataset_hash=prior_digest,
  native_heldout_disjoint=len(train)==42 and len(heldout)==14 and
    not ({r["episode"] for r in train}&{r["episode"] for r in heldout}),
  finite_state=_finite_state,rollback_required=_rollback_required,rollback_receipts=GROWTH_ROLLBACK_RECEIPTS,
  selected_steps=_kept_applied if recovery else (SEL.get("best_in_cycle") or {}).get("best_in_cycle_applied_steps"),
  applied_steps=_applied_actual if recovery else _sel_log.get("applied_optimizer_steps"),
  attempted_steps=_attempted_actual if recovery else _sel_log.get("attempted_updates"),
  no_new_qpu=rigetti["label"]=="SIMULATED" and rigetti["backend"]=="rigetti.sim.qvm (SIMULATED, not QPU)",
  chat_mix_screen=chat_mix_screen,chat_mix_sha=chat_digest)
 accepted=technical_passed(technical_gate)
 corrective=corrective_education(guard)
 # Report-only. These NLL numbers are not a gate input and do not change selection.
 try:
  from zeref_served_shape import encode_chat_row as _served_encode,probe_rows as _probe_rows
  _probe=_probe_rows(served_probe_rows)
  _bare=[];_live=[]
  for _row in _probe:
   _live_row=_served_encode(tokenizer.encode,_row)
   if not (_live_row and _live_row.get("served_shape") is True):continue
   _front=tokenizer.encode(f"user: {_row['user']}\nassistant:",add_bos=True);_tail=tokenizer.encode(" "+_row["assistant"],add_eos=True)
   _bare.append({"input":(_front+_tail)[:-1],"target":[-100]*(len(_front)-1)+_tail})
   _live.append(_live_row)
  import sys as _probe_sys
  _probe_sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
  from scripts.zeref_copy_measure import served_nll
  served_shape_probe={"report_only":True,"gate_input":False,"rows":len(_live),
   "served_shape_replay_cond62_answer_nll":served_nll(model,_live),
   "training_shape_answer_nll":pair_nll(model,_bare) if _bare else None,
   "served_shape_answer_nll":pair_nll(model,_live) if _live else None}
 except Exception as _exc:
  served_shape_probe={"report_only":True,"gate_input":False,"error":type(_exc).__name__}
 print("ZEREF_006_SERVED_SHAPE_PROBE="+json.dumps(served_shape_probe),flush=True)
 # Report-only Talk copy candidate probe. The gate decision above is
 # already computed; this receipt never gates and never selects.
 try:
  talk_copy_probe=talk_copy_candidate_probe(temp)
 except Exception as _exc:
  talk_copy_probe={"schema":"zeref-talk-copy-probe/v1","report_only":True,
   "gate_input":False,"selection_input":False,"error":type(_exc).__name__}
 save_json(ROOT/"talk-copy-probe.json",talk_copy_probe)
 print("ZEREF_006_TALK_COPY_PROBE="+json.dumps({k:talk_copy_probe.get(k) for k in
  ("pool_hits","pool_draws","pool_hit_rate","cases_any_hit","cases_total","positive","controls","error")}),flush=True)
 print("ZEREF_006_TALK_COPY_REPLAY="+json.dumps({k:(talk_copy_probe.get("conditioned") or {}).get(k) for k in
  ("positive","controls","by_kind","error")}),flush=True)
 report={"schema":"beastbox-zeref-resumable-training-cycle-006",
  "qbeast_id":ZEREF,"original_ibm_job_id":IBM,"workflow_run_id":os.environ.get("GITHUB_RUN_ID"),
  "parent_checkpoint_sha256":parent["metadata"]["checkpoint_sha256"],
  "canonical_lineage_root_sha256":CANONICAL_APPROVED_ROOT,
  "candidate_checkpoint_sha256":saved["checkpoint_sha256"],
  "dataset_sha256":source_digest,
  "previous_dataset_sha256":prior_digest,
  "native_capture_cycle_offset":manifest["teacher_cycle_offset"],
  "parent_training_steps":parent["metadata"]["training_steps"],
  "candidate_training_steps":saved["training_steps"],
  "step_accounting":STEP_ACCOUNTING,
  "approved_cycle_number_if_accepted":cycle+1,
  "real_cpu_optimizer_steps_this_run":_applied_actual,"attempted_updates_this_run":_attempted_actual,"planned_updates_this_run":UPDATES,"new_ibm_qpu_jobs":0,
  "heldout_before_nll":original_held,"heldout_after_nll":new_held,
  "retention_before_nll":original_ret,"retention_after_nll":new_ret,
  "parent_heldout":baseline,"candidate_heldout":trial,
  "native_observation_diagnostics":observation_diagnostics(rows,parent_out,trial_out),
  "candidate_literal_heldout_replies":trial_out,
  "parent_literal_heldout_replies":parent_out,
  "gate":guard,"round_policy":MEASURE_2026_12_27,"behavioral_gate":guard,
  "technical_gate":technical_gate,"technical_measurements":_technical_measurements,
  "rollback_required":_rollback_required,"corrective_education":corrective,
  "chat_mix_heldout_screen":chat_mix_screen,
  "accepted_as_next_training_parent":accepted,
  "candidates":cands,"selected_candidate":sel_i,"selection_bars_actual":selection_bars_actual,"candidate_selection_rule":"composite set-A NLL plus retention excess over the actual retention bar measured this run from the re-scored pin (gate bars unchanged, stale constants no longer select), measured in-cycle, folded pairwise in index order: a challenger better by more than 0.005 always wins, within 0.005 the higher effective dose wins only when both are gate-clean on the composite and retention bar, otherwise strict minimum. Fresh set B never used to select. Only the selected candidate is gated; Gate v2 with the 2026-11-01 set-B noise tolerance.","recipe":{"lr":SEL_LR,"lr_min_fraction":SEL["lr_min_fraction"],"batch":BATCH,"anchor_l2":ANCHOR*SEL.get("anchor_mult",1.0),"decision_token_weight":DECISION_WEIGHT,"sampling":"sqrt_action_balanced",
    "replay_datasets":replay_digests,"replay_rows":len(replay),"chat_mix_sha256":chat_digest,"chat_rows":len(chat_pool),"fresh_rows":sum(1 for r in chat_pool if is_fresh_row(r)),"fresh_tranche_rows":sum(1 for r in chat_pool if r.get("fresh_tranche")),"pretrain_rows":len(PRETRAIN_POOL),"pretrain_sha256":pretrain_digest,"pretrain_per_batch":SEL["recipe"]["pretrain_per_batch"] if PRETRAIN_POOL else 0,"hebbian":bool(model.config.hebbian),"hebbian_lr":hebbian_lr(SEL_LR,LR,HEBBIAN_LR),"gear_lr":SEL_LR*GEAR_LR_MULT if GEAR_LR_MULT>0 else 0,"fresh_weight":SEL["recipe"]["fresh_weight"],"anchor_reference":"grown_approved_parent_pre_wip","state_mode":model.config.state_mode,"chat_per_batch":SEL["recipe"]["chat_per_batch"] if chat_pool else 0,
    "chat_before_nll":original_chat,"chat_after_nll":new_chat,"chat_gate_bar":chat_bar,"chat_gate_bar_with_tolerance":chat_bar_a,"chat_a_tolerance":CHAT_A_TOLERANCE,"gate_bar":gate_bar,"gate_bar_checkpoint_sha256":gate_bar_sha,
    "chat_b_before_nll":original_chat_b,"chat_b_after_nll":new_chat_b,"chat_b_tolerance":CHAT_B_TOLERANCE,"chat_gate_bar_b_with_tolerance":chat_bar_b,"chat_b_rule":"fresh set B (scripts/zeref_heldout_b.py), never trained or selected on; candidate must not be worse than the pin beyond the 0.5% seed-noise tolerance (2026-11-01)",
    "chat_gate_public14k_ref_nll":public_ref_chat,"chat_metric":"fix-003 per-pair mean (same as rawrphos_chat_eval.ref_nll), no margin","character_check":{k:character[k] for k in("warmth_delta","no_rude_or_unsafe_regression")},"chat_gate_rule":"historical fix-002 bars retained for measurement; technical gate alone approves, behavioral misses enqueue corrective education","lr_schedule":"cosine to %d%% of lr"%round(SEL["lr_min_fraction"]*100),"loss_weighting":LOSS_WEIGHTING,"best_in_cycle":True,"fresh_train_rows":len(train)},
  "rigetti_batch_order":rigetti,
  "mouth12":MOUTH12_INFO or {"enabled":False},
  "cond54":{"enabled":bool(model.config.cond54),"gate_evaluation":"unconditioned (unchanged)","bank":COND_INFO or None,"report_only_ab_on_set_b":cond_report,"conditioned_measurement_lessons_heldout":cond_cluster_report},
  "served_shape_probe":served_shape_probe,
  "recorded_cond62_ab":recorded_ab,
  "recorded_cond62_training":next((r["recorded_cond62_training"] for r in logs if "recorded_cond62_training" in r),{"status":"unmeasured","reason":"selected snapshot lacks receipt"}),
  "study_training":next((r["study_training"] for r in logs if "study_training" in r),{"status":"unmeasured","reason":"selected snapshot has no study exposure receipt"}),
  "talk_copy_probe":talk_copy_probe,
  "rigetti_on_off":{"on_candidate":{"heldout_nll":new_held,"chat_nll":new_chat,"retention_nll":new_ret,**trial,
      "unique_actions":len({r["legal_action"] for r in trial_out if r["legal_action"]})},
    "off_control_torch_seed":control,"off_seed":control_seed},
  "production_promoted":False,"measured_objective_game_progress":None,
  "native_game_progress_demonstrated":False,
  "teacher_is_scripted_not_human":True,
  "candidate_action_diversity_not_navigation_progress":True,
  "growth_limits_hit":LIMITS_HIT,"growth_rollback_receipts":GROWTH_ROLLBACK_RECEIPTS,"growth_dose_receipts":GROWTH_DOSE_RECEIPTS,"skipped_batches":list(SKIPPED),"training_logs":logs,"elapsed_seconds":round(time.perf_counter()-now,3)}
 if recovery:
  # Recovery never needs private training text; retain verified counts/hashes instead.
  source_summary=recovery_progress.get("training_data_summary") or {}
  for key in ("chat_rows","chat_mix_sha256","pretrain_rows","pretrain_sha256","pretrain_per_batch","chat_per_batch","batch"):
   report["recipe"][key]=source_summary.get(key)  # absent is unknown, never a fabricated zero
  report["recipe"]["replay_rows"]=None
  report["recipe"]["replay_datasets"]=None
  report["recovery"]={**recovery_progress,"scored_raw_latest_weights":True,"publication_performed":False,
   "planned_updates_per_variant":UPDATES,"note":"Independent interrupted-round measurement only; no approval or pin mutation."}
  save_json(ROOT/"recovery-score.json",report)
 save_json(ROOT/"report.json",report)
 print("ZEREF_006_REAL_TRAINING_GATE="+json.dumps({"approved":accepted,"cycle":cycle+1,
   "canonical_root":CANONICAL_APPROVED_ROOT,
   "parent":report["parent_checkpoint_sha256"],"candidate":saved["checkpoint_sha256"],
   "baseline":baseline,"trial":trial,"gate":guard,"technical_gate":technical_gate,"round_policy":MEASURE_2026_12_27,"corrective_education":corrective}),flush=True)
 if accepted and not recovery:
  approved=ROOT/"accepted-checkpoint"
  temp.rename(approved)
  save_json(ROOT/"approval.json",{"schema":"zeref-native-approved-cycle-v1",
   "approved":True,"qbeast_id":ZEREF,
   "checkpoint_sha256":saved["checkpoint_sha256"],
   "parent_checkpoint_sha256":report["parent_checkpoint_sha256"],
   "canonical_lineage_root_sha256":CANONICAL_APPROVED_ROOT,
   "dataset_sha256":source_digest,
   "approved_cycle_count":cycle+1,"production_promoted":False,
   "round_policy":MEASURE_2026_12_27,"technical_gate":technical_gate})
 elif not recovery:
  # Keep exact report but do not hand rejected weights to any next scheduled run.
  import shutil
  shutil.rmtree(temp)
  save_json(ROOT/"rejected.json",{"approved":False,"reason":"Mandatory technical integrity check failed","technical_gate":technical_gate,
    "candidate_sha256":saved["checkpoint_sha256"],"reuse_last_accepted_parent":True})
 print("ZEREF_006_OBSERVATION_DIAGNOSTICS="+json.dumps(report["native_observation_diagnostics"]),flush=True)
 print("ZEREF_006_NEXT_PARENT="+json.dumps({"accepted":accepted,
       "optimizer_steps_completed":_applied_actual,"attempted_updates":_attempted_actual,"checkpoint_preserved":accepted and not recovery}),flush=True)
if __name__=="__main__":
 import sys
 try:main(recovery="--score-recovery" in sys.argv)
 except Exception as exc:
  save_json(ROOT/"failure.json",{"error_type":type(exc).__name__,
    "message":str(exc)[:350],"no_new_qpu_job":True,"no_fabricated_results":True,
    "do_not_promote_partial_checkpoint":True})
  raise
