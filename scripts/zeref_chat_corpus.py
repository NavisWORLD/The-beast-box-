#!/usr/bin/env python3
"""Build Zeref's bounded chat-training mix (serving format "user: X\\nassistant: Y").

Sources (public, reviewed, no private transcripts):
 1. evidence/final-whole-organism-001/corpus/TRAIN.jsonl: supervised_dialogue rows
    with training_allowed=true, memory_scope=none, review_status=REVIEWED_CLEAN.
 2. evidence/zeref-dad-voice-001/dialogue.jsonl: original warm dad-voice pairs (x2).
 3. databricks-dolly-15k pinned revision (CC BY-SA 3.0, Databricks), short
    no-context instructions only. Attribution kept in the manifest.
Chat-test prompts (scripts/rawrphos_chat_eval.py) are excluded from training.
Usage: zeref_chat_corpus.py DOLLY_JSONL OUT_JSONL
"""
import os,hashlib,json,random,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from rawrphos_chat_eval import PAIRS,CHAT
DOLLY_SHA="2df9083338b4abd6bceb5635764dab5d833b393b55759dffb0959b6fcbf794ec"
DOLLY_REV="bdd27f4d94b9c1f951818a7da7fd7aeea5dbff1a"
MAX_DOLLY=1200
DAD_VOICE=Path("evidence/zeref-dad-voice-001/dialogue.jsonl")
DAD_REPEAT=2  # 2026-10-16: 3x->2x calms drift/repetition; still upweighted
from zeref_character_check import CHARACTER_PROMPTS
from zeref_heldout_b import PAIRS_B
held={p.strip().lower() for p,_ in PAIRS_B}|{p.strip().lower() for p,_ in PAIRS}|{p.strip().lower() for p in CHAT}|{p.strip().lower() for p in CHARACTER_PROMPTS}
ALIEN_MAX_FRACTION=0.06;ALIEN_REPEAT=2
# Zeref Music 001 (2026-10-17): authored dialogues about Cory's own songs (titles and
# themes only, no lyrics). Capped at 4% of the mix, separate from the 6% alien cap.
MUSIC=Path("evidence/zeref-music-001/dialogue.jsonl");MUSIC_MAX_FRACTION=0.04;MUSIC_REPEAT=2
def music_slice(base_rows,held):
 if not MUSIC.is_file():return []
 from zeref_teacher_distill import persona_style,SECRET
 out=[]
 for r in map(json.loads,MUSIC.read_text().splitlines()):
  q,a=r["user"].strip(),r["assistant"].strip()
  if q.lower() in held or SECRET.search(q+" "+a) or persona_style(a)!=a:continue
  out+=[{"mode":"chat","source":"zeref-music-001","user":q,"assistant":a}]*MUSIC_REPEAT
 return out[:int((base_rows+len(out))*MUSIC_MAX_FRACTION)]
# Zeref Warm 001 (2026-10-18): authored loving/kind/goofy/sweet/smart dialogues, capped at 5%.
WARM_DIALOGUE=Path("evidence/zeref-warm-001/dialogue.jsonl");WARM_MAX_FRACTION=0.05;WARM_REPEAT=2
def warm_slice(base_rows,held):
 if not WARM_DIALOGUE.is_file():return []
 from zeref_teacher_distill import persona_style,SECRET
 out=[]
 for r in map(json.loads,WARM_DIALOGUE.read_text().splitlines()):
  q,a=r["user"].strip(),r["assistant"].strip()
  if q.lower() in held or SECRET.search(q+" "+a) or persona_style(a)!=a:continue
  out+=[{"mode":"chat","source":"zeref-warm-001","user":q,"assistant":a}]*WARM_REPEAT
 return out[:int((base_rows+len(out))*WARM_MAX_FRACTION)]
# Zeref IBM Play 001 (2026-10-18): authored "plays in every area" dialogues (Beast Box areas +
# Lost Cosmos canon quests/biomes), order seeded by IBM heart seed v5. Capped at 5%.
PLAY=Path("evidence/zeref-ibm-play-001/dialogue.jsonl");PLAY_MAX_FRACTION=0.05;PLAY_REPEAT=2
def play_slice(base_rows,held):
 if not PLAY.is_file():return []
 from zeref_teacher_distill import persona_style,SECRET
 out=[]
 for r in map(json.loads,PLAY.read_text().splitlines()):
  q,a=r["user"].strip(),r["assistant"].strip()
  if q.lower() in held or SECRET.search(q+" "+a) or persona_style(a)!=a:continue
  out+=[{"mode":"chat","source":"zeref-ibm-play-001","user":q,"assistant":a}]*PLAY_REPEAT
 return out[:int((base_rows+len(out))*PLAY_MAX_FRACTION)]
# Zeref Knowledge 001 -> 002 (2026-10-19, "give him all knowledge"): ~1265 fact-checked facts, answer-first rows plus warm
# variants with happy openers. 001 at 10% moved held chat 3.946 -> 3.52 -> 3.367 with retention intact, so 002 gets 25%.
# Each round takes a different rotating window (seeded by ZEREF_CHAT_ROTATE_SEED) so all facts get seen across rounds.
KNOW=Path("evidence/zeref-knowledge-002/dialogue.jsonl");KNOW_MAX_FRACTION=0.25;KNOW_REPEAT=1
if not KNOW.is_file():KNOW=Path("evidence/zeref-knowledge-001/dialogue.jsonl");KNOW_MAX_FRACTION=0.10;KNOW_REPEAT=2
def knowledge_slice(base_rows,held):
 if not KNOW.is_file():return []
 from zeref_teacher_distill import persona_style,SECRET
 out=[]
 for r in map(json.loads,KNOW.read_text().splitlines()):
  q,a=r["user"].strip(),r["assistant"].strip()
  if q.lower() in held or SECRET.search(q+" "+a) or persona_style(a)!=a:continue
  out+=[{"mode":"chat","source":KNOW.parent.name,"user":q,"assistant":a}]*KNOW_REPEAT
 cap=int(base_rows*KNOW_MAX_FRACTION/(1-KNOW_MAX_FRACTION))
 if len(out)>cap:
  import random as _r
  _r.Random(os.environ.get("ZEREF_CHAT_ROTATE_SEED","0")).shuffle(out);out=out[:cap]
 return out
