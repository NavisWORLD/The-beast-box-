"""Guard contract for any phos_grow style checkpoint growth write.

The kit trainer architecture/phos_grow.py is an orphan: GitHub neither pins
nor runs it (models/qc67/orphans.json, RK-G09). Its known defect is RK-G10:
a growth burst overwrites the checkpoint in place with no backup, no atomic
rename, and no validation gate, and best_val_loss can store a worse value.

This module is the GitHub-side contract a future adoption must pass
through. It does not run phos_grow, train anything, or touch the creature
pin. Rules:

- No in-place overwrite without a backup: the existing checkpoint is copied
  to a content-named backup first, and an existing backup is never
  overwritten.
- Validation gate before the write lands: candidate bytes are written to a
  temp file in the same directory and validated there. A validator returns
  True, or a validation loss float that must not exceed the best known
  loss plus tolerance. A failed gate leaves the original checkpoint byte
  identical and removes the temp file.
- Atomic replace only after the gate passes, then rollback stays possible
  from the named backup.
- Rate limits are kept (burst steps, new chars to burst, poll seconds).
  The lifetime ceiling is null: rate limits slow growth, they never cap
  a lifetime.
"""
from __future__ import annotations

import hashlib
import math
import os
import shutil
from pathlib import Path
from typing import Any, Callable

SCHEMA = "beastbox-phos-grow-guard-v1"
RATE_LIMITS = {
    "burst_steps": 400,
    "new_chars_to_burst": 2000,
    "poll_s": 900,
    "lifetime_ceiling": None,
}


class GrowthGateError(RuntimeError):
    """Raised when a growth write fails its backup or validation gate."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def backup_checkpoint(path: Path, backup_dir: Path | None = None) -> Path | None:
    """Copy the existing checkpoint to a content-named backup.

    Returns None when there is no existing checkpoint (a birth write has
    nothing to back up). Never overwrites an existing backup: identical
    content maps to the same name and is already preserved.
    """
    path = Path(path)
    if not path.exists():
        return None
    data = path.read_bytes()
    directory = Path(backup_dir) if backup_dir is not None else path.parent
    directory.mkdir(parents=True, exist_ok=True)
    backup = directory / f"{path.name}.bak-{_sha256(data)[:16]}"
    if backup.exists():
        if backup.read_bytes() != data:
            raise GrowthGateError(f"backup name collision at {backup}")
        return backup
    tmp = directory / f".{backup.name}.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, backup)
    return backup


def guarded_checkpoint_write(path: Path, candidate: bytes,
                             validate: Callable[[bytes], Any],
                             *, backup_dir: Path | None = None,
                             best_val_loss: float | None = None,
                             val_tolerance: float = 0.0) -> dict[str, Any]:
    """Write candidate checkpoint bytes only through backup plus val gate.

    validate(candidate) returns True to pass, False to fail, or a finite
    validation loss float. A loss passes only when best_val_loss is None
    or loss <= best_val_loss + val_tolerance, so a worse value can never
    be stored as best. On any failure the original file is untouched.
    """
    path = Path(path)
    if not isinstance(candidate, (bytes, bytearray)) or not candidate:
        raise GrowthGateError("candidate checkpoint bytes must be nonempty")
    candidate = bytes(candidate)
    if val_tolerance < 0 or not math.isfinite(val_tolerance):
        raise GrowthGateError("val_tolerance must be finite and nonnegative")
    backup = backup_checkpoint(path, backup_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.candidate.tmp"
    try:
        tmp.write_bytes(candidate)
        verdict = validate(tmp.read_bytes())
        val_loss = None
        if isinstance(verdict, bool):
            passed = verdict
        elif isinstance(verdict, (int, float)):
            val_loss = float(verdict)
            if not math.isfinite(val_loss):
                raise GrowthGateError("validation loss must be finite")
            passed = (best_val_loss is None
                      or val_loss <= float(best_val_loss) + val_tolerance)
        else:
            raise GrowthGateError(
                "validator must return bool or a validation loss float")
        if not passed:
            raise GrowthGateError(
                "validation gate rejected candidate; original untouched")
        os.replace(tmp, path)
    except BaseException:
        if tmp.exists():
            tmp.unlink()
        raise
    return {
        "schema": SCHEMA,
        "path": str(path),
        "sha256": _sha256(candidate),
        "backup": str(backup) if backup is not None else None,
        "backup_sha256": (_sha256(backup.read_bytes())
                          if backup is not None else None),
        "val_loss": val_loss,
        "best_val_loss_before": best_val_loss,
        "rate_limits": dict(RATE_LIMITS),
        "lifetime_ceiling": None,
    }


def rollback_checkpoint(path: Path, backup: Path) -> dict[str, Any]:
    """Restore a checkpoint from its named backup, atomically."""
    path = Path(path)
    backup = Path(backup)
    if not backup.exists():
        raise GrowthGateError(f"backup does not exist: {backup}")
    data = backup.read_bytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.rollback.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return {"schema": SCHEMA, "path": str(path), "backup": str(backup),
            "sha256": _sha256(data)}


def check_rate_limits(*, burst_steps: int, new_chars: int,
                      poll_s: float) -> dict[str, Any]:
    """Rate limits kept, lifetime ceiling null.

    A single burst may not exceed the step or char rate limits and the
    poll interval may not shrink below the floor. There is no lifetime
    cap on bursts, steps, or vocabulary: lifetime_ceiling stays None.
    """
    if burst_steps < 0 or burst_steps > RATE_LIMITS["burst_steps"]:
        raise GrowthGateError("burst_steps exceeds rate limit")
    if new_chars < 0 or new_chars > RATE_LIMITS["new_chars_to_burst"]:
        raise GrowthGateError("new_chars exceeds rate limit")
    if poll_s < RATE_LIMITS["poll_s"]:
        raise GrowthGateError("poll_s below rate limit floor")
    return {"schema": SCHEMA, "rate_limits": dict(RATE_LIMITS),
            "lifetime_ceiling": None, "within_rate_limits": True}
