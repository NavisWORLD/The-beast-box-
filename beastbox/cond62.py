"""One shared cond62 builder contract for every Zeref surface.

Geometry, fixed for training, browser Talk, server Talk, guest, and
Onyxx/live-math:

    slots 0-11   dyn12 state
    slots 12-17  versioned semantics contract
                 beastbox-cond62-slots12-17/v1: HER54 body derived,
                 routed band derived, or quantum band simulated,
                 named by slots_12_17_semantics in every receipt
    slots 18-29  spark state, SIMULATED
    slots 30-41  spark derivative, SIMULATED
    slots 42-53  respark, RECORDED-derived
    slots 54-61  step counters, labels per slot in beastbox.step_signal

Every slot carries a present mask beside its value. A legitimate
present zero (mask True, value 0.0) is distinct from an absent or
stale zero (mask False, value exactly 0.0, presence ABSENT or STALE).
Freshness is aged at use time from an injected ``now`` so tests are
deterministic; no route trusts an applied flag minted earlier.

Canonical freshness bounds, one table for all routes:
dyn12 and HER54 body 900 s (the Onyxx cycle stale bound), spark
480 s (producer 180 s plus 300 s transport slack, the bound browser
Talk already used), step runner and round slots 480 s (the bound
browser Talk already used for both). Slow step counters (pin, cycle,
lessons) stay present with their age shown; they are never dressed
as fresh runner data.

Guest isolation is enforced by data provenance, not source names:
guest dyn12 and body blocks must carry provenance minted by
guest_block() at a public producer boundary (data_scope guest,
private_signals False, producer on the public allowlist, token
checked by identity). A hand-made block with a guest-looking
source name raises. The routed adapter also rejects routed state
carrying private source receipts.

Spark bound contract: the producer mints applied at 180 s. The
consumer bound is 480 s, producer bound plus 300 s transport
slack, because the Onyxx meta transport cadence is 300 to 600 s
and browser Talk already contracted 480 s with age receipted.
Age is always shown in the block receipt; past 480 s slots are
exact zeros mask False labelled STALE. One bound every route.

Values are clipped to [-1, 1] and rounded to float32, so the same
inputs give a bit-identical vector in Python and in the JavaScript
mirror (docs/zeref-brain/cond62.mjs in the Pages repo). Golden
vectors in tests/test_cond62.py pin the contract.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import math
import struct
from typing import Any, Mapping, Sequence

SCHEMA = "beastbox-cond62/v1"
WIDTH = 62
SLOTS_12_17_CONTRACT = "beastbox-cond62-slots12-17/v1"
HER54_BODY_SUMMARY_CONTRACT = "beastbox-her54-body-summary/v1"
HER54_BODY_SUMMARY_SOURCES = frozenset({
    "owner:onyxx_her54_output_condition54_12_17",
    "browser:local_her54_runtime_body_12_17",
    "training:recorded_her54_body_12_17",
})
SLOTS_12_17_SEMANTICS = frozenset({
    "quantum_band_simulated", "routed_band_derived",
    "her54_body_derived", "absent"})
_SLOTS_12_17_PAIRINGS = {
    "training": {"training:routed_quantum_band_12_17":
                 "quantum_band_simulated",
                 "training:recorded_her54_body_12_17":
                 "her54_body_derived"},
    "guest": {"guest:routed_quantum_band": "quantum_band_simulated"},
    "owner": {"owner:routed_band_12_17": "routed_band_derived",
              "owner:onyxx_her54_output_condition54_12_17":
              "her54_body_derived"},
    "onyxx": {"owner:onyxx_her54_output_condition54_12_17":
              "her54_body_derived"},
    "browser": {"browser:local_her54_runtime_body_12_17":
                "her54_body_derived"},
}
_SLOTS_12_17_LABEL_PREFIX = {
    "quantum_band_simulated": "SIMULATED",
    "routed_band_derived": "DERIVED",
    "her54_body_derived": "DERIVED",
}
_SLOTS_12_17_LABEL = {
    "quantum_band_simulated": "slots 12-17 quantum band SIMULATED",
    "routed_band_derived": "slots 12-17 routed band DERIVED",
    "her54_body_derived": "slots 12-17 HER54 body DERIVED",
    "absent": "slots 12-17 absent exact zeros",
}

DYN12_STALE_AFTER_S = 900.0
HER54_BODY_STALE_AFTER_S = 900.0
SPARK_PRODUCER_STALE_AFTER_S = 180.0
SPARK_TRANSPORT_SLACK_S = 300.0
SPARK_STALE_AFTER_S = SPARK_PRODUCER_STALE_AFTER_S + SPARK_TRANSPORT_SLACK_S
STEP_RUNNER_STALE_AFTER_S = 480.0
STEP_ROUND_STALE_AFTER_S = 480.0

BLOCKS = (
    # name, start, width, label, stale bound or None
    ("dyn12", 0, 12, "DERIVED", DYN12_STALE_AFTER_S),
    ("her54_body", 12, 6, "DERIVED", HER54_BODY_STALE_AFTER_S),
    ("spark_state", 18, 12, "SIMULATED", SPARK_STALE_AFTER_S),
    ("spark_derivative", 30, 12, "SIMULATED", SPARK_STALE_AFTER_S),
    ("respark", 42, 12, "RECORDED-derived", SPARK_STALE_AFTER_S),
    ("step", 54, 8, "DERIVED/RECORDED-derived per slot", None),
)

STEP_SLOT_LABELS = ("DERIVED", "DERIVED", "RECORDED-derived",
                    "RECORDED-derived", "RECORDED-derived",
                    "DERIVED", "DERIVED", "DERIVED")
STEP_SLOT_NAMES = ("pin_step", "cycle", "runner_t", "runner_phase_sin",
                   "runner_phase_cos", "round_phase_sin",
                   "round_phase_cos", "lessons")

_GUEST_PROVENANCE_TOKEN = object()
PUBLIC_GUEST_PRODUCERS = frozenset({
    "live_routing_public", "routed_quantum_band", "guest_routed_d12",
})


def guest_block(*, values, age_s, producer, label=None, mask=None,
                semantics=None):
    """Mint a guest cond62 block at a public producer boundary.

    Provenance is the authorization: data_scope guest,
    private_signals False, producer on the public allowlist. The
    builder checks the token by identity, so a caller cannot pass
    owner values with a guest-looking source name.
    """
    if producer not in PUBLIC_GUEST_PRODUCERS:
        raise ValueError(
            f"guest producer {producer!r} is not on the public allowlist")
    return {"values": values, "mask": mask, "age_s": age_s,
            "source": f"guest:{producer}", "label": label,
            "semantics": semantics,
            "provenance": {"data_scope": "guest",
                           "private_signals": False,
                           "producer": producer,
                           "authorization": "public_route_no_private_store",
                           "_token": _GUEST_PROVENANCE_TOKEN}}


def float32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", float(value)))[0]


def vector_sha256(vector: Sequence[float]) -> str:
    return hashlib.sha256(
        struct.pack("<%df" % len(vector), *[float(v) for v in vector])
    ).hexdigest()


def her54_body_summary(condition54, *, age_s, source, mask54=None):
    """Versioned six-coordinate HER54 body readout, not a routed band.

    For the oscillator, condition54 is [mean(x12), mean(x42)].
    The browser supplies its local 54-coordinate HER54 state. Both
    select the same coordinate indices, not the same numerical state.
    No private owner values are accepted as a guest producer.
    """
    if source not in HER54_BODY_SUMMARY_SOURCES:
        raise ValueError("HER54 body summary source not authorized")
    values = _finite_list(condition54, 54)
    mask = _mask_list(mask54, 54)
    if values is None or mask is None or any(abs(v) > 1.0 for v in values):
        values, mask = None, None
    return {
        "values": values[12:18] if values is not None else None,
        "mask": mask[12:18] if mask is not None else None,
        "age_s": age_s, "source": source,
        "label": "DERIVED (HER54 body state)",
        "semantics": "her54_body_derived",
        "body_summary_contract": HER54_BODY_SUMMARY_CONTRACT,
        "body_summary_state_sha256": vector_sha256(values) if values is not None else None,
    }


def _finite_list(values: Any, width: int) -> list[float] | None:
    if not isinstance(values, (list, tuple)) or len(values) != width:
        return None
    out = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if not math.isfinite(float(value)):
            return None
        out.append(float(value))
    return out


def _mask_list(mask: Any, width: int) -> list[bool] | None:
    if mask is None:
        return [True] * width
    if not isinstance(mask, (list, tuple)) or len(mask) != width:
        return None
    if not all(isinstance(v, bool) for v in mask):
        return None
    return list(mask)


def _age(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    age = float(value)
    return age if math.isfinite(age) and age >= 0 else None


def parse_epoch(value: Any) -> float | None:
    """Epoch seconds from a number or an ISO timestamp, else None."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, str) and value:
        try:
            parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.timestamp()
    return None


