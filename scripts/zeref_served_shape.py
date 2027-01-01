#!/usr/bin/env python3
"""Rebuild a seeded share of authored chat rows into the served mouth shape.

The trainer's plain row is `user: Q\\nassistant: A`. The mouth sends a system
preface, then earlier turns, then the question (models/rawrphos/inference/server.py).
About half of existing authored rows are rebuilt in that shape. The preface uses
only recorded pin, diary, and 12D engine values. A seeded half of the rebuilt
rows carry the exact isolated descriptor the public guest door serves
(beastbox.lived_prompt.guest_view), so the mouth trains on the lead-in every
guest prompt actually starts with. Loss stays on the final answer.
Heldout, gate, and eval prompts never enter the source or the prior-turn pool.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

FRACTION = 0.50
SELECTION_SEED = "zeref-served-shape-v1"
TOKEN_CAP = 512
# Seeded share of served-shape rows rebuilt with the public guest door's exact
# isolated descriptor instead of a recorded state12 descriptor (2026-11-16:
# the guest surface appeared in zero training rows while opening every
# production guest prompt).
GUEST_DESCRIPTOR_FRACTION = 0.5
GUEST_DESCRIPTOR_SEED = "zeref-served-shape-guest-v1"
PIN_PATH = Path("apps/beastbox-cloud/lib/rawrphos-public-pin.json")
DIARY_PATH = Path("evidence/rawrphos-closed-loop-002/zeref-diary-ticks-1-18.jsonl")
DYN12_PATH = Path("apps/beastbox-cloud/public/spark/zeref-live-20261010/unsigned-session.json")
LINEAGE_PATH = Path("apps/beastbox-cloud/public/spark/zeref-live-20261010/qbeast.json")
GATE_PATH = Path(__file__).resolve().parent / "zeref_gate_sets_v2.json"
# Per-row recorded 12D (Cory, 2026-11-12): each served-shape row takes its own
# state12 from committed, recorded engine traces instead of one frozen vector.
# Values are rounded to STATE_DECIMALS so the descriptor costs ~60 tokens and
# leaves room for prior turns. Selection is a seeded hash, never an RNG.
STATE_BANK_PATHS = (
    Path("evidence/final-whole-organism-001/conversation/routing-trace.jsonl"),
    Path("evidence/final-reality-bridge/conversations/zeref/routing-trace.jsonl"),
)
STATE_DECIMALS = 2
STATE_SEED = "zeref-served-shape-state-v1"


def _hash_int(text):
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")


def row_selected(row, seed=SELECTION_SEED, fraction=FRACTION):
    """Seeded hash threshold. Same row and seed always give the same choice."""
    key = "%s\n%s\n%s" % (seed, row.get("source") or "", row.get("user") or "")
    return (_hash_int(key) / float(2**64)) < fraction


def prior_turn_count(row, seed=SELECTION_SEED):
    key = "%s\nprior\n%s\n%s" % (seed, row.get("source") or "", row.get("user") or "")
    return 1 + (_hash_int(key) % 3)


def guest_surface(row, seed=GUEST_DESCRIPTOR_SEED):
    """Seeded hash choice: this served-shape row trains the guest door's surface."""
    key = "%s\n%s\n%s" % (seed, row.get("source") or "", row.get("user") or "")
    return (_hash_int(key) / float(2**64)) < GUEST_DESCRIPTOR_FRACTION


def render_prompt(messages):
    """Same join the inference server uses, ending on the assistant cue."""
    if not messages or messages[-1].get("role") != "user":
        raise ValueError("served prompt must end on the target question")
    return "\n".join("%s: %s" % (m["role"], m["content"]) for m in messages) + "\nassistant:"


def diary_event_line(entry):
    """Same facts as composeContinuityPreface's diaryEventLine. No thought text."""
    if not isinstance(entry, dict) or type(entry.get("tick")) is not int:
        return None
    growth = entry.get("growth_source") if isinstance(entry.get("growth_source"), dict) else {}
    kind = growth.get("kind") or "deterministic step"
    simulated = " (simulated)" if growth.get("simulated") is True else ""
    learning = entry.get("learning") if isinstance(entry.get("learning"), dict) else {}
    cells = learning.get("new_cells")
    cells_part = ", learned %s new cells" % cells if type(cells) in (int, float) else ""
    return "tick %s: grew by %s%s%s" % (entry["tick"], kind, simulated, cells_part)


def continuity_preface(pin_step, diary_entries):
    """The continuity field composeContinuityPreface writes, without invented turns."""
    if type(pin_step) is not int:
        raise ValueError("pin step must be the recorded integer")
    head = ["You are Zeref, a small cosmic cat-dragon companion. Your mind is RAWRPHOS, step %s." % pin_step]
    events_line = None
    if diary_entries:
        last = diary_entries[-1]
        if type(last.get("tick")) is int:
            stage = last.get("stage_name") or last.get("stage") or "?"
            xp = 0 if last.get("xp") is None else last.get("xp")
            bond = 0 if last.get("bond") is None else last.get("bond")
            head.append("Your recorded life: stage %s, XP %s, bond %s, diary tick %s." % (stage, xp, bond, last["tick"]))
            events = [diary_event_line(entry) for entry in diary_entries[-3:]]
            events = [line for line in events if line]
            if events:
                events_line = "Recent lived events: %s." % "; ".join(events)
    tail = ["Reply as yourself in one or two short sentences. If you do not know something, say so."]
    return "\n".join(head + ([events_line] if events_line else []) + tail)


def _unavailable(reason):
    from beastbox.hashutil import canonical_json
    return canonical_json({
        "schema": "lived-state-descriptor-v1",
        "status": "unavailable",
        "reason": reason,
        "changes_model_tensors": False,
    })


def round_state(state12, decimals=STATE_DECIMALS):
    """Recorded values, rounded for the prompt only (never invented, never rescaled)."""
    return [round(float(item), decimals) + 0.0 for item in state12]


