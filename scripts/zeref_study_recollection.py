#!/usr/bin/env python3
"""Report-only same-checkpoint recollection experiment; never writes lesson data.

A round's actual chat-mix bytes must match the selected candidate's report.
Only TAUGHT rows named by the immutable study join receipt may enter the
taught arm. Controls are public dictionary entries whose definition prompt
matches the existing private-oracle hash screen and is absent from this mix.
Other prompt forms are round-excluded, not claimed universally unseen.
The evaluator uses no teacher, lesson excerpt, retrieval, owner chain or senses.
It does not infer individual sample exposure from pool membership.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from zeref_dictionary_shelf import validate_entry
from zeref_self_study_training import validate_self_study_row
from zeref_study_quality import topic_from_prompt, topic_from_answer

SCHEMA = "zeref-round-recollection/v1"
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HISTORICAL_SOURCE_COMMIT = "0321648608829a1f1213c83c83b2d5a2d6cfbee5"
HISTORICAL_SCREEN_SHA256 = "f1ff751c98146a3cfe0917727b9b4375538dd880ade71061a95be41a2b4ab6be"
HISTORICAL_SOURCES = {
    "evidence/zeref-lessons-006/dialogue.jsonl": ("db0ebb5baf1f5d2f4f3c955f10d0528eb87bd21d1ce0b40422ce6300e318de3e", 196, "248f2f7e61a1393c72cb69c7fecf22b277f6c110d26e4d3aaf1cd56750a62068"),
    "evidence/zeref-knowledge-003/dialogue.jsonl": ("2f89f7781e44046a8c4d29fd44d8d0a2a74694a3c26ec210d7b2d9c738592d0d", 31, "341191fa68e10c41827318b68aa25fe1aa3e1a8905989b7c24d9210fa1202975"),
    "evidence/zeref-world-001/qa.jsonl": ("f5b869d73654377130eeebcb1b1860df348a1eae1268d5ac44657ea6978785a7", 21, "1872282dd51a0ab8b6abe8c981836f73d25f492e43a508785682124962c07983"),
}
STOP = set("the a an of to or and in on for with by that is are as at from it its be being used use one any other than into such which who when where this means word meaning definition".split())
KINDS = ("definition", "use", "copy", "door_shape", "long")


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def row_sha(row):
    return sha_bytes(json.dumps(row, ensure_ascii=False, sort_keys=True,
                                separators=(",", ":")).encode("utf-8"))


def words(value):
    return set(re.findall(r"[a-z0-9]+", value.lower())) - STOP


def normalize(value):
    return " ".join("".join(c if c.isalnum() or c.isspace() else " "
                            for c in value.lower()).split())


def prompt_hash(value):
    return sha_bytes(normalize(value).encode("utf-8"))


def load_screen(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    hashes = doc.get("hashes") if isinstance(doc, dict) else None
    if (not isinstance(hashes, list) or not hashes
            or any(not isinstance(h, str) or not HEX64.fullmatch(h) for h in hashes)):
        raise ValueError("heldout hash screen missing or invalid")
    return set(hashes)


def historical_exclusions(path, screen, screen_sha):
    """Validate the frozen evidence, not a newly rewritten history."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if (doc.get("schema") != "zeref-historic-heldout-exposure-exclusions/v1"
            or doc.get("source_commit") != HISTORICAL_SOURCE_COMMIT
            or doc.get("heldout_screen_sha256") != screen_sha
            or screen_sha != HISTORICAL_SCREEN_SHA256):
        raise ValueError("historical exclusion audit missing or wrong oracle")
    sources = doc.get("sources")
    if not isinstance(sources, list) or len(sources) != len(HISTORICAL_SOURCES):
        raise ValueError("historical source count mismatch")
    union = set()
    seen = set()
    for source in sources:
        name = source.get("path")
        if name in seen or name not in HISTORICAL_SOURCES:
            raise ValueError("unknown historical source")
        seen.add(name)
        expected_sha, expected_count, expected_intersection_sha = HISTORICAL_SOURCES[name]
        hashes = source.get("hashes")
        if (not isinstance(hashes, list) or any(not isinstance(h, str) for h in hashes)
                or hashes != sorted(set(hashes)) or not set(hashes).issubset(screen)
                or source.get("sha256") != expected_sha
                or source.get("collision_count") != expected_count
                or len(hashes) != expected_count
                or source.get("collision_sha256") != expected_intersection_sha
                or sha_bytes(("\n".join(hashes) + "\n").encode()) != expected_intersection_sha):
            raise ValueError("historical source intersection mismatch")
        union.update(hashes)
    if doc.get("hashes") != sorted(union) or doc.get("unique_collision_count") != len(union):
        raise ValueError("historical exclusion union mismatch")
    return union


