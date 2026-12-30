"""Independent CST local skill layer: bounded public procedures, no P2P.

Inspiration credit: Timothy White / Farnsworth. No Farnsworth source code
or model weights are incorporated. Signed catalog contains original CST
procedures, never answer memoranda, private transcripts, or external code.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = "evidence/zeref-local-skills/catalog.json"
PUBLIC_KEY = "047c7c994490f9cfb017e7ace54560eab16fe93b79ebda3d3979007a7ae6c838c639eecb4489224942f0d39d0ac0145ca26fa3f21ae890fcb10d6ed3ffe3cc8b90"
MAX_BYTES = 196608
ATTRIBUTION = "Timothy White / Farnsworth (skill-memory concept); Cory Shane Davis / CST (local implementation)"
SCHEMA = "zeref-local-skill-route/v1"
PII = re.compile(r"@|https?://|\b(?:secret|password|passcode|api key|token key|private key|address|social security|ssn|credit card|planetary)\b|(?:\d[\s().+-]*){7,}", re.I)


def verify_catalog(raw: bytes) -> dict:
    """Verify detached P-256 signature with the pinned public key."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError("catalog byte cap")
    doc = json.loads(raw)
    if doc.get("schema") != "zeref-signed-skill-envelope/v1":
        raise ValueError("catalog envelope")
    payload = doc["payload"].encode("utf-8")
    sig = bytes.fromhex(doc["signature"])
    if len(sig) != 64 or hashlib.sha256(payload).hexdigest() != doc["sha256"]:
        raise ValueError("catalog integrity")
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), bytes.fromhex(PUBLIC_KEY))
    public.verify(encode_dss_signature(int.from_bytes(sig[:32], "big"), int.from_bytes(sig[32:], "big")),
                  payload, ec.ECDSA(hashes.SHA256()))
    obj = json.loads(payload)
    if obj.get("schema") != "zeref-local-skill-catalog/v1" or obj.get("scope") != "public_local_only":
        raise ValueError("catalog scope")
    rows, screen = obj["rows"], obj["screen"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 16 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("catalog rows")
    for row in rows:
        if not re.fullmatch("[a-z]+", row["id"]) or not 10 <= len(row["procedure"]) <= 150 or PII.search(row["procedure"]):
            raise ValueError("catalog procedure")
        if len(row["groups"]) != 2 or any(not 1 <= len(group) <= 32 or any(not re.fullmatch("[a-z]+", term) for term in group) for group in row["groups"]):
            raise ValueError("catalog match groups")
    for code in ("blocked16", "gate16"):
        items = screen[code]
        if not isinstance(items, list) or not 1 <= len(items) <= 12000 or any(not re.fullmatch("[a-f0-9]{16}", h) for h in items) or len(set(items)) != len(items):
            raise ValueError("catalog screen")
    return {**obj, "sha256": doc["sha256"]}


def _result(status, **extra):
    return {"schema": SCHEMA, "label": "PLANETARY", "status": status,
            "source": "signed local CST procedures", "attribution": ATTRIBUTION,
            "scope": "public_local_only", "external_calls": 0, "private_sharing": False,
            "training_admission": "none", "new_hebbian_writes": 0, **extra}


def normalize(text: str) -> str:
    return " ".join(re.findall("[a-z0-9]+", text.lower()))


def route_catalog(catalog, query, *, evaluation=False, extra_blocked=()):
    if evaluation:
        return _result("evaluation_disabled")
    if not isinstance(query, str) or not 1 <= len(query) <= 512 or not query.isascii() or PII.search(query):
        return _result("private_or_unsupported_query")
    norm = normalize(query)
    if not norm:
        return _result("no_match")
    digest = hashlib.sha256(norm.encode()).hexdigest()
    screen = catalog["screen"]
    if digest[:16] in screen["blocked16"] or digest[:16] in screen["gate16"] or digest in extra_blocked:
        return _result("heldout_screened")
    words = set(norm.split())
    ranked = []
    for row in catalog["rows"]:
        a, b = (words.intersection(g) for g in row["groups"])
        if not any(x != y for x in a for y in b):
            continue
        # Exact bounded lexical evidence, not calibrated semantic probability.
        score = len(a | b)
        ranked.append((score, row["id"], row))
    ranked.sort(key=lambda r: (-r[0], r[1]))
    if not ranked:
        return _result("no_match")
    if len(ranked) > 1 and ranked[0][0] == ranked[1][0]:
        return _result("ambiguous")
    score, skill, row = ranked[0]
    block = "PLANETARY | TEACHER_NOT_BEAST_VOICE | procedure " + skill + ": " + row["procedure"]
    return _result("selected", signature_verified=True, catalog_sha256=catalog["sha256"],
                   skill=skill, matched_terms=score, guidance_sha256=hashlib.sha256(block.encode()).hexdigest(),
                   guidance=block, confidence_kind="two_distinct_lexical_groups",
                   confidence=min(1.0, .75 + .05 * (score - 2)))


def select_skill(query, *, evaluation=False, root=ROOT):
    if evaluation:
        return _result("evaluation_disabled")
    # Check query privacy before disk work. Never send query or private state.
    if not isinstance(query, str) or not 1 <= len(query) <= 512 or not query.isascii() or PII.search(query):
        return _result("private_or_unsupported_query")
    try:
        from scripts.zeref_teacher_connecting import load_gate_screen, _gate_answer_hit
        from scripts.zeref_educational_screen import load_oracle, _gate_hashes
        root = Path(root)
        with (root / CATALOG).open("rb") as handle:
            catalog = verify_catalog(handle.read(MAX_BYTES + 1))
        oracle = load_oracle(root / "evidence/zeref-self-study/heldout-hashes.json")
        gate = load_gate_screen(root)
        # The native training gate adds any newly registered held-out probes.
        extra = oracle["hashes"] | _gate_hashes()
        result = route_catalog(catalog, query, extra_blocked=extra)
        if result["status"] == "selected" and _gate_answer_hit(result["guidance"], gate):
            return _result("heldout_guidance_screened")
        return result
    except Exception as exc:
        return _result("unavailable", reason=type(exc).__name__)


def consumed_receipt(selection, *, present: bool):
    return {**{k: v for k, v in selection.items() if k != "guidance"},
            "prompt_present": bool(present),
            "status": "attached" if present else ("budget_dropped" if selection["status"] == "selected" else selection["status"])}