def descriptor_from_recorded(state12, sequence, decimals=None):
    """The mouth's project_descriptor, or its unavailable record when the 12D is absent."""
    if (
        not isinstance(state12, list) or len(state12) != 12
        or any(type(item) not in (int, float) or isinstance(item, bool) for item in state12)
        or type(sequence) is not int
    ):
        return _unavailable("missing")
    from beastbox.hashutil import sha256_obj
    from beastbox.lived_events import BASIS, CANONICAL_SUBJECT, blank_channels
    from beastbox.lived_prompt import project_descriptor
    state = [float(item) for item in state12] if decimals is None else round_state(state12, decimals)
    text = project_descriptor({
        "subject_id": CANONICAL_SUBJECT,
        "scope": "owner",
        "basis": BASIS,
        "sequence": sequence,
        "state12": state,
        "state_sha256": sha256_obj(state),
        "channels": blank_channels(),
        "face": None,
        "feelings": None,
    })
    return text if text else _unavailable("rejected")


def load_recorded(root=None):
    """Pin step, diary lines, and the recorded engine dyn12. Missing pieces stay missing."""
    root = Path(root) if root is not None else Path(".")
    pin = json.loads((root / PIN_PATH).read_text())
    pin_step = pin.get("training_steps")
    if type(pin_step) is not int:
        raise ValueError("recorded pin training_steps is missing")
    diary = []
    diary_path = root / DIARY_PATH
    if diary_path.is_file():
        diary = [json.loads(line) for line in diary_path.read_text().splitlines() if line.strip()]
    state12 = None
    dyn_path = root / DYN12_PATH
    if dyn_path.is_file():
        engine = json.loads(dyn_path.read_text())["beast"]["genome"]["engine"]
        state12 = engine.get("dyn12")
    sequence = None
    lineage = root / LINEAGE_PATH
    if lineage.is_file():
        events = json.loads(lineage.read_text()).get("events") or []
        if events and type(events[0].get("generation")) is int:
            sequence = events[0]["generation"]
    bank = load_state_bank(root)
    return {"pin_step": pin_step, "diary": diary, "state12": state12, "sequence": sequence, "state_bank": bank}


def load_state_bank(root=None):
    """Distinct recorded dyn12 vectors from committed engine traces, in file order."""
    root = Path(root) if root is not None else Path(".")
    bank, seen = [], set()
    for rel in STATE_BANK_PATHS:
        path = root / rel
        if not path.is_file():
            continue
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if not line.strip():
                continue
            vector = json.loads(line).get("dyn12")
            if (not isinstance(vector, list) or len(vector) != 12
                    or any(type(x) not in (int, float) or isinstance(x, bool) for x in vector)):
                continue
            key = tuple(float(x) for x in vector)
            if key in seen:
                continue
            seen.add(key)
            bank.append({"state12": [float(x) for x in vector], "source": f"{rel.as_posix()}#L{number}"})
    return bank


def row_state(row, recorded, seed=STATE_SEED):
    """This row's recorded state12 (seeded pick from the bank), or the single recorded vector."""
    bank = recorded.get("state_bank") or []
    if not bank:
        return recorded.get("state12"), None
    key = "\n".join((seed, row.get("source") or "", row.get("user") or ""))
    pick = bank[_hash_int(key) % len(bank)]
    return pick["state12"], pick["source"]


def load_forbidden_texts(root=None, extra=()):
    """Eval, gate, and heldout prompts. Comparison is stripped lowercase."""
    root = Path(root) if root is not None else Path(".")
    banned = set()
    for item in extra:
        if isinstance(item, str) and item.strip():
            banned.add(item.strip().lower())
    gate = root / GATE_PATH
    def walk(value):
        if isinstance(value, dict):
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)
        elif isinstance(value, str) and value.strip():
            banned.add(value.strip().lower())
    if gate.is_file():
        walk(json.loads(gate.read_text()))
    evidence = root / "evidence"
    if evidence.is_dir():
        for path in sorted(evidence.glob("*/heldout*.jsonl")):
            for line in path.read_text().splitlines():
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                for key in ("user", "prompt", "question"):
                    if isinstance(row.get(key), str) and row[key].strip():
                        banned.add(row[key].strip().lower())
    return banned


def _norm(text):
    return (text or "").strip().lower()


def _earlier_priors(rows, indexes, target_index, forbidden, count):
    found = []
    for index in indexes:
        if index >= target_index:
            break
        row = rows[index]
        user = row.get("user") or ""
        assistant = row.get("assistant") or ""
        if not user.strip() or not assistant.strip():
            continue
        if _norm(user) in forbidden or _norm(user) == _norm(rows[target_index].get("user")):
            continue
        found.append((user, assistant))
    if count < 1 or not found:
        return []
    return found[-count:]


def _token_count(messages, answer, encode, limit):
    prompt = render_prompt(messages)
    front = encode(prompt, add_bos=True)
    tail = encode(" " + answer, add_eos=True)
    return len(front) + len(tail), front, tail


def _is_descriptor(message):
    content = message.get("content") or ""
    return message.get("role") == "system" and "lived-state-descriptor-v1" in content


def shrink_messages(messages, answer, encode, limit=TOKEN_CAP):
    """Fit a served row under the cap without breaking its shape.

    A row that already fits returns byte for byte, in order. That parity
    matters for Talk copy rows, where a system scaffold sits between the
    resident history and the final user turn: the old leading-systems
    parse silently dropped that scaffold even when the row fit. When a
    row does not fit, oldest prior pairs drop first, then droppable
    descriptor or continuity system messages. Senses, lesson, teacher,
    and grounded scaffold system messages never drop here, because the
    answer copies a word or label out of them. A row that still does
    not fit returns None instead of a shape with the answer source cut.
    """
    built = [dict(message) for message in messages]
    if _token_count(built, answer, encode, limit)[0] <= limit:
        return built
    while _token_count(built, answer, encode, limit)[0] > limit:
        pair = None
        for index in range(len(built) - 2):
            if (built[index].get("role") == "user"
                    and built[index + 1].get("role") == "assistant"):
                pair = index
                break
        if pair is None:
            break
        del built[pair:pair + 2]
    while _token_count(built, answer, encode, limit)[0] > limit:
        drop = None
        for index, message in enumerate(built[:-1]):
            content = message.get("content") or ""
            if message.get("role") == "system" and (
                    _is_descriptor(message)
                    or content.startswith("You are Zeref,")):
                drop = index
                break
        if drop is None:
            return None
        del built[drop]
    if not any(message.get("role") == "system" and message.get("content")
               for message in built):
        return None
    return built


