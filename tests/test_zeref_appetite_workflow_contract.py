from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "zeref-appetite-loop.yml"


def test_appetite_runner_checks_out_sensorium_dependencies():
    text = WORKFLOW.read_text(encoding="utf-8")
    sparse = text.split("sparse-checkout: |", 1)[1].split("persist-credentials:", 1)[0]
    assert "\n            world\n" in sparse
    assert "scripts/zeref_spark_live_bridge.py" in sparse
    assert "scripts/zeref_spark_injector.py" in sparse


def test_appetite_runner_revalidates_after_runtime_changes():
    text = WORKFLOW.read_text(encoding="utf-8")
    push = text.split("on:", 1)[1].split("workflow_run:", 1)[0]
    assert "branches: [main]" in push
    assert "scripts/zeref_appetite_loop.py" in push
    assert "world/**" in push
