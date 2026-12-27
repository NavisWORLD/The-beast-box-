"""Live per-turn routing: owner sensors + Zeref's Rigetti SIMULATED spark -> 12D / 42D / 54D, with receipts.

Two routers, both additive and never touching the chat gate or the pin check:

* owner  - reads the owner's FeatureStore (numeric features extracted on the owner's device or box, with
           opt-in) plus the public spark feed. Drives the owner runtime's StateFamily every turn.
* public - guests are stateless and have NO private signals: only the spark feed (SIMULATED) is routed.

Every route() call appends one receipt line (JSONL) that carries hashes of the inputs and of the routed
state, counts per slot class and the spark loop status. It never carries a feature value, a file path or
any raw recording. A feed that is late, failed or missing is reported as such and its slots are masked to
exactly 0.0; nothing is invented to fill a slot.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import spark_feed
from .hashutil import sha256_obj
from .routing import ROUTING_SHA256, route
from .cond62 import SPARK_STALE_AFTER_S, from_routed
from .spark_signal import absent_signal, spark_signal
from .step_signal import counters_from_pin, step_signal

SCHEMA = "beastbox-live-routing-v1"


class LiveRouter:
    def __init__(self, receipts_path: str | os.PathLike[str] | None = None, *, scope: str = "public",
                 store_dir: str | os.PathLike[str] | None = None,
                 fetch: Callable[[], dict[str, Any] | None] | None = None, ttl: float = 15.0,
                 clock: Callable[[], float] = time.time,
                 step_counters: Callable[[], dict[str, Any]] | dict[str, Any] | None = None):
        if scope not in ("owner", "public"):
            raise ValueError("scope must be owner or public")
        self.scope, self.ttl, self.clock = scope, float(ttl), clock
        self.receipts_path = Path(receipts_path) if receipts_path else None
        self._fetch = fetch or spark_feed.fetch_latest
        self._store = None
        if scope == "owner":
            from .private_features import FeatureStore
            try:
                self._store = FeatureStore(store_dir)
            except (OSError, ValueError):
                self._store = None  # unusable store: private bands are reported missing, never faked
        self._latest: dict[str, Any] | None = None
        self._latest_at = -1e18
        # Bounded window of recent spark ticks seen by this process, for
        # the causal spark signal EMA. A cold process starts in warmup
        # with the derivative block absent; the sidecar says so.
        self._spark_history: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        # Step counters for cond62 slots 54-61. Default reads the
        # public pin (pin step, DERIVED cycle, ledger lessons), the
        # same public counters for owner and guest scope. Runner t
        # stays absent here: this router holds no fresh runner
        # attestation, so slots 56-58 fail closed labeled ABSENT
        # rather than holding a stale value. Inject step_counters to
        # supply a fresh attestation.
        self._step_counters = step_counters

    def _spark(self, now: float) -> dict[str, Any] | None:
        with self._lock:
            if now - self._latest_at >= self.ttl:
                latest = self._fetch()
                if latest is not None:  # a failed fetch keeps the last record so its age stays honest
                    self._latest = latest
                self._latest_at = now
            return self._latest

    def _spark_signal(self, latest: dict[str, Any] | None,
                      spark_src: dict[str, Any] | None,
                      now: float) -> dict[str, Any]:
        """Spark signal for cond62 slots 18-53, both scopes.

        One geometry for every route: slots 18-53 carry spark state
        and derivative SIMULATED plus respark RECORDED-derived from
        the same producer training uses. Owner private bands stay in
        the routed state and receipt inputs; they no longer occupy
        mouth slots 18-53, which training never fed them into.
        Stale or absent spark is exact zeros with a labeled sidecar.
        """
        good = latest.get("last_ok") if isinstance(latest, dict) else None
        if spark_src is not None and isinstance(good, dict):
            tick_row = {"tick": good.get("tick"), "at_epoch": good.get("at_epoch"),
                        "growth_source": {"target": latest.get("target", "rigetti.sim.qvm"),
                                          "counts": good.get("counts"),
                                          "shots": good.get("shots"),
                                          "job_id": good.get("job_id")}}
            last = self._spark_history[-1] if self._spark_history else None
            if last is None or (last.get("tick"), last.get("at_epoch")) != (
                    tick_row["tick"], tick_row["at_epoch"]):
                self._spark_history.append(tick_row)
                del self._spark_history[:-600]
        if spark_src is None:
            return absent_signal("ABSENT", "no fresh Rigetti SIMULATED spark source")
        return spark_signal(self._spark_history, now=now,
                            stale_after_s=SPARK_STALE_AFTER_S)

    def _step_signal(self) -> dict[str, Any]:
        """Step signal for cond62 slots 54-61, both scopes, public counters."""
        counters: dict[str, Any] = {}
        try:
            if callable(self._step_counters):
                counters = dict(self._step_counters() or {})
            elif isinstance(self._step_counters, dict):
                counters = dict(self._step_counters)
            else:
                pin_path = (Path(__file__).resolve().parent.parent
                            / "apps/beastbox-cloud/lib/rawrphos-public-pin.json")
                counters = counters_from_pin(
                    json.loads(pin_path.read_text(encoding="utf-8")))
        except Exception:
            counters = {}
        return step_signal(**counters)

    def route_turn(self, turn: Any, now: float | None = None) -> dict[str, Any]:
        now = self.clock() if now is None else float(now)
        sources: dict[str, dict[str, Any]] = {}
        if self._store is not None:
            sources.update(self._store.load_all())
        latest = self._spark(now)
        spark_src, spark_status = spark_feed.spark_source(latest)
        if spark_src is not None:
            sources["quantum_rigetti"] = spark_src
        routed = route(sources, now=now)
        signal = self._spark_signal(latest, spark_src, now)
        step = self._step_signal()
        # One shared cond62 builder for guest and owner routes. The
        # condition54 key carries the 62-wide vector; condition62 is
        # the same list under its true name. Senders slice to 54 for
        # a checkpoint without step slots. Present mask and per-block
        # ages ride the summary so a present zero stays distinct
        # from an absent or stale zero.
        built = from_routed(
            routed, scope="guest" if self.scope == "public" else "owner",
            now=now, spark_result=signal, step_result=step)
        condition62 = built["vector62"]
        condition54 = condition62
        receipt_sidecar = {k: v for k, v in signal["sidecar"].items()
                           if k not in ("alpha", "kappa", "eta", "blocks")}
        receipt_sidecar["blocks"] = {
            name: {k: v for k, v in block.items() if k != "weight"}
            for name, block in signal["sidecar"]["blocks"].items()}
        inputs = {name: {"feature_sha256": sha256_obj({k: src["features"][k] for k in sorted(src["features"])}),
                         "kind": src.get("kind"), "age_seconds": round(now - float(src.get("captured_at", now)), 3)}
                  for name, src in sorted(sources.items())}
        # Slots 0-17 sidecar, parity with the spark (18-53) and step
        # (54-61) sidecars: what fed the HER54/dyn12 block, its label,
        # norm and nonzero count. Values themselves stay out of the
        # hashes-only receipt. Public scope routes only the Rigetti
        # SIMULATED quantum band into slots 7 and 12-17, the rest are
        # masked exact zeros. Owner scope routes fresh device feature
        # summaries, stale or missing slots masked exact zeros.
        her54_block = condition62[:18]
        cond_blocks = built["receipt"]["blocks"]
        her54_present = built["present_mask"][:18]
        her54_sidecar = {
            "slots": "0-17",
            "applied": any(her54_present),
            "presence": "PRESENT" if any(her54_present) else "ABSENT",
            "present_mask": her54_present,
            "dyn12": cond_blocks["dyn12"],
            "her54_body": cond_blocks["her54_body"],
            "slots_12_17_semantics": built["receipt"].get(
                "slots_12_17_semantics"),
            "slots_12_17_semantics_contract": built["receipt"].get(
                "slots_12_17_semantics_contract"),
            "label": ("HER54/dyn12 DERIVED from routed Rigetti SIMULATED "
                      "quantum band (rigetti.sim.qvm, not a QPU); masked "
                      "slots exact zeros with mask False" if self.scope == "public" else
                      "HER54/dyn12 DERIVED from routed owner feature "
                      "summaries; stale or missing slots exact zeros "
                      "with mask False"),
            "norm": round(sum(v * v for v in her54_block) ** 0.5, 6),
            "nonzero": sum(1 for v in her54_block if v != 0.0),
            "max_abs": round(max((abs(v) for v in her54_block), default=0.0), 6),
        }
        summary = {"schema": SCHEMA, "scope": self.scope, "routing_sha256": ROUTING_SHA256,
                   "receipt_sha256": routed["receipt_sha256"], "tally": routed["tally"], "inputs": inputs,
                   "condition54_sha256": sha256_obj(condition54),
                   "condition62_sha256": sha256_obj(condition62),
                   "condition_width": len(condition62), "spark": spark_status,
                   "her54_dyn12": her54_sidecar,
                   "cond62": built["receipt"],
                   "step_signal": step["sidecar"],
                   # Receipt sidecar: presence, source labels, age, norm,
                   # saturation. Transform constants stay out of the
                   # hashes-only receipt log.
                   "spark_signal": receipt_sidecar,
                   "label": "Rigetti band is SIMULATED (rigetti.sim.qvm, not a QPU)",
                   "raw_stays_on_device": True}
        if self.receipts_path is not None:
            line = {"at": round(now, 3), "turn_sha256": sha256_obj(str(turn)), **summary}
            try:
                self.receipts_path.parent.mkdir(parents=True, exist_ok=True)
                with self.receipts_path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(line, sort_keys=True) + "\n")
            except OSError:
                summary["receipt_write_failed"] = True
        return {"routed": routed, "summary": summary,
                "condition54": condition54, "condition62": condition62}


def from_env(data_dir: str | os.PathLike[str], *, scope: str = "owner") -> LiveRouter | None:
    """Host opt-in: BEASTBOX_LIVE_ROUTING=on enables per-turn routing; anything else leaves the runtime exactly as before."""
    if os.environ.get("BEASTBOX_LIVE_ROUTING", "off") != "on":
        return None
    return LiveRouter(Path(data_dir) / "routing-receipts.jsonl", scope=scope)