def _block_receipt(name, start, width, label, source, presence, mask,
                   values, age_s, stale_after_s, reason=None,
                   semantics=None):
    receipt = {
        "slots": f"{start}-{start + width - 1}",
        "presence": presence,
        "applied": any(mask),
        "mask": list(mask),
        "source": source,
        "label": label,
        "age_seconds": age_s,
        "stale_after_s": stale_after_s,
        "norm": round(math.sqrt(sum(v * v for v in values)), 6),
        "nonzero": sum(1 for v in values if v != 0.0),
        "present_count": sum(1 for v in mask if v),
    }
    if semantics is not None:
        receipt["semantics"] = semantics
    if reason:
        receipt["reason"] = reason
    return receipt


def _place(vector, mask62, presence62, start, values, mask, presence):
    for i, (value, present) in enumerate(zip(values, mask)):
        slot = start + i
        mask62[slot] = bool(present)
        presence62[slot] = presence if present else (
            presence if presence in ("STALE", "INVALID") else "ABSENT")
        vector[slot] = float32(max(-1.0, min(1.0, value))) if present else 0.0


def _her54_semantics(scope, block):
    """(receipt semantics, error reason or None) for slots 12-17.

    Pairing is scope plus source plus declared semantics, with label
    prefix checked when a label is supplied. Guest provenance remains
    the authorization; this pairing is an accidental-mismatch guard
    that fails closed to exact zeros, never a forgery proof.
    """
    if not isinstance(block, Mapping):
        return "absent", None
    declared = block.get("semantics")
    values_present = block.get("values") is not None
    if declared is None:
        if values_present:
            return "unknown", "slots_12_17_semantics_unknown"
        return "absent", None
    if declared not in SLOTS_12_17_SEMANTICS:
        return (declared if isinstance(declared, str) else "unknown",
                "slots_12_17_semantics_unknown")
    if declared == "absent":
        if values_present:
            return declared, "slots_12_17_semantics_mismatch"
        return "absent", None
    source = str(block.get("source") or "unnamed")
    expected = _SLOTS_12_17_PAIRINGS.get(scope, {}).get(source)
    if expected != declared:
        return declared, "slots_12_17_semantics_mismatch"
    if scope == "guest":
        prov = block.get("provenance")
        producer = prov.get("producer") if isinstance(prov, Mapping) else None
        if producer != "routed_quantum_band":
            return declared, "slots_12_17_semantics_mismatch"
    label = block.get("label")
    if label is not None and not str(label).startswith(
            _SLOTS_12_17_LABEL_PREFIX[declared]):
        return declared, "slots_12_17_semantics_mismatch"
    return declared, None


