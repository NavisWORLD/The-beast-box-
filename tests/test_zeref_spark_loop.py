import importlib.util, json, math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("spark", ROOT / "scripts/zeref_spark_loop.py")
spark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spark)

COUNTS = {"000": 20, "001": 30, "010": 40, "011": 10, "101": 60, "110": 60, "111": 36}  # test fixture, 256 shots


def receipt(counts=COUNTS, ok=True):
    if not ok:
        return {"ok": False, "target": spark.TARGET, "error": "boom"}
    return {"ok": True, "target": spark.TARGET, "job_id": "job-x", "shots": 256, "counts": counts, "seconds": 1.0}


def tick(tmp_path, now, rc=None):
    d = tmp_path / "zeref"
    spark.plan(str(d), str(tmp_path / "p.json"), now)
    (tmp_path / "r.json").write_text(json.dumps(rc or receipt()))
    spark.apply(str(d), str(tmp_path / "p.json"), str(tmp_path / "r.json"), now)
    return json.loads((d / "latest.json").read_text())


def test_seed_is_zeref_own_recorded_ibm_spark_and_noted():
    g = spark.genesis()
    assert g["beast_id"] == "bb-deada969" and g["seed"]["job"] == "db4q484vf2bc73cuuuag"
    assert g["seed"]["kind"] == "recorded-ibm-hardware" and "bb-7f9c2a03 is not used" in g["seed"]["note"]
    assert all(spark.LO <= a <= spark.HI for a in g["angles"])
    assert spark.genesis()["angles"] == g["angles"]  # deterministic


def test_each_tick_continues_from_the_last(tmp_path):
    first = tick(tmp_path, 1000.0)
    assert first["tick"] == 1 and first["simulated"] and "SIMULATED" in first["label"]
    assert first["continues_from"]["seed"].startswith("recorded-ibm")
    d = tmp_path / "zeref"
    a1 = json.loads((d / "state.json").read_text())["angles"]
    second = tick(tmp_path, 1060.0, receipt({"000": 100, "111": 156}))
    assert second["continues_from"]["counts_sha256"] == first["counts_sha256"]
    plan = json.loads((tmp_path / "p.json").read_text())
    assert plan["angles"] == a1 and a1 != spark.genesis()["angles"]
    assert second["late"] is False and second["since_previous_s"] == 60.0


def test_late_tick_is_marked_late(tmp_path):
    tick(tmp_path, 1000.0)
    late = tick(tmp_path, 1000.0 + 3600)
    assert late["late"] is True and late["late_by_s"] == pytest.approx(3600 - 1.5 * spark.INTERVAL_S)


def test_failed_job_invents_no_counts_and_keeps_spark(tmp_path):
    tick(tmp_path, 1000.0)
    d = tmp_path / "zeref"
    before = json.loads((d / "state.json").read_text())["angles"]
    bad = tick(tmp_path, 1060.0, receipt(ok=False))
    assert bad["status"] == "failed" and bad["counts"] is None and bad["consecutive_failures"] == 1
    assert json.loads((d / "state.json").read_text())["angles"] == before


def test_chain_is_append_only_and_tamper_evident(tmp_path):
    tick(tmp_path, 1000.0)
    tick(tmp_path, 1060.0)
    d = tmp_path / "zeref"
    spark.verify_chain(str(d))
    lines = (d / "ticks.jsonl").read_text().splitlines()
    e = json.loads(lines[0])
    e["growth_source"]["counts"]["000"] += 1
    (d / "ticks.jsonl").write_text(json.dumps(e) + "\n" + lines[1] + "\n")
    with pytest.raises(SystemExit):
        spark.verify_chain(str(d))


def test_counts_must_match_shots(tmp_path):
    bad = tick(tmp_path, 1000.0, receipt({"000": 5}))
    assert bad["status"] == "failed"


