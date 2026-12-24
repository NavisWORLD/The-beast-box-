#!/usr/bin/env python3
"""Read-only IBM quota preflight. NEVER submits a QPU job.

The GitHub Actions secret is consumed only on the runner. Receipts exclude tokens,
instance CRNs and user-provided circuits. Quota seconds mean QPU execution time,
not queue waiting time. This preflight does not reserve any quota.

Bounded math (Cory, 2026-12-20): bounded spend, unbounded record. A rate limit
yes, a lifetime record never deleted. The default guard still accepts only a
confirmed 600-second Open Plan limit. A caller may instead pass an explicit
bounded daily cap (CHSH passes 20 QPU seconds): then the instance is accepted
only when limit, consumed and remaining are all read from the IBM preflight
receipt, consumed + cap <= limit, and remaining >= cap. Unknown or
inconsistent numbers fail closed. The cap bounds the spend; the receipt
record is append-only and never deleted.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

OPEN_PLAN_LIMIT_SECONDS = 600
EXPERIMENT_BUDGET_SECONDS = 300
SCHEMA = "beastbox-ibm-open-plan-preflight-v1"


def _number(usage: dict[str, Any], key: str) -> float:
    value = usage.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"IBM usage metric {key} missing or invalid; no submission permitted")
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"IBM usage metric {key} outside valid range; no submission permitted")
    return float(value)


def quota_receipt(usage: dict[str, Any], instance_ref: str, bounded_daily_cap: float | None = None) -> dict[str, Any]:
    if not isinstance(usage, dict):
        raise ValueError("IBM did not return a usage dictionary")
    limit = _number(usage, "usage_limit_seconds")
    consumed = _number(usage, "usage_consumed_seconds")
    remaining = _number(usage, "usage_remaining_seconds")

    # Observed numbers ride in errors so a fail-closed run records what IBM
    # actually reported (quota seconds, not credential material).
    if bounded_daily_cap is None:
        # Default guard unchanged: anything other than a confirmed
        # 600-second Open Plan limit refuses, no submission permitted.
        if limit != OPEN_PLAN_LIMIT_SECONDS:
            raise ValueError(
                "Selected instance has no confirmed 600-second Open Plan limit "
                f"(observed limit_seconds={limit:g} consumed_seconds={consumed:g} "
                f"remaining_seconds={remaining:g}); no submission permitted"
            )
    else:
        # Bounded-spend guard: the daily cap is the bound, not the instance
        # size. Accept only a positive finite limit read from the receipt,
        # with room for exactly the capped spend and nothing more assumed.
        cap = float(bounded_daily_cap)
        if not math.isfinite(cap) or cap <= 0:
            raise ValueError("Bounded daily cap must be positive and finite; no submission permitted")
        if limit <= 0:
            raise ValueError(
                "Selected instance limit is unknown or not positive "
                f"(observed limit_seconds={limit:g} consumed_seconds={consumed:g} "
                f"remaining_seconds={remaining:g}); no submission permitted"
            )
        if consumed + cap > limit or remaining < cap:
            raise ValueError(
                "Bounded daily cap does not fit the reported quota "
                f"(observed limit_seconds={limit:g} consumed_seconds={consumed:g} "
                f"remaining_seconds={remaining:g} daily_cap_seconds={cap:g}); "
                "no submission permitted"
            )
    if consumed > limit or remaining > limit or remaining > limit - consumed + 1:
        raise ValueError(
            "IBM usage metrics disagree "
            f"(observed limit_seconds={limit:g} consumed_seconds={consumed:g} "
            f"remaining_seconds={remaining:g}); no submission permitted"
        )
    if usage.get("usage_limit_reached") is True and remaining > 0:
        raise ValueError("IBM marks the limit reached despite positive remaining time")

    available = max(0, min(int(remaining), int(limit - consumed)))
    return {
        "schema": SCHEMA,
        "observed_utc": datetime.now(timezone.utc).isoformat(),
        "instance_ref_sha256": hashlib.sha256(instance_ref.encode()).hexdigest(),
        "quantum_time_unit": "qpu_seconds",
        "open_plan_limit_seconds": int(limit),
        "limit_seconds": int(limit),
        "bounded_daily_cap_seconds": (float(bounded_daily_cap) if bounded_daily_cap is not None else None),
        "bounded_spend_unbounded_record": bounded_daily_cap is not None,
        "already_consumed_seconds": round(consumed, 3),
        "remaining_seconds": round(remaining, 3),
        "experiment_total_budget_seconds": EXPERIMENT_BUDGET_SECONDS,
        "headroom_for_one_300_second_job": available >= EXPERIMENT_BUDGET_SECONDS,
        "maximum_possible_job_limit_seconds": min(EXPERIMENT_BUDGET_SECONDS, available),
        "hardware_jobs_submitted": 0,
        "submit_enabled": False,
        "credential_material_recorded": False,
        "notice": "Read-only check. No 300-second reservation or actual hardware verification was performed.",
    }


def run() -> dict[str, Any]:
    token = os.environ.get("IBM_QUANTUM_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Missing IBM_QUANTUM_TOKEN Actions Secret; no QPU action taken")
    from qiskit_ibm_runtime import QiskitRuntimeService

    # No IBM_QUANTUM_INSTANCE is injected. Free Open Plan only; never select
    # a paid instance that happens to be available under the same key.
    service = QiskitRuntimeService(
        channel="ibm_quantum_platform",
        token=token,
        plans_preference=["open"],
    )
    usage = service.usage()
    instance = service.active_instance()
    if not instance:
        raise RuntimeError("IBM did not identify an active instance; no QPU action taken")
    return quota_receipt(usage, str(instance))


if __name__ == "__main__":
    destination = Path("_ibm_open_plan_preflight/receipt.json")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        receipt = run()
    except Exception as exc:
        # Sanitized failure receipt: error type and message only, with the
        # token value stripped if it ever appeared. Still fails closed.
        token = os.environ.get("IBM_QUANTUM_TOKEN", "")
        message = str(exc)[:500].replace(token, "[REDACTED]") if token else str(exc)[:500]
        destination.write_text(json.dumps({
            "schema": SCHEMA,
            "observed_utc": datetime.now(timezone.utc).isoformat(),
            "status": "failed_closed",
            "error_type": type(exc).__name__,
            "error_message": message,
            "hardware_jobs_submitted": 0,
            "submit_enabled": False,
            "credential_material_recorded": False,
        }, sort_keys=True, indent=2) + "\n", encoding="utf8")
        raise
    destination.write_text(json.dumps(receipt, sort_keys=True, indent=2) + "\n", encoding="utf8")
    print(json.dumps({k: receipt[k] for k in (
        "schema", "open_plan_limit_seconds", "already_consumed_seconds",
        "remaining_seconds", "experiment_total_budget_seconds",
        "headroom_for_one_300_second_job", "hardware_jobs_submitted",
        "submit_enabled")}, sort_keys=True))
