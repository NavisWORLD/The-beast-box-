from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUTO_LEARN = ROOT / ".github" / "workflows" / "zeref-auto-learn.yml"
SELF_STUDY = ROOT / ".github" / "workflows" / "zeref-self-study.yml"


def test_auto_learn_calls_the_self_study_workflow():
    # Regression guard for the 2026-12-18 drift: PR #1206 made
    # --zeref-asset required and updated zeref-self-study.yml only, so the
    # copied auto-learn job died at argparse (exit code 2) on every run.
    # Auto-learn must stay a thin caller of the one study definition.
    auto_learn = AUTO_LEARN.read_text(encoding="utf-8")
    self_study = SELF_STUDY.read_text(encoding="utf-8")
    assert "uses: ./.github/workflows/zeref-self-study.yml" in auto_learn
    assert "workflow_call:" in self_study
    # No copied study steps may creep back into the caller. Comments may
    # name the script for history; executable lines may not run it.
    executable = "\n".join(
        line for line in auto_learn.splitlines()
        if not line.lstrip().startswith("#")
    )
    assert "scripts/zeref_self_study.py" not in executable
    assert "--zeref-asset" not in executable
    assert "runs-on:" not in executable
    # Sharing the called workflow's concurrency group deadlocks the
    # reusable call at startup (run 50516050563, zero jobs).
    assert "group: zeref-auto-learn" in executable
    assert "group: zeref-self-study" in self_study
