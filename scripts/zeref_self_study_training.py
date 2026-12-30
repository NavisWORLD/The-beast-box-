"""Validated self-study rows for the isolated Growing Zeref corpus.

Only source-attributed TAUGHT rows with a supported license and a well-formed
definition are eligible. This module never writes checkpoints or the public pin.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

try:
    from .zeref_study_quality import (
        is_valid_narration, is_valid_zeref_narration, topic_from_answer, topic_from_prompt, usable_recovery_definition
    )
    from .zeref_license_registry import STUDY_LICENSES, is_approved_study_origin
except ImportError:
    from zeref_study_quality import (
        is_valid_narration, is_valid_zeref_narration, topic_from_answer, topic_from_prompt, usable_recovery_definition
    )
    from zeref_license_registry import STUDY_LICENSES, is_approved_study_origin

CORPUS = "evidence/zeref-growing-self-study/dialogue.jsonl"
ALLOWED_LICENSES = STUDY_LICENSES
_WORD = re.compile(r"[a-z0-9'-]+", re.I)


def _literal_teacher_pass(review) -> bool:
    """Reject asserted pass flags that contradict the retained verdict."""
    return (isinstance(review, str) and bool(review.strip())
            and review.strip().splitlines()[0].strip().upper() == "PASS")


def teacher_recovery_review_verified(provenance) -> bool:
    """One literal-review contract for the writer, landing and consumers."""
    if not isinstance(provenance, dict):
        return False
    recovery = provenance.get("recovery")
    if not isinstance(recovery, dict):
        return False
    return (provenance.get("teacher_review_passed") is True
            and _literal_teacher_pass(provenance.get("teacher_review"))
            and ("teacher_model_review_passed" not in recovery
                 or recovery.get("teacher_model_review_passed") is True)
            and ("teacher_review_passed" not in recovery
                 or recovery.get("teacher_review_passed") is True)
            and ("teacher_review" not in recovery
                 or _literal_teacher_pass(recovery.get("teacher_review"))))


def validate_self_study_row(row: dict) -> bool:
    """Return True only for complete, attributable, quality-checked TAUGHT rows."""
    if not isinstance(row, dict) or row.get("label") != "TAUGHT":
        return False
    prompt = str(row.get("user") or row.get("prompt") or "").strip()
    answer = str(row.get("assistant") or "").strip()
    origin = str(row.get("origin") or "").strip()
    license_name = str(row.get("license") or "").strip()
    if not prompt or not answer or not origin.startswith("https://"):
        return False
    if (license_name not in ALLOWED_LICENSES
            or row.get("source") != "zeref-self-study-taught"
            or not is_approved_study_origin(origin, license_name)):
        return False
    prompt_words = _WORD.findall(prompt)
    answer_words = _WORD.findall(answer)
    if not 3 <= len(prompt_words) <= 80 or not 6 <= len(answer_words) <= 40:
        return False
    topic = topic_from_prompt(prompt) or topic_from_answer(answer)
    if row.get("narrator") == "teacher-recovery":
        provenance = row.get("narration_provenance")
        if not isinstance(provenance, dict):
            return False
        recovery = provenance.get("recovery")
        if not isinstance(recovery, dict):
            return False
        candidate_sha = hashlib.sha256(answer.encode("utf-8")).hexdigest()
        if (row.get("speaker_label") != "TEACHER_NOT_BEAST_VOICE"
                or provenance.get("narrator") != "teacher-recovery"
                or provenance.get("speaker_label") != "TEACHER_NOT_BEAST_VOICE"
                or provenance.get("teacher_model") != "smollm2:360m"
                or not teacher_recovery_review_verified(provenance)
                or not str(provenance.get("teacher_reply") or "").strip()
                or not isinstance(provenance.get("source_excerpt"), str)
                or not provenance.get("source_excerpt")
                or not isinstance(provenance.get("narration_attempts"), list)
                or recovery.get("candidate_admitted") is not True
                or recovery.get("candidate") != answer
                or recovery.get("candidate_sha256") != candidate_sha
                or recovery.get("speaker_label") != "TEACHER_NOT_BEAST_VOICE"):
            return False
        return bool(topic and usable_recovery_definition(topic, answer, provenance["source_excerpt"], prompt) and (
            is_valid_narration(topic, answer)
            or is_valid_zeref_narration(
                topic, answer, provenance["source_excerpt"])))
    if row.get("narrator") == "pinned-rawrphos":
        provenance = row.get("narration_provenance")
        if not isinstance(provenance, dict):
            return False
        checkpoint_sha = str(provenance.get("checkpoint_sha256") or "")
        if (provenance.get("release_asset_verified") is not True
                or provenance.get("teacher_model") != "smollm2:360m"
                or provenance.get("teacher_review_passed") is not True
                or not str(provenance.get("teacher_reply") or "").strip()
                or not str(provenance.get("teacher_review") or "").strip()
                or not re.fullmatch(r"[a-f0-9]{64}", checkpoint_sha)
                or not isinstance(provenance.get("source_excerpt"), str)
                or not provenance.get("source_excerpt")):
            return False
        return bool(topic and is_valid_zeref_narration(
            topic, answer, provenance["source_excerpt"]
        ))
    return bool(topic and is_valid_narration(topic, answer))


def load_approved_rows(root: Path) -> list[dict]:
    """Load valid, deduplicated TAUGHT rows from the growing-only corpus."""
    path = Path(root) / CORPUS
    if not path.is_file():
        return []
    accepted, seen = [], set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except (TypeError, ValueError):
            continue
        if not validate_self_study_row(row):
            continue
        prompt = str(row.get("user") or row.get("prompt") or "").strip()
        answer = str(row.get("assistant") or "").strip()
        digest = hashlib.sha256(
            json.dumps([prompt, answer], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        accepted.append(row)
    return accepted


def ensure_self_study_in_batch(batch: list, self_study_rows: list, step: int, reading: bool) -> list:
    """Guarantee one rotating self-study example every 32 training updates."""
    if reading and self_study_rows and step % 32 == 2:
        batch[0] = self_study_rows[(step // 32) % len(self_study_rows)]
    return batch