def _simple_block(block, width, stale_after_s):
    """(values, mask, presence, age, source, label, reason) for one block."""
    if not isinstance(block, Mapping):
        return ([0.0] * width, [False] * width, "ABSENT", None,
                "NONE", None, "block absent")
    source = str(block.get("source") or "unnamed")
    label = block.get("label")
    age = _age(block.get("age_s", block.get("age_seconds")))
    if block.get("values") is None:
        return ([0.0] * width, [False] * width, "ABSENT", age,
                source, label, "block values absent")
    values = _finite_list(block.get("values"), width)
    mask = _mask_list(block.get("mask"), width)
    if values is None or mask is None:
        return ([0.0] * width, [False] * width, "INVALID", age,
                source, label, "values or mask malformed")
    if age is None:
        return ([0.0] * width, [False] * width, "ABSENT", None,
                source, label, "age unprovable; never held as fresh")
    if stale_after_s is not None and age > stale_after_s:
        return ([0.0] * width, [False] * width, "STALE", age,
                source, label, "age exceeds the freshness bound")
    presence = "PRESENT" if any(mask) else "ABSENT"
    return values, mask, presence, age, source, label, None


def _spark_parts(block, now):
    """Spark vector36 block aged at use time. Returns per-subblock data."""
    absent = ([0.0] * 36, [False] * 36, "ABSENT", None, "NONE", None,
              "spark block absent", None)
    if not isinstance(block, Mapping):
        return absent
    source = str(block.get("source") or "spark_signal_block")
    values = _finite_list(block.get("vector36", block.get("values")), 36)
    mask = _mask_list(block.get("mask36", block.get("mask")), 36)
    tick = block.get("tick")
    if values is None or mask is None:
        return ([0.0] * 36, [False] * 36, "INVALID", None, source,
                None, "vector36 or mask36 malformed", tick)
    if block.get("applied") is not True or block.get("presence") in (
            "ABSENT", "STALE", "INVALID"):
        presence = block.get("presence") if block.get("presence") in (
            "STALE", "INVALID") else "ABSENT"
        return ([0.0] * 36, [False] * 36, presence, None, source,
                None, "producer block not applied", tick)
    age = None
    tick_epoch = parse_epoch(block.get("tick_at_epoch"))
    if tick_epoch is not None and now is not None:
        age = float(now) - tick_epoch
        if age < 0:
            return ([0.0] * 36, [False] * 36, "INVALID", age, source,
                    None, "spark tick ahead of consumer clock", tick)
    else:
        base_age = _age(block.get("tick_age_seconds",
                                  block.get("age_seconds")))
        published = parse_epoch(block.get("generated_at_epoch",
                                          block.get("generated_at_utc")))
        if base_age is not None and published is not None and now is not None:
            age = base_age + max(0.0, float(now) - published)
        elif base_age is not None and block.get("age_is_at_use") is True:
            age = base_age
    if age is None:
        return ([0.0] * 36, [False] * 36, "STALE", None, source,
                None, "spark age unprovable; fail closed stale", tick)
    if age > SPARK_STALE_AFTER_S:
        return ([0.0] * 36, [False] * 36, "STALE", age, source,
                None, "spark tick age exceeds the freshness bound", tick)
    return values, mask, "PRESENT", age, source, None, None, tick