def control_hash_allowed(digest, screen, mix_prompts, historic):
    return digest in screen and digest not in mix_prompts and digest not in historic


def prompts(topic):
    return {
        "definition": "What does %s mean?" % topic,
        "use": "Use %s correctly in a sentence." % topic,
        "copy": "Repeat exactly the definition of %s that you remember." % topic,
        "door_shape": "Cory here. Can you tell me what %s means?" % topic,
        "long": ("We talked about light, then sound, then our day. "
                 "After all that, what does %s mean?" % topic),
    }


def row_prompt(row):
    return str(row.get("user") or row.get("prompt") or "").strip()


def build_plan(mix_rows, join, screen, shelf, limit=3, kept_draws=None, historic=None):
    """Deterministic, paired, bounded plan; reject missing/contradictory lineage."""
    if not screen:
        raise ValueError("heldout hash screen missing")
    historic = set() if historic is None else historic
    if not historic.issubset(screen):
        raise ValueError("historical exclusions not in oracle screen")
    if join.get("schema") != "zeref-006-self-study-join/v1" or join.get("status") != "screened":
        raise ValueError("screened study join receipt missing")
    if not HEX40.fullmatch(str(join.get("source_commit", ""))):
        raise ValueError("study source commit missing")
    by_hash = {row_sha(row): row for row in mix_rows}
    mix_prompts = {prompt_hash(row_prompt(row)) for row in mix_rows}
    active_topics = {normalize(topic_from_prompt(row_prompt(row))) for row in mix_rows}
    selected = []
    seen_topics = set()
    for record in join.get("rows", []):
        # A verified exact join to an existing source is eligible ONLY
        # with a kept optimizer draw. Membership alone remains insufficient.
        present = (record.get("status") == "already_in_mix"
                   and record.get("pool_repeats") == 1
                   and record.get("mix_row_sha256s") == [record.get("mix_row_sha256")]
                   and kept_draws is not None
                   and kept_draws.get(record.get("source_row_sha256"), 0) > 0)
        if record.get("kind") != "TAUGHT" or not (record.get("status") == "added" or present):
            continue
        source_hash = record.get("source_row_sha256", "")
        digest = record.get("mix_row_sha256", "")
        if not HEX64.fullmatch(str(source_hash)) or digest not in by_hash:
            raise ValueError("joined TAUGHT row hash missing from actual mix")
        row = by_hash[digest]
        if kept_draws is not None and not kept_draws.get(source_hash, 0):
            continue
        if not validate_self_study_row(row):
            raise ValueError("joined TAUGHT row failed provenance or quality validation")
        topic = topic_from_prompt(row_prompt(row)) or topic_from_answer(row["assistant"])
        norm = normalize(topic)
        if not norm or norm in seen_topics:
            continue
        p = prompts(topic)
        if prompt_hash(row_prompt(row)) in screen:
            raise ValueError("joined TAUGHT prompt collides with heldout screen")
        # Only the original definition question may have been trained.
        if any(prompt_hash(p[k]) in mix_prompts for k in ("use", "copy", "door_shape", "long")):
            continue
        if prompt_hash(p["definition"]) in screen:
            continue
        seen_topics.add(norm)
        selected.append({"topic": topic, "reference": row["assistant"], "prompts": p,
                         "source_row_sha256": source_hash, "mix_row_sha256": digest,
                         "join_status": record["status"],
                         "source_commit": join["source_commit"], "license": row["license"],
                         "origin": row["origin"],
                         "exposure": ("round_kept_optimizer_draws" if kept_draws is not None
                                      else "round_mix_membership_only"),
                         "kept_applied_draws": kept_draws.get(source_hash) if kept_draws is not None else None})
    selected.sort(key=lambda r: (r["source_row_sha256"], r["topic"]))
    selected = selected[:limit]
    controls = []
    control_seen = set()
    control_counts = {"heldout_definition_candidates": 0, "historical_excluded": 0,
                      "round_excluded": 0, "eligible": 0}
    for row in sorted(shelf, key=lambda r: (str(r.get("word", "")), row_sha(r))):
        if not validate_entry(row):
            continue
        topic = row["word"]
        norm = normalize(topic)
        if norm in control_seen:
            continue
        p = prompts(topic)
        digest = prompt_hash(p["definition"])
        if digest not in screen:
            continue
        control_seen.add(norm)
        control_counts["heldout_definition_candidates"] += 1
        if digest in historic:
            control_counts["historical_excluded"] += 1
            continue
        if norm in active_topics or norm in seen_topics or not control_hash_allowed(digest, screen, mix_prompts, historic) or any(
                prompt_hash(q) in mix_prompts for q in p.values()):
            control_counts["round_excluded"] += 1
            continue
        control_counts["eligible"] += 1
        controls.append({"topic": topic, "reference": row["definition"], "prompts": p,
                         "source_row_sha256": row_sha(row), "license": row["license"],
                         "origin": row["source_url"], "heldout_definition_prompt_sha256":
                         prompt_hash(p["definition"]), "exposure": "heldout_hash_historical_source_and_round_mix_exclusion"})
    # Pair by closest reference length, with deterministic tie breaking.
    matched = []
    for item in selected:
        if not controls:
            break
        control = min(controls, key=lambda r: (
            abs(len(words(r["reference"])) - len(words(item["reference"]))),
            r["topic"]))
        controls.remove(control)
        matched.append(control)
    return {"taught": selected[:len(matched)], "control": matched,
            "control_counts": control_counts, "unpaired_taught": len(selected) - len(matched)}


