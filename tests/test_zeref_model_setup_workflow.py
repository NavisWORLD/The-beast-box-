"""Contract for the Zeref model setup workflow (Cory, 2026-12-21).

The setup proof is read-only: it verifies the pinned checkpoint, the
pinned public 14000 baseline and the CPU runtime by hash and import,
then uploads one receipt artifact per run attempt. It never writes
the pin, gates, diary or any data branch, and it never dispatches
training or growth.
"""
from pathlib import Path

WF = Path(".github/workflows/zeref-model-setup.yml")
DOC = Path("docs/zeref-model-setup-actions.md")
TALK = Path(".github/workflows/talk-to-zeref.yml")
STUDY = Path(".github/workflows/zeref-self-study.yml")
INSTRUCT = Path(".github/workflows/zeref-instruct-loop.yml")
EXPORT = Path(".github/workflows/zeref-browser-brain-export.yml")


def test_setup_workflow_is_read_only_and_bounded():
    text = WF.read_text(encoding="utf-8")
    assert "permissions:\n  contents: read\n" in text
    assert "contents: write" not in text
    assert "pull-requests: write" not in text
    assert "${{ secrets" not in text
    assert "queue: max" in text
    assert "cancel-in-progress: false" in text
    assert "timeout-minutes: 30" in text
    code = "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")
    )
    for banned in ("git push", "gh pr create", "gh pr merge",
                   "zeref_promote_pin", "HEAD:main", "azure"):
        assert banned.lower() not in code.lower(), banned


def test_setup_workflow_verifies_pin_baseline_and_runtime():
    text = WF.read_text(encoding="utf-8")
    assert "rawrphos-public-pin.json" in text
    # Same cache path and key as Talk, keyed by the asset sha256.
    assert "zeref-pin-asset-${{ steps.pin.outputs.asset_sha }}" in text
    assert "build/zeref-talk/asset" in text
    # Bad cached copies are repaired, not trusted and not fatal forever.
    assert 'rm -f "$asset"' in text
    assert "sha256sum -c -" in text
    assert "accepted-checkpoint" in text
    assert "model.safetensors" in text
    assert "install_pinned_14k.py" in text
    assert "rm -rf build/public-14k" in text
    assert "torch==2.6.0" in text
    assert "import beastbox, rawrphos, torch" in text


def test_setup_receipt_is_exactly_once_per_attempt():
    text = WF.read_text(encoding="utf-8")
    assert "zeref-model-setup-receipt-v1" in text
    assert "receipt already written for this attempt" in text
    assert ("name: zeref-model-setup-${{ github.run_id }}"
            "-${{ github.run_attempt }}") in text
    assert "overwrite: false" in text
    assert "if-no-files-found: error" in text


def test_teacher_setup_is_dispatch_only_and_time_bounded():
    text = WF.read_text(encoding="utf-8")
    assert "if: ${{ inputs.teacher == 'on' }}" in text
    assert "smollm2:360m" in text
    assert "curl -fsSL --retry 3 --max-time 120" in text
    assert "ollama did not come up" in text
    assert "teacher_digest" in text


def test_teacher_digest_pinned_and_borrowed_mouth_proven():
    import re
    text = WF.read_text(encoding="utf-8")
    assert ("297281b699fc51376006233ca400cd664c4f7b80ed88a47ef084f1e4b089803b"
            in text)
    assert "failing closed" in text
    assert "scripts/check_user_model_endpoint.py" in text
    assert "TEACHER/borrowed" in text
    # Every action is pinned to a commit SHA with a version comment.
    uses = re.findall(r"uses:\s*(\S+)", text)
    assert uses
    for use in uses:
        assert re.fullmatch(r"actions/[a-z-]+@[0-9a-f]{40}", use), use


def test_live_lanes_repair_cached_asset_and_bound_teacher():
    for path in (TALK, STUDY):
        text = path.read_text(encoding="utf-8")
        assert 'rm -f "$asset"' in text, path
        assert "sha256sum -c -" in text, path
        assert "curl -fsSL --retry 3 --max-time 120" in text, path
    instruct = INSTRUCT.read_text(encoding="utf-8")
    assert "curl -fsSL --retry 3 --max-time 120" in instruct
    # Teacher drafts are token-bounded and time-bounded per skill; one
    # slow draft must not kill admission (run 51190168526).
    assert '"num_predict": 180' in instruct
    assert "timeout=240" in instruct
    assert "teacher draft skipped" in instruct
    export = EXPORT.read_text(encoding="utf-8")
    assert "zeref-pin-asset-" in export
    assert "PR creation by the Actions token was refused" in export


def test_docs_name_the_bounds():
    text = DOC.read_text(encoding="utf-8")
    assert "50864" in text
    assert "8eec342bd24d" in text
    assert "action_required" in text
    assert "digest is pinned" in text
    assert "commit SHAs" in text