def _step_parts(block, now):
    """Step vector8 with per-slot ages, masks, and presence.

    Runner slots 56-58 age from runner_age_seconds plus block age and
    fail closed past 480 s. Round slots 59-60 fail closed past
    480 s of block age. Slow counters stay present with age shown.
    A slot the producer masked stays masked with its producer
    presence, so a present zero stays distinct from an absent zero.
    """
    if not isinstance(block, Mapping):
        return ([0.0] * 8, [False] * 8, ["ABSENT"] * 8, [None] * 8,
                "NONE", "step block absent", {})
    source = str(block.get("source") or "step_signal_block")
    values = _finite_list(block.get("vector8", block.get("values")), 8)
    mask = _mask_list(block.get("mask8", block.get("mask")), 8)
    if values is None or mask is None:
        return ([0.0] * 8, [False] * 8, ["INVALID"] * 8, [None] * 8,
                source, "vector8 or mask8 malformed", {})
    producer_presence = block.get("slot_presence")
    if not (isinstance(producer_presence, (list, tuple))
            and len(producer_presence) == 8
            and all(isinstance(v, str) for v in producer_presence)):
        producer_presence = ["PRESENT" if m else "ABSENT" for m in mask]
    block_age = _age(block.get("age_seconds", block.get("age_s")))
    published = parse_epoch(block.get("generated_at_epoch",
                                      block.get("generated_at_utc")))
    if published is not None and now is not None:
        elapsed = max(0.0, float(now) - published)
        block_age = elapsed if block_age is None else block_age + elapsed
    generated_age = _age(block.get("generated_age_seconds"))
    if block_age is None and generated_age is not None:
        block_age = generated_age
    runner_age = _age(block.get("runner_age_seconds"))
    if runner_age is not None and block_age is not None:
        runner_age = runner_age + block_age
    slot_ages = [block_age] * 8
    for i in (2, 3, 4):
        slot_ages[i] = runner_age
    out_values = [0.0] * 8
    out_mask = [False] * 8
    out_presence = ["ABSENT"] * 8
    for i in range(8):
        if not mask[i]:
            out_presence[i] = producer_presence[i]
            continue
        if i in (2, 3, 4):
            if runner_age is None:
                out_presence[i] = "ABSENT"
                continue
            if runner_age > STEP_RUNNER_STALE_AFTER_S:
                out_presence[i] = "STALE"
                continue
        if i in (5, 6):
            if block_age is None:
                out_presence[i] = "ABSENT"
                continue
            if block_age > STEP_ROUND_STALE_AFTER_S:
                out_presence[i] = "STALE"
                continue
        out_values[i] = values[i]
        out_mask[i] = True
        out_presence[i] = "PRESENT"
    meta = {"counters": block.get("counters"),
            "runner_age_seconds": runner_age,
            "block_age_seconds": block_age,
            "slot_ages_seconds": slot_ages}
    return out_values, out_mask, out_presence, slot_ages, source, None, meta


def _fresh_runner_receipt(receipt, now, previous_counter):
    """Validate the independent public HER54 runner attestation at use time.

    Only the recorded runner triple can be repaired. The source timestamp
    is the step timestamp, not the carrier publication or fetch time.
    """
    if not isinstance(receipt, Mapping) or now is None:
        return None
    phase2 = receipt.get("phase2")
    if (receipt.get("schema") != "onyxx-her54-receipt/v1"
            or not isinstance(phase2, Mapping) or phase2.get("status") != "PASS"):
        return None
    step = receipt.get("spark_live_step")
    if (type(step) is not int or not 0 < step <= 2**53 - 1
            or (isinstance(previous_counter, (int, float))
                and not isinstance(previous_counter, bool)
                and step < previous_counter)):
        return None
    step_at = parse_epoch(receipt.get("spark_live_step_at"))
    generated = parse_epoch(receipt.get("generated_at_utc"))
    if (step_at is None or generated is None
            or not step_at <= generated <= now
            or not 0 <= now - step_at <= STEP_RUNNER_STALE_AFTER_S):
        return None
    from .step_signal import runner_t_value, runner_phase_values
    return {"values": [runner_t_value(step), *runner_phase_values(step)],
            "counter": step, "age": now - step_at,
            "step_at": receipt["spark_live_step_at"],
            "generated_at": receipt["generated_at_utc"],
            "source": "HER54 receipt spark_live_step",
            "transport": receipt.get("transport"),
            "label": "RECORDED-derived"}


