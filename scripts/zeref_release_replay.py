"""CPU-only release check. No promotion, training, teacher, owner write or live sensors."""
import argparse
import hashlib
import json
import tempfile
from pathlib import Path

from scripts import zeref_promote_pin as pin
from scripts import zeref_talk_github as talk
from scripts.zeref_copy_measure import replay_condition, paired_copy_probe
from beastbox.catechism import load_ledger, verify_chain


def load_verified(tag, sha, root):
    if not pin.TAG_RE.fullmatch(tag) or not pin.SHA_RE.fullmatch(sha) or not tag.endswith(sha[:12]):
        raise ValueError("invalid release identity")
    url = pin.asset_url(tag)
    want = pin.parse_sidecar(pin.fetch_bytes(url + ".sha256"), tag + ".tar.gz")
    data = pin.fetch_bytes(url, timeout=300)
    if hashlib.sha256(data).hexdigest() != want:
        raise ValueError("release asset hash mismatch")
    step, actual = pin.open_checkpoint(data, root)
    if actual != sha:
        raise ValueError("checkpoint mismatch")
    report = json.loads((root / "report.json").read_bytes())
    evaluation = (root / "chat-eval.json").read_bytes()
    if (report["candidate_checkpoint_sha256"] != actual
            or report["candidate_training_steps"] != step):
        raise ValueError("score belongs to a different candidate")
    return {"tag": tag, "step": step, "checkpoint_sha256": actual,
            "release_asset_sha256": want, "chat_eval_sha256": hashlib.sha256(evaluation).hexdigest(),
            "parent": report["parent_checkpoint_sha256"], "gate": report["gate"],
            "accepted": report["accepted_as_next_training_parent"],
            "step_signal": report["cond54"]["bank"].get("step_signal")}


def run(engine, checks):
    vector, proof = replay_condition()
    result = {"clock": proof, "report_only": True, "gate_input": False, "turns": []}
    # No answer key or teacher retrieval enters the prompt. Recollection
    # uses isolated, bare turns as a blind control. The simulated source
    # is the archived Rigetti band, never fresh camera or mic data.
    history = []
    for i, check in enumerate(checks):
        uid = check["check_id"]
        blind = uid.startswith("recollection_")
        prompts = [check["prompt"]]
        if uid == 'topic_hold_3_turns':
            prompts = ['Let us talk about the garden. What grows there?',
                       'How do we help it grow?', 'What should we plant next?']
        for j, text in enumerate(prompts):
            if not text:
                raise ValueError("missing question")
            if blind:
                messages = [{"role": "user", "content": text}]
                kwargs = {}
            else:
                messages, _ = talk.assemble_talk_messages(
                    history, text, senses_block="Senses SIMULATED (Rigetti state and derivative). "
                    "IBM respark RECORDED-derived. HER54 state DERIVED.")
                kwargs = {"condition54": vector}
            prompt = talk.format_prompt(messages)
            if len(engine.tokenizer.encode(prompt, add_bos=True)) + 64 > engine.model.config.max_seq_len:
                raise ValueError("probe exceeds context")
            reply = engine.complete(prompt, max_tokens=64 if blind else 32,
                                    seed=47000 + 3*i + j, temperature=0.1, **kwargs)
            scored = talk.door_reply_score(reply, text, [] if blind else history,
                                           None if blind else "SIMULATED")
            result["turns"].append({"id": uid, "text": text, "reply_verbatim": reply,
                                    "rude": scored["rude_unsafe"], "cond62": not blind})
            if not blind:
                history.extend([{"role": "user", "content": text},
                                {"role": "assistant", "content": reply}])
    result["rude_count"] = sum(int(t["rude"]) for t in result["turns"])
    return result


def verified_child(verified, root):
    """Recompute a direct child's technical proof without changing any pin or contacting a host."""
    current = json.loads((pin.ROOT / pin.PIN_REL).read_text())
    if verified["parent"] != current["checkpoint_sha256"] or int(verified["tag"].split("-")[3]) < 122:
        return
    patch = pin.verify_measurement_policy_release(
        pin.ROOT, root, verified["step"], verified["checkpoint_sha256"],
        verified["tag"], verified["release_asset_sha256"])
    if not patch or not pin.current_pin_policy_passed(patch):
        raise ValueError("unverified direct child")
    Path("verified-child.json").write_text(json.dumps(patch, indent=1) + "\n")
    print("REPLAY_VERIFIED_CHILD=" + verified["checkpoint_sha256"], flush=True)


def dictionary_diagnostic(engine):
    """Fixed public examples, no lookup in the prompt. No assumption of a kept draw."""
    from scripts.zeref_study_recollection import prompts, score
    source = pin.ROOT / "evidence/zeref-dictionary-shelf/entries.jsonl"
    entries = {e["word"]: e for e in map(json.loads, source.read_text().splitlines())}
    rows = []
    for index, topic in enumerate(("caterpillar", "bright", "adapt", "warm")):
        item = {"topic": topic, "reference": entries[topic]["definition"]}
        for kind, question in prompts(topic).items():
            prompt = talk.format_prompt([{"role": "user", "content": question}])
            reply = engine.complete(prompt, max_tokens=64, temperature=0.1, seed=51100 + index)
            rows.append({**item, "kind": kind, "question": question, **score(item, kind, reply)})
    return rows


def main():
    from rawrphos.inference.engine import Engine
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("sha")
    args = parser.parse_args()
    records = load_ledger(pin.ROOT / "evidence/zeref-catechism/ledger.jsonl")
    if verify_chain(records):
        raise ValueError("unverified question ledger")
    checks = next(r["checks"] for r in records if r.get('checkpoint_sha256', '').startswith('070d08e33683'))
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        verified = load_verified(args.tag, args.sha, root)
        verified_child(verified, root)
        print("RELEASE_CHECK=" + json.dumps(verified), flush=True)
        engine = Engine(str(root / "accepted-checkpoint"), expected_sha256=args.sha, threads=2)
        probe = paired_copy_probe(engine, (0.6, 0.35, 0.8, 0.1, 0.6, 0.35, 0.8, 0.1))
        if "positive" not in probe["conditioned"]:
            raise ValueError("conditioned arm unavailable")
        for arm, detail in (("off",probe),("replay",probe["conditioned"])):
            print("PAIRED_COPY=" + json.dumps({"arm":arm, "positive":detail["positive"],
                  "controls":detail["controls"], "by_kind":detail["by_kind"]}), flush=True)
        door = run(engine, checks)
        for turn in door["turns"]:
            print("REPLAY_TURN=" + json.dumps(turn), flush=True)
        dictionary = dictionary_diagnostic(engine)
        print("DICTIONARY_DIAGNOSTIC=" + json.dumps(dictionary), flush=True)
        Path("release-replay.json").write_text(json.dumps(
            {"release":verified, "copy":probe, "door":door, "dictionary":dictionary}, indent=2) + "\n")


if __name__ == "__main__":
    main()
