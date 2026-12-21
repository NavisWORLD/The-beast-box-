"""User growth and safe add-feature path (Cory order 2026-12-21).

Every creature starts from the same RAWRPHOS origin brain. Smarts differ by
each creature's own growth: lessons, dictionary shelf, Hebbian bonds, body
and vocab width, Talk turns, diary chain, and consented sensors. Lineage
receipts and one shared world connect creatures. Minds are never merged.

This module is the code interface other lanes build on. It does not render
page UI, run sensors, train, or execute extension code. Extensions are
declarative manifests only: capability bounds, exact labels, source and
license, screens, exactly-once install, and rollback by tombstone receipt.
A model manifest names an existing modular provider (beastbox.model_providers)
and an environment variable for any key. Key values never enter a manifest,
a receipt, or this module's output. Teacher manifests are knowledge only:
voice is forced false, so a teacher can never speak as the creature.
No consciousness claim is made or accepted in a manifest claim field.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

SCHEMA_MANIFEST = "beastbox-extension/v1"
SCHEMA_CREATURE = "beastbox-own-beast/v1"
SCHEMA_GROWTH = "beastbox-user-growth/v1"
ORIGIN_BRAIN = "RAWRPHOS"
LABELS = {"MEASURED", "DERIVED", "RECORDED", "SIMULATED", "TAUGHT", "UNAVAILABLE"}
KINDS = {"feature", "plugin", "model", "teacher", "sensor", "lesson_pack", "dictionary_pack"}
CAPABILITIES = {
    "read_growth", "read_diary", "append_lesson", "append_dictionary",
    "propose_talk_context", "generate_text", "read_sensor_summary",
    "write_own_store",
}
# Hard ceilings. A manifest may ask for less, never more.
BOUND_CAPS = {
    "max_reply_tokens": 512,
    "max_context_tokens": 2048,
    "max_bytes_per_write": 65536,
    "max_writes_per_day": 1000,
    "max_sensor_hz": 10,
}
SENSORS = {"light", "sound", "motion", "bio"}
_ID = re.compile(r"[a-z0-9][a-z0-9._-]{1,63}\Z")
_SECRET_KEYS = {"api_key", "apikey", "token", "password", "secret", "authorization", "cookie"}
_CODE_KEYS = {"code", "script", "command", "shell", "entrypoint", "eval", "exec", "html", "javascript"}
_CLAIM_REJECT = ("conscious", "sentient", "alive as a fact", "live quantum", "entangled")


class UserGrowthError(ValueError):
    """Fail-closed user growth or extension error."""


def _canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _sha(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _write_json(path: Path, value: Any) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")
    tmp.chmod(0o600)
    os.replace(tmp, path)
    path.chmod(0o600)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text())


def _guard_root(root: str | Path) -> Path:
    base = Path(root).expanduser()
    if ".." in base.parts:
        raise UserGrowthError("root must not contain a parent-traversing path")
    base.mkdir(parents=True, exist_ok=True)
    if base.is_symlink():
        raise UserGrowthError("root must not be a symlink")
    return base.absolute()


def _creature_dir(root: Path, creature_id: str) -> Path:
    if not _ID.fullmatch(creature_id or ""):
        raise UserGrowthError("invalid creature id")
    path = root / "creatures" / creature_id
    if path.is_symlink():
        raise UserGrowthError("creature path must not be a symlink")
    return path


def start_own_beast(root, *, name, owner_id, idempotency_key, scope="owner",
                    sensor_consent=None, lineage_receipt=None):
    """Start one isolated creature from the RAWRPHOS origin. Exactly once.

    Repeating the same idempotency key returns the first genesis receipt and
    writes nothing new. Sensors default off; each sensor needs explicit
    consent True, and consent alone is labelled CONSENTED_NO_DATA until a
    sensor lane supplies fresh measured summaries. Guests get a guest-scoped
    creature in their own store and cannot write an owner creature.
    """
    if scope not in {"owner", "guest"}:
        raise UserGrowthError("scope must be owner or guest")
    if not isinstance(name, str) or not name.strip() or len(name) > 64:
        raise UserGrowthError("name must be 1..64 characters")
    if not isinstance(owner_id, str) or not owner_id.strip() or len(owner_id) > 128:
        raise UserGrowthError("owner_id is required")
    if not isinstance(idempotency_key, str) or not idempotency_key.strip():
        raise UserGrowthError("idempotency_key is required")
    consent = dict(sensor_consent or {})
    if not set(consent) <= SENSORS or any(v is not True for v in consent.values()):
        raise UserGrowthError("sensor_consent keys must be known sensors with explicit True")
    base = _guard_root(root)
    owner_hash = hashlib.sha256(owner_id.encode()).hexdigest()[:16]
    key_hash = hashlib.sha256(idempotency_key.encode()).hexdigest()
    creature_id = f"{scope}-{owner_hash}-{key_hash[:12]}"
    cdir = _creature_dir(base, creature_id)
    genesis_path = cdir / "genesis.json"
    if genesis_path.exists():
        genesis = _read_json(genesis_path)
        if genesis.get("idempotency_key_sha256") != key_hash:
            raise UserGrowthError("creature id collision with a different key")
        return {**genesis, "duplicate": True, "creature_dir": str(cdir)}
    cdir.mkdir(parents=True, mode=0o700)
    (cdir / "extensions").mkdir(mode=0o700)
    sensors = {
        s: {"consent": bool(consent.get(s)), "label": "UNAVAILABLE",
             "state": "CONSENTED_NO_DATA" if consent.get(s) else "OFF",
             "raw_retention": False}
        for s in sorted(SENSORS)
    }
    genesis = {
        "schema": SCHEMA_CREATURE,
        "creature_id": creature_id,
        "name": name.strip(),
        "scope": scope,
        "owner_id_sha256": hashlib.sha256(owner_id.encode()).hexdigest(),
        "idempotency_key_sha256": key_hash,
        "origin_brain": ORIGIN_BRAIN,
        "origin_note": "Same RAWRPHOS origin brain for every creature. Growth is this creature's own.",
        "lineage_receipt": lineage_receipt,
        "shared_world": True,
        "merged_minds": False,
        "guest_isolated": True,
        "training_eligible_from_guest": False,
        "sensors": sensors,
        "consciousness_claim": False,
    }
    genesis["genesis_sha256"] = _sha(genesis)
    diary = [{"seq": 0, "kind": "genesis", "prev_sha256": None,
              "genesis_sha256": genesis["genesis_sha256"]}]
    diary[0]["entry_sha256"] = _sha(diary[0])
    _write_json(genesis_path, genesis)
    _write_json(cdir / "diary.json", diary)
    _write_json(cdir / "growth.json", _initial_growth())
    _write_json(cdir / "extensions" / "ledger.json", [])
    return {**genesis, "duplicate": False, "creature_dir": str(cdir),
            "diary_head_sha256": diary[0]["entry_sha256"]}


def _initial_growth():
    zero = lambda unit: {"value": 0, "unit": unit, "label": "MEASURED",  # noqa: E731
                         "source": "this creature local store at genesis"}
    return {
        "lessons": zero("lessons landed for this creature"),
        "dictionary": {"shelf": 0, "whole_set": None, "label": "MEASURED",
                       "source": "this creature local store at genesis"},
        "hebbian": {"bonds": 0, "label": "MEASURED", "source": "this creature local store"},
        "body": {"vocab_width": None, "body_width": None, "label": "UNAVAILABLE",
                 "source": "set by the growth lane when a body receipt lands"},
        "talk": {"turns": 0, "door": None, "label": "MEASURED",
                 "source": "this creature local store"},
        "diary": {"entries": 1, "label": "MEASURED", "source": "hash chained local diary"},
    }


def _load_creature(root, creature_id, *, scope=None):
    base = _guard_root(root)
    cdir = _creature_dir(base, creature_id)
    if not (cdir / "genesis.json").exists():
        raise UserGrowthError("unknown creature")
    genesis = _read_json(cdir / "genesis.json")
    if scope is not None and genesis.get("scope") != scope:
        raise UserGrowthError("scope isolation: this creature belongs to another scope")
    return cdir, genesis


def growth_view(root, creature_id, *, scope=None, shared_counters=None):
    """One honest growth view. Missing counters stay UNAVAILABLE, never zero.

    shared_counters optionally carries labelled shared-world counters (for
    example the flagship lessons, dictionary, Talk door, and pin state) as
    {name: {value, label, source}}. They are shown beside this creature's
    own growth, never merged into it.
    """
    cdir, genesis = _load_creature(root, creature_id, scope=scope)
    growth = _read_json(cdir / "growth.json")
    diary = _read_json(cdir / "diary.json")
    growth["diary"] = {"entries": len(diary), "label": "MEASURED",
                       "source": "hash chained local diary",
                       "head_sha256": diary[-1]["entry_sha256"] if diary else None}
    shared = {}
    for key, row in (shared_counters or {}).items():
        if not isinstance(row, dict) or row.get("label") not in LABELS or not row.get("source"):
            raise UserGrowthError(f"shared counter {key} needs a value, exact label, and source")
        shared[key] = {"value": row.get("value"), "label": row["label"], "source": row["source"]}
    return {
        "schema": SCHEMA_GROWTH,
        "creature_id": creature_id,
        "name": genesis["name"],
        "scope": genesis["scope"],
        "origin_brain": genesis["origin_brain"],
        "genesis_sha256": genesis["genesis_sha256"],
        "shared_world": True,
        "merged_minds": False,
        "own_growth": growth,
        "sensors": genesis["sensors"],
        "active_extensions": [r["extension_id"] for r in _active_extensions(cdir)],
        "shared_world_counters": shared,
        "consciousness_claim": False,
    }


def _scan_forbidden(value, path="manifest"):
    if isinstance(value, dict):
        for k, v in value.items():
            lk = str(k).lower()
            if lk in _SECRET_KEYS:
                raise UserGrowthError(f"{path}.{k}: secret values are forbidden, name an env var instead")
            if lk in _CODE_KEYS:
                raise UserGrowthError(f"{path}.{k}: arbitrary code is forbidden, manifests are declarative")
            _scan_forbidden(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            _scan_forbidden(v, f"{path}[{i}]")
    elif isinstance(value, str) and ("://" in value and "@" in value.split("://", 1)[1].split("/", 1)[0]):
        raise UserGrowthError(f"{path}: credentials in a URL are forbidden")


def validate_manifest(manifest):
    """Screen one extension manifest. Returns a normalized copy or raises."""
    if not isinstance(manifest, dict):
        raise UserGrowthError("manifest must be a JSON object")
    _scan_forbidden(manifest)
    if manifest.get("schema") != SCHEMA_MANIFEST:
        raise UserGrowthError(f"schema must be {SCHEMA_MANIFEST}")
    kind = manifest.get("kind")
    if kind not in KINDS:
        raise UserGrowthError(f"kind must be one of {sorted(KINDS)}")
    ext_id = manifest.get("id")
    if not isinstance(ext_id, str) or not _ID.fullmatch(ext_id):
        raise UserGrowthError("id must be 2..64 lowercase letters, digits, . _ -")
    for field in ("title", "source", "license"):
        if not isinstance(manifest.get(field), str) or not manifest[field].strip():
            raise UserGrowthError(f"{field} is required (provenance and license per entry)")
    label = manifest.get("label")
    if label not in LABELS or label == "UNAVAILABLE":
        raise UserGrowthError(f"label must be one exact label from {sorted(LABELS - {'UNAVAILABLE'})}")
    caps = manifest.get("capabilities")
    if not isinstance(caps, list) or not caps or not set(caps) <= CAPABILITIES:
        raise UserGrowthError(f"capabilities must be a non-empty subset of {sorted(CAPABILITIES)}")
    bounds = manifest.get("bounds")
    if not isinstance(bounds, dict) or not bounds:
        raise UserGrowthError("bounds are required: every capability is bounded")
    for key, val in bounds.items():
        if key not in BOUND_CAPS:
            raise UserGrowthError(f"unknown bound {key}")
        if not isinstance(val, (int, float)) or isinstance(val, bool) or val <= 0 or val > BOUND_CAPS[key]:
            raise UserGrowthError(f"bound {key} must be > 0 and <= {BOUND_CAPS[key]}")
    claims = str(manifest.get("claims") or "").lower()
    if any(phrase in claims for phrase in _CLAIM_REJECT):
        raise UserGrowthError("claims screen: no consciousness, sentience, or live quantum claim")
    if manifest.get("merged_minds") is True:
        raise UserGrowthError("merged_minds is always false: lineage receipts, shared world, separate minds")
    out = dict(manifest)
    out["capabilities"] = sorted(set(caps))
    if kind == "teacher":
        if manifest.get("voice") is not False:
            raise UserGrowthError("teacher voice must be false: knowledge only, never the creature voice")
        if "generate_text" in caps:
            raise UserGrowthError("teacher may not hold generate_text for the creature")
        out["training_eligible"] = bool(manifest.get("training_eligible", False))
    if kind == "sensor":
        if manifest.get("consent_required") is not True:
            raise UserGrowthError("sensor consent_required must be true")
        if manifest.get("raw_retention") is not False:
            raise UserGrowthError("sensor raw_retention must be false: summaries to numbers only")
        if manifest.get("sensor") not in SENSORS:
            raise UserGrowthError(f"sensor must be one of {sorted(SENSORS)}")
        if label != "MEASURED":
            raise UserGrowthError("a live sensor summary is MEASURED or it is not installed as a sensor")
    if kind in {"lesson_pack", "dictionary_pack"} and label not in {"TAUGHT", "RECORDED"}:
        raise UserGrowthError("lesson and dictionary packs carry TAUGHT or RECORDED, never MEASURED")
    if kind == "model":
        out["model"] = verify_model_manifest(manifest.get("model") or {})
    return out


def verify_model_manifest(model):
    """Verify an add-any-model block against the modular provider registry.

    Dry verification only: provider id must exist (an unknown id is rejected
    here even though provider_by_id falls back for display), endpoint rules
    come from ProviderSettings.validate, and any key is named by env var.
    Use verify_model_connection for an explicit live list-models check.
    """
    if not isinstance(model, dict):
        raise UserGrowthError("model manifest needs a model object")
    _scan_forbidden(model, "manifest.model")
    from .model_providers import PROVIDERS, ProviderSettings

    provider_id = model.get("provider_id")
    known = {p.id for p in PROVIDERS}
    if provider_id not in known:
        raise UserGrowthError(f"provider_id must be one of {sorted(known)}")
    key_env = model.get("key_env") or ""
    if key_env and not re.fullmatch(r"[A-Z][A-Z0-9_]{2,63}", key_env):
        raise UserGrowthError("key_env must be an environment variable name, never a key value")
    settings = ProviderSettings(provider_id=provider_id,
                                endpoint=str(model.get("endpoint") or ""),
                                model=str(model.get("model") or ""))
    problem = settings.validate()
    if problem:
        raise UserGrowthError(problem)
    provider = settings.provider
    if provider.needs_key and not (key_env or provider.key_env):
        raise UserGrowthError("this provider needs a key: name it with key_env")
    return {
        "provider_id": provider_id,
        "kind": provider.kind,
        "endpoint": settings.resolved_endpoint(),
        "model": settings.model,
        "needs_key": provider.needs_key,
        "key_env": key_env or provider.key_env,
        "key_value_present": False,
        "role": "mouth_or_teacher_by_manifest_kind",
        "verified": "dry: registry, endpoint rules, key by env name only",
    }


def verify_model_connection(model, opener=None):
    """Explicit live check: list models through the existing provider client."""
    verified = verify_model_manifest(model)
    from .model_providers import ProviderSettings, list_models

    if verified["kind"] == "local":
        return {**verified, "live": "local-free runs in the page or Actions worker", "models": []}
    settings = ProviderSettings(provider_id=verified["provider_id"],
                                endpoint=verified["endpoint"], model=verified["model"])
    models = list_models(settings, opener=opener)
    return {**verified, "live": "list_models answered", "models": models,
            "model_present": (verified["model"] in models) if verified["model"] else None}


def _ledger(cdir):
    path = cdir / "extensions" / "ledger.json"
    return _read_json(path) if path.exists() else []


def _active_extensions(cdir):
    active = {}
    for row in _ledger(cdir):
        if row["action"] == "install":
            active[row["extension_id"]] = row
        elif row["action"] == "rollback":
            active.pop(row["extension_id"], None)
    return [active[k] for k in sorted(active)]


def _append_ledger(cdir, row):
    ledger = _ledger(cdir)
    row = {**row, "seq": len(ledger),
           "prev_sha256": ledger[-1]["entry_sha256"] if ledger else None}
    row["entry_sha256"] = _sha(row)
    ledger.append(row)
    _write_json(cdir / "extensions" / "ledger.json", ledger)
    return row


def install_extension(root, creature_id, manifest, *, idempotency_key, scope=None):
    """Install one screened manifest exactly once into one creature store."""
    if not isinstance(idempotency_key, str) or not idempotency_key.strip():
        raise UserGrowthError("idempotency_key is required")
    cdir, genesis = _load_creature(root, creature_id, scope=scope)
    clean = validate_manifest(manifest)
    if clean["kind"] == "sensor" and not genesis["sensors"][clean["sensor"]]["consent"]:
        raise UserGrowthError("sensor install needs this creature explicit sensor consent first")
    manifest_sha = _sha(clean)
    key_hash = hashlib.sha256(idempotency_key.encode()).hexdigest()
    for row in _ledger(cdir):
        if row["action"] == "install" and row.get("idempotency_key_sha256") == key_hash:
            if row["manifest_sha256"] != manifest_sha:
                raise UserGrowthError("idempotency key already used for a different manifest")
            return {**row, "duplicate": True}
    for row in _active_extensions(cdir):
        if row["extension_id"] == clean["id"]:
            if row["manifest_sha256"] == manifest_sha:
                return {**row, "duplicate": True}
            raise UserGrowthError("extension id already active with a different manifest, roll back first")
    _write_json(cdir / "extensions" / f"{clean['id']}.json", clean)
    row = _append_ledger(cdir, {
        "action": "install", "extension_id": clean["id"], "kind": clean["kind"],
        "label": clean["label"], "manifest_sha256": manifest_sha,
        "idempotency_key_sha256": key_hash, "merged_minds": False,
        "teacher_voice": False if clean["kind"] == "teacher" else None,
    })
    return {**row, "duplicate": False}


def rollback_extension(root, creature_id, extension_id, *, scope=None):
    """Roll back by tombstone receipt. History stays, active set shrinks."""
    cdir, _ = _load_creature(root, creature_id, scope=scope)
    if extension_id not in {r["extension_id"] for r in _active_extensions(cdir)}:
        raise UserGrowthError("extension is not active")
    path = cdir / "extensions" / f"{extension_id}.json"
    if path.exists():
        path.unlink()
    return _append_ledger(cdir, {"action": "rollback", "extension_id": extension_id})


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m beastbox.user_growth",
                                     description="Start your own beast, see growth, add safe features")
    sub = parser.add_subparsers(dest="cmd", required=True)
    start = sub.add_parser("start")
    start.add_argument("--root", default=str(Path.home() / ".beastbox" / "user-growth"))
    start.add_argument("--name", required=True)
    start.add_argument("--owner-id", required=True)
    start.add_argument("--idempotency-key", required=True)
    start.add_argument("--scope", choices=["owner", "guest"], default="owner")
    start.add_argument("--consent-sensor", action="append", default=[])
    for name in ("growth", "list-extensions"):
        p = sub.add_parser(name)
        p.add_argument("--root", default=str(Path.home() / ".beastbox" / "user-growth"))
        p.add_argument("--creature-id", required=True)
        p.add_argument("--scope", choices=["owner", "guest"])
    val = sub.add_parser("validate-manifest")
    val.add_argument("manifest", type=Path)
    inst = sub.add_parser("install")
    inst.add_argument("--root", default=str(Path.home() / ".beastbox" / "user-growth"))
    inst.add_argument("--creature-id", required=True)
    inst.add_argument("--scope", choices=["owner", "guest"])
    inst.add_argument("--idempotency-key", required=True)
    inst.add_argument("manifest", type=Path)
    roll = sub.add_parser("rollback")
    roll.add_argument("--root", default=str(Path.home() / ".beastbox" / "user-growth"))
    roll.add_argument("--creature-id", required=True)
    roll.add_argument("--scope", choices=["owner", "guest"])
    roll.add_argument("--extension-id", required=True)
    args = parser.parse_args(argv)
    try:
        if args.cmd == "start":
            out = start_own_beast(args.root, name=args.name, owner_id=args.owner_id,
                                  idempotency_key=args.idempotency_key, scope=args.scope,
                                  sensor_consent={s: True for s in args.consent_sensor})
        elif args.cmd == "growth":
            out = growth_view(args.root, args.creature_id, scope=args.scope)
        elif args.cmd == "list-extensions":
            cdir, _ = _load_creature(args.root, args.creature_id, scope=args.scope)
            out = {"active_extensions": _active_extensions(cdir)}
        elif args.cmd == "validate-manifest":
            out = {"valid": True, "manifest": validate_manifest(_read_json(args.manifest))}
        elif args.cmd == "install":
            out = install_extension(args.root, args.creature_id, _read_json(args.manifest),
                                    idempotency_key=args.idempotency_key, scope=args.scope)
        else:
            out = rollback_extension(args.root, args.creature_id, args.extension_id, scope=args.scope)
    except (UserGrowthError, OSError, ValueError) as exc:
        parser.exit(2, f"user-growth error: {exc}\n")
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