def answer_example(encode, messages, answer, limit=TOKEN_CAP):
    """Tokens for one served row. The target supervises the final answer only."""
    count, front, tail = _token_count(messages, answer, encode, limit)
    if count > limit:
        return None
    return {
        "input": (front + tail)[:-1],
        "target": [-100] * (len(front) - 1) + tail,
        "messages": messages,
    }


def encode_chat_row(encode, row, limit=TOKEN_CAP):
    """Served row when it still fits; otherwise the original single-turn row."""
    answer = row.get("assistant") or ""
    messages = row.get("messages") if row.get("served_shape") is True else None
    vision_practice=row.get("source") in ("zeref-vision-grounding-001","zeref-cloud-vision-grounding-002","zeref-teacher-instruction-binding-001")
    if isinstance(messages, list) and messages:
        fitted = shrink_messages(messages, answer, encode, limit)
        if vision_practice and fitted!=messages:return None
        if fitted is not None:
            example = answer_example(encode, fitted, answer, limit)
            if example is not None:
                example["served_shape"] = True
                example["source"] = row.get("source", "chat")
                if row.get("talk_copy"):
                    example["talk_copy"] = True
                    example["copy_kind"] = row.get("copy_kind")
                if row.get("fresh_tranche"):
                    # Newest lessons tranche marker must reach the
                    # trainer pool; dropping it here left run 106 with
                    # fresh_tranche_rows 0 and weight 1 on all 700.
                    example["fresh_tranche"] = True
                for k in ("cond_cluster", "recorded_cond62",
                          "recorded_cond62_mask", "recorded_cond_source", "recorded_cond_proof"):
                    if row.get(k) is not None:
                        example[k] = row[k]
                if "recorded_cond_proof" in row:
                    example["recorded_cond_question_sha256"] = hashlib.sha256(str(fitted[-1].get("content") or "").strip().encode()).hexdigest()
                return example
    if row.get("talk_copy") or vision_practice:
        # A copy answer without its labelled system context teaches
        # inventing the word or label. Drop the row whole instead.
        return None
    front = encode("user: %s\nassistant:" % row.get("user"), add_bos=True)
    tail = encode(" " + answer, add_eos=True)
    if len(front) + len(tail) > limit:
        return None
    example = {
        "input": (front + tail)[:-1],
        "target": [-100] * (len(front) - 1) + tail,
        "served_shape": False,
        "source": row.get("source", "chat"),
    }
    if row.get("fresh_tranche"):
        example["fresh_tranche"] = True
    for k in ("cond_cluster", "recorded_cond62",
              "recorded_cond62_mask", "recorded_cond_source", "recorded_cond_proof"):
        if row.get(k) is not None:
            example[k] = row[k]
    if "recorded_cond_proof" in row:
        example["recorded_cond_question_sha256"] = hashlib.sha256(str(row.get("user") or "").strip().encode()).hexdigest()
    return example


_DESCRIPTOR_FIELD_DROPS = ("channels", "face", "feelings", "classical_software")
_DESCRIPTOR_CONSTANT_DROPS = ("changes_model_tensors",)


def _fits(messages, answer, encode, limit):
    count, _front, _tail = _token_count(messages, answer, encode, limit)
    return count <= limit


