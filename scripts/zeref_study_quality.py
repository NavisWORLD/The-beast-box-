"""Quality checks for the fixed-template Zeref self-study narration."""

import re

_WORD = re.compile(r"[a-z0-9'-]+")
_BAD_PREDICATE_START = re.compile(
    r"^(?:there|it|they|we|you|i|he|she|this|that|these|those|"
    r"multiple|several|various|many|when|where|why|how|what)\b"
)
_COPULA_CHAIN = re.compile(r"\b(?:is|are|was|were)\s+(?:is|are|was|were)\b")


def _topic_words(topic: str) -> str:
    return " ".join(_WORD.findall(str(topic or "").lower()))


def topic_from_answer(answer: str) -> str:
    """Extract the topic from the self-study template 'The TOPIC is ...'."""
    match = re.match(r"^\s*The\s+(.+?)\s+is\s+.+[.!?]\s*$", str(answer or ""), re.I)
    return match.group(1).strip() if match else ""


def is_valid_narration(topic: str, answer: str) -> bool:
    """Reject malformed clauses while keeping short, direct definitions."""
    topic_text = _topic_words(topic)
    topic_parts = topic_text.split()
    value = str(answer or "").strip()
    words = _WORD.findall(value.lower())
    # A bare ordinal/number token is too ambiguous to become a lesson topic.
    # Require a contextual phrase such as "42d state" rather than silently
    # teaching an unrelated encyclopedia page titled "42nd".
    if len(topic_parts) == 1 and re.fullmatch(r"[0-9]+(?:st|nd|rd|th|d)", topic_parts[0]):
        return False
    if not topic_text or not 4 <= len(words) <= 25:
        return False
    if not value or not value[0].isupper() or value[-1] not in ".!?":
        return False
    lower = value.lower()
    prefix = "the " + topic_text + " is "
    if not lower.startswith(prefix):
        return False
    predicate = lower[len(prefix):].strip().rstrip(".!?").strip()
    if not predicate or _BAD_PREDICATE_START.match(predicate):
        return False
    if _COPULA_CHAIN.search(predicate):
        return False
    if re.search(r"\bthere\s+(?:is|are|was|were)\b", predicate):
        return False
    return True
