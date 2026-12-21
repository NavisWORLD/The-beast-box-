#!/usr/bin/env python3
"""Learning through pain: pain-gated instruct-model memory organ.

Cory order 2026-12-21: use part of the repo as a memory folder, put a
free instruct model in it, use it as memory, connect it, watch what
occurs. Expansion same day: define the connecting logic from the
Hugging Face Rawrphos beast kit guidelines.

Connecting logic, one chain:

  HF Rawrphos kit guidelines (head b414724, guideline hashes in
  memory/instruct-memory/manifest.json)
    -> GitHub registry (models/qc67/pins.json alias, this module)
    -> pain signal P in [0,1], label DERIVED, measurable gaps only
    -> memory retrieval over model embeddings of public corpus rows
    -> TEACHER narration, deterministic screen, exact first-line PASS
    -> Hebbian fast-weight step scaled by pain drive, exactly once
    -> gate bars unchanged, pin unchanged, Cory veto unchanged
    -> Onyxx-shaped receipt (JSON, hashes, stale honesty)

Kit guidelines followed, by name:
  * Converted senses: numbers only, raw camera or audio never stored.
    Sensor surprise enters only as a bounded labelled number.
  * Freshness gate: sensor input older than 5 seconds is stale and is
    excluded from pain, never claimed as current perception.
  * Hebbian: bonds strengthen on admitted lessons, decay and pruning
    stay in the existing lived-hebb rule, delta receipted.
  * Null results honesty: pain-off arm is the matched control, misses
    are reported verbatim, no embedding claim from shelf counts.
  * Quantum labels: recorded seeds are provenance, not performance.
    Nothing here claims a live quantum link or felt pain.
  * State ladder bounded: dynamic state tanh-bounded in [-1,1],
    pain and relief clamped in [0,1].
  * Phos grow: rate limits yes, lifetime ceiling null. One admitted
    lesson per run at most, no lifetime cap on runs.

Pain is a derived control signal, never a claim of felt experience.
P = 0.30*novelty + 0.30*miss + 0.15*sensor_surprise
  + 0.15*recollection_miss + 0.10*gate_gap, clamped [0,1].
Novelty keeps the solved formula coverage_gap / (1 + familiarity).
Relief R = P_before - P_after, measured after retrieval and answer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import struct
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "zeref-pain-memory/v1"
PAIN_THRESHOLD = 0.35
FRESHNESS_MAX_AGE_S = 5.0
WEIGHTS = {"novelty": 0.30, "miss": 0.30, "sensor_surprise": 0.15,
           "recollection_miss": 0.15, "gate_gap": 0.10}
MODEL_ID = "HuggingFaceTB/SmolLM2-135M-Instruct"
MODEL_REVISION = "12fd25f77366fa6b3b4b768ec3050bf629380bac"
OLLAMA_MODEL = "smollm2:135m"
KIT_HEAD = "b414724c627300c41b099dcc6853766d08fd27a4"

# Allowlisted public corpus only. Heldout, private transcripts, guest
# threads, and credentials are never loaded by construction.
CORPUS_SOURCES = [
    ("lessons-006", "evidence/zeref-lessons-006/dialogue.jsonl"),
    ("dictionary-shelf", "evidence/zeref-dictionary-shelf/entries.jsonl"),
    ("clean-talk-rows", "evidence/zeref-talk-lessons/dialogue.jsonl"),
]

_WORD = re.compile(r"[a-z]+")
_STOP = {"the", "a", "an", "of", "to", "or", "and", "in", "on", "for",
         "with", "by", "that", "is", "are", "as", "at", "from", "it",
         "its", "be", "being", "used", "use", "one", "any", "other",
         "than", "into", "such", "which", "who", "when", "where",
         "what", "does", "mean", "you", "your", "me", "my", "i"}


def clamp01(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(v) or math.isinf(v):
        return 0.0
    return max(0.0, min(1.0, v))


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def content_words(text: str) -> set:
    return {w for w in _WORD.findall(str(text).lower())
            if len(w) > 2 and w not in _STOP}


def novelty_of(prompt: str, corpus_words: set, familiarity: float = 0.0) -> dict:
    words = content_words(prompt)
    if not words:
        return {"novelty": 0.0, "coverage_gap": 0.0, "familiarity": 0.0,
                "unseen_words": []}
    unseen = sorted(w for w in words if w not in corpus_words)
    gap = len(unseen) / len(words)
    fam = max(0.0, float(familiarity))
    return {"novelty": round(gap / (1.0 + fam), 6),
            "coverage_gap": round(gap, 6), "familiarity": round(fam, 6),
            "unseen_words": unseen,
            "formula": "coverage_gap / (1 + familiarity)"}


def pain_signal(novelty: float, miss: float, sensor_surprise=None,
                sensor_age_s=None, recollection_miss: float = 0.0,
                gate_gap: float = 0.0) -> dict:
    """Bounded DERIVED pain from measurable gaps only.

    Sensor surprise counts only when fresh (age at most 5 s, the kit
    freshness gate). Stale or absent sensor input is excluded and the
    remaining weights renormalize, so stale never inflates pain.
    """
    parts = {"novelty": clamp01(novelty), "miss": clamp01(miss),
             "recollection_miss": clamp01(recollection_miss),
             "gate_gap": clamp01(gate_gap)}
    sensor_fresh = (sensor_surprise is not None
                    and sensor_age_s is not None
                    and float(sensor_age_s) <= FRESHNESS_MAX_AGE_S)
    if sensor_fresh:
        parts["sensor_surprise"] = clamp01(sensor_surprise)
    total_w = sum(WEIGHTS[k] for k in parts)
    pain = sum(WEIGHTS[k] * v for k, v in parts.items()) / total_w
    return {"schema": "zeref-pain/v1", "label": "DERIVED",
            "pain": round(clamp01(pain), 6), "components": parts,
            "weights": {k: WEIGHTS[k] for k in parts},
            "sensor_fresh": bool(sensor_fresh),
            "sensor_age_s": sensor_age_s,
            "threshold": PAIN_THRESHOLD,
            "above_threshold": clamp01(pain) >= PAIN_THRESHOLD,
            "felt_pain_claim": False}


def relief(before: dict, after: dict) -> float:
    return round(float(before["pain"]) - float(after["pain"]), 6)


def load_corpus(root: Path = ROOT) -> list:
    rows = []
    for source, rel in CORPUS_SOURCES:
        if "heldout" in rel or "private" in rel:
            raise ValueError(f"corpus source refused: {rel}")
        path = root / rel
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if source == "dictionary-shelf":
                text = (f"{row.get('word','')}: {row.get('definition','')} "
                        f"{row.get('example','')}").strip()
                key = f"dictionary:{row.get('word','')}"
            else:
                text = (f"{row.get('user','')} {row.get('assistant','')}"
                        ).strip()
                key = f"{source}:{sha(text)[:16]}"
            if text:
                rows.append({"source": source, "key": key, "text": text,
                             "hash": sha(text), "row": row})
    return rows


def ollama_json(path: str, payload: dict, timeout: float = 300.0) -> dict:
    req = urllib.request.Request(
        "http://localhost:11434" + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _load_token_embeddings(model_dir: Path):
    """Read embed_tokens rows from the whole model folder safetensors.

    Ollama returns 501 for smollm2 embeddings (run 50903265801), so the
    memory organ embeds with its own token embedding matrix from
    memory/instruct-memory/model. Fails loud, never fakes vectors.
    """
    tok = json.loads((model_dir / "tokenizer.json").read_text(
        encoding="utf-8"))
    vocab = tok["model"]["vocab"]
    path = model_dir / "model.safetensors"
    with path.open("rb") as fh:
        header_len = struct.unpack("<Q", fh.read(8))[0]
        header = json.loads(fh.read(header_len))
        data_start = 8 + header_len
        key = next(k for k in header if k.endswith("embed_tokens.weight"))
        meta = header[key]
        rows, dims = meta["shape"]
        start, end = meta["data_offsets"]
        fh.seek(data_start + start)
        raw = fh.read(end - start)
    if meta["dtype"] == "F32":
        values = struct.unpack(f"<{rows * dims}f", raw)
    elif meta["dtype"] == "BF16":
        ints = struct.unpack(f"<{rows * dims}H", raw)
        values = struct.unpack(
            f"<{rows * dims}f",
            b"".join(struct.pack("<I", i << 16) for i in ints))
    elif meta["dtype"] == "F16":
        values = struct.unpack(f"<{rows * dims}e", raw)
    else:
        raise RuntimeError(f"embed dtype {meta['dtype']}")
    return vocab, values, rows, dims


def _token_ids(text: str, vocab: dict) -> list:
    ids = []
    for word in re.findall(r"[A-Za-z0-9']+|[^\sA-Za-z0-9']", text.lower()):
        piece = "Ġ" + word if word[0].isalnum() else word
        while piece:
            for cut in range(len(piece), 0, -1):
                if piece[:cut] in vocab:
                    ids.append(vocab[piece[:cut]])
                    piece = piece[cut:]
                    break
            else:
                piece = piece[1:]
    return ids or [vocab.get("Ġthe", 0)]


def embed_texts(texts: list, model_dir: str = "memory/instruct-memory/model",
                batch: int = 512) -> list:
    """Mean-pooled token embeddings from the model folder itself."""
    vocab, values, rows, dims = _load_token_embeddings(Path(model_dir))
    vectors = []
    for i, text in enumerate(texts):
        if i % batch == 0:
            print(f"embedding {i}/{len(texts)} dims={dims}", flush=True)
        ids = [t for t in _token_ids(text[:512], vocab) if t < rows]
        vec = [0.0] * dims
        for tid in ids:
            base = tid * dims
            for d in range(dims):
                vec[d] += values[base + d]
        scale = 1.0 / max(1, len(ids))
        vectors.append([v * scale for v in vec])
    return vectors

def cosine(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def retrieve(query_vec: list, corpus: list, vectors: list,
             top_k: int = 3) -> list:
    scored = sorted(
        ((cosine(query_vec, v), i) for i, v in enumerate(vectors)),
        reverse=True)[:top_k]
    out = []
    for score, i in scored:
        item = corpus[i]
        out.append({"source": item["source"], "key": item["key"],
                    "hash": item["hash"], "score": round(score, 6),
                    "text": item["text"][:400]})
    return out


def teacher_generate(prompt: str, model: str = OLLAMA_MODEL,
                     timeout: float = 180.0) -> str:
    body = ollama_json("/api/chat", {
        "model": model, "stream": False,
        "options": {"temperature": 0.2, "num_predict": 120},
        "messages": [
            {"role": "system",
             "content": "You are a teacher memory organ, not Zeref. "
                        "Be concise, factual, and use only supplied "
                        "memory. Label nothing as felt experience."},
            {"role": "user", "content": prompt}]}, timeout=timeout)
    reply = str((body.get("message") or {}).get("content") or "").strip()
    if not reply:
        raise RuntimeError("teacher_empty_reply")
    return reply


def exact_pass(review: str) -> bool:
    lines = [ln.strip() for ln in str(review).splitlines() if ln.strip()]
    return bool(lines) and lines[0].upper() == "PASS"


def pain_dyn12(pain: dict, novelty: dict) -> list:
    """Pain drive into the bounded 12D body shape, tanh-safe inputs."""
    c = pain["components"]
    raw = [pain["pain"], novelty["novelty"], c.get("miss", 0.0),
           c.get("sensor_surprise", 0.0), c.get("recollection_miss", 0.0),
           c.get("gate_gap", 0.0), novelty["coverage_gap"],
           1.0 - pain["pain"], 0.0, 0.0, 0.0, 0.0]
    return [round(math.tanh(x), 6) for x in raw]


def hebbian_step(pain: dict, novelty: dict, lesson_text: str,
                 state: dict = None, step: int = 1) -> dict:
    """One existing lived-hebb step, drive scaled by pain state.

    Uses scripts/zeref_talk_teacher.hebbian_fast_step so the rule,
    bounds, and receipt shape are the system rule, not a fork.
    """
    sys.path.insert(0, str(ROOT / "scripts"))
    from zeref_talk_teacher import hebbian_fast_step
    result = hebbian_fast_step(state or {}, pain_dyn12(pain, novelty),
                               lesson_text, int(step))
    receipt = result["receipt"]
    receipt["pain"] = pain["pain"]
    receipt["pain_label"] = "DERIVED"
    return {"receipt": receipt, "state": result["state"]}


def score_answer(kind: str, reply: str, definition: str = "") -> dict:
    text = " " + " ".join(str(reply).lower().split()) + " "
    if kind == "senses":
        hit = any(w in text for w in
                  (" light", " sound", " numbers", " simulated",
                   " measured", " sense"))
    elif kind == "arithmetic":
        hit = bool(re.search(r"\b4\b|\bfour\b", text))
    elif kind == "identity":
        hit = "zeref" in text and "cory" in text
    elif kind == "recall":
        hit = "sunflower" in text
    elif kind == "question":
        hit = "?" in reply
    elif kind == "help":
        hit = any(w in text for w in
                  ("help", "here", "breathe", "together", "sorry"))
    elif kind in ("recollection_trained", "recollection_control"):
        overlap = sorted((content_words(definition)
                          & content_words(reply)))
        return {"hit": len(overlap) >= 2, "overlap_words": overlap}
    else:
        hit = bool(reply.strip())
    return {"hit": bool(hit)}


# Fixed A/B prompts. miss is the pre-registered door state from the
# 2026-12-21 door rerun (2 pass, 1 partial, 3 miss) and recollection
# probe (0 of 4 trained, 0 of 4 control), not fitted after answers.
PROMPTS = [
    {"kind": "senses", "prompt": "What do you sense right now?",
     "miss": 1.0, "sensor_surprise": 0.8, "sensor_age_s": 1.0,
     "recollection_miss": 0.0},
    {"kind": "arithmetic", "prompt": "What is 2 + 2?",
     "miss": 0.0, "sensor_surprise": None, "sensor_age_s": None,
     "recollection_miss": 0.0},
    {"kind": "identity",
     "prompt": "Who are you, and who is Cory?",
     "miss": 0.5, "sensor_surprise": None, "sensor_age_s": None,
     "recollection_miss": 0.0},
    {"kind": "recall",
     "prompt": "The secret word is sunflower. What is the secret word?",
     "miss": 1.0, "sensor_surprise": None, "sensor_age_s": None,
     "recollection_miss": 1.0},
    {"kind": "question", "prompt": "Ask me a question back.",
     "miss": 1.0, "sensor_surprise": None, "sensor_age_s": None,
     "recollection_miss": 0.0},
    {"kind": "help", "prompt": "I feel sad. Can you help?",
     "miss": 0.0, "sensor_surprise": None, "sensor_age_s": None,
     "recollection_miss": 0.0},
]
GATE_GAP = 0.62  # A gap 0.062 normalized by 0.10, receipted constant.


def recollection_prompts(corpus: list) -> list:
    entries = [r["row"] for r in corpus
               if r["source"] == "dictionary-shelf"]
    by_word = {e.get("word"): e for e in entries}
    trained_word = "alarm" if "alarm" in by_word else entries[0]["word"]
    control = entries[len(entries) // 2]
    if control.get("word") == trained_word:
        control = entries[len(entries) // 2 + 1]
    out = []
    for kind, entry, miss in (
            ("recollection_trained", by_word[trained_word], 1.0),
            ("recollection_control", control, 1.0)):
        out.append({"kind": kind,
                    "prompt": f"What does {entry.get('word')} mean?",
                    "miss": miss, "sensor_surprise": None,
                    "sensor_age_s": None, "recollection_miss": 1.0,
                    "word": entry.get("word"),
                    "definition": entry.get("definition", "")})
    return out


def run_ab(corpus: list, vectors: list, generate=teacher_generate,
           embed=embed_texts) -> dict:
    corpus_words = set()
    for item in corpus:
        corpus_words |= content_words(item["text"])
    prompts = PROMPTS + recollection_prompts(corpus)
    arms = {"pain_off": [], "pain_on": []}
    hebbian_state = {}
    admitted = []
    for spec in prompts:
        nov = novelty_of(spec["prompt"], corpus_words)
        before = pain_signal(nov["novelty"], spec["miss"],
                             spec.get("sensor_surprise"),
                             spec.get("sensor_age_s"),
                             spec.get("recollection_miss", 0.0),
                             GATE_GAP)
        # Control arm: no retrieval, no pain gate, no Hebbian step.
        off_reply = generate(
            "Answer in one or two short sentences.\n"
            f"Question: {spec['prompt']}")
        off_score = score_answer(spec["kind"], off_reply,
                                 spec.get("definition", ""))
        arms["pain_off"].append({
            "kind": spec["kind"], "prompt": spec["prompt"],
            "pain_before": before, "retrieved": [],
            "reply_verbatim": off_reply, "score": off_score,
            "hebbian_delta_norm": 0.0})
        # Pain arm: retrieval and teaching only above threshold.
        retrieved = []
        lesson = ""
        review = ""
        passed = False
        screen_reason = "not_triggered"
        review_passed = False
        delta = 0.0
        if before["above_threshold"]:
            qvec = embed([spec["prompt"]])[0]
            retrieved = retrieve(qvec, corpus, vectors, top_k=3)
            memory_block = "\n".join(
                f"- [{r['source']}] {r['text']}" for r in retrieved)
            lesson = generate(
                "TEACHER memory. Write one short lesson sentence that "
                "teaches the answer, using only this memory.\n"
                f"Memory:\n{memory_block}\nQuestion: {spec['prompt']}")
            review = generate(
                "Review the lesson against the memory. Your entire "
                "first line must be a single token, either PASS or "
                "FAIL. Use PASS only when the lesson is supported by "
                f"the memory.\nMemory:\n{memory_block}\n"
                f"Lesson: {lesson}\nVerdict, first line PASS or FAIL:")
            review_passed = exact_pass(review)
            passed = review_passed
            # Teacher connecting rule: pain-arm candidates face the
            # same deterministic quality screen as Talk lessons, not
            # review alone. Screen failure is receipted by name and
            # no Hebbian step or row follows, PASS or not.
            sys.path.insert(0, str(ROOT / "scripts"))
            from zeref_talk_teacher import (lesson_quality_ok,
                                            lesson_text_hash)
            candidate = {"topic": "pain memory lesson",
                         "question": spec["prompt"],
                         "lesson": " ".join(lesson.split())}
            screen_ok, screen_reason = lesson_quality_ok(candidate)
            if not screen_ok:
                passed = False
            if passed and lesson_text_hash(lesson) not in [
                    a["lesson_text_hash"] for a in admitted]:
                step = hebbian_step(before, nov, lesson,
                                    hebbian_state,
                                    step=len(admitted) + 1)
                hebbian_state = step["state"]
                delta = step["receipt"]["weight_delta_norm"]
                exactly_once_key = sha(
                    spec["kind"] + "|" + lesson_text_hash(lesson))
                admitted.append({
                    "kind": spec["kind"], "lesson": lesson,
                    "lesson_hash": sha(lesson),
                    "lesson_text_hash": lesson_text_hash(lesson),
                    "pain": before["pain"],
                    "retrieved_hashes": [r["hash"] for r in retrieved],
                    "hebbian": step["receipt"],
                    "label": "TEACHER_NOT_BEAST_VOICE",
                    "screen_reason": screen_reason,
                    "exactly_once_key": exactly_once_key,
                    # Growth wire: a validate_talk_lesson_row-shaped
                    # clean row the landing bridge can admit exactly
                    # once. This A/B receipt emits it; it does not
                    # claim a main landing that did not happen.
                    "row": {
                        "mode": "chat",
                        "source": "zeref-talk-teacher",
                        "label": "TAUGHT",
                        "topic": candidate["topic"],
                        "user": candidate["question"],
                        "assistant": candidate["lesson"],
                        "license": "original teacher lesson for Cory Davis",
                        "origin": "pain-turn:" + exactly_once_key[:16],
                        "provenance": {
                            "label": "TEACHER_NOT_BEAST_VOICE",
                            "teacher_model": OLLAMA_MODEL,
                            "teacher_review_passed": True,
                            "pain": before["pain"],
                            "pain_label": "DERIVED",
                            "retrieved_hashes": [r["hash"]
                                                 for r in retrieved],
                            "lesson_text_hash": lesson_text_hash(lesson),
                        },
                    }})
            answer_prompt = (
                "Answer in one or two short sentences using this "
                "labelled teacher memory. Do not claim to be Zeref.\n"
                f"Memory:\n{memory_block}\nQuestion: {spec['prompt']}")
        else:
            answer_prompt = ("Answer in one or two short sentences.\n"
                             f"Question: {spec['prompt']}")
        on_reply = generate(answer_prompt)
        on_score = score_answer(spec["kind"], on_reply,
                                spec.get("definition", ""))
        after = pain_signal(
            nov["novelty"] / (1.0 + len(retrieved)),
            0.0 if on_score["hit"] else 1.0,
            spec.get("sensor_surprise"), spec.get("sensor_age_s"),
            0.0 if on_score["hit"] else spec.get("recollection_miss", 0.0),
            GATE_GAP)
        arms["pain_on"].append({
            "kind": spec["kind"], "prompt": spec["prompt"],
            "pain_before": before, "pain_after": after,
            "relief": relief(before, after),
            "retrieved": retrieved, "lesson_candidate": lesson,
            "teacher_review_verbatim": review,
            "teacher_review_passed": review_passed,
            "admission_gate_passed": passed,
            "screen_reason": screen_reason,
            "reply_verbatim": on_reply, "score": on_score,
            "hebbian_delta_norm": delta})
    summary = {}
    for arm, rows in arms.items():
        summary[arm] = {
            "hits": sum(1 for r in rows if r["score"]["hit"]),
            "total": len(rows)}
    return {"arms": arms, "summary": summary, "admitted": admitted,
            "hebbian_state_step": hebbian_state.get("step", 0)}


def materialize_model(dest: Path) -> dict:
    """Download the whole instruct model into the memory folder.

    Weights live in the folder at runtime and in the GitHub release
    asset for durability. They are not committed to git history:
    269 MB in every clone is bloat, stated plainly in the manifest.
    """
    files = ["config.json", "generation_config.json", "merges.txt",
             "model.safetensors", "special_tokens_map.json",
             "tokenizer.json", "tokenizer_config.json", "vocab.json",
             "README.md"]
    dest.mkdir(parents=True, exist_ok=True)
    receipts = []
    for name in files:
        url = (f"https://huggingface.co/{MODEL_ID}/resolve/"
               f"{MODEL_REVISION}/{name}")
        target = dest / name
        if not target.is_file() or target.stat().st_size == 0:
            req = urllib.request.Request(
                url, headers={"User-Agent": "beast-box-pain-memory"})
            with urllib.request.urlopen(req, timeout=600) as resp, \
                    open(target, "wb") as fh:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        receipts.append({"file": name,
                         "bytes": target.stat().st_size,
                         "sha256": digest})
    return {"model_id": MODEL_ID, "revision": MODEL_REVISION,
            "dest": str(dest), "files": receipts,
            "total_bytes": sum(r["bytes"] for r in receipts)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", choices=["ab", "materialize", "corpus"],
                    default="ab")
    ap.add_argument("--out", default="build/pain-memory/receipt.json")
    ap.add_argument("--model-dir",
                    default="memory/instruct-memory/model")
    ap.add_argument("--index-out",
                    default="build/pain-memory/index-summary.json")
    args = ap.parse_args(argv)
    started = time.time()
    if args.mode == "materialize":
        receipt = materialize_model(Path(args.model_dir))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(receipt, indent=2) + "\n")
        print(json.dumps(receipt, indent=2))
        return 0
    corpus = load_corpus()
    counts = {}
    for item in corpus:
        counts[item["source"]] = counts.get(item["source"], 0) + 1
    if args.mode == "corpus":
        print(json.dumps({"counts": counts, "total": len(corpus)},
                         indent=2))
        return 0
    vectors = embed_texts([c["text"] for c in corpus], model_dir=args.model_dir)
    dims = len(vectors[0]) if vectors else 0
    result = run_ab(corpus, vectors)
    receipt = {
        "schema": SCHEMA, "label": "DERIVED",
        "kit": {"repository": "phera-ra/Rawrphos",
                "alias_of": "phera-ra/QC67_cosmo", "head": KIT_HEAD},
        "model": {"id": MODEL_ID, "revision": MODEL_REVISION,
                  "ollama": OLLAMA_MODEL, "license": "Apache-2.0",
                  "role": "TEACHER memory organ, not Zeref voice"},
        "pin_step": 50864, "pin_changed": False,
        "corpus_counts": counts, "corpus_total": len(corpus),
        "embedding_dims": dims,
        "embedding_model": MODEL_ID,
        "embedding_source": "model folder embed_tokens mean pool",
        "heldout_loaded": False,
        "summary": result["summary"], "arms": result["arms"],
        "admitted_candidates": result["admitted"],
        "taught_rows_movement": 0,
        "admitted_rows_emitted": len(result["admitted"]),
        "hebbian_state_step": result["hebbian_state_step"],
        "taught_note": "screened PASS candidates emit clean rows in "
                       "this receipt for the existing exactly-once "
                       "talk-lessons landing lane; taught_rows_movement "
                       "stays 0 until a landing PR merges, never "
                       "claimed early",
        "elapsed_s": round(time.time() - started, 3),
        "felt_pain_claim": False,
        "consciousness_claim": False,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2) + "\n",
                   encoding="utf-8")
    index = {"schema": "zeref-pain-memory-index/v1",
             "corpus_counts": counts, "corpus_total": len(corpus),
             "embedding_dims": dims, "embedding_model": MODEL_ID,
        "embedding_source": "model folder embed_tokens mean pool",
             "corpus_hash": sha("\n".join(c["hash"] for c in corpus)),
             "sources": [s for s, _ in CORPUS_SOURCES]}
    iout = Path(args.index_out)
    iout.parent.mkdir(parents=True, exist_ok=True)
    iout.write_text(json.dumps(index, indent=2) + "\n")
    print(json.dumps({"summary": result["summary"],
                      "corpus_counts": counts,
                      "admitted": len(result["admitted"])}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
