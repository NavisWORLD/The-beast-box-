"""Live-talk learning landing and validation.

Cory order 2026-12-27: Zeref learns while he talks. Browser Talk queues
owner corrections and autonomous study candidates in the append-only memory
ledger. This script is the honest landing bridge from an exported memory
bundle into the training pool. It never uploads anything, never invents a
teacher PASS, and never trains a candidate that was screened out.

Two evidence sources train through zeref_chat_corpus.EXTRA:
- evidence/zeref-live-dialogue/dialogue.jsonl: Emeth original corrective
  dialogue curriculum (greeting, feelings, why, identity only when asked).
- evidence/zeref-live-learning/dialogue.jsonl: landed owner corrections and
  screened autonomous study Q/A rows from exported Talk bundles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

if __package__:
    from .zeref_memory_bundle_integrity import HEX, verify_owner_bundle
else:
    from zeref_memory_bundle_integrity import HEX, verify_owner_bundle

LIVE_DIALOGUE_PATH = "evidence/zeref-live-dialogue/dialogue.jsonl"
LIVE_LEARNING_PATH = "evidence/zeref-live-learning/dialogue.jsonl"
LIVE_SOURCES = ("zeref-live-dialogue", "zeref-owner-talk", "zeref-autonomous-study")
REQUIRED_TOPICS = {
    "greeting", "greeting_repair", "identity_asked", "cory_emeth",
    "feelings_safety", "why_how", "topic_hold",
    "clarification_humor_question", "senses_labels", "recall_earlier",
    "intent_contrast",
}
RUDE = re.compile(r"\b(stupid|idiot|hate you|shut up|kill|hurt you)\b", re.I)
IDENTITY = re.compile(r"\bi am zeref\b", re.I)


def _norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def validate_live_row(row, *, curriculum=False):
    if not isinstance(row, dict):
        return False
    user = str(row.get("user") or "").strip()
    assistant = str(row.get("assistant") or "").strip()
    source = str(row.get("source") or "")
    if source not in LIVE_SOURCES:
        return False
    verified_owner = (source == "zeref-owner-talk" and row.get("label") == "TAUGHT"
                      and isinstance(row.get("approved_memory_head"), str)
                      and HEX.fullmatch(row["approved_memory_head"])
                      and isinstance(row.get("memory_hash"), str)
                      and HEX.fullmatch(row["memory_hash"])
                      and type(row.get("source_checkpoint_step")) is int
                      and row["source_checkpoint_step"] > 0)
    if not user or not assistant or (len(assistant.split()) < 2 and not verified_owner):
        return False
    if row.get("label") not in ("TAUGHT", "TAUGHT_CANDIDATE"):
        return False
    if not str(row.get("license") or "").strip():
        return False
    if not str(row.get("origin") or "").strip():
        return False
    if "\u2014" in user + assistant or RUDE.search(assistant):
        return False
    if curriculum:
        topic = str(row.get("topic") or "")
        if topic not in REQUIRED_TOPICS:
            return False
        if topic in ("greeting", "greeting_repair") and not re.search(
                r"\b(hello|hi|hey|heya|howdy|good morning|good evening|good afternoon)\b",
                assistant, re.I):
            return False
        if topic not in ("identity_asked", "intent_contrast", "cory_emeth") and IDENTITY.search(assistant):
            return False
        if topic == "why_how" and user.lower().startswith("why") and "because" not in assistant.lower():
            return False
    return True


def validate_curriculum(rows):
    counts = Counter(str(r.get("topic") or "") for r in rows)
    missing = sorted(REQUIRED_TOPICS - set(counts))
    invalid = [i for i, r in enumerate(rows) if not validate_live_row(r, curriculum=True)]
    return {
        "rows": len(rows),
        "topics": dict(sorted(counts.items())),
        "missing_topics": missing,
        "invalid_rows": invalid,
        "valid": not missing and not invalid and len(rows) >= 240,
    }


def _event_content(event):
    content = event.get("content")
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _study_qa(candidate):
    text = str(candidate or "").strip()
    match = re.search(r"(?:user|question)\s*:\s*(.+?)\s*(?:zeref|assistant|answer)\s*:\s*(.+)$",
                      text, re.I | re.S)
    if not match:
        return None
    user = " ".join(match.group(1).split())[:300]
    assistant = " ".join(match.group(2).split())[:500]
    if len(assistant.split()) < 2:
        return None
    return user, assistant


# Browser cleanPhrase normalizes the ECMAScript whitespace set and slices
# UTF-16 code units. Re-derive the explicit lesson from its actual source
# prompt rather than trusting a local payload's asserted TAUGHT label.
_JS_SPACE = re.compile(r"[\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+")


def _clean_browser_phrase(value, cap):
    if not isinstance(value, str):
        return ""
    normalized = _JS_SPACE.sub(" ", value).strip(" ")
    return normalized.encode("utf-16-le", errors="surrogatepass")[:cap * 2].decode(
        "utf-16-le", errors="surrogatepass")


_CATEGORY = re.compile(r"^(?:(?:lol|no|actually)[, ]+)?(a|an) ([a-z][a-z'-]*(?: [a-z][a-z'-]*){0,3}) is ((?:a|an|something) [^.!?]{1,150})\.?$", re.I | re.ASCII)
_CATEGORY_REPAIR = re.compile(r"^no[, ]+(?:it is|it['’]s) ((?:a|an|something) [^.!?]{1,150})\.?$", re.I | re.ASCII)
_CATEGORY_QUESTION = re.compile(r"^what is (a|an) ([a-z][a-z'-]*(?: [a-z][a-z'-]*){0,3})\?$", re.I | re.ASCII)
_PRIVATE = re.compile(r"\b(?:my|your|his|her|their|our|password|secret|token|address)\b", re.I | re.ASCII)


def _category_statement(prompt):
    if not isinstance(prompt, str):
        return None
    text = prompt.strip()
    if not text or len(text.encode("utf-16-le", errors="surrogatepass")) > 480 or re.search(r"[?\n\r]", text):
        return None
    match = _CATEGORY.fullmatch(text)
    if not match or _PRIVATE.search(match[2] + " " + match[3]):
        return None
    return match[1], match[2], match[3]


def _category_browser_correction(prompt, prior):
    """Mirror the explicit browser grammar, not an asserted payload."""
    definition = _category_statement(prompt)
    kind = "category_definition"
    antecedent = None
    if definition is None and isinstance(prompt, str) and prior and not re.search(r"[?\n\r]", prompt):
        repair = _CATEGORY_REPAIR.fullmatch(prompt.strip())
        previous = _event_content(prior)
        preceding_prompt = previous.get("prompt")
        response = previous.get("response")
        if repair and not _PRIVATE.search(repair[1]):
            statement = _category_statement(preceding_prompt)
            if statement:
                definition = statement[0], statement[1], repair[1]
                kind = "category_followup"
            elif isinstance(preceding_prompt, str) and isinstance(response, str) and response.strip() and len(response.encode("utf-16-le", errors="surrogatepass")) <= 4800:
                question = _CATEGORY_QUESTION.fullmatch(preceding_prompt.strip())
                if question and not _PRIVATE.search(question[2]):
                    definition = question[1], question[2], repair[1]
                    kind = "category_question_followup"
            if definition:
                antecedent = _clean_browser_phrase(preceding_prompt, 240)
    if not definition:
        return None
    article, subject, answer = definition
    trigger = _clean_browser_phrase(subject, 80)
    result = {"trigger": trigger, "user": f"What is {article.lower()} {trigger}?",
              "assistant": _clean_browser_phrase(answer, 160), "kind": kind,
              "ownerText": _clean_browser_phrase(prompt, 1200)}
    if antecedent is not None:
        result["antecedentText"] = antecedent
    if kind == "category_question_followup":
        result.update(targetTurnHash=prior["hash"], targetTurnSequence=prior["sequence"])
    return result


def _explicit_browser_correction(prompt, prior=None):
    text = _clean_browser_phrase(prompt, 1200)
    flags = re.I | re.ASCII
    match = re.search(r"\bwhen i say\s+([^,.!?]+?)\s*,?\s*(?:please\s+)?say\s+([^.!?]+[.!?]?)", text, flags)
    if match:
        trigger, answer, kind = _clean_browser_phrase(match[1], 80), _clean_browser_phrase(match[2], 160), "when_i_say"
    else:
        match = re.search(r"\b([a-z][a-z0-9' -]{0,40}?)\s+means\s+([^.!?]+[.!?]?)", text, flags)
        if match and not re.match(r"^(what|why|how|who|where|when)\b", match[1].strip(), re.ASCII):
            trigger, answer, kind = _clean_browser_phrase(match[1], 80), _clean_browser_phrase(match[2], 160), "means"
        else:
            match = re.search(r"\bplease say\s+([^.!?]+[.!?]?)", text, flags)
            if not match:
                return _category_browser_correction(prompt, prior)
            trigger, answer, kind = "the last request", _clean_browser_phrase(match[1], 160), "please_say"
    if not answer:
        return None
    return {"trigger": trigger, "user": trigger, "assistant": answer, "kind": kind, "ownerText": text}


def _verified_correction_source(event, data, verified_by_hash):
    """Require an earlier native turn in the independently verified chain.

    New browser exports carry explicit source hash and sequence in both
    content and metadata. Legacy direct-parent records remain recoverable
    only when that exact parent is the matching native turn; nothing is
    deleted or retroactively relabelled.
    """
    meta = event["metadata"]
    link_fields = ("sourceTurnHash", "sourceTurnSequence")
    explicit = any(field in meta or field in data for field in link_fields)
    source_hash = meta.get("sourceTurnHash") if explicit else event["previousHash"]
    if not isinstance(source_hash, str) or not HEX.fullmatch(source_hash):
        return None
    source = verified_by_hash.get(source_hash)
    if not source or source.get("type") != "zeref_turn" or source["sequence"] >= event["sequence"]:
        return None
    if explicit and (data.get("sourceTurnHash") != source_hash
                     or type(meta.get("sourceTurnSequence")) is not int
                     or meta["sourceTurnSequence"] != source["sequence"]
                     or type(data.get("sourceTurnSequence")) is not int
                     or data["sourceTurnSequence"] != source["sequence"]):
        return None
    original_meta = source["metadata"]
    if (original_meta.get("source") != "zeref_pinned_brain"
            or original_meta.get("trainingStatus") != "experience_record"
            or original_meta.get("checkpointStep") != meta["checkpointStep"]):
        return None
    checkpoint_sha = original_meta.get("checkpointSha256")
    if explicit and (not isinstance(checkpoint_sha, str) or not HEX.fullmatch(checkpoint_sha)
                     or meta.get("checkpointSha256") != checkpoint_sha
                     or data.get("sourceCheckpointSha256") != checkpoint_sha):
        return None
    if not isinstance(checkpoint_sha, str) or not HEX.fullmatch(checkpoint_sha):
        checkpoint_sha = None
    original = _event_content(source)
    # A category followup must refer to the immediately preceding verified
    # native turn, never a teacher message or an arbitrary old answer.
    prior = next((r for r in reversed(verified_by_hash.values())
                  if r["sequence"] < source["sequence"] and r.get("type") == "zeref_turn"), None)
    if prior and (prior["metadata"].get("source") != "zeref_pinned_brain"
                  or prior["metadata"].get("trainingStatus") != "experience_record"):
        prior = None
    expected = _explicit_browser_correction(original.get("prompt"), prior)
    if not expected or any(data.get(key) != value for key, value in expected.items()):
        return None
    target = {}
    if expected["kind"] == "category_question_followup":
        if not explicit or any(meta.get(k) != expected[k] for k in ("targetTurnHash", "targetTurnSequence")):
            return None
        target = {"target_turn_hash": expected["targetTurnHash"],
                  "target_turn_sequence": expected["targetTurnSequence"]}
    return {"source_turn_hash": source_hash, "source_turn_sequence": source["sequence"],
            "source_turn_link": "explicit" if explicit else "verified_legacy_direct_parent",
            "source_checkpoint_sha256": checkpoint_sha, **target}


def rows_from_bundle_text(text, heldout_prompts=(), *, approved_head):
    """Only an independently approved exact device export can land lessons."""
    held = {_norm(p) for p in heldout_prompts if _norm(p)}
    rows = []
    skipped = Counter()
    verified_by_hash = {}
    for event in verify_owner_bundle(text, approved_head=approved_head):
        verified_by_hash[event["hash"]] = event
        data = _event_content(event)
        row = None
        if event.get("type") == "correction_lesson":
            metadata = event["metadata"]
            if (data.get("schema") != "zeref-live-learning/v1" or data.get("label") != "TAUGHT" or data.get("source") != "zeref-owner-talk"
                    or data.get("trainingStatus") != "queued_training_pool"
                    or metadata.get("source") != "zeref-owner-talk"
                    or metadata.get("trainingStatus") != "queued_training_pool"
                    or type(metadata.get("checkpointStep")) is not int or metadata["checkpointStep"] <= 0):
                skipped["untrusted_correction"] += 1
                continue
            source_link = _verified_correction_source(event, data, verified_by_hash)
            if source_link is None:
                skipped["unverified_source_turn"] += 1
                continue
            row = {
                "topic": "owner_correction",
                "user": str(data.get("user") or data.get("trigger") or "").strip(),
                "assistant": str(data.get("assistant") or "").strip(),
                "label": "TAUGHT",
                "source": "zeref-owner-talk",
                "license": "owner Talk correction, Cory device export",
                "origin": "Cory owner Talk correction exported from Zeref memory bundle",
                "author": "Cory",
                "training_status": "landed_training_pool",
                "memory_sequence": event.get("sequence"),
                "memory_hash": event.get("hash"),
                "approved_memory_head": approved_head,
                "source_checkpoint_step": metadata["checkpointStep"],
                **source_link,
            }
        elif event.get("type") == "self_study_event":
            if (data.get("schema") != "zeref-live-learning/v1" or data.get("label") != "TAUGHT_CANDIDATE"
                    or data.get("source") != "zeref-autonomous-study"
                    or event["metadata"].get("source") != "zeref-autonomous-study"):
                skipped["untrusted_study"] += 1
                continue
            if data.get("accepted") is not True:
                skipped["study_screened_out"] += 1
                continue
            qa = _study_qa(data.get("candidate"))
            if qa is None:
                skipped["study_not_qa"] += 1
                continue
            row = {
                "topic": "autonomous_study",
                "user": qa[0],
                "assistant": qa[1],
                "label": "TAUGHT_CANDIDATE",
                "source": "zeref-autonomous-study",
                "license": "Zeref autonomous study candidate, screened on device",
                "origin": "Zeref pinned mouth autonomous study candidate exported from memory bundle",
                "author": "Zeref",
                "training_status": "landed_training_pool",
                "study_topic": data.get("topic"),
                "memory_sequence": event.get("sequence"),
                "memory_hash": event.get("hash"),
            }
        else:
            continue
        if _norm(row["user"]) in held:
            skipped["heldout"] += 1
            continue
        if not validate_live_row(row):
            skipped["invalid_row"] += 1
            continue
        rows.append(row)
    return rows, dict(skipped)


def row_key(row):
    payload = [row.get("source"), _norm(row.get("user")), _norm(row.get("assistant"))]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def append_rows(path, new_rows):
    target = Path(path)
    existing = []
    if target.is_file():
        for line in target.read_text().splitlines():
            if line.strip():
                existing.append(json.loads(line))
    seen = {row_key(r) for r in existing}
    added = []
    for row in new_rows:
        key = row_key(row)
        if key in seen:
            continue
        seen.add(key)
        added.append(row)
    if added:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a") as handle:
            for row in added:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return {"existing": len(existing), "added": len(added), "total": len(existing) + len(added)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate-curriculum")
    check.add_argument("--path", default=LIVE_DIALOGUE_PATH)
    land = sub.add_parser("land-bundle")
    land.add_argument("--bundle", required=True)
    land.add_argument("--approved-head", required=True,
                      help="Exact head independently confirmed by the owner for this export; not copied from an untrusted bundle")
    land.add_argument("--out", default=LIVE_LEARNING_PATH)
    land.add_argument("--heldout", default="")
    args = parser.parse_args(argv)
    if args.command == "validate-curriculum":
        rows = [json.loads(line) for line in Path(args.path).read_text().splitlines() if line.strip()]
        receipt = validate_curriculum(rows)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if receipt["valid"] else 1
    heldout = []
    if args.heldout:
        for line in Path(args.heldout).read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
                heldout.append(parsed.get("user") or parsed.get("prompt") or "")
            except json.JSONDecodeError:
                heldout.append(line)
    rows, skipped = rows_from_bundle_text(
        Path(args.bundle).read_text(encoding="utf-8"), heldout,
        approved_head=args.approved_head)
    receipt = append_rows(args.out, rows)
    receipt["extracted"] = len(rows)
    receipt["skipped"] = skipped
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