def build_cond62(*, scope: str, now: float | None = None,
                 dyn12: Mapping[str, Any] | None = None,
                 her54_body: Mapping[str, Any] | None = None,
                 spark: Mapping[str, Any] | None = None,
                 step: Mapping[str, Any] | None = None,
                 runner_receipt: Mapping[str, Any] | None = None,
                 body_summary_only: bool = False) -> dict[str, Any]:
    """Build the cond62 vector, present mask, and receipt.

    Block inputs are mappings. dyn12 and her54_body carry
    {values, mask, age_s, source, label}. Spark carries the published
    spark_signal block shape. Step carries the published step_signal
    block shape. ``now`` is epoch seconds, injected by callers and
    tests; it ages spark and step blocks at use time.
    """
    if scope not in ("owner", "guest", "training", "onyxx", "browser"):
        raise ValueError(f"unknown cond62 scope {scope!r}")
    if scope == "guest":
        for name, block in (("dyn12", dyn12), ("her54_body", her54_body)):
            if isinstance(block, Mapping) and block.get("values") is not None:
                prov = block.get("provenance")
                ok = (isinstance(prov, Mapping)
                      and prov.get("_token") is _GUEST_PROVENANCE_TOKEN
                      and prov.get("data_scope") == "guest"
                      and prov.get("private_signals") is False
                      and prov.get("producer") in PUBLIC_GUEST_PRODUCERS)
                if not ok:
                    raise ValueError(
                        f"guest cond62 {name} lacks public data "
                        "provenance; source names do not authorize "
                        "guest data and owner signals never enter a "
                        "guest vector")
    # Legacy pin routes remain unchanged. A future body-summary-only
    # diagnostic/candidate may request the canonical contract; without an
    # authorized HER54 producer (notably guest), these six slots are absent.
    body_summary_declared = (isinstance(her54_body, Mapping)
                             and her54_body.get("body_summary_contract") == HER54_BODY_SUMMARY_CONTRACT
                             and her54_body.get("source") in HER54_BODY_SUMMARY_SOURCES)
    if body_summary_only and not body_summary_declared:
        her54_body = None
    vector = [0.0] * WIDTH
    mask62 = [False] * WIDTH
    presence62 = ["ABSENT"] * WIDTH
    blocks: dict[str, Any] = {}

    slots_semantics = "absent"
    for name, start, width, label, bound, block in (
            ("dyn12", 0, 12, "DERIVED", DYN12_STALE_AFTER_S, dyn12),
            ("her54_body", 12, 6, "DERIVED", HER54_BODY_STALE_AFTER_S,
             her54_body)):
        semantics = None
        if name == "her54_body":
            semantics, sem_error = _her54_semantics(scope, block)
            slots_semantics = semantics
            if sem_error is not None:
                source = (str(block.get("source") or "unnamed")
                          if isinstance(block, Mapping) else "NONE")
                block_label = (block.get("label")
                               if isinstance(block, Mapping) else None)
                values = [0.0] * width
                mask = [False] * width
                _place(vector, mask62, presence62, start, values, mask,
                       "INVALID")
                blocks[name] = _block_receipt(
                    name, start, width, block_label or label, source,
                    "INVALID", mask, vector[start:start + width], None,
                    bound, sem_error, semantics=semantics)
                continue
        values, mask, presence, age, source, block_label, reason = \
            _simple_block(block, width, bound)
        _place(vector, mask62, presence62, start, values, mask, presence)
        blocks[name] = _block_receipt(
            name, start, width, block_label or label, source, presence,
            mask, vector[start:start + width], age, bound, reason,
            semantics=semantics)

    # Canonical body receipt is distinct from v1 slot semantics, which
    # also admits legacy quantum/routed bands for existing trained pins.
    body_block = blocks["her54_body"]
    if body_summary_declared and body_block["presence"] != "INVALID":
        body_summary_status = "canonical_her54_body"
        body_block["body_summary_contract"] = HER54_BODY_SUMMARY_CONTRACT
        body_block["body_summary_state_sha256"] = her54_body.get("body_summary_state_sha256")
    elif slots_semantics in ("quantum_band_simulated", "routed_band_derived", "her54_body_derived"):
        body_summary_status = "legacy_" + slots_semantics
    else:
        body_summary_status = "absent"
    body_block["body_summary_status"] = body_summary_status

    s_values, s_mask, s_presence, s_age, s_source, _l, s_reason, s_tick = \
        _spark_parts(spark, now)
    for offset, name, label in ((0, "spark_state", "SIMULATED"),
                                (12, "spark_derivative", "SIMULATED"),
                                (24, "respark", "RECORDED-derived")):
        sub_values = s_values[offset:offset + 12]
        sub_mask = s_mask[offset:offset + 12]
        sub_presence = s_presence if any(sub_mask) else (
            s_presence if s_presence in ("STALE", "INVALID") else "ABSENT")
        _place(vector, mask62, presence62, 18 + offset, sub_values,
               sub_mask, sub_presence)
        receipt = _block_receipt(
            name, 18 + offset, 12, label, s_source, sub_presence,
            sub_mask, vector[18 + offset:30 + offset], s_age,
            SPARK_STALE_AFTER_S, s_reason)
        receipt["tick"] = s_tick
        blocks[name] = receipt

    (t_values, t_mask, t_presence, t_ages, t_source, t_reason,
     t_meta) = _step_parts(step, now)
    # Match browser step-signal fallback: repair only a wholly missing
    # runner triple with fresh independent public evidence. Never renew
    # the carrier's round slots, or import owner state into a guest.
    runner_repair = None
    if (scope in ("owner", "browser", "onyxx")
            and not any(t_mask[2:5]) and runner_receipt is not None):
        counters = t_meta.get("counters")
        counters = dict(counters) if isinstance(counters, Mapping) else {}
        runner_repair = _fresh_runner_receipt(
            runner_receipt, now, counters.get("runner_t"))
        if runner_repair is not None:
            t_values[2:5] = runner_repair["values"]
            t_mask[2:5] = [True] * 3
            t_presence[2:5] = ["PRESENT"] * 3
            t_ages[2:5] = [runner_repair["age"]] * 3
            counters["runner_t"] = runner_repair["counter"]
            t_meta.update(counters=counters,
                          runner_age_seconds=runner_repair["age"])
    for i in range(8):
        _place(vector, mask62, presence62, 54 + i, [t_values[i]],
               [t_mask[i]], t_presence[i])
    step_presence = ("PRESENT" if all(t_mask) else
                     "PARTIAL" if any(t_mask) else
                     t_presence[0] if t_presence else "ABSENT")
    step_receipt = _block_receipt(
        "step", 54, 8, "DERIVED/RECORDED-derived per slot", t_source,
        step_presence, t_mask, vector[54:62], t_meta.get("block_age_seconds"),
        None, t_reason)
    step_receipt.update({
        "slot_names": list(STEP_SLOT_NAMES),
        "slot_labels": list(STEP_SLOT_LABELS),
        "labels": list(STEP_SLOT_LABELS),
        "slot_presence": t_presence,
        "slot_ages_seconds": t_ages,
        "runner_age_seconds": t_meta.get("runner_age_seconds"),
        "runner_stale_after_s": STEP_RUNNER_STALE_AFTER_S,
        "round_stale_after_s": STEP_ROUND_STALE_AFTER_S,
        "counters": t_meta.get("counters"),
    })
    if runner_repair is not None:
        step_receipt["runner_transport"] = {
            k: v for k, v in runner_repair.items() if k != "values"}
        step_receipt["slot_sources"] = [
            runner_repair["source"] if i in (2, 3, 4) else t_source
            for i in range(8)]
    blocks["step"] = step_receipt

    receipt = {
        "schema": SCHEMA,
        "scope": scope,
        "width": WIDTH,
        "present": any(mask62),
        "present_mask": list(mask62),
        "slot_presence": list(presence62),
        "blocks": blocks,
        "vector_sha256": vector_sha256(vector),
        "slots_12_17_semantics": slots_semantics,
        "slots_12_17_semantics_contract": SLOTS_12_17_CONTRACT,
        "body_summary_profile": HER54_BODY_SUMMARY_CONTRACT if body_summary_only else "legacy_compatible",
        "body_summary_status": body_summary_status,
        "label": ("cond62: dyn12 DERIVED, "
                  + _SLOTS_12_17_LABEL.get(
                      slots_semantics, "slots 12-17 semantics unknown")
                  + ", spark state/derivative SIMULATED, respark "
                  "RECORDED-derived, step DERIVED/RECORDED-derived per "
                  "slot; absent or stale slots exact zeros with mask "
                  "False"),
    }
    return {"vector62": vector, "present_mask": mask62,
            "slot_presence": presence62, "receipt": receipt}


