from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_portable_desktop_gates_run_on_main_and_on_demand():
    text = (ROOT / ".github/workflows/portable-products.yml").read_text()
    assert "workflow_dispatch:" in text
    assert "branches: [main, polish/beast-box-launch-003]" in text
    assert "pull_request:" in text
    assert "paths: *portable-paths" in text
