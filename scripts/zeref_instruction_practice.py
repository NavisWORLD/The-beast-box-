"""Original reviewed practice only, not model output or measurements."""
# Original train-only alternatives. None of the scored conversation prompts,
# topics or fixture answers are copied into this pool. Exact repeats choose
# the same row, while varied user forms can reach different original lessons.
_CREATIVE_PRACTICE = (
    ("Write a playful question-and-answer joke about a pencil.", "Why did the pencil need a break? It was worn down to the point."),
    ("Make a gentle two-part joke about a sleepy sock.", "Why did the sock sleep in? It needed a little heel time."),
    ("Invent a silly question with a punchline about a teapot.", "Why was the teapot so patient? It knew how to let things steep."),
    ("Create a playful question and answer involving a ladder.", "Why did the ladder feel proud? It had taken everything one step at a time."),
    ("Write a tiny question-and-answer joke about a bookcase.", "Why did the bookcase stand so straight? It had a lot of spine support."),
    ("Invent a friendly pun about a broom in two short parts.", "Why did the broom win the race? It swept past the finish line."),
    ("Offer a funny setup and punchline about a clock.", "Why did the clock take a vacation? It needed some time off."),
    ("Make a light question-and-answer joke about a mitten.", "Why was the mitten a good friend? It always lent a hand."),
)


def approved_question_shaped_lesson(topic, question, answer):
    """Exact authored pair only; arbitrary teacher questions remain rejected."""
    return topic == "playful question and answer" and (question, answer) in _CREATIVE_PRACTICE

SOURCE = "zeref-instruct-loop-creative"
PACK = "evidence/zeref-instruct-loop-creative"
SCHEMA = "zeref-instruct-creative-practice/v1"

def rows():
    return [
        {"mode": "chat", "source": SOURCE, "label": "TAUGHT",
         "license": "original", "author": "OpenAI assistant for Cory Shane Davis",
         "origin": "Original reviewed instructional examples; TEACHER_NOT_BEAST_VOICE; not native output",
         "split": "train", "topic": "playful question and answer",
         "form": "creative-setup-punchline", "curriculum": SCHEMA,
         "measurement_claim": False, "user": q, "assistant": a}
        for q, a in _CREATIVE_PRACTICE
    ]

def validate(root):
    import hashlib, json
    from pathlib import Path
    pack = Path(root) / PACK
    data = (pack / "dialogue.jsonl").read_bytes()
    deny = (pack / "heldout-hashes.json").read_bytes()
    manifest = json.loads((pack / "manifest.json").read_bytes())
    actual = [json.loads(x) for x in data.splitlines()]
    expected = rows()
    if (manifest.get("schema") != SCHEMA
            or manifest.get("sha256") != hashlib.sha256(data).hexdigest()
            or manifest.get("heldout_sha256") != hashlib.sha256(deny).hexdigest()
            or manifest.get("train_rows") != len(expected)
            or actual != expected):
        raise ValueError("creative practice differs from reviewed original rows")
    try:
        from zeref_educational_screen import prompt_hash
        from zeref_talk_teacher import lesson_quality_ok
    except ImportError:
        from scripts.zeref_educational_screen import prompt_hash
        from scripts.zeref_talk_teacher import lesson_quality_ok
    denied=set(json.loads(deny)["hashes"])
    for r in actual:
        if prompt_hash(r["user"]) in denied or not lesson_quality_ok(
            {"topic":r["topic"],"question":r["user"],"lesson":r["assistant"]},r["user"])[0]:
            raise ValueError("creative practice quality or holdout overlap")
    return actual
