"""Live add-any-model proof against a real local endpoint (2026-12-21).

Proves the user model path in beastbox.model_providers against a real
free local Ollama endpoint: list models, generate a short reply through
the same ProviderSettings a user configures, and receipt it as a
borrowed mouth labelled TEACHER/borrowed, never pinned voice. The key,
when a provider needs one, comes from the environment only; this local
proof needs no key and no secret value is read, printed or receipted.

The same run receipts manifest rejection, fail closed, for a bad hash,
an unlicensed model, a script file and a secret field. Rejection
messages never echo manifest values.

Read-only: writes only the receipt path it is given.
"""

import argparse
import json
import urllib.request
from pathlib import Path

from beastbox.model_providers import (
    PINNED_TEACHER_DIGEST,
    PINNED_TEACHER_LICENSE,
    PINNED_TEACHER_MODEL,
    ProviderSettings,
    generate,
    list_models,
    validate_user_model_manifest,
)


def rejection_receipts():
    good = {
        "model": PINNED_TEACHER_MODEL,
        "license": PINNED_TEACHER_LICENSE,
        "sha256": PINNED_TEACHER_DIGEST,
        "files": ["model.gguf"],
        "label": "TEACHER/borrowed",
    }
    cases = [
        ("bad-hash", dict(good), "0" * 64),
        ("unlicensed", dict(good, license="unknown"), None),
        ("script", dict(good, files=["run.sh"]), None),
        ("secret", dict(good, api_key="placeholder-not-a-real-key"), None),
    ]
    receipts = []
    for name, manifest, weights in cases:
        try:
            validate_user_model_manifest(manifest, weights_sha256=weights)
        except ValueError as exc:
            receipts.append({"case": name, "rejected": True,
                             "reason": str(exc)})
        else:
            raise AssertionError(f"manifest case {name} was accepted")
    assert "placeholder-not-a-real-key" not in json.dumps(receipts)
    return receipts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default=PINNED_TEACHER_MODEL)
    parser.add_argument("--expected-digest", default=PINNED_TEACHER_DIGEST)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()

    settings = ProviderSettings(
        "ollama-local", endpoint=args.endpoint, model=args.model)
    problem = settings.validate()
    assert problem == "", problem

    models = list_models(settings)
    assert args.model in models, f"{args.model} not served: {models}"

    with urllib.request.urlopen(
            args.endpoint.rstrip("/") + "/api/tags", timeout=30) as resp:
        tags = json.load(resp)
    served = [m for m in tags.get("models", [])
              if m.get("name") == args.model]
    assert len(served) == 1, tags
    digest = served[0].get("digest")
    assert digest == args.expected_digest, (
        f"teacher digest mismatch: served {digest}, "
        f"pinned {args.expected_digest}; failing closed")

    manifest = validate_user_model_manifest(
        {"model": args.model, "license": PINNED_TEACHER_LICENSE,
         "sha256": digest, "files": ["model.gguf"],
         "label": "TEACHER/borrowed"},
        weights_sha256=args.expected_digest)

    pieces, fold = [], None
    for item in generate(
            settings,
            [{"role": "user",
              "content": "Say hello in five words or fewer."}],
            mode="streaming"):
        if isinstance(item, dict):
            fold = item["receipt"]
        else:
            pieces.append(item)
    reply = "".join(pieces).strip()
    assert reply, "borrowed mouth returned no text"
    assert fold is not None and fold["dropped"] == 0, fold

    receipt = {
        "schema": "zeref-borrowed-mouth-receipt-v1",
        "label": "TEACHER/borrowed",
        "pinned_voice": False,
        "provider_id": settings.provider_id,
        "endpoint": settings.resolved_endpoint(),
        "model": args.model,
        "model_digest": digest,
        "digest_pinned": True,
        "license": PINNED_TEACHER_LICENSE,
        "key_source": "environment only; none needed for local endpoint",
        "models_listed": models,
        "reply_chars": len(reply),
        "reply_preview": reply[:120],
        "folded_context": fold,
        "manifest_accepted": manifest,
        "manifest_rejections": rejection_receipts(),
        "writes": "none: read-only endpoint proof, pin and gates untouched",
    }
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    args.receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True)
                            + "\n")
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