def record_age_seconds(record: Mapping[str, Any] | None,
                       now: float) -> float | None:
    """Age of an Onyxx cycle record at use time, or None."""
    if not isinstance(record, Mapping):
        return None
    for candidate in (record.get("generated_at_utc"),
                      (record.get("appetite") or {}).get("ts")
                      if isinstance(record.get("appetite"), Mapping)
                      else None):
        epoch = parse_epoch(candidate)
        if epoch is not None:
            return max(0.0, float(now) - epoch)
    return None


def from_onyxx_record(record, *, now, pin=None, spark_block=None,
                      scope="owner"):
    """Owner cond62 from an Onyxx cycle record.

    dyn12 from cns.roles.dyn12, body from her54.output_condition54
    slots 12-17, both aged by the record timestamp. Spark from a
    fresh producer block when supplied, else the record copy. Step
    from the record block, else recomputed from public pin counters
    plus the record runner attestation.
    """
    record = record if isinstance(record, Mapping) else {}
    age = record_age_seconds(record, now)
    dyn12_values = (((record.get("cns") or {}).get("roles") or {})
                    .get("dyn12")) if isinstance(record.get("cns"), Mapping) else None
    her54 = record.get("her54") if isinstance(record.get("her54"), Mapping) else {}
    condition = her54.get("output_condition54")
    spark = spark_block if isinstance(spark_block, Mapping) else \
        record.get("spark_signal")
    if isinstance(spark, Mapping) and not spark.get("source"):
        spark = {**spark, "source": "onyxx_record_spark_signal"}
    step = record.get("step_signal")
    if isinstance(step, Mapping):
        step = {**step, "source": step.get("source") or "onyxx_record_step_signal",
                "generated_age_seconds": age if age is not None
                else step.get("generated_age_seconds")}
        # A spliced step block whose round slots are past the round
        # bound keeps slow and runner slots through the builder; the
        # builder ages each slot class itself.
    else:
        step = step_block_from_counters(record, pin, age)
    return build_cond62(
        scope=scope, now=now,
        dyn12={"values": dyn12_values, "age_s": age,
               "source": "owner:onyxx_cns_dyn12",
               "label": "DERIVED (Onyxx CNS dyn12, SIMULATED sensorium)"},
        her54_body=her54_body_summary(
            condition, age_s=age, source="owner:onyxx_her54_output_condition54_12_17"),
        spark=spark, step=step)