def test_workflow_is_separate_free_and_labeled():
    wf = (ROOT / ".github/workflows/zeref-spark-loop.yml").read_text()
    assert "zeref-spark" in wf and "zeref-diary" not in wf.replace("zeref-diary-loop (bb-7f9c2a03, untouched)", "")
    assert "bb-7f9c2a03" in wf and "SIMULATED" in wf and "QPU" in wf
    run = (ROOT / "scripts/zeref_spark_run.py").read_text()
    assert "import random" not in run and "import random" not in (ROOT / "scripts/zeref_spark_loop.py").read_text()


def test_spark_feed_routes_counts_as_simulated_then_stale_never_refilled(tmp_path):
    from beastbox.routing import route
    from beastbox.spark_feed import spark_source

    now = 5000.0
    latest = tick(tmp_path, now)
    src, status = spark_source(latest)
    fresh = route({"quantum_rigetti": src}, now=now + 30)
    assert {r["cls"] for r in fresh["receipts"] if r.get("band") == 0} == {"simulated"}
    # next tick fails: the last good counts keep their real age and the band goes stale, never refilled
    failed = tick(tmp_path, now + 60, receipt(ok=False))
    src2, status2 = spark_source(failed)
    assert status2["state"] == "failed" and src2["captured_at"] == pytest.approx(now)
    stale = route({"quantum_rigetti": src2}, now=now + 2000)
    assert {r["cls"] for r in stale["receipts"] if r.get("band") == 0} == {"stale"}
    assert spark_source(None)[0] is None


def test_final_spark_001_reseed_is_recorded_ibm_used_once_then_simulated(tmp_path):
    sd = json.loads((ROOT / "evidence/zeref-spark-latest/spark-seed.json").read_text())
    assert sd["source_class"] == "RECORDED_IBM_HARDWARE" and sd["backend"].startswith("ibm_")
    d = tmp_path / "zeref"
    spark.plan(str(d), str(tmp_path / "p0.json"), 1000.0)
    p0 = json.loads((tmp_path / "p0.json").read_text())
    assert p0["reseed"]["job"] == sd["job"] and p0["angles"] != spark.genesis()["angles"]
    first = tick(tmp_path, 1000.0)
    ent = json.loads((d / "ticks.jsonl").read_text().splitlines()[0])
    assert ent["reseed"]["job"] == sd["job"] and ent["simulated"] is True and "SIMULATED" in first["label"]
    assert json.loads((d / "state.json").read_text())["reseeded_from"] == sd["job"]
    spark.plan(str(d), str(tmp_path / "p1.json"), 1060.0)
    assert "reseed" not in json.loads((tmp_path / "p1.json").read_text())  # used once only
    spark.verify_chain(str(d))


