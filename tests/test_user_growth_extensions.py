import io
import json
from pathlib import Path

import pytest

from beastbox.user_growth import (
    UserGrowthError, growth_view, install_extension, rollback_extension,
    start_own_beast, validate_manifest, verify_model_connection,
    verify_model_manifest,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "user-growth"


def manifest(**over):
    base = {
        "schema": "beastbox-extension/v1", "id": "growth-card", "kind": "feature",
        "title": "Growth card", "source": "test", "license": "Apache-2.0",
        "label": "DERIVED", "capabilities": ["read_growth"],
        "bounds": {"max_writes_per_day": 10},
    }
    base.update(over)
    return base


def start(tmp_path, **over):
    kw = dict(name="My Beast", owner_id="you@example.com",
              idempotency_key="first-1")
    kw.update(over)
    return start_own_beast(tmp_path, **kw)


def test_start_exactly_once_and_isolated(tmp_path):
    a = start(tmp_path)
    b = start(tmp_path)
    assert a["duplicate"] is False and b["duplicate"] is True
    assert a["creature_id"] == b["creature_id"]
    assert a["origin_brain"] == "RAWRPHOS"
    assert a["merged_minds"] is False and a["shared_world"] is True
    assert a["consciousness_claim"] is False
    assert "you@example.com" not in json.dumps(a)
    view = growth_view(tmp_path, a["creature_id"], scope="owner")
    assert view["own_growth"]["diary"]["entries"] == 1
    assert view["own_growth"]["body"]["label"] == "UNAVAILABLE"
    assert view["own_growth"]["body"]["vocab_width"] is None
    assert view["sensors"]["light"]["state"] == "OFF"
    with pytest.raises(UserGrowthError):
        growth_view(tmp_path, a["creature_id"], scope="guest")


def test_guest_scope_and_sensor_consent(tmp_path):
    g = start(tmp_path, scope="guest", idempotency_key="g1",
              sensor_consent={"light": True})
    assert g["sensors"]["light"]["state"] == "CONSENTED_NO_DATA"
    assert g["sensors"]["light"]["label"] == "UNAVAILABLE"
    assert g["training_eligible_from_guest"] is False
    with pytest.raises(UserGrowthError):
        start(tmp_path, idempotency_key="g2", sensor_consent={"light": False})
    with pytest.raises(UserGrowthError):
        start(tmp_path, idempotency_key="g3", sensor_consent={"camera": True})


def test_shared_counters_need_label_and_source(tmp_path):
    a = start(tmp_path)
    view = growth_view(tmp_path, a["creature_id"], shared_counters={
        "flagship_lessons": {"value": 3375, "label": "RECORDED", "source": "lessons ledger"},
        "talk_door": {"value": "2 pass 1 partial 3 miss", "label": "MEASURED", "source": "door run"},
    })
    assert view["shared_world_counters"]["flagship_lessons"]["value"] == 3375
    assert view["own_growth"]["lessons"]["value"] == 0
    with pytest.raises(UserGrowthError):
        growth_view(tmp_path, a["creature_id"], shared_counters={
            "x": {"value": 1, "label": "MEASURED"}})


def test_examples_all_validate():
    files = sorted(EXAMPLES.glob("*.json"))
    assert len(files) >= 6
    for f in files:
        assert validate_manifest(json.loads(f.read_text()))["id"]


def test_manifest_screens():
    for bad in [
        manifest(capabilities=["run_shell"]),
        manifest(bounds={"max_reply_tokens": 99999}),
        manifest(bounds={}),
        manifest(label="UNAVAILABLE"),
        manifest(kind="lesson_pack", label="MEASURED"),
        manifest(claims="this creature is conscious"),
        manifest(merged_minds=True),
        manifest(extra={"api_key": "value"}),
        manifest(extra={"script": "alert(1)"}),
        manifest(source="https://user:pass@example.com/x"),
        manifest(license=""),
        manifest(kind="teacher", voice=True),
        manifest(kind="teacher", voice=False, capabilities=["generate_text"]),
        manifest(kind="sensor", sensor="light", label="MEASURED",
                 consent_required=False, raw_retention=False),
        manifest(kind="sensor", sensor="light", label="SIMULATED",
                 consent_required=True, raw_retention=False),
    ]:
        with pytest.raises(UserGrowthError):
            validate_manifest(bad)


def test_install_exactly_once_and_rollback(tmp_path):
    a = start(tmp_path)
    r1 = install_extension(tmp_path, a["creature_id"], manifest(),
                           idempotency_key="i1", scope="owner")
    r2 = install_extension(tmp_path, a["creature_id"], manifest(),
                           idempotency_key="i1", scope="owner")
    assert r1["duplicate"] is False and r2["duplicate"] is True
    assert r1["entry_sha256"] == r2["entry_sha256"]
    with pytest.raises(UserGrowthError):
        install_extension(tmp_path, a["creature_id"], manifest(title="Other"),
                          idempotency_key="i2")
    with pytest.raises(UserGrowthError):
        install_extension(tmp_path, a["creature_id"], manifest(id="other-card"),
                          idempotency_key="i1")
    view = growth_view(tmp_path, a["creature_id"])
    assert view["active_extensions"] == ["growth-card"]
    rb = rollback_extension(tmp_path, a["creature_id"], "growth-card")
    assert rb["action"] == "rollback" and rb["prev_sha256"] == r1["entry_sha256"]
    assert growth_view(tmp_path, a["creature_id"])["active_extensions"] == []
    with pytest.raises(UserGrowthError):
        rollback_extension(tmp_path, a["creature_id"], "growth-card")


def test_sensor_install_needs_consent(tmp_path):
    sensor = json.loads((EXAMPLES / "sensor-light.json").read_text())
    a = start(tmp_path)
    with pytest.raises(UserGrowthError):
        install_extension(tmp_path, a["creature_id"], sensor, idempotency_key="s1")
    b = start(tmp_path, idempotency_key="second", sensor_consent={"light": True})
    ok = install_extension(tmp_path, b["creature_id"], sensor, idempotency_key="s1")
    assert ok["kind"] == "sensor" and ok["label"] == "MEASURED"


def test_add_any_model_verification():
    ok = verify_model_manifest({"provider_id": "ollama-local", "model": "m"})
    assert ok["endpoint"] == "http://localhost:11434" and ok["key_value_present"] is False
    cloud = verify_model_manifest({"provider_id": "openai-compatible", "model": "m",
                                   "key_env": "OPENAI_API_KEY"})
    assert cloud["needs_key"] is True and cloud["key_env"] == "OPENAI_API_KEY"
    for bad in [
        {"provider_id": "no-such-provider"},
        {"provider_id": "custom", "endpoint": "http://example.com"},
        {"provider_id": "custom", "endpoint": "https://user:pass@example.com"},
        {"provider_id": "openai-compatible", "key_env": "sk-not-an-env-name"},
        {"provider_id": "openai-compatible", "api_key": "value"},
    ]:
        with pytest.raises(UserGrowthError):
            verify_model_manifest(bad)


def test_model_connection_live_check_with_fake_opener():
    class FakeRes(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    seen = {}

    def opener(req):
        seen["url"] = req.full_url
        return FakeRes(b'{"data": [{"id": "m"}, {"id": "n"}]}')

    out = verify_model_connection(
        {"provider_id": "openai-compatible", "model": "m", "key_env": "OPENAI_API_KEY"},
        opener=opener)
    assert out["models"] == ["m", "n"] and out["model_present"] is True
    assert seen["url"].endswith("/models")


def test_no_em_dashes_in_new_surfaces():
    root = Path(__file__).resolve().parents[1]
    for rel in ["beastbox/user_growth.py", "docs/USER_GROWTH_AND_EXTENSIONS.md"]:
        assert "\u2014" not in (root / rel).read_text()
