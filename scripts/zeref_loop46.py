"""Local native inference only. Invoke via python -m scripts.zeref_loop46."""

import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import time

import torch
from beastbox import cond62
from beastbox.zeref_loop46 import Loop46, Route, check, macs

ROOT = Path(__file__).resolve().parents[1]
PIN = "c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00"
CONTRACT = "zeref-loop46-her54/v1"
ZERO = "0" * 64


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), allow_nan=False, ensure_ascii=False
    ).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified(path, expected):
    data = Path(path).read_bytes()
    check(digest(data) == expected, "artifact hash mismatch")
    return data


def condition(scope, now, blob=None, expected=None):
    """Local trusted operator supplies an independently pinned Onyxx artifact hash."""
    check(
        scope in ("guest", "owner", "training") and math.isfinite(now), "scope or clock"
    )
    if blob is None:
        check(expected is None, "missing artifact")
        built = cond62.build_cond62(scope=scope, now=now)
    else:
        check(
            scope != "guest" and digest(blob) == expected,
            "private or unverified source",
        )
        r = json.loads(blob)
        stamp = cond62.parse_epoch(r["generated_at_utc"])
        check(
            r["schema"] == "zeref-onyxx-layer-cycle/v1"
            and r["chain_verified"] is True
            and stamp is not None
            and 0 <= now - stamp <= cond62.HER54_BODY_STALE_AFTER_S,
            "source time or chain",
        )
        h = r["her54"]
        v = h["output_condition54"]
        check(
            h["schema"] == "zeref-her54-bridge/v1"
            and h["hardware_jobs_submitted"] == 0
            and h["simulated"] is True
            and len(v) == 54
            and all(
                type(a) in (float, int) and math.isfinite(a) and abs(a) <= 1 for a in v
            )
            and digest(canonical(v)) == h["output_condition54_sha256"],
            "HER54 provenance",
        )
        spark = r.get("spark_signal") or {}
        if spark.get("applied"):
            from beastbox.spark_signal import BLOCK_ORDER, BLOCKS, LABELS, SCHEMA

            epoch = cond62.parse_epoch(spark.get("tick_at_epoch"))
            check(
                spark.get("schema") == SCHEMA
                and epoch is not None
                and epoch <= now
                and spark["mask36"]
                == [bit for key in BLOCK_ORDER for bit in spark["blocks"][key]["mask"]]
                and all(
                    b["label"] == LABELS[k] and b["source"] == BLOCKS[k][-1]
                    for k, b in spark["blocks"].items()
                    if any(b["mask"])
                )
                and set(spark["blocks"]) == set(LABELS),
                "spark provenance",
            )
        st = r.get("step_signal")
        if st:
            check(
                st.get("schema") == "beastbox-step-signal/v1"
                and len(st["mask8"]) == 8
                and all(type(bit) is bool for bit in st["mask8"]),
                "step schema",
            )
            check(st.get("labels") == list(cond62.STEP_SLOT_LABELS), "step labels")
        built = cond62.from_onyxx_record(r, now=now, scope="owner")
        receipt = built["receipt"]
        check(
            receipt["slots_12_17_semantics"] == "her54_body_derived"
            and all(built["present_mask"][12:18])
            and built["vector62"][12:18] == [cond62.float32(a) for a in v[12:18]]
            and "INVALID" not in built["slot_presence"],
            "invalid condition",
        )
    # The inner contract identifies the producer. Usage scope is separate.
    c = torch.tensor([built["vector62"]], dtype=torch.float32)
    m = torch.tensor([built["present_mask"]], dtype=torch.bool)
    return (
        c,
        m,
        dict(
            contract=CONTRACT,
            usage=scope,
            source_sha256=expected,
            source=built["receipt"],
        ),
    )


