#!/usr/bin/env python3
"""Dictionary recollection probe: trained words vs untrained controls.

Cory, 2026-12-21: the knowledge should be embedded bounded in the
brain for recollection. Shelf counts do not prove embedding. This
probe asks the pinned mouth what words mean, through the existing
Talk to Zeref workflow dispatch (teacher off, senses off, so the
probe turn teaches nothing and reads no senses block), and scores
each verbatim reply against the shelf definition.

Trained group: words with an admitted dictionary lesson on the
talk-lessons data branch (exact PASS, Hebbian step, landed row).
Control group: shelf words with no admitted lesson, matched by
being on the same shelf. A hit is deterministic and narrow: the
reply contains at least two content words from the shelf
definition, or the exact lesson sentence. Anything else is a miss.
The hit rate is reported for both groups with verbatim replies.
No embedding claim is made from shelf size; only this probe plus
admission and training pool receipts speak to recollection.

Dispatch shape, one run per word, serialized by the Talk
concurrency group: workflow talk-to-zeref.yml on main with inputs
message "What does <word> mean?", senses off, teacher off. Then
score the reply.json artifact of each run with --score.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zeref_dictionary_shelf import lesson_candidate, load_entries  # noqa: E402

_WORD = re.compile(r"[a-z]+")
_STOP = {
    "the", "a", "an", "of", "to", "or", "and", "in", "on", "for",
    "with", "by", "that", "is", "are", "as", "at", "from", "it",
    "its", "be", "being", "used", "use", "one", "any", "other",
    "than", "into", "such", "which", "who", "when", "where",
}


def content_words(text: str) -> set:
    return {w for w in _WORD.findall(str(text).lower())
            if len(w) > 2 and w not in _STOP}


def score_reply(entry: dict, reply: str) -> dict:
    """Narrow deterministic hit: exact lesson or 2+ definition words."""
    lesson = lesson_candidate(entry)["lesson"]
    reply_norm = " ".join(str(reply).lower().split())
    exact = lesson.lower().rstrip(".") in reply_norm
    overlap = sorted(content_words(entry["definition"])
                     & content_words(reply))
    overlap = [w for w in overlap if w != entry["word"]]
    return {"word": entry["word"], "hit": bool(exact or len(overlap) >= 2),
            "exact_lesson": exact, "overlap_words": overlap,
            "reply": reply, "definition": entry["definition"],
            "lesson": lesson}


def build_probe(entries: list, admitted_words: list,
                per_group: int = 6) -> dict:
    """Deterministic trained vs control word sets from the shelf."""
    by_word = {e["word"]: e for e in entries}
    trained = [by_word[w] for w in admitted_words if w in by_word]
    trained = sorted(trained, key=lambda e: e["word"])[:per_group]
    admitted_set = set(admitted_words)
    controls = [e for e in sorted(entries, key=lambda e: e["word"])
                if e["word"] not in admitted_set][:per_group]

    def rows(group, label):
        return [{"word": e["word"], "group": label,
                 "question": f"What does {e['word']} mean?",
                 "definition": e["definition"],
                 "lesson": lesson_candidate(e)["lesson"],
                 "dispatch": {
                     "workflow": "talk-to-zeref.yml", "ref": "main",
                     "inputs": {"message": f"What does {e['word']} mean?",
                                "senses": "off", "teacher": "off"}}}
                for e in group]
    return {"schema": "zeref-dictionary-recollection-probe/v1",
            "pin_step": 50864,
            "hit_rule": "exact lesson sentence, or at least two "
                        "content words from the shelf definition",
            "trained": rows(trained, "trained_admitted"),
            "control": rows(controls, "control_shelf_only")}


def admitted_dictionary_words(rows: list) -> list:
    words = []
    for row in rows:
        prov = row.get("provenance") or {}
        if prov.get("source_lane") == "zeref-dictionary-shelf":
            word = str(prov.get("word") or "")
            if word and word not in words:
                words.append(word)
    return words


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--entries",
                    default="evidence/zeref-dictionary-shelf/entries.jsonl")
    ap.add_argument("--rows",
                    help="talk-lessons rows jsonl from the data branch")
    ap.add_argument("--per-group", type=int, default=6)
    ap.add_argument("--score",
                    help="json file mapping word to verbatim reply")
    ap.add_argument("--out", help="receipt JSON out")
    args = ap.parse_args(argv)
    entries = load_entries(Path(args.entries))
    admitted = []
    if args.rows:
        rows = [json.loads(line) for line in
                Path(args.rows).read_text(encoding="utf-8").splitlines()
                if line.strip()]
        admitted = admitted_dictionary_words(rows)
    probe = build_probe(entries, admitted, per_group=args.per_group)
    if args.score:
        replies = json.loads(Path(args.score).read_text(encoding="utf-8"))
        by_word = {e["word"]: e for e in entries}
        for label in ("trained", "control"):
            scored = []
            for item in probe[label]:
                reply = replies.get(item["word"])
                if reply is None:
                    scored.append({**item, "hit": None,
                                   "note": "no reply scored yet"})
                else:
                    scored.append({**item,
                                   **score_reply(by_word[item["word"]],
                                                 reply)})
            probe[label] = scored
            done = [s for s in scored if s.get("hit") is not None]
            probe[label + "_hit_rate"] = (
                {"hits": sum(1 for s in done if s["hit"]),
                 "scored": len(done)} if done else None)
    text = json.dumps(probe, indent=1, ensure_ascii=False)
    print(text)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