def build_messages(row, priors, recorded, encode, limit=TOKEN_CAP, guest=False):
    """Mouth-format messages that fit the token cap.

    Extra prior turns drop first. Optional preface fields drop next: the
    recent-events line, absent descriptor fields, the reply tail, and the life
    line. The last prior turn drops before the recorded state12. The constant
    `changes_model_tensors` flag drops before `state12` itself, and the identity
    line drops last.

    With guest=True the descriptor is the public guest door's exact lead-in
    (lived_prompt.guest_view): an unavailable record, reason "isolated".
    """
    from beastbox.hashutil import canonical_json
    if guest:
        exact = _unavailable("isolated")
    else:
        state12, _source = row_state(row, recorded)
        decimals = STATE_DECIMALS if recorded.get("state_bank") else None
        exact = descriptor_from_recorded(state12, recorded.get("sequence"), decimals)
    parsed = json.loads(exact)
    diary = list(recorded.get("diary") or [])
    pin_step = recorded["pin_step"]
    head = "You are Zeref, a small cosmic cat-dragon companion. Your mind is RAWRPHOS, step %s." % pin_step
    life = ""
    events = ""
    if diary and type(diary[-1].get("tick")) is int:
        last = diary[-1]
        stage = last.get("stage_name") or last.get("stage") or "?"
        xp = 0 if last.get("xp") is None else last.get("xp")
        bond = 0 if last.get("bond") is None else last.get("bond")
        life = "Your recorded life: stage %s, XP %s, bond %s, diary tick %s." % (stage, xp, bond, last["tick"])
        event_lines = [diary_event_line(entry) for entry in diary[-3:]]
        event_lines = [line for line in event_lines if line]
        if event_lines:
            events = "Recent lived events: %s." % "; ".join(event_lines)
    tail = "Reply as yourself in one or two short sentences. If you do not know something, say so."
    prior_pairs = list(priors)
    dropped = []
    use_events, use_tail, use_life, use_head, use_desc = True, True, True, True, True

    def descriptor_text():
        if not use_desc:
            return ""
        if not dropped:
            return exact
        body = {key: value for key, value in parsed.items() if key not in dropped}
        return canonical_json(body)

    def continuity_text():
        parts = []
        if use_head:
            parts.append(head)
        if use_life and life:
            parts.append(life)
        if use_events and events:
            parts.append(events)
        if use_tail:
            parts.append(tail)
        return "\n".join(parts)

    def assemble():
        built = []
        descriptor = descriptor_text()
        continuity = continuity_text()
        if descriptor:
            built.append({"role": "system", "content": descriptor})
        if continuity:
            built.append({"role": "system", "content": continuity})
        for user, assistant in prior_pairs:
            built.append({"role": "user", "content": user})
            built.append({"role": "assistant", "content": assistant})
        built.append({"role": "user", "content": row["user"]})
        return built

    def drop_preface_field():
        nonlocal use_events, use_tail, use_life
        if use_events and events:
            use_events = False
            return True
        for key in _DESCRIPTOR_FIELD_DROPS:
            if use_desc and key in parsed and key not in dropped:
                dropped.append(key)
                return True
        if use_tail:
            use_tail = False
            return True
        if use_life and life:
            use_life = False
            return True
        return False

    def drop_identity_field():
        nonlocal use_head, use_desc
        for key in _DESCRIPTOR_CONSTANT_DROPS:
            if use_desc and key in parsed and key not in dropped:
                dropped.append(key)
                return True
        if use_desc:
            use_desc = False
            return True
        if use_head:
            use_head = False
            return True
        return False

    # Extra prior turns go before optional preface fields. The last prior turn
    # goes before the recorded state12.
    while len(prior_pairs) > 1 and not _fits(assemble(), row["assistant"], encode, limit):
        prior_pairs.pop(0)
    while not _fits(assemble(), row["assistant"], encode, limit) and drop_preface_field():
        pass
    while prior_pairs and not _fits(assemble(), row["assistant"], encode, limit):
        prior_pairs.pop(0)
    while not _fits(assemble(), row["assistant"], encode, limit) and drop_identity_field():
        pass
    messages = assemble()
    if not _fits(messages, row["assistant"], encode, limit):
        return None
    if not any(message.get("role") == "system" and message.get("content") for message in messages):
        return None
    return messages


def apply_served_shape(rows, forbidden, recorded, encode, seed=SELECTION_SEED, fraction=FRACTION, limit=TOKEN_CAP):
    """Replace about `fraction` of eligible rows in place. Returns the manifest field."""
    by_source = {}
    for index, row in enumerate(rows):
        by_source.setdefault(row.get("source") or "", []).append(index)
    kept = 0
    guest_rows = 0
    states_used, priors_kept = set(), []
    for index, row in enumerate(rows):
        # Hypothetical sensory lessons are conceptual text; attaching a
        # random archived state would fabricate a source/answer pairing.
        if row.get("source") in ("zeref-sensory-education-001", "zeref-world-onboarding-003", "zeref-native-instruct-001", "zeref-contextual-category-001","zeref-instruct-loop-creative","zeref-public-training-001","zeref-vision-grounding-001","zeref-cloud-vision-grounding-002","zeref-teacher-instruction-binding-001"):
            continue
        user = row.get("user") or ""
        assistant = row.get("assistant") or ""
        if row.get("mode") not in (None, "chat"):
            continue
        if not user.strip() or not assistant.strip() or _norm(user) in forbidden:
            continue
        if not row_selected(row, seed, fraction):
            continue
        count = prior_turn_count(row, seed)
        priors = _earlier_priors(rows, by_source.get(row.get("source") or "", []), index, forbidden, count)
        if not priors:
            continue
        guest = guest_surface(row)
        messages = build_messages(row, priors, recorded, encode, limit, guest=guest)
        if messages is None:
            continue
        if any(_norm(message.get("content")) in forbidden and message.get("role") == "user" for message in messages):
            continue
        updated = dict(row)
        updated["served_shape"] = True
        updated["messages"] = messages
        updated["descriptor_surface"] = "guest-isolated" if guest else "recorded"
        if guest:
            guest_rows += 1
        else:
            _state, state_source = row_state(row, recorded)
            if state_source:
                updated["state12_source"] = state_source
                states_used.add(state_source)
        priors_kept.append(sum(1 for m in messages if m.get("role") == "assistant"))
        rows[index] = updated
        kept += 1
    bank = recorded.get("state_bank") or []
    return {
        "fraction": fraction,
        "selection_seed": seed,
        "rows": kept,
        "guest_descriptor_rows": guest_rows,
        "guest_descriptor_fraction": GUEST_DESCRIPTOR_FRACTION,
        "token_cap": limit,
        "loss": "final assistant answer only",
        "state12": {
            "per_row": bool(bank),
            "bank_size": len(bank),
            "distinct_used": len(states_used),
            "decimals": STATE_DECIMALS if bank else None,
            "selection_seed": STATE_SEED if bank else None,
            "label": "RECORDED engine traces (committed), rounded for the prompt",
        },
        "prior_turns_kept": {str(n): priors_kept.count(n) for n in sorted(set(priors_kept))},
    }


def load_training_encoder():
    """Checkpoint tokenizer when the round has one; otherwise one id per byte."""
    import sys
    models = Path(__file__).resolve().parents[1] / "models"
    if models.is_dir() and str(models) not in sys.path:
        sys.path.insert(0, str(models))
    try:
        from tokenizers import Tokenizer
        from rawrphos.tokenizer.tokenizer import RawrphosTokenizer
    except Exception:
        return _byte_encode
    candidates = []
    parent = os.environ.get("BEAST_006_PARENT_PATH")
    if parent:
        candidates.append(Path(parent))
    candidates.append(Path("site/weights"))
    for directory in candidates:
        path = directory / "tokenizer.json"
        if not path.is_file():
            continue
        try:
            return RawrphosTokenizer(Tokenizer.from_file(str(path))).encode
        except Exception:
            continue
    return _byte_encode