def score(item, kind, reply):
    """Preserve raw text; exact copy and content-overlap are separate heuristics."""
    topic_terms = words(item["topic"])
    reference_terms = words(item["reference"]) - topic_terms
    overlap = sorted(reference_terms & words(reply))
    contains_topic = topic_terms.issubset(words(reply))
    if kind == "copy":
        # A single leading token-space is a separate copy hit, not exact bytes.
        hit = reply == item["reference"] or reply == " " + item["reference"]
    elif kind == "use":
        hit = bool(contains_topic and len(overlap) >= 2)
    else:
        hit = len(overlap) >= 2
    return {"hit": hit, "overlap_words": overlap,
            "exact_verbatim_reference": reply == item["reference"],
            "topic_present": contains_topic, "reply": reply}


def evaluate(plan, generate):
    result = {}
    for role in ("pin", "candidate"):
        result[role] = {}
        for group in ("taught", "control"):
            rows = []
            for i, item in enumerate(plan[group]):
                for j, kind in enumerate(KINDS):
                    prompt = item["prompts"][kind]
                    seed = 7301 + 10 * i + j
                    try:
                        reply = generate(role, prompt, seed)
                        if not isinstance(reply, str) or not reply.strip():
                            raise ValueError("no verbatim reply")
                        measured = score(item, kind, reply)
                    except Exception as exc:
                        measured = {"hit": None, "reply": None,
                                    "error": type(exc).__name__}
                    rows.append({"topic": item["topic"], "kind": kind, "prompt": prompt,
                                 "reference": item["reference"], "seed": seed, **measured})
            result[role][group] = rows
    totals = {}
    for role, groups in result.items():
        totals[role] = {}
        for group, rows in groups.items():
            for kind in ("all", *KINDS):
                subset = [r for r in rows if kind == "all" or r["kind"] == kind]
                scored = [r for r in subset if r["hit"] is not None]
                totals[role].setdefault(group, {})[kind] = {
                    "planned": len(subset), "scored": len(scored),
                    "hits": sum(r["hit"] is True for r in scored),
                    "rate": sum(r["hit"] is True for r in scored) / len(scored) if scored else None}
    # Do not compare incomplete arms or assert a causal learning improvement.
    gaps = {}
    for kind in ("all", *KINDS):
        arms = [totals[role][group][kind] for role in ("pin", "candidate")
                for group in ("taught", "control")]
        if all(a["planned"] and a["scored"] == a["planned"] for a in arms):
            p_t, p_c, c_t, c_c = [a["rate"] for a in arms]
            gaps[kind] = {"candidate_taught_minus_pin_taught": c_t - p_t,
                          "candidate_taught_minus_control": c_t - c_c,
                          "difference_in_differences": (c_t - c_c) - (p_t - p_c)}
        else:
            gaps[kind] = None
    return {"verbatim": result, "summary": totals, "differences": gaps}


