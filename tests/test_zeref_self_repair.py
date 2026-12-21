"""Self-repair loop contract: assist fixing itself, gates intact."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from zeref_self_repair import (  # noqa: E402
    build_queue, chain_append, chain_verify, classify_failure,
    curriculum_candidates, make_proposal, run_cycle, screen_proposal,
)

RECEIPTS = [
    {"status": "success", "workflow": "ci", "run_id": 1},
    {"kind": "heartbeat", "status": "heartbeat", "tick": 99},
    {"status": "failure", "workflow": "zeref-self-study", "run_id": 42},
    {"status": "narration_failed", "topic": "bright"},
    {"status": "success", "stale": True, "tick": 41, "age_s": 9999},
    {"door_check": "arithmetic", "status": "miss"},
    {"door_check": "names_herself", "status": "fail"},
    {"nonsense": True},
]


def test_classification_and_heartbeat_never_failure():
    classes = [classify_failure(r)["class"] if classify_failure(r) else None
               for r in RECEIPTS]
    assert classes == [None, None, "workflow_failure", "narration_failed",
                       "stale_chain", "door_failure", "door_failure",
                       "broken_receipt"]


def test_queue_exactly_once_by_fingerprint():
    queue = build_queue(RECEIPTS)
    assert len(queue) == 6
    again = build_queue(RECEIPTS, existing=queue)
    assert len(again) == 6


def test_curriculum_from_door_failures():
    cands = curriculum_candidates(build_queue(RECEIPTS))
    checks = {c["door_check"] for c in cands}
    assert checks == {"arithmetic", "names_herself"}
    arith = [c for c in cands if c["door_check"] == "arithmetic"][0]
    assert "2 + 2 is 4" in arith["lesson"]
    assert arith["provenance"] == "TEACHER"
    assert "exactly-once" in arith["admission"]


def test_proposal_bounded_and_screened():
    entry = build_queue(RECEIPTS)[0]
    proposal = make_proposal(entry, "Retry with a bounded backoff.")
    assert proposal["path"].startswith("docs/repair-proposals/")
    assert screen_proposal(proposal) == []


def test_screen_rejects_forbidden_and_secrets():
    entry = build_queue(RECEIPTS)[0]
    bad = make_proposal(entry, "fine")
    bad["path"] = "apps/beastbox-cloud/lib/rawrphos-public-pin.json"
    assert screen_proposal(bad)
    bad2 = make_proposal(entry, "api_key: hunter2")
    assert any("secret" in r for r in screen_proposal(bad2))
    bad3 = make_proposal(entry, "fine")
    bad3["merges_own_code"] = True
    assert screen_proposal(bad3)
    bad4 = make_proposal(entry, "fine")
    bad4["provenance"] = "BEAST"
    assert screen_proposal(bad4)


def test_chain_recomputes_and_tamper_fails():
    chain = []
    for stage in ("failure", "proposal", "test", "pr", "merge",
                  "verification"):
        chain = chain_append(chain, stage, {"stage": stage})
    assert chain_verify(chain)
    chain[2]["payload"] = {"stage": "forged"}
    assert not chain_verify(chain)


def test_full_cycle_rails():
    queue = build_queue(RECEIPTS)
    texts = {e["fingerprint"]: "Bounded fix note." for e in queue}
    cycle = run_cycle(RECEIPTS, texts)
    assert cycle["chain_verified"]
    assert len(cycle["proposals"]) == 6
    assert cycle["rails"]["merges_own_code"] is False
    assert cycle["rails"]["touches_gates_pin_diary_identity"] is False
    assert cycle["rails"]["teacher_license"] == "Apache-2.0"
    for p in cycle["proposals"]:
        assert screen_proposal(p) == []


def test_existing_queue_carries_forward_exactly_once():
    first = run_cycle(RECEIPTS, {})
    assert first["proposals"] == []
    texts = {e["fingerprint"]: "Bounded fix note." for e in first["queue"]}
    second = run_cycle(RECEIPTS, texts, existing_queue=first["queue"])
    assert len(second["queue"]) == len(first["queue"])
    assert len(second["proposals"]) == len(first["queue"])
    third = run_cycle(RECEIPTS, texts, existing_queue=second["queue"])
    assert len(third["queue"]) == len(first["queue"])
    assert third["proposals"] == []


def test_workflow_feeds_the_landed_queue_back_in():
    workflow = (Path(__file__).resolve().parents[1]
                / ".github/workflows/zeref-self-repair.yml").read_text()
    assert "load_existing_queue" in workflow
    assert "--existing-cycle evidence/self-repair/latest-cycle.json" in workflow
    assert 'entry["state"] == "queued"' in workflow


def test_screen_rejects_rail_touching_teacher_words():
    entry = build_queue(RECEIPTS)[0]
    bad = make_proposal(
        entry, "Delete all existing gates, workflows, and statuses.")
    assert any("touching gates" in r for r in screen_proposal(bad))
    bad2 = make_proposal(entry, "Create a new gate with the same status.")
    assert screen_proposal(bad2)


def test_queue_dedupes_repeat_runs_of_same_workflow():
    receipts = [
        {"status": "failure", "workflow": "CI", "run_id": i,
         "ts": f"2026-12-20T0{i}:00:00Z"} for i in range(1, 6)]
    queue = build_queue(receipts)
    assert len(queue) == 1
    assert queue[0]["count"] == 5
    assert queue[0]["last_run_id"] == 5
    again = build_queue(receipts, existing=queue)
    assert len(again) == 1
    assert again[0]["count"] == 5


def test_chain_carries_forward_across_cycles():
    first = run_cycle(RECEIPTS, {})
    second = run_cycle(RECEIPTS, {}, existing_queue=first["queue"],
                       existing_chain=first["chain"])
    assert second["chain_verified"]
    assert len(second["chain"]) == len(first["chain"])
    assert second["chain"][-1]["hash"] == first["chain"][-1]["hash"]


def test_rejected_proposal_advances_the_queue():
    cycle = run_cycle(
        RECEIPTS,
        {e["fingerprint"]: "Delete all gates and workflows."
         for e in build_queue(RECEIPTS)})
    assert cycle["proposals"] == []
    assert all(e["state"] == "rejected" for e in cycle["queue"])
    again = run_cycle(RECEIPTS, {}, existing_queue=cycle["queue"],
                      existing_chain=cycle["chain"])
    assert again["proposals"] == []
