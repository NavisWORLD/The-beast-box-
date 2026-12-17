"""Phase 1 growth-governance primitives for Growing Zeref.

This module is deliberately side-branch only. It creates auditable data and
exposure receipts without changing the production pin or promotion gate.
"""
from __future__ import annotations

import hashlib
import json
import math
import torch
from collections import Counter
from typing import Any


ROW_EXPOSURE_CAP = 2
SOURCE_SHARE_CAP = 0.60
SHELF_SHARE_CAP = 0.80


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def count_parameters(model: Any) -> int:
    """Count model parameters from live tensor shapes, never a config estimate."""
    total = 0
    for parameter in model.parameters():
        total += math.prod(int(dimension) for dimension in parameter.shape)
    return total


def trust_tier(row: dict) -> str:
    kind = str(row.get("kind", ""))
    if kind in {"chat", "home-lesson"}:
        return "T0"
    if kind in {"reading", "self-study"}:
        return "T1"
    if kind == "guest-tutor":
        return "T2"
    if kind == "zeref-generated":
        return "T3"
    if kind in {"world-now", "simulated-sensor"}:
        return "T4"
    raise ValueError(f"unknown training row kind: {kind or 'missing'}")


def build_data_card(rows: list[dict]) -> dict:
    tiers = Counter()
    sources = Counter()
    shelves = Counter()
    verdicts = Counter()
    row_hashes = []
    for row in rows:
        tier = trust_tier(row)
        row_hash = str(row.get("row_sha256", ""))
        source = str(row.get("source", "")).strip()
        shelf = str(row.get("kind", "")).strip()
        if len(row_hash) != 64:
            raise ValueError("training row is missing a SHA-256 row hash")
        if not source or not shelf:
            raise ValueError("training row is missing source or shelf")
        tiers[tier] += 1
        sources[source] += 1
        shelves[shelf] += 1
        verdicts[str(row.get("checker_verdict", "not_required"))] += 1
        row_hashes.append(row_hash)
    card = {
        "schema": "zeref-growth-data-card/v1",
        "row_count": len(rows),
        "tier_counts": dict(sorted(tiers.items())),
        "source_counts": dict(sorted(sources.items())),
        "shelf_counts": dict(sorted(shelves.items())),
        "checker_verdict_counts": dict(sorted(verdicts.items())),
        "row_manifest_sha256": canonical_sha256(sorted(row_hashes)),
    }
    card["card_sha256"] = canonical_sha256(card)
    return card


def sample_capped_batch(
    pool: list[dict],
    exposure_counts: Counter,
    source_counts: Counter,
    shelf_counts: Counter,
    generator: Any,
    batch_size: int,
    target_exposures: int,
    row_cap: int = ROW_EXPOSURE_CAP,
    source_share_cap: float = SOURCE_SHARE_CAP,
    shelf_share_cap: float = SHELF_SHARE_CAP,
) -> list[dict]:
    """Select deterministically without allowing row/source/shelf flooding."""
    if not pool or batch_size < 1 or target_exposures < batch_size:
        raise ValueError("invalid pool or exposure target")
    if row_cap < 1 or not (0 < source_share_cap <= 1) or not (0 < shelf_share_cap <= 1):
        raise ValueError("invalid exposure cap")
    source_limit = max(1, math.floor(target_exposures * source_share_cap), math.ceil(target_exposures / len({str(r["source"]) for r in pool})))
    shelf_limit = max(1, math.floor(target_exposures * shelf_share_cap), math.ceil(target_exposures / len({str(r["kind"]) for r in pool})))
    order = torch.randperm(len(pool), generator=generator).tolist()
    selected = []
    selected_ids = set()
    for index in order:
        row = pool[index]
        row_id = str(row["row_sha256"])
        source = str(row["source"])
        shelf = str(row["kind"])
        if row_id in selected_ids or exposure_counts[row_id] >= row_cap:
            continue
        if source_counts[source] >= source_limit or shelf_counts[shelf] >= shelf_limit:
            continue
        selected.append(row)
        selected_ids.add(row_id)
        if len(selected) == batch_size:
            break
    if len(selected) != batch_size:
        raise ValueError(
            "exposure caps cannot fill batch; refusing to exceed caps "
            f"(selected={len(selected)}, required={batch_size})"
        )
    for row in selected:
        exposure_counts[str(row["row_sha256"])] += 1
        source_counts[str(row["source"])] += 1
        shelf_counts[str(row["kind"])] += 1
    return selected


def exposure_histogram(rows_log: list[dict], row_cap: int = ROW_EXPOSURE_CAP) -> dict:
    by_row = Counter(str(row["row_sha256"]) for row in rows_log)
    by_source = Counter(str(row["source"]) for row in rows_log)
    by_shelf = Counter(str(row["kind"]) for row in rows_log)
    return {
        "schema": "zeref-growth-exposure/v1",
        "row_cap": row_cap,
        "max_row_exposure": max(by_row.values(), default=0),
        "row_exposures": dict(sorted(by_row.items())),
        "source_exposures": dict(sorted(by_source.items())),
        "shelf_exposures": dict(sorted(by_shelf.items())),
        "within_row_cap": all(count <= row_cap for count in by_row.values()),
        "source_share_cap": SOURCE_SHARE_CAP,
        "shelf_share_cap": SHELF_SHARE_CAP,
        "max_source_share": max(by_source.values(), default=0) / max(1, len(rows_log)),
        "max_shelf_share": max(by_shelf.values(), default=0) / max(1, len(rows_log)),
    }
