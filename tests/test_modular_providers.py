import io
import json

from beastbox.model_providers import (
    PROVIDERS, ProviderSettings, fold_context, generate, list_models,
    parse_stream_chunk, provider_by_id, redact_key,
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