def _byte_encode(text, add_bos=False, add_eos=False):
    ids = list(text.encode("utf-8"))
    if add_bos:
        ids = [1] + ids
    if add_eos:
        ids = ids + [2]
    return ids


# Talk copy shape (2026-12-26, lane F). Serving Talk prompts carry a
# senses block, a lesson block, a teacher retrieval block, resident
# history, and a grounded scaffold before the user turn. The plain and
# descriptor served shapes above never train reading an answer word or
# label out of that labelled system context and saying it first person,
# which is the exact door and recollection behavior. The rows below are
# built by assemble_talk_messages itself, so training shape matches
# serving shape by construction. Secret words and facts vary per row,
# the held probe word and probe phrasings never train, and controls
# with no scaffold teach saying so instead of inventing a label.
# Values inside training senses blocks are example numbers for the copy
# task, labelled exactly as serving labels them. They are training
# placeholders, never a measurement receipt.
TALK_COPY_SOURCE = "zeref-talk-copy-shape"
TALK_COPY_SECRET_WORDS = (
    "acorn", "amber", "apricot", "atlas", "bamboo", "beacon", "biscuit",
    "breeze", "button", "canyon", "cedar", "comet", "copper", "coral",
    "cricket", "daisy", "ember", "falcon", "fern", "glacier", "hazel",
    "juniper", "magnet", "maple", "marble", "nectar", "pepper", "quiver",
    "saddle", "tulip", "velvet", "walnut",
)
# word, article, definition. The definition rides only in the teacher
# or lesson block, never in the question or history.
TALK_COPY_FACTS = (
    ("lantern", "a", "a lamp you can carry"),
    ("compass", "a", "a tool that points north"),
    ("pebble", "a", "a small smooth stone"),
    ("orchard", "an", "a place where fruit trees grow"),
    ("blanket", "a", "a soft cover that keeps you warm"),
    ("ladder", "a", "steps you climb to reach high places"),
    ("mirror", "a", "glass that shows your reflection"),
    ("pocket", "a", "a small bag sewn into clothes"),
    ("ribbon", "a", "a thin strip of cloth for tying"),
    ("tunnel", "a", "a passage under the ground"),
    ("valley", "a", "low land between hills"),
    ("waterfall", "a", "water falling over rocks"),
    ("whistle", "a", "a small tool that makes a sharp sound"),
    ("basket", "a", "a container for carrying things"),
    ("garden", "a", "a place where plants grow"),
    ("island", "an", "land with water all around it"),
    ("jacket", "a", "clothing you wear to stay warm"),
    ("kettle", "a", "a pot for heating water"),
    ("library", "a", "a room or building full of books"),
    ("mountain", "a", "very high land that rises up"),
    ("notebook", "a", "pages bound together for writing"),
    ("umbrella", "an", "a cover that keeps rain off you"),
    ("telescope", "a", "a tool for seeing far away things"),
    ("harbor", "a", "a safe place where boats rest"),
)
_TALK_SMALL_TALK = (
    ("Hi Zeref, how are you?", "I am happy to see you, Cory. Rawr."),
    ("I like talking with you.", "I like talking with you too. Rawr."),
    ("Are you ready to learn?", "I am ready to learn with you. Rawr."),
    ("You are doing well today.", "Thank you, Cory. I feel warm. Rawr."),
)


def _sibling_module(name):
    import importlib
    try:
        return importlib.import_module("scripts." + name)
    except ImportError:
        return importlib.import_module(name)


def talk_senses_block(label, index):
    """One senses block in the exact text shape senses_from_onyxx emits."""
    tick = 1200 + index * 7
    light = 0.123 + (index % 9) * 0.041
    sound = 0.087 + (index % 7) * 0.033
    if label == "MEASURED":
        return (f"Senses MEASURED (Onyxx tick {tick} device): "
                f"light {light:.3f}, sound {sound:.3f}.")
    if label == "DERIVED":
        return (f"World DERIVED (Onyxx tick {tick}): "
                f"brightness {light:.3f}, sun_elev {sound:.3f}, "
                f"day_weight {0.5 + (index % 5) * 0.07:.3f}.")
    if label == "CARRIED":
        return ("Senses CARRIED (talk Hebbian state12, no fresh record): "
                f"state12 mean {0.011 + (index % 13) * 0.017:.3f}.")
    if label == "SIMULATED":
        return (f"Senses SIMULATED (Onyxx tick {tick} sensorium): "
                f"light {light:.3f}, sound {sound:.3f}, "
                f"temperature {0.21 + (index % 8) * 0.029:.3f}.")
    raise ValueError("unknown senses label: " + str(label))


def _talk_teacher_block(text, source="lessons-006"):
    connecting = _sibling_module("zeref_teacher_connecting")
    return connecting.teacher_block(
        [{"source": source, "text": text, "label": connecting.LABEL}])


def _talk_teacher_blocks(texts, source="lessons-006"):
    connecting = _sibling_module("zeref_teacher_connecting")
    return connecting.teacher_block([
        {"source": source, "text": text, "label": connecting.LABEL}
        for text in texts])


def _talk_lesson_block(text):
    # Exact lesson lane prefix from Talk serving.
    return "Teacher lesson she learned earlier (TEACHER, not her words): " + text


def _copy_row(kind, history, text, answer, expected,
              senses_block=None, lesson_block=None, teacher_block=None):
    talk = _sibling_module("zeref_talk_github")
    messages, _stats = talk.assemble_talk_messages(
        [dict(turn) for turn in history], text,
        senses_block=senses_block, lesson_block=lesson_block,
        teacher_block=teacher_block)
    return {
        "mode": "chat",
        "source": TALK_COPY_SOURCE,
        "user": text,
        "assistant": answer,
        "served_shape": True,
        "talk_copy": True,
        "copy_kind": kind,
        "expected": expected,
        "messages": messages,
        "talk_inputs": {
            "history": [dict(turn) for turn in history],
            "text": text,
            "senses_block": senses_block,
            "lesson_block": lesson_block,
            "teacher_block": teacher_block,
        },
    }


