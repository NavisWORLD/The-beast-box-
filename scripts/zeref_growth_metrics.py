#!/usr/bin/env python3
"""Transparent longitudinal metrics for Zeref's native self-study attempts.

These are observable development indicators, not proof of consciousness,
understanding, or factual correctness. Teacher review is reported as a
teacher-model judgment, not an independent ground-truth label.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

_WORD = re.compile(r"[a-z0-9']+", re.I)
_STOP = set(
    "a an the is are was were be been being of in on to and or for with by it "
    "its this that these those as at from has have had do does did can could "
    "would should will may might must we you they he she i me my your their "
    "our not no yes".split()
)


def tokens(text: str) -> list[str]:
    return [word.lower() for word in _WORD.findall(str(text or ""))]


def content_tokens(text: str) -> set[str]:
    return {word for word in tokens(text) if len(word) > 2 and word not in _STOP}


def source_term_coverage(answer: str, source: str) -> float | None:
    """Fraction of source content terms present in the answer; lexical proxy only."""
    expected = content_tokens(source)
    if not expected:
        return None
    observed = content_tokens(answer)
    return round(len(expected & observed) / len(expected), 6)


def source_copy_overlap(answer: str, source: str, width: int = 8) -> float | None:
    """Largest exact n-gram overlap ratio; zero means no exact run of this width."""
    answer_words = tokens(answer)
    source_words = tokens(source)
    if len(answer_words) < width or len(source_words) < width:
        return None
    source_runs = {
        tuple(source_words[i:i + width])
        for i in range(len(source_words) - width + 1)
    }
    answer_runs = [
        tuple(answer_words[i:i + width])
        for i in range(len(answer_words) - width + 1)
    ]
    return round(sum(run in source_runs for run in answer_runs) / len(answer_runs), 6)


def _native(entry: dict) -> bool:
    provenance = entry.get("narration_provenance") or {}
    return provenance.get("narrator") == "pinned-rawrphos"


def _attempt(entry: dict) -> dict:
    provenance = entry.get("narration_provenance") or {}
    answer = str(entry.get("zeref_narration") or "")
    source = str(provenance.get("source_excerpt") or "")
    words = tokens(answer)
    unique_ratio = round(len(set(words)) / len(words), 6) if words else None
    review = provenance.get("teacher_review_passed")
    return {
        "id": entry.get("id"),
        "timestamp": entry.get("ts"),
        "topic": str(entry.get("topic") or ""),
        "source_url": entry.get("source_url"),
        "checkpoint_sha256": provenance.get("checkpoint_sha256"),
        "status": entry.get("status"),
        "word_count": len(words),
        "lexical_diversity": unique_ratio,
        "source_term_coverage": source_term_coverage(answer, source),
        "source_copy_overlap_8gram": source_copy_overlap(answer, source),
        "teacher_review": (
            "pass" if review is True else "fail" if review is False else "unavailable"
        ),
    }


def summarize(entries: list[dict]) -> dict:
    """Build aggregate counts and comparable same-topic trajectories."""
    native_entries = [entry for entry in entries if _native(entry)]
    attempts = [_attempt(entry) for entry in native_entries]
    grouped: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for entry, attempt in zip(native_entries, attempts):
        provenance = entry.get("narration_provenance") or {}
        key = (
            " ".join(str(entry.get("topic") or "").lower().split()),
            str(entry.get("source_url") or ""),
            str(provenance.get("checkpoint_sha256") or ""),
        )
        if key[0] and key[1] and key[2]:
            grouped[key].append(entry)

    trajectories = []
    for (topic, source_url, checkpoint_sha), records in sorted(grouped.items()):
        if len(records) < 2:
            continue
        first, latest = records[0], records[-1]
        first_provenance = first.get("narration_provenance") or {}
        latest_provenance = latest.get("narration_provenance") or {}
        baseline = source_term_coverage(
            str(first.get("zeref_narration") or ""),
            str(first_provenance.get("source_excerpt") or ""),
        )
        latest_coverage = source_term_coverage(
            str(latest.get("zeref_narration") or ""),
            str(first_provenance.get("source_excerpt") or ""),
        )
        delta = (
            round(latest_coverage - baseline, 6)
            if baseline is not None and latest_coverage is not None else None
        )
        trajectories.append({
            "topic": topic,
            "source_url": source_url,
            "checkpoint_sha256": checkpoint_sha,
            "attempts": len(records),
            "first_review": (
                "pass" if first_provenance.get("teacher_review_passed") is True
                else "fail" if first_provenance.get("teacher_review_passed") is False
                else "unavailable"
            ),
            "latest_review": (
                "pass" if latest_provenance.get("teacher_review_passed") is True
                else "fail" if latest_provenance.get("teacher_review_passed") is False
                else "unavailable"
            ),
            "revisit_source_term_coverage": latest_coverage,
            "source_term_coverage_delta": delta,
            "review_transition": (
                "fail_to_pass"
                if first_provenance.get("teacher_review_passed") is False
                and latest_provenance.get("teacher_review_passed") is True
                else "no_verified_transition"
            ),
        })

    reviewed = [a for a in attempts if a["teacher_review"] != "unavailable"]
    passed = sum(1 for a in reviewed if a["teacher_review"] == "pass")
    return {
        "schema": "zeref-growth-metrics/v1",
        "measurement_policy": {
            "growth_is_not_a_single_speaking_counter": True,
            "teacher_review_is_not_ground_truth": True,
            "source_term_coverage_is_lexical_proxy": True,
            "blind_recall_is_not_measured": True,
            "pinned_checkpoint_is_never_modified": True,
        },
        "counts": {
            "ledger_entries": len(entries),
            "native_attempts": len(native_entries),
            "teacher_reviews": len(reviewed),
            "teacher_review_passes": passed,
            "teacher_review_pass_rate": round(passed / len(reviewed), 6) if reviewed else None,
            "comparable_topic_trajectories": len(trajectories),
        },
        "latest_attempts": attempts[-20:],
        "trajectories": trajectories,
    }


def verify_ledger(entries: list[dict]) -> bool:
    """Verify the existing append-only diary chain before publishing metrics."""
    previous = "genesis"
    for index, entry in enumerate(entries):
        if entry.get("prev") != previous:
            raise ValueError("ledger hash chain broken at entry %d" % index)
        payload = dict(entry)
        digest = payload.pop("hash", None)
        entry_id = payload.pop("id", None)
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        expected = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if digest != expected or entry_id != expected[:16]:
            raise ValueError("ledger digest mismatch at entry %d" % index)
        previous = digest
    return True


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError("invalid JSONL at line %d" % line_number) from exc
        if not isinstance(value, dict):
            raise ValueError("non-object JSONL row at line %d" % line_number)
        rows.append(value)
    return rows


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Summarize Zeref's measured self-study development.")
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    entries = read_jsonl(Path(args.ledger))
    verify_ledger(entries)
    result = summarize(entries)
    result["ledger_chain_verified"] = True
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"schema": result["schema"], "counts": result["counts"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