def alien_slice(base_rows,held):
 import subprocess,tempfile
 from zeref_teacher_distill import persona_style,SECRET
 tmp=Path(tempfile.mkdtemp())
 subprocess.run([sys.executable,str(Path(__file__).parent/"build_zeref_talk006_alien_corpus.py"),"--out-dir",str(tmp)],check=True,capture_output=True)
 out=[]
 for r in map(json.loads,(tmp/"train.jsonl").read_text().splitlines()):
  if r.get("split")!="train" or "\nZeref: " not in r.get("text",""):continue
  q,a=r["text"].split("\nZeref: ",1);q=q.removeprefix("Dad: ").strip();a=a.strip()
  w=a.split()
  if q.lower() in held or SECRET.search(q+" "+a) or persona_style(a)!=a or (len(w)>=4 and len(set(w))/len(w)<.4):continue
  out+=[{"mode":"chat","source":"talk006-alien-authored","user":q,"assistant":a,"alien_category":r["category"]}]*ALIEN_REPEAT
 cap=int((base_rows+len(out))*ALIEN_MAX_FRACTION)
 return out[:cap]
# Zeref 2026-10-22 ("plug everything up", Cory approved): labeled extra sources, each capped.
#  warm-002: varied warm/dad-voice replies (breaks the "I'm not happy" habit)
#  voice-guide-001: Emeth's guide sample lines (invented fear EXCLUDED)
#  lyrics-001: Cory's lyrics (Rainbows clean text; others whisper machine-transcribed, labeled)
#  music-features-002: numbers MEASURED from audio + heartbeat bpm (no raw audio)
EXTRA=[("evidence/zeref-warm-002/dialogue.jsonl",0.05,2),("evidence/zeref-voice-guide-001/dialogue.jsonl",0.02,2),
 ("evidence/zeref-lyrics-001/dialogue.jsonl",0.05,1),("evidence/zeref-music-features-002/dialogue.jsonl",0.02,2),
 ("evidence/zeref-identity-001/dialogue.jsonl",0.15,3),
 ("evidence/zeref-talk-001/dialogue.jsonl",0.06,3),
 ("evidence/zeref-qa-001/dialogue.jsonl",0.12,2),
 ("evidence/zeref-lessons-003/dialogue.jsonl",0.27,1),  # 2026-10-24 all-subjects lessons (authored, held-out slice in heldout.jsonl is never loaded)
 ("evidence/zeref-lessons-004/dialogue.jsonl",0.35,1),
 ("evidence/zeref-lessons-005/dialogue.jsonl",0.18,1),  # 2026-10-25 grade 3-6 English/math/world lessons (authored; heldout.jsonl never loaded; deduped vs Gate v2 sets A and B)
 ("evidence/zeref-lessons-006/dialogue.jsonl",0.78,1),
 ("evidence/zeref-lessons-007/dialogue.jsonl",0.05,1),
 ("evidence/zeref-growing-self-study/dialogue.jsonl",0.04,1),
 ("evidence/zeref-talk-lessons/dialogue.jsonl",0.08,1),
 ("evidence/zeref-live-dialogue/dialogue.jsonl",0.10,1),
 ("evidence/zeref-live-learning/dialogue.jsonl",0.04,1),
 ("evidence/zeref-world-onboarding-001/dialogue.jsonl",0.04,1),  # Earth onboarding, original train-only concept pairs
 ("evidence/zeref-world-onboarding-002/dialogue.jsonl",0.04,1),
 ("evidence/zeref-world-onboarding-003/dialogue.jsonl",0.04,1),  # hypothetical geometry and Earth teaching
 ("evidence/zeref-talk-repair-129/dialogue.jsonl",0.02,1),  # bounded train-only corrective forms
 ("evidence/zeref-sensory-education-001/dialogue.jsonl",0.02,1),  # original source-labelled sensory education
 ("evidence/zeref-native-instruct-001/dialogue.jsonl",0.02,1),  # verified exact-output practice, bounded independent source
 ("evidence/zeref-vision-grounding-001/dialogue.jsonl",0.02,1),
 ("evidence/zeref-cloud-vision-grounding-002/dialogue.jsonl",0.02,1),
 ("evidence/zeref-teacher-correction-c136/dialogue.jsonl",0.02,1),  # original, screened teacher-guided science corrections
 ("evidence/zeref-teacher-instruction-binding-001/dialogue.jsonl",0.02,1),  # synthetic teacher instruction binding, answer-only supervised practice  # selected object grounding practice, original hypothetical only
 ("evidence/zeref-instruct-loop-creative/dialogue.jsonl",0.01,1),  # original creative instruction, exact checked and heldout disjoint
 ("evidence/zeref-contextual-category-001/dialogue.jsonl",0.02,1),  # original category/correction practice, distinct transfer probes
 ("evidence/zeref-knowledge-003/dialogue.jsonl",0.05,2)]  # 2026-12-21 knowledge wiring audit: talk lessons and self-study rows enter once each. Fresh weight in the recipe is the upweight; repeat 3 copies at cap 0.02 truncated 37 unique talk lessons to 56 copies covering only 30 unique lessons at seed 0, so the cap starved admitted knowledge. Talk cap 0.03 (86 rows at base 2788) and self-study cap 0.02 (56 rows) admit every unique row now on main. Knowledge-003, the corpus-format export of the Oct 26 knowledge bank english and math rules (31 rows, source and license per row), joins at 0.05 repeat 2 so all 31 unique rows enter the pool; Cory feed-the-brain order 2026-12-21 is the go-ahead the bank manifest waited for. Validated rows only, see extra_slice  # 2026-12-16 beginner prime-number lesson pairs, reviewed and separate from held-out evaluation.  # 2026-10-27 world curriculum lessons authored by Emeth for Cory (landed PR #653; deduped vs Gate v2 sets A and B and all heldout files). 2026-11-16: cap 0.18 -> 0.60 so the whole landed conversational pack trains every round; at 0.18 the seeded shuffle truncated it below the exam-style sources and growth past the cap rotated instead of adding exposure, while the mouth speaks at the dominant mix register (median 3-5 word answers).