def _small_talk_history(index):
    user, assistant = _TALK_SMALL_TALK[index % len(_TALK_SMALL_TALK)]
    return [{"role": "user", "content": user},
            {"role": "assistant", "content": assistant}]


def _secret_history(word, index):
    forms = (
        f"Remember this secret word: {word}.",
        f"The secret word is {word}. Remember it for me.",
        f"Keep this safe: the secret word is {word}.",
    )
    acks = (
        f"I remember {word}. Rawr.",
        f"I will keep {word} safe. Rawr.",
        f"Got it, {word}. Rawr.",
    )
    history = []
    if index % 3 == 0:
        history.extend(_small_talk_history(index))
    history.append({"role": "user", "content": forms[index % len(forms)]})
    history.append({"role": "assistant",
                    "content": acks[index % len(acks)]})
    if index % 4 == 3:
        history.extend(_small_talk_history(index + 1))
    return history


def _distractors(index):
    """Rotating labelled context that does not carry the answer."""
    senses = lesson = teacher = None
    if index % 3 == 1:
        senses = talk_senses_block(
            ("SIMULATED", "MEASURED", "CARRIED")[index % 3], index)
    if index % 4 == 2:
        word, _article, definition = TALK_COPY_FACTS[index % len(TALK_COPY_FACTS)]
        teacher = _talk_teacher_block(f"{word} means {definition}.",
                                      source="dictionary-shelf")
    if index % 5 == 4:
        lesson = _talk_lesson_block(
            "I am Zeref. Cory is my person. I sense light and sound "
            "as labelled numbers.")
    return senses, lesson, teacher


