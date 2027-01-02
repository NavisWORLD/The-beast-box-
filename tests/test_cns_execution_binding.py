from beastbox.cns import CNS
from beastbox.state import MissionState
from beastbox.heartbeat import Heartbeat


def test_binding_actual_heartbeat_task_registration_and_failure_status():
    h = Heartbeat()
    h.add("consolidate", 2, lambda: None)
    h.add("health", 1, lambda: (_ for _ in ()).throw(RuntimeError("fixture")))
    c = CNS()
    mission = MissionState("fixture", "bind", evidence=["local source"])
    h.tick()
    roles = c.tick(mission, {})
    before = (list(roles["dyn12"]), roles["phos"], roles["plasticity"].copy())
    c.bind_execution(mission, roles, workers=[
        {"name": "consolidate", "kind": "heartbeat_task", "status": "not_due"},
        {"name": "health", "kind": "heartbeat_task", "status": "failed"}],
        evidence_refs=[{"selected_memory_id": 1}])
    assert roles["daemons"] == ["consolidate", "health"]
    assert roles["surgeon"]["maintenance_status"] == "FAILED"
    assert roles["emeth"]["current_reference_count"] == 1
    assert before == (roles["dyn12"], roles["phos"], roles["plasticity"])
    assert "local source" not in str(roles["emeth"])


def test_existing_runtime_maintenance_results_reach_cns(tmp_path):
    from beastbox.runtime import CosmosRuntime, RuntimeConfig
    runtime = CosmosRuntime(RuntimeConfig(data_dir=str(tmp_path),
                            memory_db=str(tmp_path / "memory.sqlite"),
                            heartbeat_every_ticks=1))
    try:
        first = runtime.respond("A reference lesson about caterpillars.")
        result = runtime.respond("What about caterpillars?")
        assert first["cns"]["daemons"] == ["memory_consolidation", "system_health"]
        workers = result["cns"]["awareness"]["execution"]["workers"]
        assert [w["status"] for w in workers] == ["completed", "completed"]
        assert result["cns"]["emeth"]["current_reference_count"] == len(result["memory_hits"])
        assert runtime.ledger.verify()
        assert result["cns"]["awareness"]["execution"]["independent_processes_claimed"] is False
    finally:
        runtime.close()
