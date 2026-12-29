"""Rebuild the compact receipt from append-only training logs and all replies."""

import json
import sys
from collections import Counter
from pathlib import Path

from beastbox.zeref_loop46 import margin_stats
from scripts.zeref_earth46 import PIN, STAGES, Chain, canonical, check, digest, plan
from scripts.zeref_earth46_score import report, requests, restore


def read(file):
    return json.loads(file.read_bytes())


def audit(folder):
    meta = read(folder / "1280.json")
    ledger = folder / "steps.jsonl"
    Chain(ledger, meta["head"])
    events = [json.loads(line)["event"] for line in ledger.read_bytes().splitlines()]
    info = events[0]
    check(
        info["pin"] == PIN and info["plan"] == digest(canonical(plan(816))), "protocol"
    )
    updates = [r for r in events if "step" in r]
    check([r["step"] for r in updates] == list(range(1, 1561)), "steps")
    check(all(r["source"][0] == "interference" for r in updates[280:]), "interference")
    stats = {}
    for k in STAGES:
        score = read(folder / f"score-{k}.json")
        m = read(folder / f"{k}.json")
        net, tau = restore(folder, k)
        del net
        check(
            m["steps"] == 280 + k
            and tau == score["tau"] == meta["tau"]
            and score["sidecar"] == m["sha"]
            and score["checkpoint"] == PIN,
            "checkpoint",
        )
        check(
            {"k": k, "tau": tau, "steps": 280 + k, "sha": m["sha"]} in events,
            "snapshot",
        )
        rows = score["rows"]
        check(
            len(rows) == 96
            and not any(
                score[x] for x in ("teacher", "retrieval", "sensors", "history")
            ),
            "scope",
        )
        for expected, r in zip(requests(), rows):
            check(all(r[x] == v for x, v in expected.items()), "test set")
            check(
                r["exact"] == bool(r.get("eos") and r["reply"] == " " + r["answer"]),
                "score",
            )
        for tag, counts in report(rows).items():
            s = score["stats"][tag]
            check(
                all(s[x] == v for x, v in counts.items())
                and s["margin_stats"] == margin_stats(s["margins"]),
                "aggregate",
            )
        stats[k] = {
            "sha": m["sha"],
            "head": m["head"],
            "stats": score["stats"],
            "replies": [[r["reply"], bool(r.get("eos"))] for r in rows],
        }
    result = {
        "protocol": info,
        "updates": len(updates),
        "source_steps": Counter(r["source"][0] for r in updates),
        "correct_tokens": sum(r["token_count"] for r in updates),
        "first_alpha": next((r["step"] for r in updates if r["alpha"]), None),
        "max_beta": max(r["beta"] for r in updates),
        "dev": next(r for r in events if "dev_all_argmax" in r),
        "results": stats,
    }
    if (folder / "probe.json").exists():
        result["probe"] = read(folder / "probe.json")
    return result


if __name__ == "__main__":
    dest = Path(sys.argv[1])
    dest.mkdir(parents=True, exist_ok=False)
    (dest / "queries.json").write_bytes(canonical(requests()) + b"\n")
    for source in sys.argv[2:]:
        result = audit(Path(source))
        with (dest / (result["protocol"]["arm"] + ".json")).open("xb") as f:
            f.write(canonical(result) + b"\n")
