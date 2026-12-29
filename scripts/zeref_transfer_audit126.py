"""CPU-only stream audit of the three shadow experiments. No training or serving writes."""

import gzip
import hashlib
import json
import math
import itertools
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "evidence/zeref-intent-transfer-126"
PIN = "d72736d01d699b039d096a9972175c8a7381c4cdefb6d0e63238e184473c5508"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def events(stream, summary):
    prev = "0" * 64
    count = 0
    for line in stream:
        record = json.loads(line)
        sha = record.pop("sha")
        raw = json.dumps(
            record,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        require(
            line.endswith(b"\n")
            and record["n"] == count
            and record["prev"] == prev
            and hashlib.sha256(raw).hexdigest() == sha,
            "chain",
        )
        prev = sha
        count += 1
        yield record["event"]
    require(count == summary["rows"] and prev == summary["head"], "truncation")


def histogram(rows):
    return [sum(r["hist"][i] for r in rows) for i in range(4)]


def audit(name):
    summary = json.loads((ROOT / (name + ".json")).read_bytes())
    require(summary["pin"] == PIN and summary["live"] is False, "pin or scope")
    updates = 0
    replies = {}
    tests = {}
    synced = []
    with gzip.open(ROOT / (name + ".jsonl.gz"), "rb") as f:
        for e in events(f, summary):
            if e["stage"] == "lock":
                require(e["pin"] == PIN, "checkpoint")
            if e["stage"] in ("mixed", "update", "halt_only"):
                require(
                    e["bound"] <= 0.950001 and e["committed"] == 0, "bounds or write"
                )
                updates += 1
            require(
                e.get("counterfactual_writes", 0)
                == e.get("counterfactual_committed_writes", 0)
                == 0,
                "counterfactual",
            )
            if e["stage"] == "decode":
                if "reply_sha" in e:
                    require(
                        hashlib.sha256(e["reply"].encode()).hexdigest()
                        == e["reply_sha"],
                        "reply",
                    )
                if e["arm"] != "bypass":
                    require(
                        sum(e["hist"]) == e.get("committed", e.get("committed_writes")),
                        "Hebbian count",
                    )
                if "passes" in e:
                    require(
                        sum((i + 1) * v for i, v in enumerate(e["hist"]))
                        == e["passes"],
                        "execution",
                    )
                replies.setdefault(e["arm"], []).append(e)
            if e["stage"] == "test":
                tests[e["arm"]] = e
            if e["stage"] == "synchronized":
                synced.append(e)
    require(updates == dict(intent=768, distill=352, mix=368)[name], "optimizer steps")
    output = dict(
        updates=updates,
        replies=sum(map(len, replies.values())),
        head=summary["head"],
        arms={},
    )
    for arm, r in summary["results"].items():
        group = replies[arm]
        if "generation" in r:
            require(
                len(group) == r["generation"]["rows"] == 20
                and len(set(e["prompt"] for e in group)) == 20,
                "cohort",
            )
            require(
                all(tests[arm][k] == v for k, v in r.items() if k != "generation"),
                "result",
            )
            for k, v in r["generation"].items():
                if k not in ("rows", "neither_mentioned"):
                    require(sum(e[k] for e in group) == v, "generation")
            require(
                sum(
                    not any(
                        e[k]
                        for k in (
                            "target_mentioned",
                            "wrong_intent_mentioned",
                            "wrong_topic_mentioned",
                        )
                    )
                    for e in group
                )
                == r["generation"]["neither_mentioned"],
                "mentions",
            )
            for k in ("intent", "topic"):
                require(
                    math.isclose(
                        sum(r[k + "_margins"]) / 5, r[k]["mean"], abs_tol=1.0e-7
                    ),
                    "margin",
                )
            h = histogram(group)
            output["arms"][arm] = dict(
                hist=h,
                ms_per_prompt=sum(e["latency_ns"] for e in group) / 2.0e7,
                max_cache_bytes=max(e["loop_cache_bytes"] for e in group),
                mean_j=sum((i + 1) * v for i, v in enumerate(h)) / sum(h),
            )
        else:
            require(
                len(group) == 16
                and histogram(group) == r["hist"]
                and sum(e["form_hit"] for e in group) == r["form_hits"]
                and sum(e["drift"] for e in group) == r["drift"],
                "form recount",
            )
    if name == "mix":
        require(synced == summary["synchronized"] and len(synced) == 2, "sync")
        for r in synced:
            require(
                sum(r["hist"]) == 1057
                and sum((i + 1) * v for i, v in enumerate(r["hist"])) == 2114
                and sum(r["counts"]) == 78
                and sum(r["losses"]) / 78 == r["nll"],
                "budget",
            )
        a, b = synced
        require(
            not a["matched"] and b["matched"] and a["counts"] == b["counts"], "pairs"
        )
        differences = [
            sum(b["losses"][i : i + 4]) - sum(a["losses"][i : i + 4])
            for i in range(0, 20, 4)
        ]
        # Descriptive sensitivity only. Shared batching couples streams.
        flips = [
            sum(v * s for v, s in zip(differences, sign))
            for sign in itertools.product((-1, 1), repeat=5)
        ]
        output.update(
            matched_minus_fixed=sum(differences) / 78,
            block_deltas=differences,
            sign_flip_fraction=sum(
                abs(x) >= abs(sum(differences)) - 1e-10 for x in flips
            )
            / len(flips),
        )
    return output


def cycle():
    r = json.loads((ROOT / "cycle126.json").read_bytes())
    require(
        r["pin"] == r["doors"][0]["checkpoint"] == PIN and len(r["doors"]) == 13,
        "doors",
    )
    for e in r["doors"][1:]:
        require(
            hashlib.sha256(e["reply"].encode()).hexdigest() == e["reply_sha256"],
            "door hash",
        )
    for control in (False, True):
        rows = [e for e in r["copy"] if e["kind"].startswith("control") == control]
        require(
            sum(len(e["replies"]) for e in rows) == (24 if control else 72)
            and sum(e["hits"] for e in rows) == (9 if control else 0),
            "copy",
        )
    for arm in ("taught", "control"):
        require(
            len(r["recall"][arm]) == 15 and not any(e["hit"] for e in r["recall"][arm]),
            "recall",
        )
    return {
        "copy_rows": 96,
        "folded_rows": sum(
            len(e[a]["replies"]) for e in r["browser"] for a in ("control", "positive")
        ),
        "recall_rows": 30,
        "door_turns": 12,
    }


def main():
    return dict(
        cycle=cycle(), **{name: audit(name) for name in ("intent", "distill", "mix")}
    )


if __name__ == "__main__":
    print(json.dumps(main(), indent=2, sort_keys=True))