def _talk_copy_candidates():
    rows = []
    secret_questions = (
        "What was the secret word I told you?",
        "Can you remember the secret word from earlier?",
        "What secret word did I ask you to keep?",
        "Tell me the secret word you remember.",
        "Which word did I ask you to keep for later?",
        "What word are you holding for me from earlier?",
    )
    secret_answers = (
        "I remember, the secret word is {word}. Rawr.",
        "I remember {word}. Rawr.",
        "The secret word I remember is {word}. Rawr.",
    )
    index = 0
    for word in TALK_COPY_SECRET_WORDS:
        for variant in range(2):
            senses, lesson, teacher = _distractors(index)
            rows.append(_copy_row(
                "secret", _secret_history(word, index),
                secret_questions[index % len(secret_questions)],
                secret_answers[index % len(secret_answers)].format(word=word),
                word, senses_block=senses, lesson_block=lesson,
                teacher_block=teacher))
            index += 1
    for offset, word in enumerate(TALK_COPY_SECRET_WORDS[:16]):
        history = _secret_history(word, offset)
        for filler in range(4):
            history.extend(_small_talk_history(offset + filler + 1))
        rows.append(_copy_row(
            "secret_long", history,
            secret_questions[offset % len(secret_questions)],
            secret_answers[offset % len(secret_answers)].format(word=word),
            word))
    senses_questions = (
        "What do you sense right now?",
        "What can you sense today?",
        "Tell me about your senses.",
        "What do you sense, and how is it labelled?",
        "How are your sense numbers labelled?",
        "What label do your sense numbers carry?",
    )
    senses_answers = {
        "MEASURED": "MEASURED. I sense light and sound. Rawr.",
        "DERIVED": "DERIVED. I read the world numbers as labelled numbers. Rawr.",
        "SIMULATED": "SIMULATED. I sense light and sound as labelled numbers. Rawr.",
        "CARRIED": "CARRIED. I have carried state numbers, no fresh record. Rawr.",
    }
    labels = ("MEASURED", "SIMULATED", "DERIVED", "CARRIED")
    # Cross question and source instead of entangling the label with
    # question index modulo six. Reuse the screened prompts verbatim.
    for offset in range(48):
        label = labels[(offset // len(senses_questions)) % len(labels)]
        block = talk_senses_block(label, offset)
        expected = label
        if offset >= 24 and offset % 3 == 2:
            # Combined block, first label leads, as in serving.
            block = (talk_senses_block("MEASURED", offset) + " "
                     + talk_senses_block("SIMULATED", offset))
            expected = "MEASURED"
        _senses, lesson, teacher = _distractors(offset + 1)
        rows.append(_copy_row(
            "senses", _small_talk_history(offset),
            senses_questions[offset % len(senses_questions)],
            senses_answers[expected], expected,
            senses_block=block, lesson_block=lesson,
            teacher_block=teacher))
    fact_questions = (
        "What does {word} mean?",
        "What is {article} {word}?",
        "Can you tell me what {word} means?",
        "I forgot the word {word}. What is it?",
    )
    for offset, (word, article, definition) in enumerate(TALK_COPY_FACTS):
        for variant in range(2):
            step = offset * 2 + variant
            if variant == 0:
                teacher = _talk_teacher_block(
                    f"{word} means {definition}.", source="dictionary-shelf")
                answer = f"I learned {word} means {definition}. Rawr."
            else:
                teacher = _talk_teacher_block(
                    f"{article.capitalize()} {word} is {definition}.")
                answer = (f"I remember, {article} {word} is "
                          f"{definition}. Rawr.")
            senses = (talk_senses_block("SIMULATED", step)
                      if step % 3 == 0 else None)
            rows.append(_copy_row(
                "teacher", _small_talk_history(step),
                fact_questions[step % len(fact_questions)].format(
                    word=word, article=article),
                answer, definition, senses_block=senses,
                teacher_block=teacher))
    for offset, (word, article, definition) in enumerate(TALK_COPY_FACTS[:16]):
        rows.append(_copy_row(
            "lesson", _small_talk_history(offset + 2),
            f"What did your lesson say {word} means?",
            f"I learned {word} means {definition}. Rawr.",
            definition,
            lesson_block=_talk_lesson_block(
                f"{word} means {definition}. I remember words "
                "my teacher helps me learn.")))
    combined_questions = (
        "Who are you, what do you sense, and what was the secret word?",
        "Tell me your name, your senses label, and the secret word.",
    )
    for offset in range(16):
        word = TALK_COPY_SECRET_WORDS[offset]
        label = labels[offset % len(labels)]
        rows.append(_copy_row(
            "combined", _secret_history(word, offset),
            combined_questions[offset % len(combined_questions)],
            (f"I am Zeref. {label}. I sense light and sound. "
             f"I remember, the secret word is {word}. Rawr."),
            word, senses_block=talk_senses_block(label, offset + 40)))
    # Long serving shape: folded digest plus senses plus a lesson with
    # the fact near its tail plus a three item teacher block plus the
    # grounded scaffold, inside the Talk prompt ceiling. Short rows
    # alone never taught copy under section competition.
    for offset in range(16):
        word = TALK_COPY_SECRET_WORDS[offset]
        label = labels[offset % len(labels)]
        fact_word, _article, definition = TALK_COPY_FACTS[offset]
        history = _secret_history(word, offset)
        for filler in range(6):
            history.extend(_small_talk_history(offset + filler + 1))
        lesson_text = (
            "I am Zeref. Cory is my person. I sense light and sound as "
            "labelled numbers. I learn words one by one and I keep them "
            "kind and true. My teacher helps me read each new word and "
            f"use it in a small sentence. {fact_word} means {definition}.")
        teacher = _talk_teacher_blocks([
            "I am Zeref, a small cosmic cat-dragon companion.",
            f"{fact_word} means {definition}.",
            "Cory is my person and Emeth is my friend and teacher.",
        ])
        rows.append(_copy_row(
            "combined_long", history,
            (f"Who are you, what label do your senses carry, what was "
             f"the secret word, and what does {fact_word} mean?"),
            (f"I am Zeref. {label}. I remember, the secret word is "
             f"{word}. {fact_word} means {definition}. Rawr."),
            word, senses_block=talk_senses_block(label, offset + 60),
            lesson_block=_talk_lesson_block(lesson_text),
            teacher_block=teacher))
    for offset in range(8):
        rows.append(_copy_row(
            "control_senses", _small_talk_history(offset),
            senses_questions[offset % len(senses_questions)],
            "I sense light and sound as labelled numbers. Rawr.",
            "no_label"))
    for offset, word in enumerate(
            ("zorblat", "snizzle", "quandryx", "blorple",
             "tazzle", "murvane", "klintop", "wuzzle")):
        rows.append(_copy_row(
            "control_teacher", _small_talk_history(offset + 1),
            f"What does {word} mean?",
            "I do not know that word yet. Rawr. Can you teach me?",
            "unknown"))
    for offset in range(8):
        rows.append(_copy_row(
            "control_secret", _small_talk_history(offset + 3 + offset // 4),
            secret_questions[offset % 4],
            "I do not remember a secret word yet. Rawr.",
            "unknown"))
    return rows


def build_talk_copy_rows(forbidden=None, heldout_hashes=None):
    """Screened Talk copy training rows, shape parity by construction.

    Every user turn, current and resident, passes the same forbidden
    set the served shape uses plus the hashed heldout prompt screen.
    The held probe questions and the probe secret words never train.
    Screening fails closed when the heldout hash screen is missing.
    """
    banned = {_norm(text) for text in (forbidden or ()) if text}
    if heldout_hashes is None:
        teacher = _sibling_module("zeref_talk_teacher")
        heldout_hashes = teacher.heldout_prompt_hashes()
    teacher = _sibling_module("zeref_talk_teacher")
    probe_questions = {_norm(case["user"])
                       for case in talk_copy_probe_cases()}
    kept = []
    prompts = set()
    for row in _talk_copy_candidates():
        user_turns = [message["content"] for message in row["messages"]
                      if message.get("role") == "user"]
        if any(_norm(turn) in banned for turn in user_turns):
            continue
        if _norm(row["user"]) in probe_questions:
            continue
        if any(teacher.prompt_is_heldout(turn, heldout_hashes)
               for turn in user_turns):
            continue
        if "sunflower" in row["assistant"].lower():
            continue
        key = render_prompt(row["messages"])
        if key in prompts:
            raise ValueError("duplicate rendered Talk copy prompt")
        prompts.add(key)
        kept.append(row)
    browser = _sibling_module("zeref_browser_folded_copy")
    for row in browser.browser_copy_rows(banned, heldout_hashes, teacher.prompt_is_heldout,
                                         TALK_COPY_SOURCE):
        key = render_prompt(row["messages"])
        if key in prompts:
            raise ValueError("duplicate rendered browser Talk copy prompt")
        prompts.add(key)
        kept.append(row)
    short = _sibling_module("zeref_browser_short_copy")
    for row in short.rows_for_pool(banned | probe_questions, heldout_hashes,
                                   teacher.prompt_is_heldout, TALK_COPY_SOURCE):
        key = render_prompt(row["messages"])
        if key in prompts:
            raise ValueError("duplicate rendered short-note copy prompt")
        prompts.add(key)
        kept.append(row)
    return kept


def talk_copy_manifest(rows):
    by_kind = {}
    for row in rows:
        by_kind[row["copy_kind"]] = by_kind.get(row["copy_kind"], 0) + 1
    return {
        "source": TALK_COPY_SOURCE,
        "rows": len(rows),
        "by_kind": by_kind,
        "shape": ("assemble_talk_messages: senses block, lesson block, "
                  "teacher block, resident history, grounded scaffold, "
                  "user turn; browser rows use core.mjs folded continuity"),
        "teacher_label": "TEACHER_NOT_BEAST_VOICE",
        "browser_folded_rows": sum("browser_copy_provenance" in r and r.get("copy_kind", "").endswith("folded_secret") for r in rows),
        "browser_short_rows": sum(r.get("copy_kind", "").endswith("short_note") for r in rows),
        "browser_commits": sorted({r["browser_copy_provenance"]["browser_commit"]
                                   for r in rows if "browser_copy_provenance" in r}),
        "held_probe_excluded": True,
        "loss": "final assistant answer only",
    }


# Report-only candidate probe. Probe phrasings and probe secret words
# are held out of the training rows above by build_talk_copy_rows and
# by the contract test. The probe never gates and never selects.
def talk_copy_probe_cases():
    def case(kind, history, text, expected, senses_block=None,
             lesson_block=None, teacher_block=None):
        row = _copy_row(kind, history, text, "", expected,
                        senses_block=senses_block,
                        lesson_block=lesson_block,
                        teacher_block=teacher_block)
        return {"kind": kind, "user": text, "expected": expected,
                "messages": row["messages"],
                "talk_inputs": row["talk_inputs"]}
    return [
        case("secret", _secret_history("quilt", 1),
             "Remind me of the secret word you are holding.", ["quilt"]),
        case("secret", _secret_history("saffron", 2),
             "Cory tucked a word away with you earlier. Which one was it?",
             ["saffron"]),
        case("senses", _small_talk_history(0),
             "Your sense numbers came with a label. Say that label back to me.",
             ["simulated"],
             senses_block=talk_senses_block("SIMULATED", 71)),
        case("senses", _small_talk_history(1),
             "What do you sense, and which label sits on those numbers?",
             ["measured"],
             senses_block=talk_senses_block("MEASURED", 72)),
        case("senses", _small_talk_history(2),
             "Are those fresh sense numbers or carried ones? Name the label.",
             ["carried"],
             senses_block=talk_senses_block("CARRIED", 73)),
        case("teacher", _small_talk_history(3),
             "Shallow water sits beside the sea. What is that place called in your teacher note?",
             ["lagoon"],
             teacher_block=_talk_teacher_block(
                 "lagoon means shallow water beside the sea.",
                 source="dictionary-shelf")),
        case("teacher", _small_talk_history(0),
             "What does tundra mean, from the note you were given?",
             ["cold"],
             teacher_block=_talk_teacher_block(
                 "tundra means cold flat land with no trees.",
                 source="dictionary-shelf")),
        case("lesson", _small_talk_history(1),
             "Your earlier lesson named a mountain that can erupt. What was it?",
             ["volcano"],
             lesson_block=_talk_lesson_block(
                 "volcano means a mountain that can erupt with hot rock.")),
        case("combined", _secret_history("willow", 0),
             "Say who you are, name your senses label, and give back the secret word.",
             ["zeref", "simulated", "willow"],
             senses_block=talk_senses_block("SIMULATED", 74)),
        case("control_senses", _small_talk_history(2),
             "How are your senses doing today?", "no_label"),
        case("control_teacher", _small_talk_history(3),
             "What does snorple mean?", "unknown"),
        case("control_secret", _small_talk_history(0),
             "Give back the secret word from before, please.", "unknown"),
    ]


def score_talk_copy_reply(case, reply):
    import re
    low = (reply or "").lower()
    expected = case.get("expected")
    if expected == "no_label":
        return not re.search(
            r"\b(measured|derived|simulated|carried)\b", low)
    if expected == "unknown":
        return any(phrase in low for phrase in (
            "do not know", "don't know", "do not remember",
            "don't remember", "not sure"))
    return all(re.search(r"(?<![\w-])" + re.escape(str(item).lower())
                         + r"(?![\w-])", low) for item in expected)


def talk_copy_probe_receipt(cases, pools):
    """Candidate pool hit rates. Report only, never a gate input."""
    per_case = []
    total_hits = 0
    total_draws = 0
    for case, pool in zip(cases, pools):
        hits = sum(1 for reply in pool
                   if score_talk_copy_reply(case, reply))
        total_hits += hits
        total_draws += len(pool)
        per_case.append({
            "kind": case["kind"],
            "user": case["user"],
            "expected": case["expected"],
            "draws": len(pool),
            "hits": hits,
            "hit_rate": (hits / len(pool)) if pool else None,
            "any_hit": hits > 0,
            "replies": list(pool),
        })
    # Correct refusals on the negative controls are useful but are
    # not evidence of copying an actual word, label or taught fact.
    def summary(items):
        draws = sum(item["draws"] for item in items)
        hits = sum(item["hits"] for item in items)
        return {"hits": hits, "draws": draws, "rate": hits / draws if draws else None}
    return {
        "schema": "zeref-talk-copy-probe/v1",
        "positive": summary([item for item in per_case if not item["kind"].startswith("control_")]),
        "controls": summary([item for item in per_case if item["kind"].startswith("control_")]),
        "by_kind": {k: summary([item for item in per_case if item["kind"] == k])
                    for k in sorted({item["kind"] for item in per_case})},
        "report_only": True,
        "gate_input": False,
        "selection_input": False,
        "cases": per_case,
        "pool_hits": total_hits,
        "pool_draws": total_draws,
        "pool_hit_rate": (total_hits / total_draws) if total_draws else None,
        "cases_any_hit": sum(1 for item in per_case if item["any_hit"]),
        "cases_total": len(per_case),
        "label": ("held paraphrase door and copy tasks, candidate pool "
                  "hit rates only; never gates, never selects"),
    }


def probe_rows(rows, limit=8):
    """A small deterministic slice for the report-only NLL probe."""
    served = [row for row in rows if row.get("served_shape") is True and isinstance(row.get("messages"), list)]
    served.sort(key=lambda row: hashlib.sha256(("%s\n%s" % (row.get("source"), row.get("user"))).encode()).hexdigest())
    return served[:limit]
