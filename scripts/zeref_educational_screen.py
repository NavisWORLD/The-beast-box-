"""Fail-closed exact screening of the actual educational chat mix.

Only normalized prompt hashes are compared or emitted. No heldout text
is loaded from the private oracle and no source archive is rewritten.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORACLE_PATH = ROOT / "evidence/zeref-self-study/heldout-hashes.json"
TALK_REPAIR_HASHES = ROOT / "evidence/zeref-talk-repair-129/heldout-hashes.json"
SENSORY_EDUCATION_HASHES = ROOT / "evidence/zeref-sensory-education-001/heldout-hashes.json"
SCALE50_HASHES = ROOT / "evidence/zeref-native-instruct-001/heldout-hashes.json"
CATEGORY_HASHES = ROOT / "evidence/zeref-contextual-category-001/heldout-hashes.json"
CREATIVE_PROBE_HASHES = ROOT / "evidence/zeref-instruct-loop-creative/heldout-hashes.json"
VISION_PROBE_HASHES = ROOT / "evidence/zeref-vision-grounding-001/heldout-hashes.json"
CLOUD_VISION_HASHES = ROOT / "evidence/zeref-cloud-vision-grounding-002/heldout-hashes.json"
INSTRUCTION_BINDING_HASHES = ROOT / "evidence/zeref-teacher-instruction-binding-001/heldout-hashes.json"
EARTH_GEOMETRY_HASHES = ROOT / "evidence/zeref-world-onboarding-003/heldout-hashes.json"
TEACHER_CORRECTION_HASHES = ROOT / "evidence/zeref-teacher-correction-c136/heldout-hashes.json"
SCHEMA = "zeref-educational-heldout-screen/v1"
_HEX = re.compile(r"[a-f0-9]{64}")


def prompt_hash(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError("educational prompt must be text")
    normalized = " ".join("".join(
        ch if ch.isalnum() or ch.isspace() else " "
        for ch in text.lower()).split())
    if not normalized:
        raise ValueError("educational prompt must not normalize to empty")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _digest_hashes(hashes) -> str:
    return hashlib.sha256(
        ("".join(h + "\n" for h in sorted(set(hashes)))).encode("ascii")
    ).hexdigest()


def load_oracle(path=None) -> dict:
    """Validate format, count, digest shape and exact hash membership."""
    target = Path(path) if path is not None else ORACLE_PATH
    raw = target.read_bytes()
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("format") != "zeref-self-study-heldout-hashes-v1":
        raise ValueError("heldout oracle format missing or invalid")
    hashes = doc.get("hashes")
    count = doc.get("oracle_unique_normalized")
    source_hash = doc.get("oracle_sha256")
    if (not isinstance(hashes, list) or not hashes
            or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
            or isinstance(count, bool) or not isinstance(count, int)
            or len(hashes) != count or len(set(hashes)) != count
            or not isinstance(source_hash, str) or not _HEX.fullmatch(source_hash)):
        raise ValueError("heldout oracle hash list/count/source digest invalid")
    return {"hashes": frozenset(hashes), "oracle_sha256": _digest_hashes(hashes),
            "oracle_hash_count": count, "oracle_source_sha256": source_hash,
            "oracle_file_sha256": hashlib.sha256(raw).hexdigest()}


def creative_probe_hashes():
    if not CREATIVE_PROBE_HASHES.exists():
        if CREATIVE_PROBE_HASHES.with_name("dialogue.jsonl").exists():
            raise ValueError("creative practice present without probe denylist")
        return frozenset()
    d = json.loads(CREATIVE_PROBE_HASHES.read_text(encoding="utf-8"))
    hashes = d.get("hashes")
    if (d.get("schema") != "zeref-instruct-creative-heldout-hashes/v1"
            or not isinstance(hashes, list) or not hashes
            or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
            or len(set(hashes)) != len(hashes) or d.get("count") != len(hashes)
            or d.get("sha256") != _digest_hashes(hashes)):
        raise ValueError("invalid creative instruction probe denylist")
    return frozenset(hashes)


def _gate_hashes(gate_prompts=None):
    if gate_prompts is None:
        # This is the same complete fixed A/B/chat/character set that the
        # actual training builder already imports, not an invented subset.
        try:
            from zeref_chat_corpus import held
        except ImportError:
            from scripts.zeref_chat_corpus import held
        gate_prompts = held
    gate = frozenset(prompt_hash(prompt) for prompt in gate_prompts)
    if not gate:
        raise ValueError("gate hash screen is empty")
    # Diagnostic prompts are sealed separately, not appended to or relabelled
    # as the historical private oracle. Include them in every normal mix
    # screening, including historical rows and served-shape histories.
    if TALK_REPAIR_HASHES.exists():
        extra = json.loads(TALK_REPAIR_HASHES.read_text(encoding="utf-8"))
        hashes = extra.get("hashes")
        if (extra.get("schema") != "zeref-talk-repair-129-probe-hashes/v1"
                or not isinstance(hashes, list) or not hashes
                or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes)
                or extra.get("count") != len(hashes)
                or extra.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid Talk repair probe denylist")
        gate = gate | frozenset(hashes)
    elif TALK_REPAIR_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("Talk repair curriculum present without probe denylist")
    if SENSORY_EDUCATION_HASHES.exists():
        extra = json.loads(SENSORY_EDUCATION_HASHES.read_text(encoding="utf-8"))
        hashes = extra.get("hashes")
        if (extra.get("schema") != "zeref-sensory-education-heldout-hashes/v1"
                or not isinstance(hashes, list) or not hashes
                or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes)
                or extra.get("count") != len(hashes)
                or extra.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid sensory education probe denylist")
        gate = gate | frozenset(hashes)
    elif SENSORY_EDUCATION_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("sensory education curriculum present without probe denylist")
    if SCALE50_HASHES.exists():
        d = json.loads(SCALE50_HASHES.read_text(encoding="utf-8"))
        hashes = d.get("hashes")
        if (d.get("schema") != "zeref-scale50-probe-hashes/v1" or not isinstance(hashes, list)
                or not hashes or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes) or d.get("count") != len(hashes)
                or d.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid scale50 probe denylist")
        gate = gate | frozenset(hashes)
    elif SCALE50_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("exact instruction curriculum present without scale50 probe denylist")
    if CATEGORY_HASHES.exists():
        d = json.loads(CATEGORY_HASHES.read_text(encoding="utf-8"))
        hashes = d.get("hashes")
        if (d.get("schema") != "zeref-contextual-category-heldout-hashes/v1"
                or not isinstance(hashes, list) or not hashes
                or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes) or d.get("count") != len(hashes)
                or d.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid contextual category probe denylist")
        gate = gate | frozenset(hashes)
    elif CATEGORY_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("contextual category curriculum present without probe denylist")
    if VISION_PROBE_HASHES.exists():
        d=json.loads(VISION_PROBE_HASHES.read_text(encoding="utf-8"))
        hashes=d.get("hashes")
        if (d.get("schema")!="zeref-vision-grounding-heldout-hashes/v1"
                or not isinstance(hashes,list) or not hashes
                or any(not isinstance(h,str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes))!=len(hashes) or d.get("count")!=len(hashes)
                or d.get("sha256")!=_digest_hashes(hashes)):
            raise ValueError("invalid vision grounding probe denylist")
        gate=gate|frozenset(hashes)
    elif VISION_PROBE_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("vision practice present without probe denylist")
    if CLOUD_VISION_HASHES.exists():
        d = json.loads(CLOUD_VISION_HASHES.read_text(encoding="utf-8"))
        hashes = d.get("hashes")
        if (d.get("schema") != "zeref-cloud-vision-grounding-heldout-hashes/v1"
                or not isinstance(hashes, list) or not hashes
                or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes) or d.get("count") != len(hashes)
                or d.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid cloud vision teacher probe denylist")
        gate = gate | frozenset(hashes)
    elif CLOUD_VISION_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("cloud vision teacher pack present without probe denylist")
    if INSTRUCTION_BINDING_HASHES.exists():
        d = json.loads(INSTRUCTION_BINDING_HASHES.read_text(encoding="utf-8"))
        hashes = d.get("hashes")
        if (d.get("schema") != "zeref-teacher-instruction-binding-heldout-hashes/v1"
                or not isinstance(hashes, list) or not hashes
                or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes) or d.get("count") != len(hashes)
                or d.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid teacher instruction binding probe denylist")
        gate = gate | frozenset(hashes)
    elif INSTRUCTION_BINDING_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("teacher instruction binding pack present without probe denylist")
    if EARTH_GEOMETRY_HASHES.exists():
        d = json.loads(EARTH_GEOMETRY_HASHES.read_text(encoding="utf-8"))
        hashes = d.get("hashes")
        if (d.get("schema") != "zeref-earth-geometry-heldout-hashes/v1"
                or not isinstance(hashes, list) or not hashes
                or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes) or d.get("count") != len(hashes)
                or d.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid Earth geometry probe denylist")
        gate = gate | frozenset(hashes)
    elif EARTH_GEOMETRY_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("Earth geometry pack present without probe denylist")
    if TEACHER_CORRECTION_HASHES.exists():
        d = json.loads(TEACHER_CORRECTION_HASHES.read_text(encoding="utf-8"))
        hashes = d.get("hashes")
        if (d.get("schema") != "zeref-teacher-correction-heldout-hashes/v1"
                or not isinstance(hashes, list) or not hashes
                or any(not isinstance(h, str) or not _HEX.fullmatch(h) for h in hashes)
                or len(set(hashes)) != len(hashes) or d.get("count") != len(hashes)
                or d.get("sha256") != _digest_hashes(hashes)):
            raise ValueError("invalid teacher correction probe denylist")
        gate = gate | frozenset(hashes)
    elif TEACHER_CORRECTION_HASHES.with_name("dialogue.jsonl").exists():
        raise ValueError("teacher correction pack present without probe denylist")
    gate = gate | creative_probe_hashes()
    return gate


def _user_hashes(row):
    if not isinstance(row, dict):
        raise ValueError("educational row must be an object")
    hashes = {prompt_hash(row.get("user"))}

    def scan_turns(turns):
        if not isinstance(turns, list):
            raise ValueError("educational history/messages must be lists")
        for turn in turns:
            if not isinstance(turn, dict):
                raise ValueError("invalid educational history turn")
            if turn.get("role") == "user":
                hashes.add(prompt_hash(turn.get("content")))
            elif "user" in turn:
                hashes.add(prompt_hash(turn["user"]))

    if "messages" in row:
        scan_turns(row["messages"])
    if "talk_inputs" in row:
        source = row["talk_inputs"]
        if not isinstance(source, dict):
            raise ValueError("talk_inputs must be an object")
        if "text" in source:
            hashes.add(prompt_hash(source["text"]))
        if "history" in source:
            scan_turns(source["history"])
    return hashes


def screen_mix_rows(rows, *, oracle=None, gate_prompts=None,
                    exclude_unhashable_candidates=False):
    """Drop a forbidden row as a whole, including its original user turns.

    Source rows and archives are not edited. Missing/malformed data refuses
    the build rather than silently skipping the screen. Only the initial
    corpus candidate intake can explicitly quarantine unhashable rows;
    verification and every post-appender screen remain strict.
    """
    oracle = load_oracle() if oracle is None else oracle
    hashes = oracle["hashes"]
    if (not hashes or oracle["oracle_hash_count"] != len(hashes)
            or oracle["oracle_sha256"] != _digest_hashes(hashes)):
        raise ValueError("heldout oracle identity inconsistent")
    gate = _gate_hashes(gate_prompts)
    kept, excluded_hashes = [], set()
    excluded_by_source = Counter()
    oracle_rows = gate_rows = input_rows = invalid_rows = 0
    invalid_by_source = Counter()
    for row in rows:
        input_rows += 1
        try:
            candidate_hashes = _user_hashes(row)
        except ValueError:
            if not exclude_unhashable_candidates:
                raise
            invalid_rows += 1
            source = str(row.get('source') or 'UNLABELLED') if isinstance(row, dict) else 'UNLABELLED'
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', source):
                source = 'UNLABELLED'
            invalid_by_source[source] += 1
            excluded_by_source[source] += 1
            continue
        oracle_hit = candidate_hashes & hashes
        gate_hit = candidate_hashes & gate
        if oracle_hit or gate_hit:
            oracle_rows += bool(oracle_hit)
            gate_rows += bool(gate_hit)
            excluded_hashes.update(oracle_hit | gate_hit)
            source = str(row.get("source") or "UNLABELLED")
            # World raw rows use URLs as source IDs. A public exclusion
            # receipt reports the lane, never URL/title-level oracle matches.
            if source.startswith(("https://", "http://")):
                source = "zeref-world-001" if row.get("split") == "bank" else "URL_SOURCE"
            elif not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", source):
                source = "UNLABELLED"
            excluded_by_source[source] += 1
            continue
        kept.append(row)
    return kept, {
        "schema": SCHEMA, "oracle_sha256": oracle["oracle_sha256"],
        "oracle_hash_count": oracle["oracle_hash_count"],
        "oracle_source_sha256": oracle["oracle_source_sha256"],
        "oracle_file_sha256": oracle["oracle_file_sha256"],
        "gate_sha256": _digest_hashes(gate), "gate_hash_count": len(gate),
        "input_rows": input_rows, "kept_rows": len(kept),
        "excluded_rows": input_rows - len(kept),
        "oracle_collision_rows": oracle_rows,
        "gate_collision_rows": gate_rows,
        "excluded_by_source": dict(sorted(excluded_by_source.items())),
        "excluded_prompt_hashes_sha256": _digest_hashes(excluded_hashes),
        "heldout_collisions_after": 0, "gate_collisions_after": 0,
        "invalid_rows": invalid_rows,
        "invalid_excluded_by_source": dict(sorted(invalid_by_source.items())),
    }


def verify_mix_rows(rows, *, oracle=None, gate_prompts=None):
    """Independently verify the exact post-appender mix, never silently filter."""
    _kept, receipt = screen_mix_rows(rows, oracle=oracle, gate_prompts=gate_prompts)
    if receipt["excluded_rows"]:
        raise ValueError("actual educational mix contains heldout or gate collisions: "
                         + json.dumps(receipt, sort_keys=True))
    return receipt


def main(argv=None):
    """One existing prepare-job writer for the final ephemeral mix.

    Complete input bytes are hashed, filtered, then atomically replaced
    before training; the receipt is independently verifiable by each leg.
    The source paths are never written.
    """
    import argparse
    import os
    import tempfile
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--screen-final-mix", required=True)
    ap.add_argument("--receipt", required=True)
    args = ap.parse_args(argv)
    target = Path(args.screen_final_mix).resolve()
    receipt_path = Path(args.receipt).resolve()
    if target == receipt_path:
        raise ValueError("mix and receipt paths must be separate")
    if any((ROOT / "evidence").resolve() in p.parents for p in (target, receipt_path)):
        raise ValueError("refusing to rewrite a source archive")
    manifest_path = target.with_suffix(".manifest.json")
    if not manifest_path.is_file():
        raise ValueError("actual mix manifest is missing")
    manifest = json.loads(manifest_path.read_bytes())
    if not isinstance(manifest, dict):
        raise ValueError("actual mix manifest must be an object")
    raw = target.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    kept, receipt = screen_mix_rows(rows)
    if not kept:
        raise ValueError("screened final chat mix is empty")
    clean = ("".join(json.dumps(row, sort_keys=True) + "\n" for row in kept)
             .encode("utf-8") if receipt["excluded_rows"] else raw)
    verified = verify_mix_rows(kept)
    receipt.update({
        "input_mix_sha256": hashlib.sha256(raw).hexdigest(),
        "output_mix_sha256": hashlib.sha256(clean).hexdigest(),
        "verified_final": verified,
    })
    def atomic_write(path, data):
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = stream.name
            try:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            except BaseException:
                os.unlink(temporary)
                raise
        try:
            os.replace(temporary, path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    if clean != raw:
        atomic_write(target, clean)
    if hashlib.sha256(target.read_bytes()).hexdigest() != receipt["output_mix_sha256"]:
        raise ValueError("actual post-screen mix bytes changed")
    receipt_bytes = (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode("utf-8")
    atomic_write(receipt_path, receipt_bytes)
    manifest.setdefault("educational_final_screen_history", []).append({
        "receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
        "receipt_file": receipt_path.name,
        "input_mix_sha256": receipt["input_mix_sha256"],
        "output_mix_sha256": receipt["output_mix_sha256"],
        "input_rows": receipt["input_rows"], "kept_rows": receipt["kept_rows"],
        "excluded_rows": receipt["excluded_rows"],
        "previous_manifest_rows": manifest.get("rows"),
        "previous_manifest_sha256": manifest.get("jsonl_sha256"),
    })
    manifest["rows"] = receipt["kept_rows"]
    manifest["jsonl_sha256"] = receipt["output_mix_sha256"]
    manifest["educational_screen_accounting"] = (
        "source counts from original intake; rows and jsonl_sha256 are actual "
        "post-screen values; prior stages preserved in educational_final_screen_history")
    atomic_write(manifest_path, (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode("utf-8"))
    print("ZEREF_EDUCATIONAL_HELDOUT_SCREEN=" + json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
