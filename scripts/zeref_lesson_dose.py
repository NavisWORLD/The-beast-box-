"""Bounded first exposures for the screened, encoded chat pool only.

A lesson admitted once can be rehearsed. Membership is never a kept draw.
Stay within the existing batch, optimizer, clock, spike and EMA budgets.
"""
from collections import Counter, deque
from hashlib import sha256
import json
import re

RECALL_INTERVAL = 4
RECALL_CAP = 8
PROTECTED_RECALL_CAP = 640
PROTECTED_RECALL_PER_BATCH = 4
PROTECTED_RECALL_PER_SOURCE = 2


def recall_feedback(path, pin):
    """Read one exact previously published measurement, never lesson text.

    Only original TAUGHT source identities with misses become eligible for
    the existing rehearsal reservation. No controls or test prompts enter
    the pool. Absent, stale, or malformed feedback is not a training veto.
    """
    result = {"status": "unavailable", "targets": [], "receipt_sha256": None}
    try:
        outer = json.loads(path.read_bytes())
        if hasattr(pin, "read_bytes"):
            pin = json.loads(pin.read_bytes())
        checkpoint = pin["checkpoint_sha256"]
        step = pin["training_steps"]
        if outer.get("schema") != "zeref-public-recollection/v1" or outer.get("checkpoint_sha256") != checkpoint or outer.get("pin_step") != step:
            return {**result, "status": "stale_or_mismatched"}
        raw = outer["raw_receipt_json"].encode("utf-8")
        if sha256(raw).hexdigest() != outer["raw_receipt_sha256"]:
            return {**result, "status": "invalid"}
        try:
            from .zeref_public_recollection import validate
        except ImportError:
            from zeref_public_recollection import validate
        doc = validate(raw, step, checkpoint, str(outer["workflow_run_id"]), str(outer["workflow_run_attempt"]))
        misses = {r["topic"] for r in doc["verbatim"]["candidate"]["taught"] if r["hit"] is False}
        targets = sorted({x["source_row_sha256"] for x in doc["plan"]["taught"] if x["topic"] in misses})
        if any(len(h) != 64 or any(c not in "0123456789abcdef" for c in h) for h in targets):
            return {**result, "status": "invalid"}
        try:
            from .zeref_educational_screen import prompt_hash
        except ImportError:
            from zeref_educational_screen import prompt_hash
        # Denylist only: no heldout text may become training input.
        probe_hashes = sorted({prompt_hash(q) for role in ("taught", "control")
                               for r in doc["plan"][role] for q in r["prompts"].values()})
        return {"status": "verified", "targets": targets[:4], "probe_prompt_hashes": probe_hashes, "receipt_sha256": outer["raw_receipt_sha256"], "pin": step, "checkpoint_sha256": checkpoint}
    except (ValueError, OSError, TypeError, KeyError, AttributeError, IndexError, ImportError):
        return result


def identity(row):
    keys = ("source", "user", "assistant", "license", "origin")
    if not all(isinstance(row.get(k), str) and row[k].strip() for k in keys):
        raise ValueError("missing taught row provenance")
    return sha256(json.dumps([row[k] for k in keys], ensure_ascii=False,
                             separators=(",", ":")).encode()).hexdigest()


def link(row, entry, study_hash=None):
    src = row.get("source")
    if row.get("label") in ("TAUGHT", "TAUGHT_CANDIDATE") and src in ("zeref-talk-teacher", "zeref-self-study-taught", "zeref-live-dialogue", "zeref-owner-talk", "zeref-autonomous-study", "zeref-world-onboarding-001","zeref-world-onboarding-002","zeref-world-onboarding-003","zeref-talk-repair-129","zeref-sensory-education-001","zeref-native-instruct-001","zeref-contextual-category-001","zeref-instruct-loop-creative","zeref-public-training-001","zeref-vision-grounding-001","zeref-cloud-vision-grounding-002","zeref-teacher-instruction-binding-001","zeref-teacher-correction-c136"):
        entry["lesson_id"] = row.get("admission_sha256") or identity(row)
    elif row.get("talk_copy") or row.get("label") == "CORRECTIVE_COPY":
        # Copy rows are context lessons: the same final question and answer
        # with a different resident history or labelled block is a distinct
        # encoded row, not a duplicate. Hash the full served context so
        # Exposure reserves and receipts each row once, while an exact
        # duplicate context still fails closed.
        context = [src, row["user"], row["assistant"], row.get("copy_kind"),
                   row.get("messages"), row.get("talk_inputs"),
                   row.get("study_parent_sha256")]
        entry["lesson_id"] = sha256(json.dumps(
            context, ensure_ascii=False, sort_keys=True,
            separators=(",", ":")).encode()).hexdigest()
        entry["lesson_copy"] = True
        if row.get("copy_kind"):
            entry["copy_kind"] = row["copy_kind"]
    if "lesson_id" in entry:
        entry["lesson_license"] = row.get("license")
        entry["lesson_origin"] = row.get("source_url") or row.get("origin")
    if study_hash:
        entry["study_source_row_sha256"] = study_hash


