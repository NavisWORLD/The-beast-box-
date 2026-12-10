from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANCHORS = (
    "c8769d0f1c9dab7a0c9adc0082d7234e7ff22f6f",
    "b43f2883425e56446d3db8c009ea301b0adc21bc",
)


def test_historical_workflows_fetch_only_the_pinned_git_anchors():
    paths = (
        ".github/workflows/ci.yml",
        ".github/workflows/product-ci.yml",
        ".github/workflows/finisher-versioned-v2.yml",
    )
    for relative in paths:
        workflow = (ROOT / relative).read_text(encoding="utf-8")
        assert "fetch-depth: 0" not in workflow
        assert "fetch-depth: 1" in workflow
        assert "fetch-tags: false" in workflow
        assert "git fetch --no-tags --depth=1 origin" in workflow
        for anchor in ANCHORS:
            assert anchor in workflow


def test_product_ci_does_not_duplicate_every_feature_branch_push():
    workflow = (ROOT / ".github/workflows/product-ci.yml").read_text(encoding="utf-8")
    assert 'branches: ["main", "quantum-beast-starter-productization-001"]' in workflow
    assert "      - '**'" not in workflow


def test_finisher_v2_replaces_obsolete_runs_for_the_same_pull_request():
    workflow = (ROOT / ".github/workflows/finisher-versioned-v2.yml").read_text(encoding="utf-8")
    assert "group: finisher-v2-${{ github.event.pull_request.number || github.ref }}" in workflow
    assert "cancel-in-progress: true" in workflow


def test_no_third_party_runner_labels():
    # GitHub-hosted runners only: no blacksmith or other third-party label.
    for relative in (
        ".github/workflows/ci.yml",
        ".github/workflows/product-ci.yml",
        ".github/workflows/finisher-versioned-v2.yml",
    ):
        workflow = (ROOT / relative).read_text(encoding="utf-8")
        assert "blacksmith" not in workflow


def test_product_ci_linux_jobs_use_github_hosted_ubuntu():
    workflow = (ROOT / ".github/workflows/product-ci.yml").read_text(encoding="utf-8")
    lines = workflow.splitlines()
    for job, label in (
        ("quality", "runs-on: ubuntu-latest"),
        ("package-smoke", "runs-on: ubuntu-latest"),
        ("cosmic-browser", "runs-on: ubuntu-24.04"),
    ):
        start = lines.index(f"  {job}:")
        block = lines[start + 1:start + 6]
        assert any(line.strip() == label for line in block)


def test_ci_linux_jobs_use_github_hosted_ubuntu():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    for job in ("quality", "test", "package-smoke"):
        start = workflow.splitlines().index(f"  {job}:")
        block = workflow.splitlines()[start + 1:start + 6]
        assert any(line.strip() == "runs-on: ubuntu-latest" for line in block)


def test_finisher_linux_jobs_use_github_hosted_ubuntu_and_windows_stays_hosted():
    workflow = (ROOT / ".github/workflows/finisher-versioned-v2.yml").read_text(encoding="utf-8")
    for job in ("historical-pristine", "secure-v2-regressions", "synthetic-retention-10000"):
        start = workflow.splitlines().index(f"  {job}:")
        block = workflow.splitlines()[start + 1:start + 6]
        assert any(line.strip() == "runs-on: ubuntu-latest" for line in block)
    assert "runs-on: windows-latest" in workflow
    assert "'ubuntu-latest' || matrix.os" in workflow
