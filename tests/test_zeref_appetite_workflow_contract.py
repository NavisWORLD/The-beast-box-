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


def test_appetite_fetch_and_sync_fallbacks_are_receipted():
    # Continue-on-error fallback stays (heartbeat, unsynced own state),
    # but it is named in the step summary and the receipt artifact, never
    # silent. The failure status is written before the risky fetch, so a
    # failed step still leaves the fallback receipt behind.
    text = WORKFLOW.read_text(encoding="utf-8")
    assert text.count("continue-on-error: true") >= 2
    assert (text.index("study_fetch_status=fetch_failed_heartbeat_fallback")
            < text.index("git fetch --quiet --depth 1 origin zeref-self-study"))
    assert "study_fetch_status=fetched_study_event" in text
    assert "study_fetch_status=no_study_event_heartbeat" in text
    assert (text.index("sync_status=sync_failed_unsynced_fallback")
            < text.index("git fetch --quiet --depth 1 origin zeref-onyxx-layer"))
    assert "sync_status=merged_with_onyxx" in text
    assert "sync_status=merged_own_state_only_onyxx_unavailable" in text
    assert "sync_status=sync_skipped_no_appetite_state" in text
    assert "merge_loss=" in text
    for status_file in ("build/appetite/study-fetch-status.txt",
                        "build/appetite/sync-status.txt"):
        # Written by its step, kept in the artifact, shown in the summary.
        assert text.count(status_file) >= 3
    assert "study_fetch_status=missing_heartbeat_fallback" in text
    assert "sync_status=missing_unsynced_fallback" in text
    assert "\u2014" not in text


ONYXX = ROOT / ".github" / "workflows" / "zeref-onyxx-layer.yml"
WORLD = ROOT / ".github" / "workflows" / "zeref-world-tick.yml"
PULSE = ROOT / ".github" / "workflows" / "zeref-autonomous-pulse.yml"
TABLE_SHA256 = "fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5"


def test_recorded_dice_table_fuels_appetite_and_onyxx_cycles():
    # Cory 2026-12-20: recorded workloads fuel the whole body, signal,
    # and layers. The 11,354,112-shot RECORDED table must be fetched
    # sha-verified and passed to both cycles, never left as a missing
    # draw (latest pre-fix Onyxx tick recorded drawn=false).
    for workflow, build in ((WORKFLOW, "build/appetite"), (ONYXX, "build/onyxx")):
        text = workflow.read_text(encoding="utf-8")
        assert TABLE_SHA256 in text
        assert "scripts.zeref_recorded_table" in text
        assert f"--dice-table {build}/quantum-dice-table.bin" in text
        assert "11,354,112 recorded shots, RECORDED" in text
        assert "\u2014" not in text


def test_recorded_table_fetch_retries_transient_raw_errors_everywhere():
    # World tick run 52174107482 failed on a raw 503 from bare curl.
    # Every live dice consumer uses the shared immutable helper, which
    # retries transient HTTP, verifies provenance, size, and SHA, and
    # publishes only verified bytes. No synthetic fallback.
    for workflow, build in (
            (WORKFLOW, "build/appetite"), (ONYXX, "build/onyxx"),
            (WORLD, "build/world-tick"), (PULSE, "build/pulse")):
        text = workflow.read_text(encoding="utf-8")
        assert f"python -m scripts.zeref_recorded_table {build}/quantum-dice-table.bin" in text
        assert "raw.githubusercontent.com/NavisWORLD/The-beast-box-/emeth/qrec-full-loop-table" not in text
        assert TABLE_SHA256 in text
        assert "RECORDED" in text
    appetite = WORKFLOW.read_text(encoding="utf-8")
    assert "scripts/zeref_recorded_table.py" in appetite
    assert "scripts/zeref_recorded_table.json" in appetite
