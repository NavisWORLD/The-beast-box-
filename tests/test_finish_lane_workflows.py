"""Portable and drift workflow contracts (finish lane, 2026-12-21)."""
import re
from pathlib import Path

PORTABLE = Path(".github/workflows/portable-state.yml")
DRIFT = Path(".github/workflows/rawrphos-kit-drift.yml")
HANDOFF = Path("scripts/check_portable_handoff.py")


def _assert_sha_pinned(path):
    uses = re.findall(r"uses:\s*(\S+)", path.read_text(encoding="utf-8"))
    assert uses, path
    for use in uses:
        assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", use), use


def test_portable_state_dispatchable_and_sha_pinned():
    text = PORTABLE.read_text(encoding="utf-8")
    assert "workflow_dispatch:" in text
    assert "workflow_call:" in text
    assert "permissions:\n  contents: read\n" in text
    assert "${{ secrets" not in text
    _assert_sha_pinned(PORTABLE)


def test_drift_workflow_sha_pinned():
    _assert_sha_pinned(DRIFT)


def test_handoff_receipts_fingerprints_dropped_and_authority():
    text = HANDOFF.read_text(encoding="utf-8")
    assert "verify_snapshot" in text
    assert "fingerprints_identical" in text
    assert '"dropped": dropped' in text
    assert '"restore_tool_permission": False' in text
    assert "SUNFLOWER" in text
