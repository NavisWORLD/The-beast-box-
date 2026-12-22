import io
import json

from beastbox.model_providers import (
    PINNED_TEACHER_DIGEST, PROVIDERS, ProviderSettings, fold_context,
    generate, list_models, parse_stream_chunk, provider_by_id, redact_key,
    validate_user_model_manifest,
)


def test_local_free_default_no_key():
    s = ProviderSettings()
    assert s.provider_id == "local-free"
    assert PROVIDERS[0].needs_key is False
    assert provider_by_id("ollama-cloud").needs_key is True
    assert s.validate() == ""


def test_key_never_in_url_or_repr():
    s = ProviderSettings("ollama-cloud", model="m", api_key="SECRET-123")
    assert "SECRET-123" not in repr(s)
    seen = {}

    class FakeRes(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req):
        seen["url"] = req.full_url
        seen["auth"] = req.headers.get("Authorization")
        return FakeRes(b'{"message":{"content":"hi SECRET-123"}}\n')

    out = list(generate(s, [{"role": "user", "content": "hello"}], opener=opener))
    assert "SECRET-123" not in seen["url"]
    assert seen["auth"] == "Bearer SECRET-123"
    assert out[0] == "hi [key hidden]"
    assert out[-1]["receipt"]["dropped"] == 0
    assert redact_key("x SECRET-123", "SECRET-123") == "x [key hidden]"


def test_endpoint_rules():
    assert ProviderSettings("ollama-local").validate() == ""
    assert "https" in ProviderSettings("custom", endpoint="http://example.com").validate()
    assert "key" in ProviderSettings(
        "custom", endpoint="https://user:pass@example.com").validate()


def test_fold_context_bounded_dropped_zero():
    turns = [{"role": "user", "content": f"turn {i} " + "word " * 60} for i in range(40)]
    turns.append({"role": "user", "content": "secret word is sunflower"})
    messages, receipt = fold_context(turns, "slow")
    assert receipt["dropped"] == 0
    assert receipt["folded_turns"] > 0
    assert "extractive digest" in messages[0]["content"]
    assert any("sunflower" in m["content"] for m in messages)


def test_list_and_stream_parse():
    s = ProviderSettings("openai-compatible", api_key="k")

    class FakeRes(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req):
        return FakeRes(json.dumps({"data": [{"id": "a"}, {"id": "b"}]}).encode())

    assert list_models(s, opener=opener) == ["a", "b"]
    assert parse_stream_chunk(s, 'data: {"choices":[{"delta":{"content":"x"}}]}') == "x"
    assert parse_stream_chunk(s, "data: [DONE]") == ""


def test_user_model_manifest_accepts_pinned_teacher_borrowed():
    receipt = validate_user_model_manifest(
        {"model": "smollm2:360m", "license": "Apache-2.0",
         "sha256": PINNED_TEACHER_DIGEST, "files": ["model.gguf"],
         "label": "TEACHER/borrowed"},
        weights_sha256=PINNED_TEACHER_DIGEST)
    assert receipt["accepted"] is True
    assert receipt["label"] == "TEACHER/borrowed"
    assert receipt["pinned_voice"] is False


def test_user_model_manifest_rejections_fail_closed():
    import pytest
    good = {"model": "m", "license": "MIT", "sha256": "0" * 64}
    cases = [
        (dict(good), "1" * 64),                      # bad hash
        (dict(good, sha256="not-a-hash"), None),     # bad hash shape
        (dict(good, license="unknown"), None),       # unlicensed
        (dict(good, files=["run.sh"]), None),        # script file
        (dict(good, script="run.py"), None),         # script field
        (dict(good, api_key="placeholder"), None),   # secret field
        (dict(good, endpoint="https://u:p@example.com"), None),
        (dict(good, label="pinned voice"), None),    # borrowed mislabel
    ]
    for manifest, weights in cases:
        with pytest.raises(ValueError, match="manifest rejected"):
            validate_user_model_manifest(manifest, weights_sha256=weights)
    # Key by environment name only is the accepted shape.
    receipt = validate_user_model_manifest(
        dict(good, key_env="BEASTBOX_PROVIDER_KEY"))
    assert receipt["key_source"] == "environment only"