def bind_recall_plain(row, entry, encode):
    """Bind an alternate text-only encoding to an existing screened TAUGHT row.

    The ordinary served-shape entry is left unchanged. A synthetic descriptor
    in an already-in-mix row must not make the exact public source ineligible
    forever. Actual recorded conditions, copied examples, and untracked rows
    are never stripped or converted. No probe question or answer is accepted.
    """
    if (row.get("source") != "zeref-self-study-taught" or row.get("label") != "TAUGHT"
            or not entry.get("study_source_row_sha256") or not entry.get("lesson_id")
            or row.get("talk_copy") or entry.get("lesson_copy")
            or any(k.startswith("recorded_cond") for obj in (row, entry) for k in obj)):
        return False
    if not row.get("served_shape") and entry.get("state12") is None:
        return False  # already plain
    try:
        from .zeref_served_shape import encode_chat_row
    except ImportError:
        from zeref_served_shape import encode_chat_row
    original = {k: row[k] for k in ("source", "user", "assistant")}
    plain = encode_chat_row(encode, original)
    if plain is None or plain.get("served_shape") or not plain.get("input") or not plain.get("target"):
        return False
    entry["recall_plain"] = {"input": plain["input"], "target": plain["target"]}
    return True


# An additive, opt-in candidate only. Terms and answers come exclusively from
# the screened, joined original public definition; no test-derived text.
def bind_recall_variants(row, entry, encode, occupied, *, gate_prompts=None):
    if (row.get("source") != "zeref-self-study-taught" or row.get("label") != "TAUGHT"
            or not entry.get("study_source_row_sha256") or not entry.get("lesson_id")
            or row.get("talk_copy") or entry.get("lesson_copy")
            or any(k.startswith("recorded_cond") for obj in (row, entry) for k in obj)):
        return False
    text = row.get("user", "")
    match = re.fullmatch(r"(?:What does ([a-z][a-z -]{0,39}) mean|What is (?:the )?([a-z][a-z -]{0,39})|Define (?:a |an |the )?([a-z][a-z -]{0,39}))\?\s*", text, re.I)
    if not match:
        return False
    term = next(x for x in match.groups() if x is not None).strip().lower()
    if not term or not re.search(r"\b" + re.escape(term) + r"\b", row["assistant"], re.I):
        return False
    try:
        from .zeref_educational_screen import prompt_hash, screen_mix_rows
        from .zeref_served_shape import encode_chat_row
    except ImportError:
        from zeref_educational_screen import prompt_hash, screen_mix_rows
        from zeref_served_shape import encode_chat_row
    templates = ("Explain the term {name} in a brief factual answer.",
                 "Teach a newcomer about {name}.",
                 "Before changing subjects, give a clear definition of {name}.")
    candidates = [{"source": row["source"], "user": t.format(name=term),
                   "assistant": row["assistant"], "license": row["license"],
                   "origin": row["origin"], "label": "TAUGHT", "mode": "chat"}
                  for t in templates if prompt_hash(t.format(name=term)) not in occupied]
    clean, _ = screen_mix_rows(candidates, gate_prompts=gate_prompts)
    variants = []
    for candidate in clean:
        h = prompt_hash(candidate["user"])
        plain = encode_chat_row(encode, candidate)
        if plain and plain.get("input") and plain.get("target") and not plain.get("served_shape"):
            variants.append({"input": plain["input"], "target": plain["target"], "recall_variant_id": h})
            occupied.add(h)
    if variants:
        entry["recall_variants"] = variants
        entry["recall_original_id"] = prompt_hash(text)
    return bool(variants)