def step_block_from_counters(record, pin, record_age):
    try:
        from .step_signal import counters_from_pin, step_signal
    except Exception:
        return None
    counters = counters_from_pin(pin)
    external = record.get("external_spark") if isinstance(
        record.get("external_spark"), Mapping) else None
    runner_age = None
    if external is not None and isinstance(external.get("live_step"), int):
        counters["runner_t"] = external["live_step"]
        age = _age(external.get("age_s"))
        if age is not None and record_age is not None:
            age = age + record_age
        runner_age = age
        if age is not None:
            counters["runner_age_s"] = age
        counters["runner_fresh"] = external.get("fresh") is True and not (
            age is not None and age > STEP_RUNNER_STALE_AFTER_S)
    signal = step_signal(**counters)
    sidecar = signal["sidecar"]
    return {"vector8": signal["vector8"], "mask8": sidecar["mask8"],
            "slot_presence": sidecar["slot_presence"],
            "counters": sidecar["counters"],
            "runner_age_seconds": runner_age,
            "age_seconds": 0.0,
            "source": "pin_counters_plus_external_spark"}


def from_routed(routed, *, scope, now, spark_result=None, step_result=None,
                dyn12_source=None, body_source=None, age_s=0.0,
                body_summary_only=False):
    """cond62 from a routing.route() result plus spark/step producers.

    Guest and training routes name public sources; owner scope names
    owner sources. Spark and step inputs accept either published
    block shapes or producer results {vector36/vector8, sidecar}.
    """
    routed = routed if isinstance(routed, Mapping) else {}
    d12 = routed.get("d12")
    d42 = routed.get("d42")
    mask12 = routed.get("mask12")
    mask42 = routed.get("mask42")
    body = d42[0:6] if isinstance(d42, (list, tuple)) and len(d42) == 42 else None
    body_mask = mask42[0:6] if isinstance(mask42, (list, tuple)) \
        and len(mask42) == 42 else None
    if scope == "guest":
        receipts = routed.get("receipts") or []
        private = {"audio", "voice", "music", "light", "heart", "eeg_muse"}
        leaked = [r.get("source") for r in receipts
                  if isinstance(r, Mapping) and r.get("source") in private
                  and not r.get("masked")]
        if leaked:
            raise ValueError(
                f"guest routed state carries private sources {leaked}; "
                "refusing to build a guest vector from owner data")
        return build_cond62(
            scope="guest", now=now,
            dyn12=guest_block(
                values=d12, mask=mask12, age_s=age_s,
                producer="guest_routed_d12",
                label="DERIVED (guest public routing, SIMULATED quantum band)"),
            her54_body=guest_block(
                values=body, mask=body_mask, age_s=age_s,
                producer="routed_quantum_band",
                semantics="quantum_band_simulated",
                label="SIMULATED (Rigetti quantum band, rigetti.sim.qvm, not a QPU)"),
            spark=_published(spark_result, "vector36"),
            step=_published(step_result, "vector8"),
            body_summary_only=body_summary_only)
    elif scope == "training":
        dyn12_source = dyn12_source or "training:routed_tick_d12"
        body_source = body_source or "training:routed_quantum_band_12_17"
        dyn12_label = "DERIVED (training tick routing, SIMULATED)"
        body_label = "SIMULATED (Rigetti quantum band, rigetti.sim.qvm, not a QPU)"
        body_semantics = "quantum_band_simulated"
    else:
        dyn12_source = dyn12_source or "owner:routed_d12"
        body_source = body_source or "owner:routed_band_12_17"
        dyn12_label = "DERIVED (owner routed feature summaries)"
        body_label = "DERIVED (owner routed band 12-17)"
        body_semantics = "routed_band_derived"
    return build_cond62(
        scope=scope, now=now,
        dyn12={"values": d12, "mask": mask12, "age_s": age_s,
               "source": dyn12_source, "label": dyn12_label},
        her54_body={"values": body, "mask": body_mask, "age_s": age_s,
                    "source": body_source, "label": body_label,
                    "semantics": body_semantics},
        spark=_published(spark_result, "vector36"),
        step=_published(step_result, "vector8"),
        body_summary_only=body_summary_only)


