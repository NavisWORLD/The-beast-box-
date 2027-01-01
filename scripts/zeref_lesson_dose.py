"""Bounded first exposures for the screened, encoded chat pool only.

A lesson admitted once can be rehearsed. Membership is never a kept draw.
Stay within the existing batch, optimizer, clock, spike and EMA budgets.
"""
from collections import Counter, deque
from hashlib import sha256
import json


def identity(row):
    keys = ("source", "user", "assistant", "license", "origin")
    if not all(isinstance(row.get(k), str) and row[k].strip() for k in keys):
        raise ValueError("missing taught row provenance")
    return sha256(json.dumps([row[k] for k in keys], ensure_ascii=False,
                             separators=(",", ":")).encode()).hexdigest()


def link(row, entry, study_hash=None):
    src = row.get("source")
    if row.get("label") in ("TAUGHT", "TAUGHT_CANDIDATE") and src in ("zeref-talk-teacher", "zeref-self-study-taught", "zeref-live-dialogue", "zeref-owner-talk", "zeref-autonomous-study", "zeref-world-onboarding-001","zeref-world-onboarding-002","zeref-world-onboarding-003","zeref-talk-repair-129","zeref-sensory-education-001","zeref-native-instruct-001","zeref-contextual-category-001","zeref-instruct-loop-creative","zeref-public-training-001","zeref-vision-grounding-001","zeref-cloud-vision-grounding-002","zeref-teacher-instruction-binding-001"):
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


class Exposure:
    def __init__(self, pool, weights):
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

    def reserve(self, draws):
        # Existing weighted draws fill remaining slots. Do not consume random
        # numbers or duplicate a reserved lesson inside the batch.
        first, keys = [], set()
        for queue, n in self.queues:
            while queue and queue[0]["lesson_id"] in self.seen:
                queue.popleft()
            for row in queue:
                if not n or len(first) >= len(draws) // 2:
                    break
                key = row["lesson_id"]
                if key not in self.seen:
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
        return {"schema": "zeref-lesson-exposure/v1", "kept_through_attempt": kept,
                "max_reserved_taught": 3, "max_reserved_copy": 2,
                "copy_by_kind": by_kind,
                "rows": {key: dict(meta, applied_draws=totals[key], kept_draws=retained[key])
                         for key, meta in self.rows.items()}}