class Chain:
    """Single writer. Require explicit previous head on reopening. Stream verification."""

    def __init__(self, path, head=ZERO):
        self.path = Path(path)
        self.head = ZERO
        self.count = 0
        if self.path.exists():
            with self.path.open("rb") as f:
                for line in f:
                    row = json.loads(line)
                    sha = row.pop("sha")
                    check(
                        line.endswith(b"\n")
                        and row["prev"] == self.head
                        and row["n"] == self.count
                        and digest(canonical(row)) == sha,
                        "broken chain",
                    )
                    self.count += 1
                    self.head = sha
        check(self.head == head, "unexpected chain head")
        self.size = self.path.stat().st_size if self.path.exists() else 0

    def append(self, event):
        row = dict(prev=self.head, n=self.count, event=event)
        sha = digest(canonical(row))
        data = canonical(dict(row, sha=sha)) + b"\n"
        fd = os.open(self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            check(os.fstat(fd).st_size == self.size, "concurrent writer")
            check(os.write(fd, data) == len(data), "short ledger write")
            os.fsync(fd)
        finally:
            os.close(fd)
        self.head = sha
        self.size += len(data)
        self.count += 1
        return sha


def engine(path):
    sys.path.insert(0, str(ROOT / "models"))
    from rawrphos.inference.engine import Engine

    pin = json.loads(
        (ROOT / "apps/beastbox-cloud/lib/rawrphos-public-pin.json").read_bytes()
    )
    check(
        pin["training_steps"] == 58224 and pin["checkpoint_sha256"] == PIN,
        "review new pin first",
    )
    # This release records planned steps in the pin and applied steps in recovery metadata.
    parent = pin["promotion"]["rollback"]
    applied = pin["promotion"]["step_signal"]["tick_synapse"]["kept_checkpoint"][
        "applied_optimizer_steps"
    ]
    check(parent["training_steps"] == 57904 and applied == 310, "cycle accounting")
    e = Engine(path, expected_sha256=PIN, threads=1)
    check(
        e.info()["checkpoint_sha256"] == PIN
        and e.info()["training_steps"] in (57904 + applied, 58224)
        and e.info()["tokenizer_sha256"]
        == "f704e9b75e816cc4ef203bc6c4afeeb966cbc11f369fb3b5f4d81c1505c8619c"
        and e.metadata["parent_checkpoint_sha256"] == parent["checkpoint_sha256"]
        and e.model.config.d_model == 256
        and e.model.config.n_heads == 4
        and e.model.config.hebbian_rate == 0.1
        and e.model.config.hebbian_decay == 0.9
        and e.model.config.attention_mode == "dyn12"
        and e.model.config.state_dt == 0.1
        and e.model.config.max_seq_len == 2048
        and e.model.parameter_count() == 23635866,
        "checkpoint",
    )
    e.model.eval().requires_grad_(False)
    return e


def save_sidecar(loop, path, source, steps):
    loop.guard()
    check(
        steps > 0 and len(source) == 64 and int(source, 16) > 0, "training provenance"
    )
    with Path(path).open("xb") as f:
        torch.save(
            dict(
                pin=PIN,
                contract=CONTRACT,
                state=loop.state_dict(),
                source=source,
                steps=steps,
            ),
            f,
        )
    return digest(Path(path).read_bytes())


def load_sidecar(path, sha):
    obj = torch.load(
        io.BytesIO(verified(path, sha)), weights_only=True, map_location="cpu"
    )
    check(
        obj["contract"] == CONTRACT
        and obj["pin"] == PIN
        and obj["steps"] > 0
        and len(obj["source"]) == 64
        and int(obj["source"], 16) > 0,
        "sidecar provenance",
    )
    loop = Loop46()
    loop.load_state_dict(obj["state"], strict=True)
    loop.guard()
    return loop.eval()


@torch.inference_mode()
def preflight(base, loop, c, m):
    ids = torch.tensor([[1, 2, 1]])
    ref = base(ids, condition54=c, use_cache=True)
    for mode, adapter in [("shadow", loop), ("live", Loop46(loop.d)), ("off", loop)]:
        out = Route(base, adapter, c, m, mode)(ids, use_cache=True)
        check(
            torch.equal(out["logits"], ref["logits"])
            and torch.equal(
                out["past_key_values"][-1]["hebbian_fast"],
                ref["past_key_values"][-1]["hebbian_fast"],
            ),
            "parity or rollback",
        )
    route = Route(base, loop, c, m, "live")
    full = route(ids, use_cache=True)
    first = route(ids[:, :2], use_cache=True)
    last = route(ids[:, 2:], past_key_values=first["past_key_values"], use_cache=True)
    for a, b in [
        (full["logits"][:, -1], last["logits"][:, -1]),
        (
            full["past_key_values"][-1]["hebbian_fast"],
            last["past_key_values"][-1]["hebbian_fast"],
        ),
    ]:
        check(torch.allclose(a, b, atol=1e-4, rtol=1e-4), "candidate prefix mismatch")


def reply(e, loop, prompt, c, m, mode, *, fixed=None, limit=32):
    # Private Engine instance only. Never change the resident base, even on exception.
    from copy import copy

    local = copy(e)
    route = Route(e.model, loop, c, m, mode, fixed=fixed)
    local.model = route
    text = local.complete(prompt, max_tokens=limit, temperature=0, use_cache=True)
    return text, dict(
        speaker="Zeref",
        reply_sha256=digest(text.encode()),
        mode=mode,
        writes=route.writes,
        passes=route.total_passes,
        extra_dense_macs=0
        if not route.total_passes
        else macs(loop.d, route.total_passes / route.writes) * route.writes,
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("checkpoint", "ledger", "prompt"):
        ap.add_argument("--" + name, required=True)
    for name in ("weights", "sha", "onyxx", "source"):
        ap.add_argument("--" + name)
    ap.add_argument("--head", default=ZERO)
    ap.add_argument("--mode", choices=["shadow", "off", "live"], default="shadow")
    a = ap.parse_args()
    check(
        bool(a.weights) == bool(a.sha) and (a.mode != "live" or a.weights),
        "live needs verified weights",
    )
    journal = Chain(a.ledger, a.head)
    e = engine(a.checkpoint)
    loop = load_sidecar(a.weights, a.sha) if a.weights else Loop46()
    c, m, meta = condition(
        "owner", time.time(), Path(a.onyxx).read_bytes() if a.onyxx else None, a.source
    )
    preflight(e.model, loop, c, m)
    answer, metrics = reply(e, loop, a.prompt, c, m, a.mode)
    head = journal.append(
        dict(pin=PIN, sidecar=a.sha, condition=meta, preflight=True, **metrics)
    )
    print("Onyxx mirror head " + head, file=sys.stderr)
    sys.stdout.write(answer)


if __name__ == "__main__":
    main()
