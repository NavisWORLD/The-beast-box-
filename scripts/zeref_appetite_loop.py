#!/usr/bin/env python3
"""The Appetite Loop: one unified cycle for Zeref (Cory, 2026-12-03).

The appetite hebbian quantum simulated recomputed method, as one runnable
loop. One cycle, in order:

    study event -> differential loops (condition54) -> Hebbian plasticity
    -> SHA-256 chain append -> recorded spark draw -> god-core recompute
    -> pin check hook

The cycle starts from the god core (genesis bb-deada969, heart seed v15)
and ends by checking whether the ledger grew enough to unlock a pin
advance. The advance itself belongs to the existing auto-promote plus
new-brain-always chain. This loop never writes the pin, never merges,
never promotes itself. Propose, gate, promote.

Two modes. Study mode: a study event is available (question, narration in
simple original words, source, license). Heartbeat mode: no study event is
available, so the cycle runs differentials from the clock, skips the
Hebbian update, invents no text, and appends a heartbeat entry. Both modes
are real cycles; the mode is recorded on the receipt.

Stage 4 (study mode only) is Spark-rate-modulated: when a live Spark
feed is present, the live branch amplitude scales the Hebbian rate
(beastbox/spark_hebb.py, f in [1, 2]), so a strong Spark learns
faster and a quiet Spark learns slower. The factor scales the whole
update term, so the equilibrium W = pre * post is unchanged, and the
[0, 1] clip stays. Without a live feed f is exactly 1, the plain
lived-hebb-v1 rule. The receipt records the amplitude, the factor,
dt_eff, and the weight delta norm for the step.

Fail-closed: any stage that cannot run raises and nothing is written. The
caller's state is never mutated on failure. No network in this module. No
timestamps in the cycle record, so identical inputs give identical records.
Stage 3 takes an optional live Spark feed (zeref_spark_live_bridge.py):
one step from the live forever-runner state adds into condition54. Without
it the cycle records spark_live null and nothing else changes. Heartbeat
mode takes an optional brain-injector feed (zeref_spark_injector.py):
when the newest injection receipt is fresh, its blended condition54 is
the cycle's stage-3 condition, so the brain's condition is the injected
condition, live and concurrent with the forever runner. A stale receipt
means spark_live null, honestly. Stage 3 also takes optional measured
field overrides (the Onyxx Layer, from the user's opted-in browser
senses): the measured now replaces the clock's now for that channel only.

Bank rules: public-domain, open-license, or original only, source and
license per entry. Recorded seeds, not live quantum. Zero em dashes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from beastbox.sensor_registry import condition54_bands_receipt
from zeref_license_registry import (
    APPETITE_ACCEPTED_LICENSES, STUDY_LICENSES,
    is_approved_study_origin, is_approved_study_source,
)
from zeref_study_quality import is_valid_narration, is_valid_zeref_narration
from zeref_self_study_training import _literal_teacher_pass, teacher_recovery_review_verified

# Spark live bridge (scripts/zeref_spark_live_bridge.py). Reads the live
# forever-runner checkpoint and adds one Spark step into stage 3. The
# bridge is optional at import time: if it cannot be imported, the loop
# records spark_live null and proceeds with its own local computation.
try:
    import zeref_spark_live_bridge as _spark_bridge
except Exception:  # pragma: no cover - sibling import by path
    try:
        _scripts_dir = Path(__file__).resolve().parent
        if str(_scripts_dir) not in sys.path:
            sys.path.insert(0, str(_scripts_dir))
        import zeref_spark_live_bridge as _spark_bridge
    except Exception:
        _spark_bridge = None

# Spark receipt bridge (scripts/zeref_spark_receipt_bridge.py). The
# production spark step from the published HER54 receipt, labeled with
# source and age, so workflows attest the live step without the box.
try:
    import zeref_spark_receipt_bridge as _spark_receipt
except Exception:  # pragma: no cover
    _spark_receipt = None

# Spark brain injector (scripts/zeref_spark_injector.py). The injector
# runs concurrently with the forever runner and appends hash-chained
# receipts of the blended brain condition. Heartbeat mode reads the
# newest receipt when fresh. Optional at import time, like the bridge.
try:
    import zeref_spark_injector as _spark_injector
except Exception:  # pragma: no cover - sibling import by path
    try:
        _scripts_dir = Path(__file__).resolve().parent
        if str(_scripts_dir) not in sys.path:
            sys.path.insert(0, str(_scripts_dir))
        import zeref_spark_injector as _spark_injector
    except Exception:
        _spark_injector = None

# ---------------------------------------------------------------- constants

SCHEMA = "zeref-appetite-loop-cycle/v1"
GENESIS_ID = "bb-deada969"
HEART_SEED_LABEL = "zeref-heart-seed-v15"
HEART_SEED_SHA256 = "0c07bd1dba6754370e47d16b3563de634e9da7ba135ffaa3d41b4827dd994df6"

# Sensorium bridge contract (world/sensorium_bridge.py, PR #1050 branch).
# KAPPA = 4.0 means a 0.25 field swing already saturates the slot; small
# ambient waves land around 0.04-0.08, readable but not saturated.
KAPPA = 4.0
FIELD_CHANNELS = ("light_flux", "acoustic_energy", "flow_rate",
                  "thermal_gradient", "magnetic_drift")
LANDMARKS = ("fort", "river", "island")
LIGHT_AMPLITUDE = 0.10
ACOUSTIC_AMPLITUDE = 0.08
CLOCK_PERIOD = 24

# Bank rules are defined in the shared source registry.
ACCEPTED_LICENSES = APPETITE_ACCEPTED_LICENSES

# Recorded quantum dice (PR #1034, open). One parity bit per recorded shot
# in phera-ra/QC67_cosmo rev b414724c; Rigetti SIMULATOR shots excluded.
TOTAL_SHOTS = 11354112
SHUFFLE_MOD = 11354129
SHUFFLE_MULT = 1000003
TABLE_SHA256 = "fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5"

HEBB_RULE = "lived-hebb-v1"
HEBB_DT = 0.05

# ---------------------------------------------------------------- hash helpers

try:
    from beastbox.hashutil import canonical_json as _canonical_json
    from beastbox.hashutil import sha256_text as _sha256_text
except Exception:  # pragma: no cover - repo without beastbox; same form
    def _canonical_json(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False)

    def _sha256_text(text):
        return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_obj(value):
    return _sha256_text(_canonical_json(value))


def _rms(xs):
    return math.sqrt(sum(x * x for x in xs) / len(xs)) if xs else 0.0


# ---------------------------------------------------------------- fields

def ambient_fields(tick: int, baseline: dict | None = None) -> dict[str, float]:
    """Node field baselines modulated by the global clock at tick `tick`.

    Closed-form sinusoids of the clock, period 24 ticks. Light swings
    plus/minus 0.10, sound plus/minus 0.08 with a quarter-period phase
    offset, so even standing still produces genuine physical wave
    differentials. Same construction as world/sensorium_bridge.py.
    """
    from world.heartbeat_sensorium import heartbeat_fields
    return heartbeat_fields(int(tick), baseline)


def _compute_condition54_local(prev_fields, curr_fields, prev_prev_fields,
                               last_action, memory):
    """Local copy of the sensorium bridge contract.

    Used only when world/sensorium_bridge.py is not importable (the world
    stack lands on main with PR #1050). The construction is identical:
    state12 slots 0..4 field differentials (tanh(KAPPA * delta)), 5..7
    action feedback, 8..11 homeostatic drives; the 42D complement is 10
    pairwise products, 5 second-order differentials, 15 action-feedback
    products, 5 squares, 5 landmark products, 2 exploration products.
    Returns (condition54, state12, rms_12d, rms_42d, m42).
    """
    delta = {ch: curr_fields[ch] - prev_fields[ch] for ch in FIELD_CHANNELS}
    state12 = [math.tanh(KAPPA * delta[ch]) for ch in FIELD_CHANNELS]

    kind = (last_action or {}).get("kind")
    state12.append(1.0 if kind == "MOVE" else 0.0)
    state12.append(1.0 if (last_action or {}).get("mutated") else 0.0)
    inspected = (last_action or {}).get("inspected_count")
    state12.append(math.exp(-float(inspected)) if inspected is not None else 0.0)

    recent = memory.get("recent_nodes", [])
    current = memory.get("current_node", "")
    window = recent[-4:] if recent else []
    repetition = (sum(1 for n in window if n == current) / len(window)) if window else 0.0
    state12.append(min(1.0, max(0.0, repetition)))
    visited = memory.get("visited_nodes", [])
    state12.append(min(1.0, max(0.0, 1.0 - len(set(visited)) / 12.0)))
    if current in LANDMARKS:
        binding = 1.0
    else:
        adjacent = memory.get("adjacent_ids", [])
        binding = 0.25 if any(a in LANDMARKS for a in adjacent) else 0.0
    state12.append(binding)
    state12.append(min(1.0, max(0.0, float(memory.get("confusion_residual", 0.0)))))

    assert len(state12) == 12

    d = [state12[i] for i in range(5)]
    comp: list[float] = []
    for i in range(5):
        for j in range(i + 1, 5):
            comp.append(d[i] * d[j])
    for ch in FIELD_CHANNELS:
        if prev_prev_fields is None:
            comp.append(0.0)
        else:
            prev_delta = prev_fields[ch] - prev_prev_fields[ch]
            comp.append(math.tanh(KAPPA * (delta[ch] - prev_delta)))
    for a in state12[5:8]:
        for k in range(5):
            comp.append(d[k] * a)
    for k in range(5):
        comp.append(d[k] * d[k])
    for k in range(5):
        comp.append(d[k] * state12[10])
    comp.append(d[0] * state12[9])
    comp.append(d[1] * state12[9])

    assert len(comp) == 42, len(comp)
    condition54 = [min(1.0, max(-1.0, float(x))) for x in (state12 + comp)]
    assert len(condition54) == 54
    assert all(math.isfinite(x) for x in condition54)

    def _rms(xs):
        return math.sqrt(sum(x * x for x in xs) / len(xs)) if xs else 0.0

    return condition54, state12, _rms(state12), _rms(comp), 1


def compute_condition54(prev_fields, curr_fields, prev_prev_fields,
                        last_action, memory):
    """Build condition54 from a world transition.

    Imports world/sensorium_bridge.py when it exists (after PR #1050
    merges) and falls back to the identical local contract until then.
    """
    try:
        from world.sensorium_bridge import compute_condition54 as bridge
    except Exception:
        bridge = None
    if bridge is not None:
        return bridge(prev_fields, curr_fields, prev_prev_fields,
                      last_action, memory)
    return _compute_condition54_local(prev_fields, curr_fields,
                                      prev_prev_fields, last_action, memory)


# ---------------------------------------------------------------- study events

def study_event_from_ledger_entry(entry: dict) -> dict:
    """Extract a study event from a self-study ledger entry.

    Ledger shape (scripts/zeref_self_study.py build_entry): question,
    taught_row (the narrated TAUGHT row), source, license, topic,
    confusion_before. The narration is the taught row's assistant text.
    """
    if entry.get("status") != "studied":
        raise ValueError("study ledger entry is not a completed study")
    row = entry.get("taught_row") or {}
    provenance = entry.get("narration_provenance") or {}
    if row.get("narrator") == "teacher-recovery":
        if (row.get("narration_provenance") != provenance
                or not teacher_recovery_review_verified(provenance)):
            raise ValueError("teacher recovery needs literal teacher PASS")
    narration = row.get("assistant") or entry.get("narration") or ""
    return {
        "event_id": entry.get("hash"),
        "question": entry.get("question") or "",
        "narration": narration,
        "source": entry.get("source_url") or entry.get("source") or "",
        "source_label": entry.get("source") or "",
        "license": entry.get("license") or "",
        "topic": entry.get("topic") or "",
        "confusion": entry.get("confusion_before"),
        "novelty": entry.get("novelty"),
        "narrator": row.get("narrator"),
        "speaker_label": row.get("speaker_label"),
        "teacher_review_passed": (entry.get("narration_provenance") or {}).get(
            "teacher_review_passed"),
        "source_excerpt": (entry.get("narration_provenance") or {}).get(
            "source_excerpt") or "",
        "teacher_review": provenance.get("teacher_review"),
        "teacher_model_review_passed": (provenance.get("recovery") or {}).get(
            "teacher_model_review_passed", provenance.get("teacher_review_passed")),

    }


def _novelty_value(value) -> float | None:
    """Extract a bounded novelty number from a receipt dict or plain number."""
    if isinstance(value, dict):
        value = value.get("novelty")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return min(1.0, max(0.0, number))


def validate_study_event(event: dict) -> dict:
    """Validate a study event under the bank rules, or raise.

    Requires a question, a narration in original words, a source, and a
    license in the accepted set. A flat event and a self-study ledger entry
    are both accepted.
    """
    if not isinstance(event, dict):
        raise ValueError("study event must be an object")
    is_ledger_entry = isinstance(event.get("taught_row"), dict) or "search_query" in event
    if is_ledger_entry:
        raw_entry = event
        event = study_event_from_ledger_entry(raw_entry)
        row = raw_entry.get("taught_row")
        if not isinstance(row, dict):
            raise ValueError("self-study ledger entry needs a TAUGHT row")
        if (row.get("label") != "TAUGHT" or row.get("mode") != "chat"
                or row.get("source") != "zeref-self-study-taught"):
            raise ValueError("self-study ledger row is not an admitted TAUGHT row")
        if (row.get("user") != event["question"] or row.get("assistant") != event["narration"]
                or row.get("origin") != event["source"] or row.get("license") != event["license"]):
            raise ValueError("self-study ledger row does not match its event metadata")
    question = str(event.get("question") or "").strip()
    narration = str(event.get("narration") or "").strip()
    source = str(event.get("source") or "").strip()
    license_ = str(event.get("license") or "").strip()
    if not question:
        raise ValueError("study event needs a question")
    if not narration:
        raise ValueError("study event needs a narration")
    if not source:
        raise ValueError("study event needs a source")
    if license_ not in ACCEPTED_LICENSES:
        raise ValueError("study event license %r is not accepted" % license_)
    if license_ in STUDY_LICENSES:
        source_label = event.get("source_label")
        approved = (is_approved_study_source(source_label, source, license_)
                    if source_label else is_approved_study_origin(source, license_))
        if not approved:
            raise ValueError("study event source and license do not match the shared registry")
    if event.get("event_id") and event.get("source_label"):
        topic = str(event.get("topic") or "").strip()
        if event.get("narrator") == "pinned-rawrphos":
            # Her own words screen, same as the selector. The legacy
            # template screen below requires "The <topic> is ..." and
            # rejected every valid pinned narration, blocking Hebbian
            # learning and re-emitting the same event forever.
            if event.get("teacher_review_passed") is not True:
                raise ValueError("pinned narration needs teacher PASS")
            valid = bool(topic) and is_valid_zeref_narration(
                topic, narration, str(event.get("source_excerpt") or ""))
        elif event.get("narrator") == "teacher-recovery":
            if event.get("speaker_label") != "TEACHER_NOT_BEAST_VOICE":
                raise ValueError("teacher recovery needs TEACHER_NOT_BEAST_VOICE label")
            if (event.get("teacher_review_passed") is not True
                    or not _literal_teacher_pass(event.get("teacher_review"))
                    or event.get("teacher_model_review_passed") is not True):
                raise ValueError("teacher recovery needs teacher PASS")
            valid = bool(topic) and (
                is_valid_narration(topic, narration)
                or is_valid_zeref_narration(
                    topic, narration, str(event.get("source_excerpt") or "")))
        elif event.get("narrator") is None:
            valid = bool(topic) and is_valid_narration(topic, narration)
        else:
            valid = False
        if not valid:
            raise ValueError("self-study topic or narration failed quality admission")
    normalized = {
        "event_id": str(event.get("event_id") or ""),
        "question": question,
        "narration": narration,
        "source": source,
        "license": license_,
        "topic": str(event.get("topic") or ""),
        "confusion": event.get("confusion"),
    }
    novelty = _novelty_value(event.get("novelty"))
    if novelty is not None:
        # Only new events carry the key. Omitting it for legacy events keeps
        # their exactly-once fingerprint byte-identical to the consumed set.
        normalized["novelty"] = novelty
    return normalized


# ---------------------------------------------------------------- Hebbian

def hebbian_step(state12, weights, text: str, dt: float, step: int,
                 spark_factor: float = 1.0) -> dict:
    """One lived-hebb-v1 plasticity step, from the repo's own module.

    The text becomes a computed drive by a fixed hash of its bytes. That
    drive is not a sensor measurement. Fails closed if beastbox cannot be
    imported: the rule must come from the repo, never from a copy here.
    spark_factor scales the whole update term (beastbox/spark_hebb.py,
    clamped to [1, 2]); 1.0 is the plain rule exactly.
    """
    from beastbox.lived_hebb import recorded_transition
    return recorded_transition(state12, weights, text, dt, step,
                               rule=HEBB_RULE, spark_factor=spark_factor)


def _weight_delta_norm(old, new) -> float:
    """Frobenius norm of the weight change between two matrices."""
    total = 0.0
    for i in range(12):
        for j in range(12):
            diff = float(new[i][j]) - float(old[i][j])
            total += diff * diff
    return math.sqrt(total)


def _weight_frobenius_norm(weights) -> float:
    """Frobenius norm of the 12 by 12 persistent fast-weight matrix."""
    total = 0.0
    for row in weights:
        for value in row:
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("Hebbian weights must be finite")
            total += number * number
    return math.sqrt(total)


# ---------------------------------------------------------------- chain

def chain_append(ledger: list, payload: dict) -> dict:
    """Append one hash-chained entry. Returns the entry (ledger mutated)."""
    seq = len(ledger)
    prev = ledger[-1]["hash"] if ledger else "genesis"
    entry = {"seq": seq, "prev": prev, "payload": payload}
    entry["hash"] = _sha256_obj({"seq": seq, "prev": prev, "payload": payload})
    ledger.append(entry)
    return entry


def verify_chain(ledger: list) -> tuple[bool, int | None]:
    """Recompute every entry hash and prev link. Returns (ok, bad_index)."""
    prev = "genesis"
    for i, entry in enumerate(ledger):
        if entry.get("seq") != i or entry.get("prev") != prev:
            return False, i
        want = _sha256_obj({"seq": entry["seq"], "prev": entry["prev"],
                            "payload": entry["payload"]})
        if entry.get("hash") != want:
            return False, i
        prev = entry["hash"]
    return True, None


# ---------------------------------------------------------------- spark

def shuffled_position(n: int) -> int:
    """Recorded-dice shuffle position for draw n (PR #1034 construction).

    old = (n * 1,000,003) mod 11,354,129, skipping old >= 11,354,112.
    gcd(1,000,003, 11,354,129) = 1, so the map is a permutation.
    """
    pos = (int(n) * SHUFFLE_MULT) % SHUFFLE_MOD
    while pos >= TOTAL_SHOTS:
        pos = (pos + 1) % SHUFFLE_MOD
    return pos


def draw_spark(table_path, position: int) -> dict:
    """Draw one recorded dice bit, from a verified table only.

    No table: the draw is recorded as missing, never invented. A table
    whose sha256 does not equal the pinned TABLE_SHA256 raises: an
    unverified table must never seed a draw.
    """
    if table_path is None:
        return {"drawn": False, "reason": "no verified dice table",
                "label": "RECORDED", "total_shots": TOTAL_SHOTS}
    data = Path(table_path).read_bytes()
    if hashlib.sha256(data).hexdigest() != TABLE_SHA256:
        raise ValueError("dice table sha256 does not match the pinned table")
    pos = int(position) % TOTAL_SHOTS
    bit = (data[pos // 8] >> (7 - (pos % 8))) & 1  # MSB-first, as packed
    # The draw receipt carries its label. A bare bit and position
    # could be read as live quantum output; it is one parity bit from
    # the recorded archive, sha-verified, never a live link.
    # Resparking receipt beside the dice bit: the same position resparked
    # from a RECORDED IBM hardware distribution, labelled exactly. The dice
    # table lineage is mixed (IBM hardware + legacy UNVERIFIED) and the
    # receipt now says so instead of a bare RECORDED.
    respark_receipt = None
    try:
        from beastbox.quantum_feed import QC67_ARCHIVE, respark as _respark
        respark_receipt = _respark("qc67-dice:" + TABLE_SHA256, pos, "appetite")
        lineage = QC67_ARCHIVE["dice_table_lineage"]
        shots_by_class = dict(QC67_ARCHIVE["shots_by_class"])
    except Exception:
        lineage = "mixed lineage; see beastbox.quantum_feed.QC67_ARCHIVE"
        shots_by_class = None
    return {"drawn": True, "position": pos, "bit": bit,
            "table_sha256": TABLE_SHA256, "label": "RECORDED",
            "source": "QC67_cosmo recorded shot archive",
            "lineage": lineage, "shots_by_class": shots_by_class,
            "respark": respark_receipt,
            "total_shots": TOTAL_SHOTS}


# ---------------------------------------------------------------- pin hook

def pin_check_hook(pin, growth: int) -> dict:
    """Check whether this cycle's ledger growth unlocks a pin advance.

    Pure function, no writes. The pin advance itself belongs to the
    existing auto-promote plus new-brain-always chain. This hook only
    reports the ledger guard's precondition: the ledger grew.
    """
    step = (pin or {}).get("training_steps")
    return {
        "pin_step": step,
        "ledger_growth": int(growth),
        "pin_advance_unlocked": int(growth) > 0,
        "action": "auto-promote chain owns the pin; this loop never writes it",
    }


# ---------------------------------------------------------------- the cycle

def initial_state() -> dict:
    """The til at rest: zero state12, zero weights, empty ledger."""
    from beastbox.lived_hebb import initial_weights
    return {
        "tick": 0,
        "state12": [0.0] * 12,
        "weights": initial_weights(),
        "ledger": [],
        "consumed_study_event_ids": [],
        "consumed_study_event_hashes": [],
        "spark_state": None,
        "memory": {
            "visited_nodes": [],
            "recent_nodes": [],
            "current_node": "",
            "adjacent_ids": [],
            "confusion_residual": 0.0,
        },
    }


def run_cycle(state: dict, study_event: dict | None = None,
              dice_table=None, pin: dict | None = None,
              spark_live=None, injection_receipts=None, spark_receipt=None,
              field_overrides: dict | None = None,
              game_events: dict | None = None,
              game_age_s: float | None = None) -> tuple[dict, dict]:
    """Run one appetite cycle. Returns (cycle_record, new_state).

    Fail-closed: the input state is copied first, so a raised stage leaves
    the caller's state untouched and nothing is appended anywhere.

    spark_live selects the live Spark feed for stage 3: None or False
    means no live state (the cycle records spark_live null); True reads
    the default checkpoint path; a path reads that checkpoint file; a
    dict is validated as a checkpoint. The default is no live state, so
    a cycle is deterministic unless the caller opts in. A missing or
    invalid live state is never an error: the cycle records null and
    proceeds with its own local computation.

    injection_receipts selects the brain-injector feed for stage 3c,
    heartbeat mode only: None or False means no receipt feed; a path
    reads the newest receipt from that injections.jsonl file when it is
    fresh (under 5 minutes old by file mtime); a dict is validated as a
    receipt and treated as fresh. A fresh receipt carries its blended
    condition54 as the cycle's stage-3 condition, so the brain's
    condition is the injected condition. Stale, missing, or invalid
    means the cycle proceeds exactly as before.

    field_overrides selects measured field values for stage 3: a dict
    of channel name to value, applied to the current fields only, so the
    differential is the measured now against the clock's previous value.
    Only the five known field channels are accepted, values are clamped
    to [0, 1], anything else is ignored. The default is no overrides,
    so a cycle is byte-identical to before unless the caller (the
    Onyxx Layer, from the user's opted-in browser senses) passes them.
    """
    new_state = copy.deepcopy(state)
    tick = int(new_state.get("tick", 0)) + 1
    memory = dict(new_state.get("memory") or {})

    # Stage 1-2: appetite and read. A study event is validated under the
    # bank rules; without one the cycle runs in heartbeat mode.
    mode = "heartbeat"
    event = None
    already_consumed = False
    if study_event is not None:
        candidate = validate_study_event(study_event)
        event_id = candidate.get("event_id") or ""
        fingerprint = _sha256_obj(candidate)
        consumed_ids = set(str(x) for x in new_state.get("consumed_study_event_ids", []) if x)
        consumed_hashes = set(str(x) for x in new_state.get("consumed_study_event_hashes", []) if x)
        # Migrate older states: every previous study cycle already records
        # the deterministic fingerprint in payload.study_hash.
        for prior in new_state.get("ledger", []):
            payload = prior.get("payload") if isinstance(prior, dict) else None
            if isinstance(payload, dict) and payload.get("study_hash"):
                consumed_hashes.add(str(payload["study_hash"]))
        already_consumed = fingerprint in consumed_hashes or bool(event_id and event_id in consumed_ids)
        new_state["consumed_study_event_ids"] = sorted(consumed_ids)
        new_state["consumed_study_event_hashes"] = sorted(consumed_hashes)
        if not already_consumed:
            event = candidate
            mode = "study"
            consumed_hashes.add(fingerprint)
            if event_id:
                consumed_ids.add(event_id)
                new_state["last_study_event_id"] = event_id
            new_state["consumed_study_event_ids"] = sorted(consumed_ids)
            new_state["consumed_study_event_hashes"] = sorted(consumed_hashes)
            confusion = event.get("confusion")
            if isinstance(confusion, (int, float)):
                memory["confusion_residual"] = min(1.0, max(0.0, float(confusion)))

    # Stage 3: differential loops. Ambient fields come from the closed-form
    # clock (period 24 ticks), so the loop runs with no world yet; real node
    # fields feed in through the same arguments once the world lands.
    prev_fields = ambient_fields(tick - 1)
    curr_fields = ambient_fields(tick)
    prev_prev_fields = ambient_fields(tick - 2) if tick >= 2 else None
    if mode == "heartbeat":
        # Heartbeat is not learning, and old confusion is not a permanent
        # drive. The residual halves each heartbeat cycle until a fresh
        # study event sets it again.
        try:
            residual = float(memory.get("confusion_residual", 0.0))
        except (TypeError, ValueError):
            residual = 0.0
        memory["confusion_residual"] = min(1.0, max(0.0, residual)) * 0.5
    last_action = None
    if mode == "study":
        novelty = _novelty_value(event.get("novelty")) if event else None
        # Sensorium slot 7 is exp(-inspected_count). Feeding it the measured
        # topic novelty makes HER54 and the Hebbian step see the same novelty
        # that selected the lesson, instead of the old constant zero.
        inspected_count = -math.log(max(novelty, 1e-6)) if novelty is not None else None
        last_action = {"kind": "STUDY", "mutated": False,
                       "inspected_count": inspected_count}
    # Measured field overrides (Onyxx Layer, from the user's opted-in
    # browser senses): the measured now replaces the clock's now for
    # that channel only, so the differential is measured against the
    # clock's previous value. Unknown channels and non-numbers are
    # ignored; values clamp to [0, 1]. No overrides means no change.
    if field_overrides:
        for ch, v in field_overrides.items():
            if ch in FIELD_CHANNELS and isinstance(v, (int, float)):
                curr_fields[ch] = min(1.0, max(0.0, float(v)))
    condition54, state12, rms_12d, rms_42d, m42 = compute_condition54(
        prev_fields, curr_fields, prev_prev_fields, last_action, memory)
    # B5 game and B6 world DERIVED bands on the condition54 receipt. B6 is
    # computed from this tick field differential. B5 needs a fresh game
    # event batch from the caller; without one it records ABSENT with
    # values null, never a zero placeholder. A stale batch (older than
    # 30s) records ABSENT stale. See beastbox/sensor_registry.py.
    condition54_bands = condition54_bands_receipt(
        prev_fields, curr_fields, game_events, game_age_s=game_age_s)
    # Novelty slot 7 receipt, captured before any spark stage can
    # overwrite condition54. Study mode: slot 7 is the topic novelty
    # that selected the lesson. Heartbeat: no novelty, slot is zero
    # and the receipt says so instead of implying a measurement.
    novelty_slot7 = {
        "slot": 7,
        "value": float(condition54[7]),
        "novelty": (_novelty_value(event.get("novelty"))
                    if mode == "study" and event else None),
        "source": ("study topic novelty" if mode == "study"
                   else "heartbeat, no study event"),
        "label": "DERIVED" if mode == "study" else "CARRIED",
    }

    # Stage 3b: Spark live bridge. When a live Spark state is available,
    # one Spark step from the live starting state at the live gain seed
    # adds into condition54. The nudge is exactly as big as the live
    # Spark is right now, so it boosts the loop's own computation without
    # replacing it. The boosted state12 feeds the Hebbian step below, and
    # the live vector is carried in the til state. When no live state is
    # available, nothing here changes and the receipt records null.
    spark_live_block = None
    spark_amplitude = None
    spark_source = None
    if (spark_live is not None and spark_live is not False
            and _spark_bridge is not None):
        live = _spark_bridge.resolve_live_spark(spark_live)
        if live is not None:
            condition54, spark_live_block, n_next = \
                _spark_bridge.apply_spark_boost(condition54, live)
            state12 = list(condition54[:12])
            rms_12d = _rms(condition54[:12])
            rms_42d = _rms(condition54[12:])
            new_state["spark_state"] = {"step": live["step"], "N": n_next}
            spark_amplitude = spark_live_block["branch_value"]
            spark_source = "spark-live-bridge"

    # Stage 3c: Spark brain injector, heartbeat mode only. When the
    # newest injection receipt is fresh, its blended condition54 IS the
    # cycle's stage-3 condition: the brain's condition is the injected
    # condition, live and concurrent with the forever runner. The
    # receipt's Spark vector is carried in the til state. A stale,
    # missing, or invalid receipt changes nothing: the cycle proceeds
    # exactly as before, with whatever stage 3b recorded (or null).
    if (mode == "heartbeat" and injection_receipts is not None
            and injection_receipts is not False
            and _spark_injector is not None):
        receipt, fresh = _spark_injector.resolve_injection_receipt(
            injection_receipts)
        if receipt is not None and fresh:
            payload = receipt["payload"]
            condition54 = [float(x) for x in payload["condition54"]]
            state12 = list(condition54[:12])
            rms_12d = _rms(condition54[:12])
            rms_42d = _rms(condition54[12:])
            spark_live_block = {
                "source": "spark-brain-injector",
                "receipt_seq": int(receipt["seq"]),
                "live_step": int(payload["live_step"]),
                "fresh": True,
                "gain": float(payload["gain"]),
                "branch_value": float(payload["branch_value"]),
                "branch_sign": int(payload["branch_sign"]),
                "norm2": float(payload["norm2"]),
                "max_abs": float(payload["max_abs"]),
                "mix": float(payload["mix"]),
                "applied": True,
            }
            new_state["spark_state"] = {
                "step": int(payload["live_step"]),
                "N": [float(x) for x in payload["spark_n"]],
            }

            new_state["spark_state"] = {
                "step": int(payload["live_step"]),
                "N": [float(x) for x in payload["spark_n"]],
            }
            spark_amplitude = float(payload["branch_value"])
            spark_source = "spark-brain-injector"

    # Stage 3d: published spark receipt. When no live vector feed ran,
    # attest the production spark step from the HER54 receipt with its
    # source and age. Applied is False: no vector rides this receipt.
    if spark_live_block is None and spark_receipt is not None:
        receipt = spark_receipt
        if isinstance(receipt, (str, Path)) and _spark_receipt is not None:
            receipt = _spark_receipt.read_spark_receipt(receipt)
        if isinstance(receipt, dict) and receipt.get("source"):
            spark_live_block = {
                "source": receipt["source"],
                "live_step": receipt.get("live_step"),
                "step": receipt.get("live_step"),
                "step_at": receipt.get("step_at"),
                "transport": receipt.get("transport"),
                "age_s": receipt.get("age_s"),
                "fresh": bool(receipt.get("fresh")),
                "stale": bool(receipt.get("stale")),
                "applied": False,
            }

    # Stage 4: Hebbian plasticity (study mode only; heartbeat invents no text).
    # The live Spark branch amplitude scales the learning rate: f in
    # [1, 2] from beastbox/spark_hebb.py, applied to the whole update
    # term, so the equilibrium W = pre * post is unchanged. No live
    # feed means f is exactly 1, the plain lived-hebb-v1 rule.
    hebb_rule = None
    hebb_spark = None
    hebb_factor = None
    hebb_dt_eff = None
    hebb_weight_delta_norm = None
    hebb_intended_delta_norm = 0.0
    hebb_applied_delta_norm = 0.0
    hebb_applied = False
    hebb_applied_threshold = 1e-12
    hebb_clip_fraction = 0.0
    hebb_zero_reason = ("already_consumed_study_event" if already_consumed
                        else "heartbeat_no_study_event")
    hebb_weight_norm_before = None
    hebb_weight_norm_after = None
    weights = new_state.get("weights")
    hebb_weights_sha256_before = _sha256_obj(weights)
    if mode == "study":
        if spark_amplitude is not None:
            from beastbox.spark_hebb import spark_rate_factor
            factor = spark_rate_factor(spark_amplitude)
        else:
            factor = 1.0
        hebb_factor = factor
        old_weights = weights
        hebb_weight_norm_before = _weight_frobenius_norm(old_weights)
        stepped = hebbian_step(state12, weights, event["narration"],
                               HEBB_DT, tick, spark_factor=factor)
        state12 = stepped["state12"]
        weights = stepped["weights"]
        hebb_rule = stepped["rule"]
        hebb_dt_eff = stepped["dt_eff"]
        hebb_weight_delta_norm = _weight_delta_norm(old_weights, weights)
        receipt = stepped.get("hebbian_receipt") or {}
        hebb_intended_delta_norm = float(receipt.get("intended_delta_norm") or 0.0)
        hebb_applied_delta_norm = float(
            receipt.get("applied_delta_norm", hebb_weight_delta_norm) or 0.0)
        hebb_applied = bool(receipt.get(
            "applied", hebb_applied_delta_norm > hebb_applied_threshold))
        hebb_applied_threshold = float(
            receipt.get("applied_threshold") or hebb_applied_threshold)
        hebb_clip_fraction = float(receipt.get("clip_fraction") or 0.0)
        hebb_zero_reason = receipt.get("zero_reason")
        hebb_weight_norm_after = _weight_frobenius_norm(weights)
        # Reconcile the claimed applied update to actual matrices before
        # committing the next identity-chain link. No mode-only success.
        if (not all(math.isfinite(x) for x in (
                    hebb_intended_delta_norm, hebb_applied_delta_norm,
                    hebb_applied_threshold, hebb_clip_fraction,
                    hebb_weight_delta_norm))
                or hebb_intended_delta_norm < 0.0
                or hebb_applied_delta_norm < 0.0
                or hebb_applied_threshold != 1e-12
                or not 0.0 <= hebb_clip_fraction <= 1.0
                or not math.isclose(hebb_applied_delta_norm,
                                    hebb_weight_delta_norm,
                                    rel_tol=1e-12, abs_tol=1e-15)
                or hebb_applied != (hebb_weight_delta_norm > hebb_applied_threshold)):
            raise ValueError("Hebbian receipt disagrees with actual matrix delta")
        if spark_amplitude is not None:
            hebb_spark = {
                "source": spark_source,
                "branch_value": spark_amplitude,
                "amplitude": abs(float(spark_amplitude)),
                "factor": factor,
                "dt": HEBB_DT,
                "dt_eff": stepped["dt_eff"],
                "weight_delta_norm": hebb_weight_delta_norm,
                "intended_delta_norm": hebb_intended_delta_norm,
                "applied_delta_norm": hebb_applied_delta_norm,
                "applied": hebb_applied,
                "zero_reason": hebb_zero_reason,
                "rule": hebb_rule,
            }

    # Stage 5: chain append. The payload carries the hashes, never the raw
    # narration: the chain is the receipt, not a copy of the lesson.
    payload = {
        "tick": tick,
        "mode": mode,
        "genesis": GENESIS_ID,
        "heart_seed": HEART_SEED_LABEL,
        "study_hash": _sha256_obj(event) if event is not None else None,
        "study_novelty": _novelty_value(event.get("novelty")) if event is not None else None,
        "condition54": [float(x) for x in condition54],
        "condition54_bands": condition54_bands,
        "rms_12d": rms_12d,
        "rms_42d": rms_42d,
        "m42": m42,
        "hebb_rule": hebb_rule,
        "hebb_spark": hebb_spark,
        "hebbian": {
            "attempted": mode == "study",
            "applied": hebb_applied,
            "tick": tick if mode == "study" else None,
            "rule": hebb_rule,
            "factor": hebb_factor,
            "dt": HEBB_DT if mode == "study" else None,
            "dt_eff": hebb_dt_eff,
            "intended_delta_norm": hebb_intended_delta_norm,
            "applied_delta_norm": hebb_applied_delta_norm,
            "applied_threshold": hebb_applied_threshold,
            "clip_fraction": hebb_clip_fraction,
            "zero_reason": hebb_zero_reason,
            "weight_delta_norm": hebb_weight_delta_norm,
            "weight_norm_before": hebb_weight_norm_before,
            "weight_norm_after": hebb_weight_norm_after,
            "weights_sha256_before": hebb_weights_sha256_before,
            "weights_sha256": _sha256_obj(weights),
            "weight_scope": "carried_lived_12x12",
            "pinned_serving_write": False,
            "recorded_archive_weight_input": False,
        },
        "weights_hash": _sha256_obj(weights),
    }
    ledger = new_state.get("ledger") or []
    entry = chain_append(ledger, payload)

    # Stage 6: recorded spark draw (verified table only, else missing).
    spark = dict(draw_spark(dice_table, shuffled_position(entry["seq"])),
                 weight_input=False, weight_write=False,
                 reason_weight_input_absent="archive_draw_after_hebbian")

    # Stage 7: god-core recompute. The whole chain must recompute to the
    # head just appended, or the cycle fails.
    ok, bad = verify_chain(ledger)
    if not ok:
        raise ValueError("chain failed to recompute at entry %s" % (bad,))

    # Stage 8: pin check hook. Reports the ledger guard's precondition.
    growth = 1
    pin_hook = pin_check_hook(pin, growth)

    new_state["tick"] = tick
    new_state["state12"] = state12
    new_state["weights"] = weights
    new_state["ledger"] = ledger
    new_state["memory"] = memory

    cycle_ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new_state["last_cycle_ts"] = cycle_ts
    record = {
        "schema": SCHEMA,
        "ts": cycle_ts,
        "tick": tick,
        "mode": mode,
        "genesis": GENESIS_ID,
        "heart_seed": HEART_SEED_LABEL,
        "heart_seed_sha256": HEART_SEED_SHA256,
        "condition54": [float(x) for x in condition54],
        "condition54_bands": condition54_bands,
        "study": {
            "question": event["question"],
            "topic": event["topic"],
            "source": event["source"],
            "license": event["license"],
            "event_id": event.get("event_id") or None,
            "event_sha256": payload["study_hash"],
            "novelty": payload["study_novelty"],
        } if event is not None else None,
        "rms_12d": rms_12d,
        "rms_42d": rms_42d,
        "m42": m42,
        "hebb_rule": hebb_rule,
        "hebb_spark": hebb_spark,
        "hebbian": payload["hebbian"],
        "chain_head": entry["hash"],
        "chain_seq": entry["seq"],
        "chain_verified": True,
        "spark": spark,
        "spark_live": spark_live_block,
        "novelty_slot7": novelty_slot7,
        "pin": pin_hook,
    }
    return record, new_state


# ---------------------------------------------------------------- CLI

def _load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Run one Appetite Loop cycle (study -> condition54 -> "
                    "Hebbian -> chain -> spark -> recompute -> pin hook).")
    parser.add_argument("--state-in", help="til state JSON (default: fresh)")
    parser.add_argument("--state-out", required=True,
                        help="til state JSON to write on success")
    parser.add_argument("--study-event",
                        help="study event JSON (flat or self-study ledger entry)")
    parser.add_argument("--dice-table",
                        help="verified recorded dice table (sha-checked)")
    parser.add_argument("--pin", help="live pin JSON (for the pin hook)")
    parser.add_argument("--spark-live-state",
                        help="live Spark checkpoint JSON to read "
                             "(missing or invalid means the cycle records "
                             "spark_live null and proceeds)")
    parser.add_argument("--spark-live", action="store_true",
                        help="read the live Spark state from "
                             "ZEREF_SPARK_LIVE_STATE or the default "
                             "runner path")
    parser.add_argument("--injection-receipts",
                        help="brain-injector receipts JSONL to read in "
                             "heartbeat mode (only a fresh newest receipt "
                             "is used; stale or missing means spark_live "
                             "null and the cycle proceeds)")
    parser.add_argument("--spark-receipt",
                        help="HER54 receipt or normalized spark receipt "
                             "JSON (attests the production spark step "
                             "with source and age)")
    parser.add_argument("--out", required=True, help="cycle record JSON")
    args = parser.parse_args(argv)

    try:
        state = _load_json(args.state_in) if args.state_in else initial_state()
        event = _load_json(args.study_event) if args.study_event else None
        pin = _load_json(args.pin) if args.pin else None
        if args.spark_live_state:
            spark_arg = args.spark_live_state
        elif args.spark_live:
            spark_arg = True
        else:
            spark_arg = None
        record, new_state = run_cycle(state, study_event=event,
                                      dice_table=args.dice_table, pin=pin,
                                      spark_live=spark_arg,
                                      injection_receipts=args.injection_receipts,
                                      spark_receipt=args.spark_receipt)
    except Exception as exc:  # fail-closed: write nothing
        print("appetite cycle failed: %r" % (exc,), file=sys.stderr)
        return 2
    Path(args.state_out).write_text(
        json.dumps(new_state, indent=1, sort_keys=True), encoding="utf-8")
    Path(args.out).write_text(
        json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    print("appetite cycle %d (%s): chain head %s" %
          (record["tick"], record["mode"], record["chain_head"][:16]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
