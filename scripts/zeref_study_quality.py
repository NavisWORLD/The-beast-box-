"""Quality checks for Zeref's verbatim native self-study narration.

Legacy fixed-template rows remain readable. New pinned-mouth rows are checked
for completeness, topic relevance, safe text and source-copy overlap without
rewriting or correcting Zeref's words.
"""
import re

_WORD = re.compile(r"[a-z0-9'-]+", re.I)
_BAD_PREDICATE_START = re.compile(
    r"^(?:there|it|they|we|you|i|he|she|this|that|these|those|"
    r"multiple|several|various|many|when|where|why|how|what)\b"
)
_COPULA_CHAIN = re.compile(r"\b(?:is|are|was|were)\s+(?:is|are|was|were)\b")
_SECRET = re.compile(
    r"(ghp_|gho_|github_pat_|sk-[a-z0-9]{8,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"password\s*[:=]\s*\S+|token\s*[:=]\s*\S+|"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|https?://\S+)"
)

# These one-word prompts are too ambiguous to admit as standalone lessons.
# Keep the raw attempt in the diary, but require a contextual topic such as
# "Banach space" or "mathematical bound" before a later retry can be taught.
_AMBIGUOUS_SINGLE_WORD_TOPICS = {"bound", "banach"}


def _topic_words(topic: str) -> str:
    return " ".join(_WORD.findall(str(topic or "").lower()))


def is_ambiguous_topic(topic: str) -> bool:
    parts = _topic_words(topic).split()
    return len(parts) == 1 and parts[0] in _AMBIGUOUS_SINGLE_WORD_TOPICS


def topic_from_prompt(prompt: str) -> str:
    """Recover a study topic from the stable question forms used by the picker."""
    value = str(prompt or "").strip()
    patterns = (
        r"^What\s+is\s+(?:the\s+)?(.+?)\s*[?.!]?$",
        r"^What\s+does\s+(.+?)\s+mean\s*[?.!]?$",
    )
    for pattern in patterns:
        match = re.match(pattern, value, re.I)
        if match:
            return match.group(1).strip()
    return ""


def topic_from_answer(answer: str) -> str:
    """Extract legacy fixed-template topic, if present."""
    match = re.match(r"^\s*The\s+(.+?)\s+is\s+.+[.!?]\s*$", str(answer or ""), re.I)
    return match.group(1).strip() if match else ""


def is_valid_narration(topic: str, answer: str) -> bool:
    """Validate legacy concise definition rows without changing their wording."""
    topic_text = _topic_words(topic)
    topic_parts = topic_text.split()
    value = str(answer or "").strip()
    words = _WORD.findall(value.lower())
    if is_ambiguous_topic(topic):
        return False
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
    if _COPULA_CHAIN.search(predicate) or re.search(r"\bthere\s+(?:is|are|was|were)\b", predicate):
        return False
    return True


def is_valid_zeref_narration(topic: str, answer: str, source: str = "") -> bool:
    """Check Zeref's own response while preserving its exact generated wording.

    This is a structural/admission screen, not a claim of independent factual
    verification. Source overlap is checked as an additional anti-copy guard.
    """
    topic_text = _topic_words(topic)
    value = str(answer or "").strip()
    words = _WORD.findall(value.lower())
    if is_ambiguous_topic(topic):
        return False
    if not topic_text or not 6 <= len(words) <= 40:
        return False
    if not value or not value[0].isupper() or value[-1] not in ".!?":
        return False
    if _SECRET.search(value) or "\u2014" in value or "http" in value.lower():
        return False
    topic_tokens = topic_text.split()
    answer_tokens = [w.lower() for w in _WORD.findall(value)]
    if not all(token in answer_tokens for token in topic_tokens):
        return False
    if len(words) >= 8 and source:
        source_words = [w.lower() for w in _WORD.findall(source)]
        source_runs = {
            tuple(source_words[i:i + 8])
            for i in range(max(0, len(source_words) - 7))
        }
        if any(tuple(words[i:i + 8]) in source_runs for i in range(len(words) - 7)):
            return False
    if len(words) >= 6 and len(set(words)) / len(words) < 0.4:
        return False
    return True

# The recorded recovery lane can revisit old source excerpts admitted before
# the current fetch filters. Re-check their sense at each new writer and
# consumer; a teacher PASS cannot rescue an unrelated sense or fragment.
# This is a narrow observed-defect screen, not a universal semantic judge.
_CODE_SENSE = re.compile(r"\b(?:ISO\s*639(?:-\d)?|language code)\b", re.I)
_WORK_SENSE = re.compile(
    r"\b(?:is|are|was|were)\s+(?:a|an|the)\s+(?:[\w/+-]+\s+){0,7}"
    r"(album|film|movie|song|single|novel|band|television series|video game)\b", re.I
)
_DANGLING = re.compile(
    r"\b(?:as if|used|such as|in order to|akin|in|of|at|with|by|for|from|to)\s*[.!?]$", re.I
)


def usable_recovery_source(topic: str, source: str, question: str = "") -> bool:
    """Revalidate known source-sense failure classes, including archived rows."""
    topic = _topic_words(topic)
    context = _topic_words(question or topic)
    source = str(source or "").strip()
    if not topic or not source or is_ambiguous_topic(topic):
        return False
    if _CODE_SENSE.search(source) and not _CODE_SENSE.search(context):
        return False
    work = _WORK_SENSE.search(source[:400])
    if work and not re.search(r"\b" + re.escape(work.group(1)) + r"\b", context):
        return False
    # Actual unqualified dictionary collision: petal selected a specialist
    # anatomical synonym, not the plant sense. Anatomy is still taught when
    # explicitly asked; never select it for this bare botanical term.
    if topic == "petal" and not re.search(r"\b(?:anatomy|anatomical|vulva|labia)\b", context):
        if not re.search(r"\b(?:flower|flowers|blossom|corolla|floral)\b", source, re.I):
            return False
    return True


def usable_recovery_definition(topic: str, answer: str, source: str, question: str = "") -> bool:
    if not usable_recovery_source(topic, source, question):
        return False
    # C137 exposed two teacher-PASS rows whose stated definitions do not
    # match the admitted source. Preserve old receipts; screen future reads.
    answer = str(answer or "").strip()
    if re.search(r"\bin the original sentence means\b", answer, re.I):
        return False
    if _topic_words(topic) == "snout" and not re.search(r"\b(?:nose|mouth|jaw|muzzle)\b", answer, re.I):
        return False
    if _DANGLING.search(answer):
        return False
    if re.search(r"\b(?:the|a)\s+(?:commonly|widely)\s+cultivated\s+species\s*[.!?]$", answer, re.I):
        return False
    # A verb gloss is not a noun definition. Keep the full source and
    # prompt, but wait for a grammatically usable teacher candidate.
    if re.match(r"^The word .+? means\s+to\b", source, re.I):
        if re.match(r"^The\s+" + re.escape(topic) + r"\s+is\s+to\b", answer, re.I):
            return False
    return True
