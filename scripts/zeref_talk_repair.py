"""Bounded cross-turn repetition and intent-form receipts for native Talk.

Selection never edits, writes, or substitutes an assistant reply. Form hits
are deliberately narrow lexical proxies, not proof of semantic understanding.
"""
from __future__ import annotations
import re

SOURCE = "zeref-talk-repair-129"
FORMS = {
    "greeting": r"\b(hello|hi|hey|heya|good morning|good evening|welcome)\b",
    "repair": r"\b(change|different|try|again|repeat|listen|answer|understand|learn)\b",
    "frustration": r"\b(sorry|frustrat\w*|annoy\w*|upset|hard|help|listen|understand)\b",
    "growth": r"\b(learn\w*|grow\w*|practice|improv\w*|study|listen)\b",
    "why": r"\b(because|reason|so that)\b",
    "feeling": r"\b(scared|afraid|fear|safe|feeling|feel|unsure)\b",
    "identity": r"\bzeref\b",
    "question_back": r"\?",
}
ROUTES = (
    ("repair", r"\b(stop repeating|repeat yourself|same answer|different answer|another way|quit repeating|say something different|repeating yourself)\b"),
    ("growth", r"\b(grow up|learn more|keep learning|more mature|keep improving|practice more)\b"),
    ("why", r"^\s*(why|what is the reason)\b"),
    ("feeling", r"\b(scared|afraid|fear|feel about)\b"),
    ("identity", r"\b(what are you|who are you|your name|which beast)\b"),
    ("question_back", r"\b(ask me|ask a question|your turn to ask)\b"),
    ("greeting", r"^\s*(hi|hey|heya|hello|howdy|good morning|good evening)\b"),
    ("frustration", r"\b(ugh|frustrat\w*|annoy\w*|bothered|fed up)\b"),
)


def normalize(text):
    return " ".join(re.findall(r"\w+", (text or "").casefold()))


def classify(text):
    for kind, pattern in ROUTES:
        if re.search(pattern, text or "", re.I):
            return kind
    return "other"


def assess(text, reply, history):
    kind = classify(text)
    key = normalize(reply)
    past = [normalize(x.get("content", "")) for x in history or []
            if isinstance(x, dict) and x.get("role") == "assistant"][-3:]
    exact = bool(key and key in past)
    third = bool(key and len(past) >= 2 and past[-2:] == [key, key])
    drift = bool(kind not in ("identity", "feeling") and re.search(
        r"\b(scared|afraid|tiny universe|my name is zeref|i am zeref)\b", reply or "", re.I))
    # More precise telemetry distinguishes identity and fear permissions.
    # The rank adjustment stays the exact development-measured formula;
    # these stricter flags are separate and do not re-tune on the holdout.
    identity_offtopic = bool(kind != "identity" and re.search(
        r"\b(i am zeref|i'm zeref|my name is zeref)\b", reply or "", re.I))
    fear_offtopic = bool(kind != "feeling" and re.search(
        r"\b(scared|afraid|tiny universe)\b", reply or "", re.I))
    form = bool(kind in FORMS and re.search(FORMS[kind], reply or "", re.I) and not drift)
    return {
        "intent": kind, "intent_form_hit": form if kind in FORMS else None,
        "exact_recent_repeat": exact, "third_identical": third,
        "unsolicited_identity_or_fear": drift,
        "identity_offtopic_strict": identity_offtopic,
        "fear_offtopic_strict": fear_offtopic,
        "corrective_education_signal": exact or drift or (kind in FORMS and not form),
        "label": "DERIVED lexical form proxy; not semantic correctness",
    }


def bounded_adjustment(receipt, repeat_penalty=2.0, form_bonus=0.75):
    """One whole repeated reply penalty, not a replacement or token blacklist."""
    if not 0 <= repeat_penalty <= 4 or not 0 <= form_bonus <= 1:
        raise ValueError("unsafe score adjustment")
    return ((form_bonus if receipt["intent_form_hit"] else 0.0)
            - (repeat_penalty if receipt["exact_recent_repeat"] else 0.0)
            - (0.75 if receipt["unsolicited_identity_or_fear"] else 0.0))
