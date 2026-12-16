from pathlib import Path


WORKFLOW = Path(".github/workflows/zeref-browser-brain-export.yml")


def test_browser_export_reads_the_canonical_main_branch():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "      - uses: actions/checkout@v4\n        with:\n          ref: main\n" in text


def test_browser_export_uses_a_unique_run_scoped_branch():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'BRANCH="zeref/browser-brain-export-$STEPS-$SHA12-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}"' in text
    assert "git switch --create \"$BRANCH\"" in text
    assert "git pull -q --rebase" not in text


def test_existing_export_pr_is_keyed_to_the_exact_pinned_checkpoint():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert 'pin_sha12 = pin["checkpoint_sha256"][:12]' in text
    assert '"--base", "main", "--state", "open", "--json", "title"' in text
    assert 'item.get("title") == title' in text