def _run_module():
    s = importlib.util.spec_from_file_location("spark_run", ROOT / "scripts/zeref_spark_run.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def test_reseed_hot_refresh_applies_a_reseed_merged_after_the_run_started(tmp_path):
    run = _run_module()
    good = (ROOT / "evidence/zeref-spark-latest/spark-seed.json").read_text()
    dest = tmp_path / "seed" / "spark-seed.json"
    d = tmp_path / "zeref"
    old = spark.RESEED_FILE
    spark.RESEED_FILE = tmp_path / "absent.json"  # a chain that is already running with no reseed file checked out
    try:
        for _ in range(3):
            tick(tmp_path, 1000.0)
    finally:
        spark.RESEED_FILE = old
    assert "reseeded_from" not in json.loads((d / "state.json").read_text())
    last = run.refresh_reseed(2000.0, -1e18, fetch=lambda u: good, dest=dest)
    assert last == 2000.0 and dest.read_text() == good
    # not before RESEED_REFRESH_S has passed
    assert run.refresh_reseed(2100.0, last, fetch=lambda u: (_ for _ in ()).throw(AssertionError("fetched too soon")), dest=dest) == last
    spark.RESEED_FILE = dest
    try:
        spark.plan(str(d), str(tmp_path / "p.json"), 2060.0)
        plan = json.loads((tmp_path / "p.json").read_text())
        assert plan["reseed"]["kind"] == "recorded-ibm-hardware" and plan["tick"] == 4
        (tmp_path / "r.json").write_text(json.dumps(receipt()))
        spark.apply(str(d), str(tmp_path / "p.json"), str(tmp_path / "r.json"), 2060.0)
        spark.plan(str(d), str(tmp_path / "p2.json"), 2120.0)
        assert "reseed" not in json.loads((tmp_path / "p2.json").read_text())  # still used once per IBM job
        spark.verify_chain(str(d))
    finally:
        spark.RESEED_FILE = old


def test_reseed_hot_refresh_rejects_bad_or_unreachable_sources_and_invents_nothing(tmp_path):
    run = _run_module()
    dest = tmp_path / "spark-seed.json"
    simulated = json.dumps({"source_class": "SIMULATED", "job": "x", "per_question_pair": {}})
    for body in (simulated, "not json", json.dumps({"source_class": "RECORDED_IBM_HARDWARE"})):
        run.refresh_reseed(5000.0, -1e18, fetch=lambda u, b=body: b, dest=dest)
        assert not dest.exists()
    def boom(u):
        raise OSError("offline")
    assert run.refresh_reseed(5000.0, -1e18, fetch=boom, dest=dest) == 5000.0 and not dest.exists()


def test_latest_pointer_is_the_newest_recorded_seed_and_each_job_is_used_once(tmp_path):
    latest = json.loads((ROOT / "evidence/zeref-spark-latest/spark-seed.json").read_text())
    bio = json.loads((ROOT / "evidence/zeref-bio-spark-001/spark-seed.json").read_text())
    s003 = json.loads((ROOT / "evidence/zeref-final-spark-003/spark-seed.json").read_text())
    s001 = json.loads((ROOT / "evidence/zeref-final-spark-001/spark-seed.json").read_text())
    assert latest == bio and latest["job"] == "dbffvhvgdj9s73bbj940" and latest["backend"] == "ibm_fez"
    assert latest["source_class"] == "RECORDED_IBM_HARDWARE" and latest["rounds"] == 8000
    assert len({latest["job"], s003["job"], s001["job"]}) == 3
    d = tmp_path / "zeref"
    old = spark.RESEED_FILE
    try:
        spark.RESEED_FILE = ROOT / "evidence/zeref-final-spark-001/spark-seed.json"
        tick(tmp_path, 1000.0)  # a chain that already used 001
        spark.RESEED_FILE = ROOT / "evidence/zeref-final-spark-003/spark-seed.json"
        spark.plan(str(d), str(tmp_path / "p0.json"), 1030.0)
        (tmp_path / "r0.json").write_text(json.dumps(receipt()))
        spark.apply(str(d), str(tmp_path / "p0.json"), str(tmp_path / "r0.json"), 1030.0)  # ...and 003
        spark.RESEED_FILE = ROOT / "evidence/zeref-spark-latest/spark-seed.json"
        spark.plan(str(d), str(tmp_path / "p1.json"), 1060.0)
        assert json.loads((tmp_path / "p1.json").read_text())["reseed"]["job"] == bio["job"]  # the bio run is new for this chain
        (tmp_path / "r.json").write_text(json.dumps(receipt()))
        spark.apply(str(d), str(tmp_path / "p1.json"), str(tmp_path / "r.json"), 1060.0)
        st = json.loads((d / "state.json").read_text())
        assert set(st["reseeded_jobs"]) == {s001["job"], s003["job"], bio["job"]}
        for jobs in (bio, s003, s001):  # none is ever applied again, even if the pointer moved back
            spark.RESEED_FILE = tmp_path / "x.json"
            (tmp_path / "x.json").write_text(json.dumps(jobs))
            spark.plan(str(d), str(tmp_path / "p2.json"), 1120.0)
            assert "reseed" not in json.loads((tmp_path / "p2.json").read_text())
        spark.verify_chain(str(d))
    finally:
        spark.RESEED_FILE = old


LOCAL_LABEL = "LOCAL SIMULATED (runner statevector, not Rigetti, not a QPU)"


def test_subscription_auth_error_is_the_only_fallback_trigger():
    assert spark.subscription_auth_error("ResourceExistsError: SubscriptionDisabled")
    assert spark.subscription_auth_error("ClientAuthenticationError: unauthorized")
    assert spark.subscription_auth_error("403 Forbidden")
    assert spark.subscription_auth_error("AZURE_QUANTUM_CONNECTION_STRING not available to this run")
    assert not spark.subscription_auth_error("boom")
    assert not spark.subscription_auth_error("emulator quota low; paused, no job submitted")
    assert not spark.subscription_auth_error("simulator result could not be parsed into 3-bit counts")
    assert not spark.subscription_auth_error("ResourceExistsError: container already exists")
    assert not spark.subscription_auth_error("")
    assert not spark.subscription_auth_error(None)


def test_zero_angles_stay_on_the_ground_state_and_a_pi_pulse_flips_the_chain():
    assert spark.local_counts([0.0, 0.0, 0.0], 256, tick=1, prior_hash="x") == {"000": 256}
    assert spark.local_counts([math.pi, 0.0, 0.0], 16, tick=1, prior_hash="x") == {"111": 16}


def test_local_sampling_is_deterministic_from_tick_and_prior_chain_hash():
    angles = [0.4, 0.5, 0.6]
    again = spark.local_counts(angles, 256, tick=3, prior_hash="abc")
    assert spark.local_counts(angles, 256, tick=3, prior_hash="abc") == again
    assert spark.local_counts(angles, 256, tick=4, prior_hash="abc") != again
    assert spark.local_counts(angles, 256, tick=3, prior_hash="abd") != again
    assert sum(again.values()) == 256
    assert all(len(k) == 3 and set(k) <= {"0", "1"} for k in again)
    text = (ROOT / "scripts/zeref_spark_loop.py").read_text()
    assert "import random" not in text and "random." not in text


def _auth_tick(tmp_path, now, error="ResourceExistsError: SubscriptionDisabled"):
    d = tmp_path / "zeref"
    spark.plan(str(d), str(tmp_path / "p.json"), now)
    auth = {"ok": False, "target": spark.TARGET, "error": error}
    (tmp_path / "r.json").write_text(json.dumps(auth))
    spark.apply(str(d), str(tmp_path / "p.json"), str(tmp_path / "r.json"), now)
    return spark.maybe_local_fallback(str(d), str(tmp_path / "p.json"), auth, now)


def test_fallback_fires_only_on_subscription_auth_and_stays_off_the_rigetti_chain(tmp_path):
    first = tick(tmp_path, 1000.0)
    d = tmp_path / "zeref"
    timeout = {"ok": False, "target": spark.TARGET, "error": "RuntimeError: timeout"}
    spark.plan(str(d), str(tmp_path / "p.json"), 1060.0)
    (tmp_path / "r.json").write_text(json.dumps(timeout))
    spark.apply(str(d), str(tmp_path / "p.json"), str(tmp_path / "r.json"), 1060.0)
    assert spark.maybe_local_fallback(str(d), str(tmp_path / "p.json"), timeout, 1060.0) is None
    assert not (d / "local-sim").exists()
    prior = json.loads((d / "latest.json").read_text())["hash"]
    local = _auth_tick(tmp_path, 1120.0)
    assert local["backend"] == "local-sim" and local["label"] == LOCAL_LABEL
    assert local["growth_source"]["backend"] == "local-sim"
    assert local["growth_source"]["kind"] == "local-sim"
    assert local["growth_source"]["target"] == "local-sim"
    assert local["shots"] == spark.SHOTS and sum(local["counts"].values()) == spark.SHOTS
    assert local["sample_seed"]["rigetti_tick"] == 3
    assert local["sample_seed"]["prior_chain_hash"] == prior
    assert prior != first["hash"]
    rigetti = (d / "ticks.jsonl").read_text()
    assert "local-sim" not in rigetti and "LOCAL SIMULATED" not in rigetti
    latest = json.loads((d / "latest.json").read_text())
    assert latest["status"] == "failed" and latest["counts"] is None
    assert latest["label"].startswith("Rigetti SIMULATED")
    assert latest["last_ok"]["tick"] == 1
    stored = json.loads((d / "local-sim" / "latest.json").read_text())
    assert stored["backend"] == "local-sim" and stored["label"] == LOCAL_LABEL
    assert stored["last_ok"]["tick"] == local["tick"]
    assert json.loads((d / "local-sim" / "ticks.jsonl").read_text().splitlines()[-1])["hash"] == local["hash"]
    spark.verify_local_chain(str(d))
    spark.verify_chain(str(d))
    again = spark.maybe_local_fallback(str(d), str(tmp_path / "p.json"), {"ok": False, "error": "SubscriptionDisabled"}, 1120.0)
    assert again["hash"] == local["hash"]
    assert len((d / "local-sim" / "ticks.jsonl").read_text().splitlines()) == 1


def test_azure_success_appends_no_local_tick(tmp_path):
    tick(tmp_path, 1000.0)
    _auth_tick(tmp_path, 1060.0)
    d = tmp_path / "zeref"
    before = (d / "local-sim" / "ticks.jsonl").read_text()
    ok = tick(tmp_path, 1120.0)
    assert ok["status"] == "ok" and ok["label"].startswith("Rigetti SIMULATED")
    assert spark.maybe_local_fallback(str(d), str(tmp_path / "p.json"), receipt(), 1120.0) is None
    assert (d / "local-sim" / "ticks.jsonl").read_text() == before


def test_training_loader_skips_local_sim_rows(tmp_path):
    from beastbox.spark_feed import load_ticks

    rig = {"beast_id": "bb-deada969", "simulated": True, "status": "ok", "tick": 1, "at_epoch": 1.0,
           "growth_source": {"target": "rigetti.sim.qvm", "counts": COUNTS, "shots": 256, "job_id": "j"}}
    loc = {"beast_id": "bb-deada969", "simulated": True, "status": "ok", "tick": 2, "at_epoch": 2.0,
           "backend": "local-sim", "label": LOCAL_LABEL,
           "growth_source": {"kind": "local-sim", "backend": "local-sim", "target": "local-sim",
                             "counts": COUNTS, "shots": 256}}
    path = tmp_path / "ticks.jsonl"
    path.write_text(json.dumps(rig) + "\n" + json.dumps(loc) + "\n")
    assert [row["tick"] for row in load_ticks(str(path))] == [1]


def test_runner_calls_the_fallback_after_the_azure_receipt():
    run = (ROOT / "scripts/zeref_spark_run.py").read_text()
    assert run.index("spark.apply(") < run.index("maybe_local_fallback")
    assert "import random" not in run


def test_old_pointer_behavior_stays_reachable_by_pointing_the_file_at_an_older_seed(tmp_path):
    s003 = json.loads((ROOT / "evidence/zeref-final-spark-003/spark-seed.json").read_text())
    old = spark.RESEED_FILE
    try:
        spark.RESEED_FILE = ROOT / "evidence/zeref-final-spark-003/spark-seed.json"
        spark.plan(str(tmp_path / "zeref"), str(tmp_path / "p.json"), 1000.0)
        assert json.loads((tmp_path / "p.json").read_text())["reseed"]["job"] == s003["job"]
    finally:
        spark.RESEED_FILE = old



def test_azure_subscription_rejection_opens_circuit_and_uses_local_sim_only(tmp_path):
    runner = _run_module()
    data = tmp_path / "clone" / "zeref"
    data.mkdir(parents=True)
    calls = []

    def rejected(plan_path, receipt_path):
        calls.append("submitted")
        Path(receipt_path).write_text(json.dumps({
            "ok": False,
            "target": spark.TARGET,
            "error": "ResourceExistsError: (SubscriptionDisabled) subscription is read-only",
        }))

    first = runner.run_tick(data, tmp_path / "p1.json", tmp_path / "r1.json", 1000.0,
                            qvm_main=rejected)
    assert first["ok"] is False
    assert calls == ["submitted"]
    breaker = json.loads((data / "azure-circuit-breaker.json").read_text())
    assert breaker["schema"] == runner.CIRCUIT_SCHEMA
    assert breaker["reason"] == "subscription_or_auth_rejected"
    assert (data / "local-sim" / "ticks.jsonl").exists()

    def must_not_submit(plan_path, receipt_path):
        raise AssertionError("Azure must stay paused while the circuit breaker is active")

    second = runner.run_tick(data, tmp_path / "p2.json", tmp_path / "r2.json", 1060.0,
                             qvm_main=must_not_submit)
    assert second["circuit_breaker"] == "active"
    assert second["ok"] is False
    assert len((data / "local-sim" / "ticks.jsonl").read_text().splitlines()) == 2
    spark.verify_chain(str(data))
    spark.verify_local_chain(str(data))


def test_azure_circuit_breaker_requires_explicit_retry_and_can_recover(tmp_path):
    runner = _run_module()
    data = tmp_path / "clone" / "zeref"
    data.mkdir(parents=True)
    (data / "azure-circuit-breaker.json").write_text(json.dumps({
        "schema": runner.CIRCUIT_SCHEMA,
        "target": spark.TARGET,
        "reason": "subscription_or_auth_rejected",
        "blocked_at_epoch": 1000.0,
    }))
    assert runner.read_azure_circuit_breaker(data) is not None
    runner.clear_azure_circuit_breaker(data)
    assert runner.read_azure_circuit_breaker(data) is None

    calls = []
    def accepted(plan_path, receipt_path):
        calls.append("submitted")
        Path(receipt_path).write_text(json.dumps({
            "ok": True,
            "target": spark.TARGET,
            "job_id": "free-qvm-test-job",
            "shots": 256,
            "counts": COUNTS,
        }))
    receipt = runner.run_tick(data, tmp_path / "p.json", tmp_path / "r.json", 1000.0,
                              qvm_main=accepted)
    assert receipt["ok"] is True
    assert calls == ["submitted"]
    assert runner.read_azure_circuit_breaker(data) is None
    assert json.loads((data / "latest.json").read_text())["status"] == "ok"


def test_transient_azure_failure_does_not_open_subscription_circuit(tmp_path):
    runner = _run_module()
    data = tmp_path / "clone" / "zeref"
    data.mkdir(parents=True)
    def transient(plan_path, receipt_path):
        Path(receipt_path).write_text(json.dumps({
            "ok": False, "target": spark.TARGET, "error": "RuntimeError: temporary timeout"
        }))
    runner.run_tick(data, tmp_path / "p.json", tmp_path / "r.json", 1000.0,
                    qvm_main=transient)
    assert runner.read_azure_circuit_breaker(data) is None


def test_segment_rotation_archives_never_deletes_and_chain_continues(tmp_path, monkeypatch):
    # 2026-12-19: ticks.jsonl hit 104,856,408 bytes, 1,192 under the GitHub
    # 100 MiB push limit, and the chain stalled at tick 78798. Rotation must
    # archive the full segment, keep every tick, and continue the hash chain.
    monkeypatch.setattr(spark, "SEGMENT_MAX_BYTES", 4096)
    for i in range(12):
        tick(tmp_path, 1000.0 + 60 * i)
    d = tmp_path / "zeref"
    archives = sorted(d.glob("ticks-??????.jsonl"))
    assert archives, "expected at least one archived segment"
    total = 0
    prev = None
    for path in archives + [d / "ticks.jsonl"]:
        assert path.stat().st_size <= 4096 + 2048  # one entry may cross alone
        for line in path.read_text().splitlines():
            entry = json.loads(line)
            assert entry["tick"] == total + 1
            assert entry["prev_hash"] == prev
            prev = entry["hash"]
            total += 1
    assert total == 12  # nothing deleted, nothing duplicated
    manifest = json.loads((d / "segments.json").read_text())
    assert [row["name"] for row in manifest["segments"]] == [p.name for p in archives]
    assert manifest["segments"][-1]["last_hash"] is not None
    spark.verify_chain(str(d))  # bounded verify anchored on the archive
    latest = tick(tmp_path, 1000.0 + 60 * 12)
    assert latest["tick"] == 13
    spark.verify_chain(str(d))


def test_segment_rotation_tamper_in_active_segment_still_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(spark, "SEGMENT_MAX_BYTES", 2048)
    for i in range(6):
        tick(tmp_path, 2000.0 + 60 * i)
    d = tmp_path / "zeref"
    assert sorted(d.glob("ticks-??????.jsonl"))
    lines = (d / "ticks.jsonl").read_text().splitlines()
    entry = json.loads(lines[-1])
    entry["status"] = "tampered"
    lines[-1] = json.dumps(entry)
    (d / "ticks.jsonl").write_text("\n".join(lines) + "\n")
    with pytest.raises(SystemExit):
        spark.verify_chain(str(d))


def test_producer_direct_signal_real_tick_hash_and_failure_expiry(tmp_path):
    from beastbox.spark_feed import load_ticks, fresh_spark_block
    for i in range(52):
        tick(tmp_path, 1000.0 + 60*i)
    d = tmp_path / "zeref"
    state = json.loads((d / "state.json").read_text())
    direct = json.loads((d / "cond62-spark.json").read_text())
    latest = json.loads((d / "latest.json").read_text())
    assert latest["cond62_spark"] == direct
    assert latest["tick"] == direct["source_head_tick"]
    assert latest["hash"] == direct["source_head_sha256"]
    expected = fresh_spark_block(now=4060.0, ticks=load_ticks(str(d / "ticks.jsonl"), 600))
    assert direct["vector36"] == expected["vector36"]
    assert direct["mask36"] == expected["mask36"] == [True]*36
    assert direct["source_head_sha256"] == state["last_hash"]
    assert direct["source_head_tick"] == direct["tick"] == 52
    assert direct["source_tick_sha256"] == state["last_hash"]
    assert len(direct["source_tail_sha256"]) == 64
    assert direct["source_tail_rows"] == 52
    bad = tick(tmp_path, 4060.0 + 181, receipt(ok=False))
    stale = json.loads((d / "cond62-spark.json").read_text())
    assert json.loads((d / "latest.json").read_text())["cond62_spark"] == stale
    assert stale["tick"] == 52 and stale["source_head_tick"] == bad["tick"]
    assert stale["presence"] == "STALE"
    assert stale["vector36"] == [0.0]*36 and stale["mask36"] == [False]*36
    assert stale["source_tick_sha256"] == direct["source_tick_sha256"]


def test_direct_pointer_never_rounds_a_tick_into_the_future(tmp_path):
    # Observed producer tick 90665: the rounded tick timestamp was
    # 0.045675 s ahead of its pointer generated_at_epoch, so the deployed
    # Pages reader rejected the otherwise fresh 36/36 direct block.
    for i in range(51):
        tick(tmp_path, 1000.0 + 60*i)
    d = tmp_path / "zeref"
    prior = (d / "ticks.jsonl").read_bytes()
    now = 4060.075
    latest = tick(tmp_path, now)
    direct = latest["cond62_spark"]
    assert latest["at_epoch"] == latest["last_ok"]["at_epoch"] == now
    assert direct["tick_at_epoch"] == direct["generated_at_epoch"] == now
    assert direct["tick_age_seconds"] == 0.0
    assert direct["mask36"] == [True] * 36
    assert direct["source_head_sha256"] == direct["source_tick_sha256"] == latest["hash"]
    assert (d / "ticks.jsonl").read_bytes().startswith(prior)
    spark.verify_chain(str(d))
