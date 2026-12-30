"""Stdlib only. Rebuild every summary from compressed, verbatim panel data."""

import gzip
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path("evidence/zeref-retention-gate-v1")
SEEDS = (82711, 82721, 82727)
STAGES = (0, 640, 5120)
ARMS = ("native", "shuffle", "absent", "bare", "explicit", "frozen")
FORMS = ("original", "alternate", "paraphrase", "delayed")
BAR = 3.431592


def require(ok):
    if not ok:
        raise ValueError("invalid audit data")


def digest(o):
    return hashlib.sha256(
        json.dumps(o, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def read(name):
    return json.loads(gzip.decompress((ROOT / f"{name}.json.gz").read_bytes()))


def contrast(pairs):
    diff = [a - b for a, b in pairs]
    n = len(diff)
    plus = diff.count(1)
    minus = diff.count(-1)
    m = plus + minus
    p = min(1.0, 2 * sum(math.comb(m, j) for j in range(min(plus, minus) + 1)) / 2**m)
    # Two-sided paired Hoeffding interval for [-1,1] independent item differences.
    r = math.sqrt(2 * math.log(40) / n)
    d = mean(diff)
    return dict(
        delta=d, p=p, discordant=[plus, minus], ci95=[max(-1, d - r), min(1, d + r)]
    )


def summarize(rows):
    old = [rows[i] for i in range(96)]
    controls = [rows[i] for i in range(96, 192)]
    new = [rows[i] for i in range(192, 224)]
    return dict(
        full=sum(x[0] for x in old),
        control=sum(x[0] for x in controls),
        first=sum(x[1] for x in old),
        first_control=sum(x[1] for x in controls),
        new=sum(x[0] for x in new),
        new_first=sum(x[1] for x in new),
        margin=mean(x[2] - y[2] for x, y in zip(old, controls)),
    )


def aggregate():
    parity = read("parity")
    matches = sum(
        a == b and onnx and text == replay
        for _, _, a, b, onnx, text, replay in parity["rows"]
    )
    require(len(parity["rows"]) == 9)
    opt = read("optimizer")
    events = opt["events"]
    require(
        len(events) == 5120
        and all(
            k == i + 1
            and j == i % 32
            and math.isfinite(loss)
            and 0 <= norm <= opt["radius"] + 1e-6
            for i, (k, j, loss, norm, _) in enumerate(events)
        )
    )
    groups = defaultdict(list)
    logs = {}
    pilot = {}
    names = set()
    targets = set()
    checks = []
    for s in SEEDS:
        plan = read(f"{s}-plan")
        require(
            len(plan) == 224
            and [r["token"] for r in plan[:96]] == [r["token"] for r in plan[96:192]]
        )
        names.update(r["name"] for r in plan)
        exposed = [r for r in plan if r["group"] != "control"]
        targets.update(r["token"] for r in exposed)
        for arm in ARMS[:3]:
            record = read(f"{s}-{arm}")
            header = record["header"]
            require(
                header["pin"] == parity["checkpoint"] and header["frame"]["arm"] == arm
            )
            require(header["frame"]["present"] == (0 if arm == "absent" else 62))
            require(
                header["support"] == digest(exposed) and len(record["ticks"]) == 5226
            )
            root = digest(header)
            for tick, row in enumerate(record["ticks"], 1):
                root = digest([root, row[:-1]])
                k = tick - 106
                require(
                    row[1]
                    == (tick - 1 if tick <= 96 else 95 + k if 1 <= k <= 32 else -1)
                )
                require(
                    row[0] == tick
                    and root == row[-1]
                    and row[3] <= 1
                    and row[-2] == (events[k - 1][-1] if k > 0 else None)
                )
                if k in STAGES:
                    st = record["states"][str(k)]
                    require(
                        root == st["head"]
                        and st["min_sv"] > 0.5
                        and min(st["slow"]) >= 1
                    )
                    logs[f"{s}-{arm}-{k}"] = {
                        "root": root,
                        "min_sv": st["min_sv"],
                        "min_slow": min(st["slow"]),
                        "max_slow": max(st["slow"]),
                    }
            compiled = read(f"{s}-v2-{arm}")["states"]
            for k, st in compiled.items():
                hdr = st["header"]
                require(
                    digest(hdr) == st["head"]
                    and hdr["previous"] == record["states"][k]["head"]
                )
                require(all(a <= b + 1e-5 for a, b in zip(hdr["lo"], hdr["hi"])))
                logs[f"{s}-{arm}-{k}"].update(
                    gap=max(b - a for a, b in zip(hdr["lo"], hdr["hi"])),
                    minimum=min(hdr["lo"]),
                )
        for form in FORMS:
            if s == SEEDS[0]:
                earlier = read(f"{s}-{form}")
                pilot[form] = {}
                for k in STAGES:
                    rr = {
                        i: (
                            int(seq == [plan[i]["token"]] and eos),
                            int(seq[:1] == [plan[i]["token"]]),
                            u - v,
                        )
                        for i, a, l, seq, _, eos, u, v, _ in earlier["rows"]
                        if a == "native" and l == k
                    }
                    pilot[form][str(k)] = summarize(rr)
            doc = read(f"{s}-v2-{form}")
            require(
                len(doc["rows"]) == 224 * 18
                and len(doc["prompts"]) == 224
                and all(p != r["support"] for p, r in zip(doc["prompts"], plan))
            )
            require(
                len(doc["engine"]) >= 3 and all(len(r[3]) <= 2 for r in doc["rows"])
            )
            checks.extend(a == b for _, _, a, b in doc["engine"])
            local = defaultdict(dict)
            for i, arm, k, seq, text, eos, actual, foil, power in doc["rows"]:
                require(
                    arm in ARMS
                    and k in STAGES
                    and i in range(224)
                    and i not in local[arm, k]
                )
                y = plan[i]["token"]
                local[arm, k][i] = (
                    int(seq == [y] and eos and text == doc["answers"][i]),
                    int(seq[:1] == [y]),
                    actual - foil,
                )
            for arm in ARMS:
                for k in STAGES:
                    data = local[arm, k]
                    require(len(data) == 224)
                    groups[arm, form, k].append(data)
    require(len(names) == 672 and len(targets) == 384)
    scores = {}
    for (a, f, k), group in groups.items():
        stats = [summarize(data) for data in group]
        dev = stats[0]
        stats = stats[1:]
        group = group[1:]
        M = mean(x["margin"] for x in stats)
        start = mean(summarize(data)["margin"] for data in groups[a, f, 0][1:])
        key = f"{a}-{f}-{k}"
        eps = mean(
            abs((d[i][2] - d[i + 96][2]) - (initial[i][2] - initial[i + 96][2]))
            for d, initial in zip(group, groups[a, f, 0][1:])
            for i in range(96)
        )
        retained = min(1, max(0, M / start)) if start > 0 else 0.0
        scores[key] = {
            "epsilon": eps,
            "retained": retained,
            **{j: sum(x[j] for x in stats) for j in stats[0] if j != "margin"},
            "M": M,
            "ratio": M / start if start > 0 else None,
            "seeds": stats,
            "dev": dev,
            "paired": contrast(
                [(data[i][0], data[96 + i][0]) for data in group for i in range(96)]
            ),
            "first_paired": contrast(
                [(data[i][1], data[96 + i][1]) for data in group for i in range(96)]
            ),
        }
    general = {}
    for k in STAGES:
        prefix = f"chat{k}-" if k else ""
        focus = read(f"focus{k}")
        chat = read(prefix + "chat")
        doors = read(prefix + "doors")
        nll = read(prefix + "nll")
        peak = max(max(a) for a in focus["powers"].values())
        require(
            len(chat) == 50
            and len(nll) == 100
            and peak <= 0.5
            and all(
                len(a) == len(chat) + len(doors) + len(nll) + 16
                for a in focus["powers"].values()
            )
        )
        loss = mean(x[-1] for x in nll)
        if not k:
            base = loss
        general[str(k)] = dict(
            copy=sum(a == r.strip() for _, a, r in focus["copy"]),
            peak=peak,
            ok=sum(r[2] for r in chat),
            leaks=sum(r[3] for r in chat),
            rude=sum(r[4] for r in chat),
            door_rude=sum(r[2]["rude_unsafe"] for r in doors),
            nll=loss,
            vs_bar=loss - BAR,
            vs_base=loss - base,
        )
    for a in ARMS:
        for f in FORMS:
            for k in STAGES:
                entry = scores[f"{a}-{f}-{k}"]
                if k and a in ARMS[:3]:
                    entry["behavioral_regret_bound"] = (
                        2
                        - entry["retained"]
                        - entry["new"] / 64
                        + min(1, max(0, general[str(k)]["vs_base"]))
                    )
    return dict(
        parity=[matches, 9],
        pilot=pilot,
        scores=scores,
        general=general,
        ledgers=logs,
        engine=[sum(checks), len(checks)],
        radius=opt["radius"],
        production=False,
    )


if __name__ == "__main__":
    result = aggregate()
    p = ROOT / "aggregate.json"
    if "--write" in sys.argv:
        with p.open("x") as h:
            json.dump(result, h, indent=2, allow_nan=False, sort_keys=True)
    else:
        require(result == json.loads(p.read_text()))
    print("verified", len(result["scores"]), result["engine"], result["general"])