class Exposure:
    def __init__(self, pool, weights, recall=None, protected=False):
        self.rows = {}
        self.applied = {}
        self.seen = set()
        taught, study, copies = [], [], []
        for i, entry in enumerate(pool):
            key = entry.get("lesson_id")
            if not key:
                continue
            if key in self.rows:
                raise ValueError("duplicate encoded lesson")
            self.rows[key] = {"source": entry["source"], "license": entry["lesson_license"],
                              "origin": entry["lesson_origin"], "encoded_repeats": 1,
                              "copy_kind": entry.get("copy_kind"),
                              "base_sampling_weight": float(weights[i]) if weights is not None else 1.0}
            if entry.get("lesson_copy"):
                copies.append(entry)
            elif entry.get("study_source_row_sha256"):
                study.append(entry)
            else:
                taught.append(entry)
        # Newest admissions first. No dependency on model scores or heldout text.
        # Copy first exposures interleave kinds with positive copy first
        # and controls last, so browser and combined rows do not wait
        # behind every secret row in pool order.
        kind_order = {
            "secret": 0, "secret_long": 1, "browser_folded_secret": 2,
            "combined": 3, "combined_long": 4, "senses": 5,
            "teacher": 6, "lesson": 7, "dictionary_unit": 8,
        }
        copies.sort(key=lambda entry: (
            kind_order.get(entry.get("copy_kind"), 9)
            if not str(entry.get("copy_kind") or "").startswith("control")
            and not str(entry.get("copy_kind") or "").endswith("_control")
            else 10))
        self.queues = [(deque(study + taught[::-1]), 3), (deque(copies), 2)]
        self.recall = recall or {"status": "unavailable", "targets": [], "receipt_sha256": None}
        requested = set(self.recall.get("targets", [])) if self.recall.get("status") == "verified" else set()
        # The current screened join must independently supply an exact original
        # row. A historical report can never create a new training row.
        self.recall_rows = {}
        self.protected = bool(protected)
        self.recall_variants = {}
        self.recall_plain_reencoded = set()
        for row in study:
            key = row.get("study_source_row_sha256")
            if key not in requested or row["source"] != "zeref-self-study-taught" or any(k.startswith("recorded_cond") for k in row):
                continue
            plain = row.get("recall_plain")
            if plain:
                # Only the separately bound original question/answer encoding
                # gets the absent-condition rehearsal; the ordinary pool row,
                # label, provenance and lesson identity do not change.
                replay = {k: v for k, v in row.items() if k not in ("state12", "hidden", "cond_cluster", "recall_plain")}
                replay.update(plain)
                self.recall_rows[key] = replay
                self.recall_plain_reencoded.add(key)
            elif row.get("state12") is None:
                self.recall_rows[key] = row
        # Only source IDs verified by the published receipt can enter this
        # bounded candidate. Reject alternate prompts matching any probe hash.
        if self.protected:
            denied = set(self.recall.get("probe_prompt_hashes", []))
            for h, replay in self.recall_rows.items():
                if not replay.get("recall_variants"):
                    continue
                original = {k: v for k, v in replay.items() if k not in ("recall_variants", "recall_original_id")}
                original["recall_variant_id"] = replay["recall_original_id"]
                variants = [dict(original, **v) for v in replay["recall_variants"] if v["recall_variant_id"] not in denied]
                if variants:
                    self.recall_variants[h] = [original] + variants
        self.recall_variant_applied = {}
        self.recall_variant_counts = Counter()
        self.recall_applied = {}
        self.recall_counts = Counter()

    def reserve(self, draws, step=None):
        # Existing weighted draws fill remaining slots. Do not consume random
        # numbers or duplicate a reserved lesson inside the batch.
        first, keys = [], set()
        protected_batch = step is not None and self.protected and self.recall_variants and len(draws) >= 4
        if protected_batch:
            per_source = Counter()
            chosen = set()
            # Share the existing half-batch ceiling. Previously four
            # protected draws subtracted four from the three first
            # exposures, starving newly admitted sources indefinitely.
            # Keep one slot per pending queue when space permits.
            pending = [any(r["lesson_id"] not in self.seen and
                           r.get("study_source_row_sha256") not in self.recall_variants
                           for r in queue) for queue, _ in self.queues]
            room = len(draws) // 2
            budget = min(PROTECTED_RECALL_PER_BATCH, max(1, room - sum(pending)))
            for _ in range(budget):
                options = [(h, v) for h, vs in self.recall_variants.items() for v in vs
                           if self.recall_counts[h] + per_source[h] < PROTECTED_RECALL_CAP
                           and per_source[h] < PROTECTED_RECALL_PER_SOURCE
                           and (h, v["recall_variant_id"]) not in chosen]
                if not options:
                    break
                h, row = min(options, key=lambda x: (self.recall_counts[x[0]] + per_source[x[0]],
                            self.recall_variant_counts[(x[0], x[1]["recall_variant_id"])], x[0], x[1]["recall_variant_id"]))
                first.append(dict(row, recall_rehearsal=True))
                chosen.add((h, row["recall_variant_id"]))
                keys.add(row["lesson_id"])
                per_source[h] += 1
        elif step is not None and step % RECALL_INTERVAL == 1 and len(draws) >= 2:
            eligible = [h for h in self.recall_rows if self.recall_counts[h] < RECALL_CAP]
            if eligible:
                h = min(eligible, key=lambda x: (self.recall_counts[x], x))
                row = self.recall_rows[h]
                first.append(dict(row, recall_rehearsal=True))
                keys.add(row["lesson_id"])
        for idx, (queue, n) in enumerate(self.queues):
            if idx == 0:
                if protected_batch:
                    # Leave a corrective-copy slot when possible. The first
                    # new source takes precedence in a two-slot reservation.
                    room = len(draws) // 2 - len(first)
                    n = min(n, room - int(room > 1 and pending[1]))
                else:
                    n = max(0, n - len(first))
            while queue and queue[0]["lesson_id"] in self.seen:
                queue.popleft()
            for row in queue:
                if not n or len(first) >= len(draws) // 2:
                    break
                key = row["lesson_id"]
                if protected_batch and row.get("study_source_row_sha256") in self.recall_variants:
                    continue  # counted in the balanced replay partition
                if key not in self.seen and key not in keys:
                    first.append(row)
                    keys.add(key)
                    n -= 1
        if not first:
            return draws
        rest = [r for r in draws if r.get("lesson_id") not in keys]
        # Avoid shrinking a tiny batch or repeating a reserved sample.
        return (first + rest)[:len(draws)] if len(first) + len(rest) >= len(draws) else draws

    def commit(self, step, batch):
        counter = Counter(r["lesson_id"] for r in batch if r.get("lesson_id"))
        self.seen.update(counter)
        if counter:
            self.applied[step] = counter
        replay = Counter(row["study_source_row_sha256"] for row in batch if row.get("recall_rehearsal") is True)
        if replay:
            self.recall_counts.update(replay)
            self.recall_applied[step] = replay
        variants = Counter((r["study_source_row_sha256"], r["recall_variant_id"]) for r in batch
                           if r.get("recall_rehearsal") and r.get("recall_variant_id"))
        if variants:
            self.recall_variant_counts.update(variants)
            self.recall_variant_applied[step] = variants

    def receipt(self, kept):
        totals, retained = Counter(), Counter()
        for step, counts in self.applied.items():
            totals.update(counts)
            if step <= kept:
                retained.update(counts)
        by_kind = {}
        for key, meta in self.rows.items():
            kind = meta.get("copy_kind")
            if not kind:
                continue
            bucket = by_kind.setdefault(kind, {
                "encoded_rows": 0, "applied_draws": 0, "kept_draws": 0,
                "sampling_weight": meta.get("base_sampling_weight")})
            bucket["encoded_rows"] += 1
            bucket["applied_draws"] += totals[key]
            bucket["kept_draws"] += retained[key]
        recall_kept = Counter()
        for step, counts in self.recall_applied.items():
            if step <= kept:
                recall_kept.update(counts)
        variant_kept = Counter()
        for step, counts in self.recall_variant_applied.items():
            if step <= kept:
                variant_kept.update(counts)
        return {"schema": "zeref-lesson-exposure/v1", "kept_through_attempt": kept,
                "recall_rehearsal": {**self.recall, "eligible_source_rows": sorted(self.recall_rows),
                                     "plain_reencoded_source_rows": sorted(self.recall_plain_reencoded),
                                     "reserved_interval": 1 if self.protected and self.recall_variants else RECALL_INTERVAL,
                                     "max_per_source": PROTECTED_RECALL_CAP if self.protected and self.recall_variants else RECALL_CAP,
                                     "protected_candidate": self.protected,
                                     "protected_variant_sources": sorted(self.recall_variants),
                                     "variant_applied": {f"{h}:{v}": n for (h,v),n in self.recall_variant_counts.items()},
                                     "variant_kept": {f"{h}:{v}": n for (h,v),n in variant_kept.items()},
                                     "applied": dict(self.recall_counts), "kept": dict(recall_kept),
                                     "evaluation_prompts_added": 0, "label": "DERIVED corrective education; not independent generalization"},
                "max_reserved_taught": 3, "max_reserved_copy": 2,
                "copy_by_kind": by_kind,
                "rows": {key: dict(meta, applied_draws=totals[key], kept_draws=retained[key])
                         for key, meta in self.rows.items()}}