def _published(result, vector_key):
    """Normalize a producer result or published block to block shape."""
    if not isinstance(result, Mapping):
        return None
    if vector_key in result and isinstance(result.get("sidecar"), Mapping):
        sidecar = result["sidecar"]
        block = {vector_key: result[vector_key],
                 "applied": sidecar.get("applied"),
                 "presence": sidecar.get("presence"),
                 "tick": sidecar.get("tick"),
                 "tick_at_epoch": sidecar.get("tick_at_epoch"),
                 "tick_age_seconds": sidecar.get("age_seconds"),
                 "mask36": sidecar.get("mask36"),
                 "mask8": sidecar.get("mask8"),
                 "slot_presence": sidecar.get("slot_presence"),
                 "counters": sidecar.get("counters"),
                 "runner_age_seconds": sidecar.get("runner_age_seconds"),
                 "age_seconds": 0.0,
                 "age_is_at_use": True,
                 "source": "producer_result"}
        return block
    return result


def from_training_row(cond54_row, *, step_vector8=None, step_mask8=None,
                      spark_present=True, spark_mask36=None, body_summary_only=False,
                      recorded_her54=None, recorded_her54_mask=None):
    """Canonicalize one training bank row through the shared builder.

    The bank row already carries routed dyn12 (slot 7 present), the
    quantum band in slots 12-17, and spark in slots 18-53 when the
    spark producer applied. Masks name exactly that shape, so a
    present zero in the band stays distinct from a masked zero.
    """
    row = _finite_list(cond54_row, 54)
    if row is None:
        raise ValueError("training cond54 row must hold 54 finite values")
    dyn12_mask = [False] * 12
    dyn12_mask[7] = True
    spark_block = None
    if spark_present:
        spark_block = {"vector36": row[18:54],
                       "mask36": list(spark_mask36) if spark_mask36 else [True] * 36,
                       "applied": True, "presence": "PRESENT",
                       "tick_age_seconds": 0.0, "age_is_at_use": True,
                       "source": "training:spark_signal_series"}
    step_block = None
    if step_vector8 is not None:
        step_block = {"vector8": list(step_vector8),
                      "mask8": list(step_mask8) if step_mask8 else [True] * 8,
                      "age_seconds": 0.0, "runner_age_seconds": 0.0,
                      "source": "training:virtual_step_counters"}
    return build_cond62(
        scope="training", now=0.0,
        dyn12={"values": row[0:12], "mask": dyn12_mask, "age_s": 0.0,
               "source": "training:routed_tick_d12",
               "label": "DERIVED (training tick routing, SIMULATED)"},
        her54_body=(her54_body_summary(
            recorded_her54, age_s=0.0, source="training:recorded_her54_body_12_17",
            mask54=recorded_her54_mask) if recorded_her54 is not None else
            {"values": row[12:18], "mask": [True] * 6, "age_s": 0.0,
             "source": "training:routed_quantum_band_12_17",
             "semantics": "quantum_band_simulated",
             "label": "SIMULATED (Rigetti quantum band, rigetti.sim.qvm, not a QPU)"}),
        spark=spark_block, step=step_block, body_summary_only=body_summary_only)
