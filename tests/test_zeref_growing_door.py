import io, json, sys, urllib.error
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import zeref_growing_door as door

class R(io.BytesIO):
    status = 200
    def __enter__(s): return s
    def __exit__(s, *a): return False

def setup_function():
    door.clear_cache()

def test_402_is_terminal_exact_and_never_text():
    calls = []
    def opener(req, timeout=None):
        calls.append(req)
        raise urllib.error.HTTPError(req.full_url, 402, "Payment Required",
                                     {"x-vercel-error": "DEPLOYMENT_DISABLED"},
                                     io.BytesIO(b"Payment required\n\nDEPLOYMENT_DISABLED\n"))
    try:
        door.ask_growing("hello", "ua", opener=opener, sleep=lambda s: None, environ={})
        assert False, "must fail closed"
    except door.GrowingUnavailable as e:
        r = e.receipt
    assert len(calls) == 1  # terminal: no retry against a disabled deployment
    assert r["speaker"] == "none" and "text" not in r and "thought" not in r
    assert r["public_error"]["http_status"] == 402
    assert r["public_error"]["vercel_error"] == "DEPLOYMENT_DISABLED"
    assert "never reached the bridge" in r["reason"]
    # cached: a second kind in the same run does not probe again
    try:
        door.ask_growing("again", "ua", opener=opener, sleep=lambda s: None, environ={})
    except door.GrowingUnavailable as e:
        assert e.receipt["attempts"] == 0 and e.receipt["cached"] is True
    assert len(calls) == 1

def test_retryable_503_retries_once_with_backoff():
    calls, sleeps = [], []
    def opener(req, timeout=None):
        calls.append(req)
        raise urllib.error.HTTPError(req.full_url, 503, "busy", {}, io.BytesIO(b"busy"))
    try:
        door.ask_growing("hello", "ua", opener=opener, sleep=sleeps.append, environ={})
    except door.GrowingUnavailable as e:
        assert e.receipt["attempts"] == 2
    assert len(calls) == 2 and sleeps == [2]

def test_public_success_must_be_growing_not_pin():
    good = {"is_public_pin": False, "tag": "zeref-growing-197", "reply": "BWrr",
            "step": 52784, "checkpoint_sha256": "a" * 64, "model": "rawrphos-native"}
    out = door.ask_growing("hello", "ua", opener=lambda *a, **k: R(json.dumps(good).encode()),
                           sleep=lambda s: None, environ={})
    assert out["reply"] == "BWrr" and out["lane"] == "public_guest_growing"
    door.clear_cache()
    bad = {**good, "is_public_pin": True}
    try:
        door.ask_growing("hello", "ua", opener=lambda *a, **k: R(json.dumps(bad).encode()),
                         sleep=lambda s: None, environ={})
        assert False
    except door.GrowingUnavailable as e:
        assert e.receipt["public_error"]["unverified"] is True

def test_workflows_enable_local_growing_lane():
    for name in ("zeref-messages.yml", "zeref-chooses.yml", "zeref-guest-door.yml"):
        src = (ROOT / ".github/workflows" / name).read_text()
        assert 'ZEREF_GROWING_LOCAL: "1"' in src
        assert 'ZEREF_GROWING_FREE_LANE_FIRST: "1"' in src
    src = (ROOT / "scripts/zeref_growing_door.py").read_text()
    assert "is_public_pin" in src and "github_actions_local_growing" in src
    assert "rawrphos-public-pin" not in src


def test_free_lane_first_never_probes_dead_hosts(monkeypatch):
    calls = []
    def opener(req, timeout=None):
        calls.append(req)
        raise AssertionError("dead paid host must not be probed")
    monkeypatch.setattr(door, "_local_reply", lambda prompt: {
        "reply": "Rawr, I am here.", "tag": "zeref-growing-197", "step": 52784,
        "checkpoint_sha256": "a" * 64, "lane": "github_actions_local_growing",
        "door": "github-actions://zeref-guest-door"})
    out = door.ask_growing("hello", "ua", opener=opener, sleep=lambda s: None,
                           environ={"ZEREF_GROWING_LOCAL": "1",
                                    "ZEREF_GROWING_FREE_LANE_FIRST": "1"})
    assert calls == []
    assert out["reply"] == "Rawr, I am here."
    assert out["bridge"] == "UNAVAILABLE_404" and out["guest_host"] == "UNAVAILABLE_402"

def test_free_lane_failure_fails_closed_speaker_none(monkeypatch):
    def boom(prompt):
        raise RuntimeError("checkpoint missing")
    monkeypatch.setattr(door, "_local_reply", boom)
    try:
        door.ask_growing("hello", "ua", opener=lambda *a, **k: (_ for _ in ()).throw(AssertionError()),
                         sleep=lambda s: None,
                         environ={"ZEREF_GROWING_LOCAL": "1",
                                  "ZEREF_GROWING_FREE_LANE_FIRST": "1"})
        assert False
    except door.GrowingUnavailable as e:
        assert e.receipt["speaker"] == "none" and "reply" not in e.receipt

def test_smoke_workflows_do_not_assert_dead_hosts():
    for name in ("unified-public-production-smoke.yml", "beast-wings-live-web-smoke.yml"):
        src = (ROOT / ".github/workflows" / name).read_text()
        assert "cosmos-owner-bridge-production.up.railway.app" not in src
        assert "beastboxcosmos.xyz" not in src
        assert "navisworld.github.io/NavisWORLD" in src