#  # 008: short simple Q&A (local free teacher, behind the scenes; gate/held disjoint)  # 007: canon-only identity/home rows; held prompts excluded
# Force feed roots 2026-12-22 (Cory order): lessons cap 0.60 truncated the
# 4401 row pack at cap 4182 (base 2788), so frac 0.65 gives cap 5177 and
# every lesson plus growth headroom enters. Talk cap 0.03 gave cap 86,
# below the 85 landed rows plus growth, so frac 0.04 gives cap 116.
# Dictionary shelf joins as its own rotating EXTRA style slice below.
# Cap audit 2026-12-23 (Cory order, fix and continue): the lessons cap is
# a bounded resident window, not a deleting or lifetime ceiling. The
# archive file is append-only, the newest 700 fresh rows always enter,
# and older rows rotate by the per-cycle seed. But frac 0.65 cap 5177
# against 5173 landed rows left 4 rows of headroom, so any new teaching
# tranche would push older lessons out of the resident window and dilute
# exposure at a fixed 320 attempt dose. Frac 0.70 gives cap 6505 at base
# 2788: the whole 5269 row pack enters with 1236 rows of headroom, still
# a bounded share of the mix. Gate bars, heldout, screens unchanged. The
# contract test now fails when headroom drops under one fresh tranche
# (700 rows), so the next squeeze is caught early, not at 4 rows.
LESSONS_006_PATH="evidence/zeref-lessons-006/dialogue.jsonl"
FRESH_TRANCHE_ROWS=700
DICTIONARY=Path("evidence/zeref-dictionary-shelf/entries.jsonl")
# Exposure fix 2026-12-23: frac 0.05 gave about 146 rows at weight 1 in
# a pool near 10374, roughly 20 dictionary draws a round spread over
# 146 rows, so most words in the window were never drawn. Frac 0.08
# gives cap 242 at base 2788 and the recipe weights dictionary rows
# 3.0 bounded (zeref_training_recipe.DICTIONARY_WEIGHT), about one
# expected draw per window row per candidate. Still a bounded slice:
# the whole shelf rotates through across rounds, never poured in raw.
DICTIONARY_FRAC=0.16
DICTIONARY_FRESH_TAIL=96
DICTIONARY_WINDOW={}
EDUCATIONAL_SCREEN_BY_SOURCE={}
def dictionary_slice(base_rows,held):
 """Rotating dictionary window: frac 0.16 of base, deterministic cursor.

 Rows are built from shelf entries with source, license and origin on
 every row. The window rotates with ZEREF_CHAT_ROTATE_SEED so the whole
 shelf is seen across rounds. This is in addition to the instruct lane
 dictionary admission, which stays as it was. Definitions train whole:
 persona trim would cut the meaning the row exists to teach. Heldout
 prompt hashes are screened here too: 35 shelf words (friend,
 astronaut, adventure and kin) are recollection probe prompts, and
 the literal gate prompt set in held never contained them, so the
 slice could train the probe it is supposed to measure.
 """
 if not DICTIONARY.is_file():return []
 from zeref_teacher_distill import SECRET
 from zeref_talk_teacher import heldout_prompt_hashes,prompt_is_heldout
 from zeref_dictionary_shelf import validate_entry
 from zeref_educational_screen import load_oracle, prompt_hash
 heldout_hashes=load_oracle()["hashes"]
 gate_hashes={prompt_hash(q) for q in held}
 out=[];seen=set();heldout_excluded=0
 for r in map(json.loads,DICTIONARY.read_text().splitlines()):
  # The same provenance/shape validator used at ingestion and lookup.
  if not validate_entry(r):continue
  word=str(r.get("word") or "").strip()
  definition=str(r.get("definition") or "").strip()
  if not word or not definition or word.lower() in seen:continue
  seen.add(word.lower())
  q=f"What does {word} mean?"
  pos=str(r.get("part_of_speech") or "").strip()
  a=f"{word} ({pos}): {definition}" if pos else f"{word}: {definition}"
  if prompt_is_heldout(q,heldout_hashes) or prompt_hash(q) in gate_hashes:
   heldout_excluded+=1;continue
  if SECRET.search(q+" "+a):continue
  out.append({"mode":"chat","source":"zeref-dictionary-shelf","user":q,
   "assistant":a,"license":r.get("license"),"origin":r.get("source_url"),
   "dictionary_source":r.get("source"),"dictionary_example":r.get("example"),
   "dictionary_word":word,"dictionary_form":"definition",
   # Deterministic text-linked cond cluster (DERIVED assignment, not a
   # recorded live state): same part of speech, same bank vector.
   "cond_cluster":"dict-pos:"+(pos.lower() or "unknown")})
 DICTIONARY_WINDOW["heldout_excluded"]=heldout_excluded
 import re as _re
 match=_re.search(r"cycle-(\d+)$",os.environ.get("ZEREF_CHAT_ROTATE_SEED",""))
 cycle=int(match.group(1)) if match else 0
 cap=int(base_rows*DICTIONARY_FRAC/(1-DICTIONARY_FRAC))
 if len(out)<=cap:
  DICTIONARY_WINDOW.update({"shelf_rows":len(out),"window_rows":len(out),"fresh_rows":min(DICTIONARY_FRESH_TAIL,len(out)),"epoch":0,"offset":0})
  return _dictionary_unit_rows(out,cycle,heldout_hashes|gate_hashes)
 # Deterministic cursor, not random rotation: hash ordered shelf,
 # contiguous window by cycle, newest tranche always resident.
 # Every shelf word enters once per epoch; no word is left to chance.
 fresh=out[-DICTIONARY_FRESH_TAIL:]
 rest=sorted(out[:-DICTIONARY_FRESH_TAIL],key=lambda r:hashlib.sha256(r["user"].encode()).hexdigest())
 span=max(1,cap-len(fresh));offset=(cycle*span)%len(rest)
 window=[rest[(offset+i)%len(rest)] for i in range(span)]
 DICTIONARY_WINDOW.update({"shelf_rows":len(out),"window_rows":cap,"fresh_rows":len(fresh),"epoch":(cycle*span)//len(rest),"offset":offset,"cycle":cycle})
 window=window+fresh
 return _dictionary_unit_rows(window,cycle,heldout_hashes|gate_hashes)
def _dictionary_unit_rows(window,cycle=0,denied=None):
 """Convert the last bounded window rows in place to dictionary units.

 The old code built units from the first 24 words and replaced the
 last 24 fresh rows, duplicating early words and losing fresh words.
 Conversion now preserves each word exactly once, includes the
 example tail when the shelf entry carries one, and receipts the
 words and any fallback instead of silently returning plain rows.
 """
 try:
  from zeref_served_shape import _copy_row,_talk_teacher_block
  from zeref_talk_teacher import lesson_quality_ok,prompt_is_heldout
  import re
  count=min(48,len(window))
  units=[];words=[];use_words=[]
  for r in window[-count:] if count else []:
   word=r["user"].removeprefix("What does ").removesuffix(" mean?")
   definition=r["assistant"].split(": ",1)[-1]
   fact=f"{word} means {definition}"
   example=str(r.get("dictionary_example") or "").strip()
   prompt=r["user"];answer=definition;expected=definition;form="definition"
   # Every even cycle trains definitions. On odd cycles at most eight
   # fresh units train usage from an actual clean licensed sentence.
   # No extra rows, no fabricated examples, no loss of word coverage.
   use_prompt=f"Use the word {word} in a sentence."
   quality=lesson_quality_ok({"topic":f"use of {word}",
                             "question":use_prompt,"lesson":example},
                            use_prompt,facts={})[0] if example else False
   if (cycle%2 and len(use_words)<8 and example and quality
       and example[0].isupper() and example[-1] in ".!?"
       and re.search(r"(?<![a-z])"+re.escape(word)+r"(?![a-z])",example,re.I)
       and not prompt_is_heldout(use_prompt,denied or set())):
    prompt=use_prompt;answer="Example: "+example;expected=example
    form="use";use_words.append(word)
   if example:
    fact+=f" Example: {example}"
   unit=_copy_row("dictionary_unit",[],prompt,answer,expected,
    teacher_block=_talk_teacher_block(fact,source="dictionary-shelf"))
   unit.update({"source":"zeref-dictionary-shelf","license":r.get("license"),
    "origin":r.get("origin"),"dictionary_source":r.get("dictionary_source"),
    "cond_cluster":r.get("cond_cluster"),"dictionary_unit":True,
    "dictionary_word":word,"dictionary_form":form,
    "dictionary_example":example or None})
   units.append(unit);words.append(word)
  DICTIONARY_WINDOW["dictionary_unit_rows"]=len(units)
  DICTIONARY_WINDOW["dictionary_unit_words"]=words
  DICTIONARY_WINDOW["dictionary_use_words"]=use_words
  DICTIONARY_WINDOW["dictionary_use_rows"]=len(use_words)
  DICTIONARY_WINDOW.pop("dictionary_unit_fallback",None)
  return window[:-len(units)]+units if units else window
 except Exception as exc:
  DICTIONARY_WINDOW["dictionary_unit_rows"]=0
  DICTIONARY_WINDOW["dictionary_unit_words"]=[]
  DICTIONARY_WINDOW["dictionary_use_words"]=[]
  DICTIONARY_WINDOW["dictionary_use_rows"]=0
  DICTIONARY_WINDOW["dictionary_unit_fallback"]=type(exc).__name__
  return window
# Zeref Funny 001 (2026-11-21, Cory: "make him funnier"): ~320 TEACHER-WRITTEN playful dad-and-son pairs
# (labelled "teacher-written, not Zeref output"; humor-probe-heldout.jsonl never loaded; deduped vs Gate v2 sets A/B and every
# heldout file by scripts/build_zeref_funny_001.py). OFF unless ZEREF_FUNNY_SHARE > 0: with it unset or 0 the mix
# and its manifest are byte-identical to before (no rows, no manifest key). Gates unchanged.
FUNNY=Path("evidence/zeref-funny-001/dialogue.jsonl");FUNNY_REPEAT=2
def funny_share():
 v=float(os.environ.get("ZEREF_FUNNY_SHARE","0") or "0")
 if not 0<=v<=0.10:raise ValueError("ZEREF_FUNNY_SHARE must be between 0 and 0.10")
 return v
def extra_slice(path,frac,repeat,base_rows,held):
 native_exact=path=="evidence/zeref-native-instruct-001/dialogue.jsonl"
 vision_practice=path in ("evidence/zeref-vision-grounding-001/dialogue.jsonl","evidence/zeref-cloud-vision-grounding-002/dialogue.jsonl","evidence/zeref-teacher-instruction-binding-001/dialogue.jsonl")
 if vision_practice:
  if path=="evidence/zeref-teacher-instruction-binding-001/dialogue.jsonl":
   from zeref_teacher_instruction_binding_pack import validate
  elif path=="evidence/zeref-cloud-vision-grounding-002/dialogue.jsonl":
   from zeref_cloud_vision_grounding_pack import validate
  else:
   from zeref_vision_grounding_pack import validate
  validate(Path.cwd(),gate_prompts=held)
 if path=="evidence/zeref-teacher-correction-c136/dialogue.jsonl":
  from zeref_teacher_correction_pack import validate
  validate(Path.cwd(),gate_prompts=held)
 if native_exact:
  from zeref_native_instruct_pack import validate
  validate(Path.cwd())
 if path=="evidence/zeref-instruct-loop-creative/dialogue.jsonl":
  from zeref_instruction_practice import validate
  validate(Path.cwd())
 if path=="evidence/zeref-contextual-category-001/dialogue.jsonl":
  from zeref_contextual_category_pack import validate
  validate(Path.cwd())
 if path in ("evidence/zeref-world-onboarding-002/dialogue.jsonl","evidence/zeref-world-onboarding-003/dialogue.jsonl"):
  from zeref_ledger_guard import count_world_onboarding_lessons
  count_world_onboarding_lessons(Path.cwd())
 if path=="evidence/zeref-talk-repair-129/dialogue.jsonl":
  from zeref_ledger_guard import count_talk_repair_lessons
  count_talk_repair_lessons(Path.cwd())
 if path=="evidence/zeref-sensory-education-001/dialogue.jsonl":
  from zeref_ledger_guard import count_sensory_education_lessons
  count_sensory_education_lessons(Path.cwd())
 p=Path(path)
 if not p.is_file():return []
 from zeref_teacher_distill import persona_style,SECRET
 from zeref_educational_screen import screen_mix_rows
 out=[];seen_talk_texts=[]
 lines=p.read_text().splitlines()
 source_rows,screen=screen_mix_rows(map(json.loads,lines),gate_prompts=held)
 EDUCATIONAL_SCREEN_BY_SOURCE[path]=screen
 for idx,r in enumerate(source_rows):
  if path=="evidence/zeref-talk-lessons/dialogue.jsonl":
   # Talk lessons enter training only as complete TAUGHT records:
   # PASS-reviewed teacher provenance required. Anything else is skipped.
   from zeref_talk_teacher import validate_talk_lesson_row
   if not validate_talk_lesson_row(r,seen_talk_texts):continue
   seen_talk_texts.append(str(r.get("assistant") or ""))
  if path in ("evidence/zeref-live-dialogue/dialogue.jsonl","evidence/zeref-live-learning/dialogue.jsonl"):
   from zeref_live_learning import validate_live_row
   if not validate_live_row(r,curriculum=path.endswith("live-dialogue/dialogue.jsonl")):continue
  if path=="evidence/zeref-growing-self-study/dialogue.jsonl":
   # Self-study rows enter training only as complete TAUGHT records:
   # label, supported license, and source origin all required. Anything
   # else in the file is skipped, never trained on.
   from zeref_self_study_training import validate_self_study_row
   if not validate_self_study_row(r):continue
  q=r["user"].strip()
  # Validated TAUGHT rows train verbatim. persona_style truncates to two
  # sentences and would cut "Rawr." off the identity lesson and the
  # measured line off the senses lesson after admission already screened
  # the full text. Other extra sources keep the persona trim.
  # Lessons-006 also trains verbatim (2026-12-22 force feed audit):
  # persona trim cut 1650 of 4401 answers and 131 lost their expect
  # regex, including the long rows Cory ordered. Authored lessons are
  # screened at authoring time, same trust shape as TAUGHT rows.
  a=(r["assistant"].strip() if path in (
      "evidence/zeref-talk-lessons/dialogue.jsonl",
      "evidence/zeref-growing-self-study/dialogue.jsonl",
      "evidence/zeref-live-dialogue/dialogue.jsonl",
      "evidence/zeref-live-learning/dialogue.jsonl",
      "evidence/zeref-world-onboarding-001/dialogue.jsonl",
      "evidence/zeref-world-onboarding-002/dialogue.jsonl",
      "evidence/zeref-world-onboarding-003/dialogue.jsonl",
      "evidence/zeref-talk-repair-129/dialogue.jsonl",
      "evidence/zeref-sensory-education-001/dialogue.jsonl",
      "evidence/zeref-native-instruct-001/dialogue.jsonl",
      "evidence/zeref-contextual-category-001/dialogue.jsonl",
      "evidence/zeref-instruct-loop-creative/dialogue.jsonl",
      "evidence/zeref-vision-grounding-001/dialogue.jsonl",
      "evidence/zeref-cloud-vision-grounding-002/dialogue.jsonl",
      "evidence/zeref-teacher-instruction-binding-001/dialogue.jsonl",
      "evidence/zeref-teacher-correction-c136/dialogue.jsonl",
      LESSONS_006_PATH)
     else persona_style(r["assistant"].strip()))
  if not a or (len(a.split())<2 and not native_exact) or q.lower() in held or SECRET.search(q+" "+a):continue
  row={"mode":"chat","source":r["source"],"user":q,"assistant":a}
  if vision_practice:
   row["served_shape"]=True
   row["messages"]=r["messages"]
  for k in("lyrics_source","song","numbers","label","license","origin","author","attribution","source_url","revision_id","bank_id","license_url","narrator","speaker_label","narration_provenance","topic","form","curriculum","training_status","study_topic","memory_sequence","memory_hash","measurement_claim"):
   if k in r:row[k]=r[k]
  # Cond relationship: subject rows carry a deterministic cluster key;
  # rows recorded live may carry their exact cond62 + mask + source.
  # Both were previously dropped here, so training cond could not be
  # related to the text at all. Labels ride with the row.
  if r.get("subject"):row["cond_cluster"]="subject:"+str(r["subject"])
  for k in("recorded_cond62","recorded_cond62_mask","recorded_cond_source"):
   if k in r:row[k]=r[k]
  # Keep the already validated public producer proof through tokenization.
  # It contains hashes/labels/tick only, never owner text or device data.
  if "recorded_cond_proof" in (r.get("provenance") or {}):
   row["recorded_cond_proof"]=(r["provenance"])["recorded_cond_proof"]
  if r.get("label") in ("TAUGHT","TAUGHT_CANDIDATE") and r.get("source") in ("zeref-talk-teacher","zeref-self-study-taught","zeref-live-dialogue","zeref-owner-talk","zeref-autonomous-study","zeref-world-onboarding-001","zeref-world-onboarding-002","zeref-world-onboarding-003","zeref-talk-repair-129","zeref-sensory-education-001","zeref-native-instruct-001","zeref-contextual-category-001","zeref-instruct-loop-creative","zeref-vision-grounding-001","zeref-cloud-vision-grounding-002","zeref-teacher-instruction-binding-001","zeref-teacher-correction-c136"):
   # The original line remains in the append-only corpus. Bind the sampler
   # receipt to those bytes, not to the transient served-shape context.
   row["admission_sha256"]=hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()
   if r.get("provenance",{}).get("dictionary_source_url"):
    row["source_url"]=r["provenance"]["dictionary_source_url"]
  out+=[row]*repeat
 if path==LESSONS_006_PATH:
  # Mark the newest ADMITTED lessons rows, not the newest file
  # lines: a held, secret or too-short row inside the last 700
  # lines used to shrink the tranche below 700 with no receipt
  # saying so. The recipe bounds the weight; older lessons stay 1.
  for row in out[-FRESH_TRANCHE_ROWS:]:
   row["fresh_tranche"]=True
  for row in out[-160:]:
   row["fresh_tail"]=True
 cap=int(base_rows*frac/(1-frac))
 if len(out)>cap:
  import random as _r
  rng=_r.Random("extra:"+path+os.environ.get("ZEREF_CHAT_ROTATE_SEED","0"))
  fresh_idx=[i for i,r in enumerate(out) if r.get("fresh_tranche")]
  if fresh_idx:
   # The cap shuffle must never eat the fresh tranche: as lessons
   # grow past the cap, truncating a shuffled pool would keep a
   # random subset of the newest 700 and the fresh dose would
   # shrink silently. Fresh rows always enter; the shuffle only
   # chooses which older rows fill the rest of the cap. Original
   # order is restored so served-shape priors still precede rows.
   rest_idx=[i for i in range(len(out)) if i not in set(fresh_idx)]
   rng.shuffle(rest_idx)
   keep=set(fresh_idx)|set(rest_idx[:max(0,cap-len(fresh_idx))])
   out=[r for i,r in enumerate(out) if i in keep]
  else:
   rng.shuffle(out);out=out[:cap]
 return out
# Zeref World 001 (2026-10-31, Cory's yes at 1:10 AM CT): word-for-word Simple English Wikipedia leads
# (CC BY-SA 4.0, per-row oldid source) + GSM8K train problems (MIT). Capped at WORLD_SHARE of the final mix
# (0.10-0.15). Rows sharing >=half their content words with ANY gate prompt or ANY evidence/*/heldout*.jsonl
# prompt are dropped. heldout.jsonl of world-001 is never loaded. Order by sha256 (no random).
WORLD=Path("evidence/zeref-world-001/qa.jsonl");WORLD_SHARE=0.12
_WSW=set("a an the is are was were what who where when why how do does did of in on to and or for with by it its this that be your you i my me he she they his her their can which as at from has have had there about tell".split())
def _wwords(s):
 import re
 return {w for w in re.sub(r"[^a-z0-9 ]"," ",s.lower()).split() if w not in _WSW}
def world_gate_prompts():
 g=set(held)
 def walk(o):
  if isinstance(o,dict):[walk(v) for v in o.values()]
  elif isinstance(o,list):[walk(v) for v in o]
  elif isinstance(o,str):g.add(o)
 gp=Path(__file__).parent/"zeref_gate_sets_v2.json"
 if gp.is_file():walk(json.loads(gp.read_text()))
 for f in sorted(Path("evidence").glob("*/heldout*.jsonl")):
  for l in f.read_text().splitlines():
   try:r=json.loads(l)
   except Exception:continue
   for k in("user","prompt","question"):
    if isinstance(r.get(k),str):g.add(r[k])
 return [w for w in map(_wwords,g) if w]
def world_overlaps(q,gate):
 s=_wwords(q)
 return bool(s) and any(len(s&t)/len(s|t)>=0.5 for t in gate)
def world_slice(other_rows):
 if not WORLD.is_file():return []
 from zeref_teacher_distill import SECRET
 from zeref_educational_screen import screen_mix_rows
 gate=world_gate_prompts();out=[]
 source_rows,screen=screen_mix_rows((r for r in map(json.loads,WORLD.read_text().splitlines()) if r.get("split")=="bank"),gate_prompts=held)
 EDUCATIONAL_SCREEN_BY_SOURCE[str(WORLD)]=screen
 for r in source_rows:
  q,a=r["user"].strip(),r["assistant"].strip()
  if not a or q.lower() in held or SECRET.search(q+" "+a) or world_overlaps(q,gate):continue
  out.append({"mode":"chat","source":"zeref-world-001","user":q,"assistant":a,"license":r["license"],"attribution":r["author"],"origin":r["source"]})
 out.sort(key=lambda x:hashlib.sha256((x["user"]+os.environ.get("ZEREF_CHAT_ROTATE_SEED","0")).encode()).hexdigest())
 return out[:int(other_rows*WORLD_SHARE/(1-WORLD_SHARE))]
def main(dolly,out):
 EDUCATIONAL_SCREEN_BY_SOURCE.clear()
 rows=[]
 for r in map(json.loads,open("evidence/final-whole-organism-001/corpus/TRAIN.jsonl")):
  if (r.get("training_allowed") is True and r.get("memory_scope")=="none" and
      r.get("review_status")=="REVIEWED_CLEAN" and r.get("role_or_type")=="supervised_dialogue"):
   lines=[l for l in r["text"].split("\n") if l.strip()]
   if len(lines)==2 and lines[0].startswith("Dad: ") and lines[1].startswith("Zeref: "):
    q,a=lines[0][5:].strip(),lines[1][7:].strip()
    if q.lower() not in held:rows.append({"mode":"chat","source":"zeref-reviewed-dialogue","user":q,"assistant":a})
 if DAD_VOICE.is_file():
  for r in map(json.loads,DAD_VOICE.read_text().splitlines()):
   if r["user"].strip().lower() not in held:
    rows+= [{"mode":"chat","source":"zeref-dad-voice-001","user":r["user"],"assistant":r["assistant"]}]*DAD_REPEAT
 raw=Path(dolly).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=DOLLY_SHA:raise ValueError("dolly revision mismatch")
 d=[json.loads(l) for l in raw.splitlines() if l.strip()]
 d=[x for x in d if not x["context"] and len(x["response"])<=160 and len(x["instruction"])<=160
    and x["category"] in ("open_qa","general_qa","brainstorming","creative_writing","classification")
    and x["instruction"].strip().lower() not in held]
 # Fix 002: rotate a FRESH Dolly sample each cycle (seeded by the run id) so the same
 # 1200 rows are not replayed ~26x across cycles (overfit -> chat ref_nll rise).
 import os
 rot=os.environ.get("ZEREF_CHAT_ROTATE_SEED","20261015")
 random.Random(f"dolly:{rot}").shuffle(d)
 for x in d[:MAX_DOLLY]:
  rows.append({"mode":"chat","source":"dolly-15k-cc-by-sa-3.0","user":x["instruction"].strip(),"assistant":x["response"].strip()})
 # Alien Injection 001 (2026-10-17): a small capped slice of the TALK-006 authored alien
 # dialogues (train split only), each passing the persona style filter, secret filter,
 # held-prompt exclusion and a degeneracy check. <=6% of the mix. Gates unchanged.
 alien=alien_slice(len(rows),held)
 rows+=alien
 music=music_slice(len(rows),held)
 rows+=music
 warm=warm_slice(len(rows),held)
 rows+=warm
 play=play_slice(len(rows),held)
 rows+=play
 knowledge=knowledge_slice(len(rows),held)
 rows+=knowledge
 extra_counts={}
 base=len(rows)
 for path,frac,rep in EXTRA:
  ex=extra_slice(path,frac,rep,base,held);rows+=ex
  for r in ex:extra_counts[r["source"]]=extra_counts.get(r["source"],0)+1
 from zeref_educational_screen import prompt_hash
 taught_questions={prompt_hash(r["user"]) for r in rows if r.get("label")=="TAUGHT"}
 dictionary=dictionary_slice(base,held)
 unique_dictionary=[r for r in dictionary if prompt_hash(r["user"]) not in taught_questions]
 DICTIONARY_WINDOW["already_taught"]=len(dictionary)-len(unique_dictionary)
 DICTIONARY_WINDOW["window_rows"]=len(unique_dictionary)
 dictionary=unique_dictionary
 from zeref_training_recipe import dictionary_receipt
 DICTIONARY_WINDOW["training_receipt"]=dictionary_receipt(dictionary)
 rows+=dictionary
 fshare=funny_share();funny=[]
 if fshare>0:
  fgate=world_gate_prompts()
  funny=[r for r in extra_slice(str(FUNNY),fshare,FUNNY_REPEAT,base,held) if not world_overlaps(r["user"],fgate)];rows+=funny
 world=world_slice(len(rows));rows+=world
 from zeref_public_training import slice_rows
 public_training,public_training_receipt=slice_rows(Path.cwd(),base,rows,held,seed=rot)
 rows+=public_training
 from zeref_educational_screen import screen_mix_rows,verify_mix_rows
 rows,pre_shape_screen=screen_mix_rows(rows,gate_prompts=held,exclude_unhashable_candidates=True)
 # Served-shape share (Cory, fix 3). Same authored rows, about 15%, chosen by a
 # seeded hash that is not the rotation seed. Heldout, gate, and eval prompts
 # stay out of the row and out of the prior-turn pool.
 from zeref_served_shape import apply_served_shape,build_talk_copy_rows,load_forbidden_texts,load_recorded,load_training_encoder,talk_copy_manifest
 forbidden=set(held)|load_forbidden_texts()
 served_shape=apply_served_shape(rows,forbidden,load_recorded(),load_training_encoder())
 # Talk copy shape (2026-12-26, lane F): rows built by
 # assemble_talk_messages itself, so senses, lesson, teacher,
 # resident history, and grounded scaffold train in serving order.
 # Screened against held, gate, and hashed heldout prompts inside
 # build_talk_copy_rows, which fails closed without the hash screen.
 talk_copy_rows=build_talk_copy_rows(forbidden)
 rows+=talk_copy_rows
 rows,post_shape_screen=screen_mix_rows(rows,gate_prompts=held)
 final_screen=verify_mix_rows(rows,gate_prompts=held)
 talk_copy=talk_copy_manifest([r for r in rows if r.get("talk_copy")])
 from zeref_training_recipe import fresh_tranche_guard
 fresh_tranche=fresh_tranche_guard(rows,20.0,exact=True)  # fail closed at mix build if the newest tranche is lost or partial
 body="".join(json.dumps(r,sort_keys=True)+"\n" for r in rows).encode()
 Path(out).write_bytes(body)
 man={"schema":"zeref-chat-mix-v2","rows":len(rows),"jsonl_sha256":hashlib.sha256(body).hexdigest(),
  "zeref_dialogue_rows":sum(r["source"]=="zeref-reviewed-dialogue" for r in rows),
  "dad_voice_rows":sum(r["source"]=="zeref-dad-voice-001" for r in rows),"dad_voice_repeat":DAD_REPEAT,"dolly_rotation_seed":rot,
  "dad_voice_provenance":"evidence/zeref-dad-voice-001 (original pairs written 2026-10-15 for Cory)",
  "dolly":{"revision":DOLLY_REV,"sha256":DOLLY_SHA,"license":"CC-BY-SA-3.0",
   "attribution":"Databricks, databricks-dolly-15k (Conover et al. 2023)",
   "license_url":"https://creativecommons.org/licenses/by-sa/3.0/"},
  "alien_injection_rows":len(alien),"alien_injection_max_fraction":ALIEN_MAX_FRACTION,"alien_source":"scripts/build_zeref_talk006_alien_corpus.py (authored supervision, train split)",
  "music_rows":len(music),"music_max_fraction":MUSIC_MAX_FRACTION,"music_source":"evidence/zeref-music-001/dialogue.jsonl (authored, themes of Cory's own songs, no lyrics)",
  "warm_rows":len(warm),"warm_max_fraction":WARM_MAX_FRACTION,"warm_source":"evidence/zeref-warm-001/dialogue.jsonl (authored, no private transcripts)",
  "play_rows":len(play),"play_max_fraction":PLAY_MAX_FRACTION,"play_source":"evidence/zeref-ibm-play-001/dialogue.jsonl (authored, seeded by IBM heart seed v5)",
  "knowledge_rows":len(knowledge),"knowledge_max_fraction":KNOW_MAX_FRACTION,"knowledge_source":str(KNOW)+" (authored, fact-checked, held-prompt near-duplicates removed)",
  "public_training":public_training_receipt,
  "extra_sources":{"rows_by_source":extra_counts,"caps":{p:f for p,f,_ in EXTRA},
   "educational_heldout_screen":{"source_screens":EDUCATIONAL_SCREEN_BY_SOURCE,"pre_shape":pre_shape_screen,"post_shape":post_shape_screen,"final":final_screen},
   "lyrics_label":"Rainbows On My Face = Emeth clean text; other songs = whisper machine transcript (may contain errors); Fa Ra Me Sleepy skipped",
   "music_numbers":"measured from audio by scripts/build_zeref_songs_002.py; raw audio never committed",
   "voice_guide_excluded":"invented fear (left in the dark) and the goodbye line tied to it"},
  "dictionary_rows":len(dictionary),"dictionary_frac":DICTIONARY_FRAC,"dictionary_window":DICTIONARY_WINDOW,
  "dictionary_source":"evidence/zeref-dictionary-shelf/entries.jsonl (Wiktionary definitions, CC-BY-SA-4.0, source URL and license on every row; deterministic cursor window plus newest tranche, instruct lane unchanged)",
  "world_rows":len(world),"world_share":WORLD_SHARE,"world_source":"evidence/zeref-world-001/qa.jsonl (Simple English Wikipedia contributors, CC BY-SA 4.0; GSM8K Cobbe et al. 2021, MIT; per-row source+licence kept; gate/held-out overlaps removed)",
 "private_transcripts":False,"chat_test_prompts_excluded":True,
 "fresh_tranche":fresh_tranche,
 "served_shape":served_shape,"talk_copy_shape":talk_copy}
 if fshare>0:
  man["funny"]={"rows":len(funny),"share":fshare,"repeat":FUNNY_REPEAT,"source":str(FUNNY),
   "label":"teacher-written, not Zeref output (Grok Bot for Cory, 2026-11-21); humor-probe-heldout.jsonl never loaded"}
 Path(out).with_suffix(".manifest.json").write_text(json.dumps(man,indent=1,sort_keys=True)+"\n")
 print("ZEREF_CHAT_MIX="+json.dumps({k:man[k] for k in("rows","zeref_dialogue_rows","dad_voice_rows","jsonl_sha256","extra_sources")}))
if __name__=="__main__":main(*sys.argv[1:3])