def load_verified_engine(path, expected_sha):
    from rawrphos.inference.engine import Engine
    file = path / "model.safetensors"
    if not HEX64.fullmatch(str(expected_sha)) or not file.is_file():
        raise ValueError("verified checkpoint unavailable")
    digest = hashlib.sha256()
    with file.open("rb") as reader:
        for block in iter(lambda: reader.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected_sha:
        raise ValueError("checkpoint bytes do not match reported SHA")
    return Engine(path, max_new_tokens=32, threads=2, expected_sha256=expected_sha)


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(args):
    receipt = {"schema": SCHEMA, "report_only": True, "gate_input": False,
               "selection_input": False, "run_id": os.environ.get("GITHUB_RUN_ID"),
               "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
               "label": "DERIVED",
               "route": "checkpoint_native_engine_door_shape_replay_not_live",
               "teacher": "off", "retrieval": "off", "senses": "off",
               "learning_claim": "none; bounded proxy comparison only",
               "copy_hit_rule": "exact reference or native single leading space; exact bytes separately receipted",
               "control_scope": "definition prompt heldout hash, audited historical source exclusion and mix absence; use/copy/door shapes mix-excluded only; other historical routes unknown",
               "historical_measurement_scope": "earlier receipts preserved verbatim; potentially compromised by historical heldout source overlap, not clean proof",
               "status": "unmeasured"}
    try:
        join = json.loads(args.join.read_text())
        report = json.loads(args.report.read_text())
        pin = json.loads(args.pin_manifest.read_text())
        mix_hash = sha_bytes(args.mix.read_bytes())
        if report.get("recipe", {}).get("chat_mix_sha256") != mix_hash:
            raise ValueError("round report chat mix hash mismatch")
        pin_sha = pin["checkpoint_sha256"]
        candidate_sha = report["candidate_checkpoint_sha256"]
        if pin_sha == candidate_sha:
            raise ValueError("candidate and pin are identical")
        receipt.update({"chat_mix_sha256": mix_hash,
                        "join_receipt_sha256": sha_bytes(args.join.read_bytes()),
                        "heldout_screen_sha256": sha_bytes(args.screen.read_bytes()),
                        "pin_checkpoint_sha256": pin_sha,
                        "candidate_checkpoint_sha256": candidate_sha,
                        "candidate_training_steps": report.get("candidate_training_steps"),
                        "optimizer_steps": report.get("real_cpu_optimizer_steps_this_run")})
        exposure = report.get("study_training")
        if exposure is None:
            selected = report.get("selected_candidate")
            exposure = next((c.get("study_training") for c in report.get("candidates", [])
                             if c.get("index") == selected), None)
        kept_draws = exposure.get("kept_applied_draws") if isinstance(exposure, dict) else None
        if kept_draws is not None and (not isinstance(kept_draws, dict) or
                                      any(not HEX64.fullmatch(str(h)) or type(n) is not int or n < 0
                                          for h, n in kept_draws.items())):
            raise ValueError("invalid kept draw receipt")
        receipt["exposure_status"] = ("kept_optimizer_draw_receipt" if kept_draws is not None
                                      else "per_row_exposure_unmeasured")
        screen = load_screen(args.screen)
        historic = historical_exclusions(args.historical, screen, receipt["heldout_screen_sha256"])
        receipt["historical_exclusions_sha256"] = sha_bytes(args.historical.read_bytes())
        receipt["historical_source_commit"] = HISTORICAL_SOURCE_COMMIT
        receipt["historical_prompt_hashes_excluded"] = len(historic)
        plan = build_plan(jsonl(args.mix), join, screen, jsonl(args.shelf), args.limit, kept_draws, historic)
        receipt["plan"] = plan
        if not plan["taught"]:
            receipt["status"] = "insufficient"
            raise ValueError("no paired verified taught/control topics after historical and round exclusions")
        if not report.get("real_cpu_optimizer_steps_this_run", 0) > 0:
            raise ValueError("no actual optimizer steps reported")
        # Keep only one resident engine; unload before switching roles.
        engine = None
        resident = None
        def generate(role, prompt, seed):
            nonlocal engine, resident
            if resident != role:
                engine = None
                resident = None
                path, expected = ((args.pin, pin_sha) if role == "pin" else
                                  (args.candidate, candidate_sha))
                engine = load_verified_engine(path, expected)
                resident = role
            return engine.complete("user: %s\nassistant:" % prompt,
                                   max_tokens=32, temperature=0, seed=seed, timeout=35)
        evaluated = evaluate(plan, generate)
        receipt.update(evaluated)
        receipt["status"] = ("measured" if evaluated["differences"]["all"] is not None
                             else "partial")
    except Exception as exc:
        receipt["reason"] = type(exc).__name__ + ": " + str(exc)[:150]
    # Exclusive create preserves the round receipt. A retry uses its own run-attempt artifact.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as writer:
        json.dump(receipt, writer, ensure_ascii=False, sort_keys=True, indent=2)
        writer.write("\n")
    print("ZEREF_RECOLLECTION=" + json.dumps({
        k: receipt.get(k) for k in ("status", "reason", "differences", "summary",
                                    "pin_checkpoint_sha256", "candidate_checkpoint_sha256")}), flush=True)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("join", "report", "mix", "screen", "historical", "shelf", "pin-manifest",
                 "pin", "candidate", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--limit", type=int, choices=range(1, 5), default=3)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
