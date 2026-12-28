#!/usr/bin/env python3
"""Zeref (bb-deada969) continuous Rigetti SIMULATED spark loop.

Separate from the bb-7f9c2a03 display diary loop (never reads or writes it). Each tick runs ONE small
circuit on the free Azure Quantum Rigetti simulator (rigetti.sim.qvm, SIMULATED, never a QPU). The circuit
angles of tick N+1 are computed from the counts of tick N, so every tick continues from the last spark.
Tick 0 is seeded from Zeref's own recorded IBM hardware spark (job db4q484vf2bc73cuuuag, ibm_fez); no game
stats or provenance are invented (his display profile bb-7f9c2a03 is not used).

    zeref_spark_loop.py genesis DIR
    zeref_spark_loop.py plan DIR PLAN_JSON [--now EPOCH]
    zeref_spark_loop.py apply DIR PLAN_JSON RECEIPT_JSON [--now EPOCH]   (append one hash-chained entry)

Honesty rules: counts are never invented (a failed job writes a failed entry and the spark is carried
unchanged); lateness is recorded (since_previous_s / late / late_by_s); entries are append-only.
A subscription or auth rejection may sample the same circuit on the runner. That result is labeled
LOCAL SIMULATED and appended only under local-sim/. It is not a Rigetti count, not a QPU count, and
it is not written into the Rigetti chain, IBM history, the heart seed, genesis, or creature identity.
"""
import hashlib, json, math, os, re, sys, time
from pathlib import Path

BEAST_ID = "bb-deada969"
SCHEMA = "zeref-spark-tick/v1"
TARGET = "rigetti.sim.qvm"
SHOTS = 256
LABEL = "Rigetti SIMULATED (Azure Quantum rigetti.sim.qvm, not a QPU)"
LOCAL_BACKEND = "local-sim"
LOCAL_LABEL = "LOCAL SIMULATED (runner statevector, not Rigetti, not a QPU)"
LOCAL_SCHEMA = "zeref-spark-local-tick/v1"
# Subscription and credential failures only. A bare ResourceExistsError, a timeout, or a low
# emulator quota is not this list: those still record a failed Rigetti tick and invent nothing.
_AUTH_MARKERS = (
    "subscriptiondisabled", "subscription disabled", "subscriptionnotfound",
    "authorizationfailed", "authenticationfailed", "authenticationerror",
    "clientauthenticationerror", "credentialunavailable",
    "unauthorized", "not authorized", "forbidden",
    "status code 401", "status code 403", "http 401", "http 403", " 401", " 403",
    "azure_quantum_connection_string not available",
)
INTERVAL_S = int(os.environ.get("ZEREF_SPARK_INTERVAL_S", "60"))
# Segment rotation (2026-12-19): ticks.jsonl reached 104,856,408 bytes on the
# zeref-spark data branch, 1,192 bytes under GitHub's 100 MiB per-file push
# limit, so the next tick could not land and the chain stalled at tick 78798.
# The active segment rotates to ticks-NNNNNN.jsonl (archived, never deleted)
# before it would cross this bound; the hash chain continues across segments
# through prev_hash, and verification reads only the active segment anchored
# on the last archived entry. Unbounded total, bounded resident.
SEGMENT_MAX_BYTES = int(os.environ.get("ZEREF_SPARK_SEGMENT_MAX_BYTES", str(32 * 1024 * 1024)))
LATE_FACTOR = 1.5
# Recorded IBM hardware spark of bb-deada969 (public/spark/ibm-zeref-heart-sound-20261010.json).
IBM_SEED = {
    "kind": "recorded-ibm-hardware", "backend": "ibm_fez", "job": "db4q484vf2bc73cuuuag",
    "counts_digest_sha256": "e0565f6879b9ac8016fb1dfc660c62962c3bdf38ae675fff23114c9cc05b12e6",
    "bell-xx": {"00": 2023, "01": 76, "10": 108, "11": 1889},
    "bell-zz": {"00": 1960, "01": 110, "10": 193, "11": 1833},
}
SEED_NOTE = ("Zeref's own cosmos loop was blocked on game stats and a provenance seed the owner never supplied. "
             "Seeded from his recorded IBM spark instead; no stats were invented and bb-7f9c2a03 is not used.")
LO, HI = 0.05 * math.pi, 0.95 * math.pi
# 2026-10-25 final spark 001: a newer RECORDED IBM hardware spark (ibm_kingston). When this file exists and the chain has not used it
# yet, the next tick's angles are moved once by its measured win rates (deterministic, no random), then the loop continues as usual.
# 2026-10-25: the path is now a LATEST pointer (evidence/zeref-spark-latest/spark-seed.json is a copy of the newest recorded seed, written by
# scripts/spark_evidence.py). Each IBM job is applied once: the chain remembers every job it has used.
RESEED_FILE = Path(__file__).resolve().parents[1] / "evidence/zeref-spark-latest/spark-seed.json"


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"))


def sha(o):
    return hashlib.sha256((o if isinstance(o, str) else canon(o)).encode()).hexdigest()


def fold(x):
    """Reflect into [LO, HI] so the spark never collapses to a fixed point at an edge."""
    span = HI - LO
    y = (x - LO) % (2 * span)
    return LO + (y if y <= span else 2 * span - y)


def seed_angles():
    xx, zz = IBM_SEED["bell-xx"], IBM_SEED["bell-zz"]
    nxx, nzz = sum(xx.values()), sum(zz.values())
    th0 = math.pi * xx["11"] / nxx
    th1 = math.pi * zz["11"] / nzz
    th2 = math.pi * (xx["01"] + xx["10"] + zz["01"] + zz["10"]) / (nxx + nzz) * 8  # error fraction, scaled into range
    return [round(fold(v), 6) for v in (th0, th1, th2)]


def features(counts, shots):
    keys = list(counts)
    if not keys or any(len(k) != 3 or set(k) - {"0", "1"} for k in keys) or sum(counts.values()) != shots:
        raise ValueError("invalid simulator counts")
    p = [sum(v for k, v in counts.items() if k[i] == "1") / shots for i in range(3)]
    odd = sum(v for k, v in counts.items() if k.count("1") % 2) / shots
    ent = -sum((v / shots) * math.log2(v / shots) for v in counts.values() if v) / 3
    return {"p0": p[0], "p1": p[1], "p2": p[2], "odd": odd, "entropy": ent}


def next_angles(angles, f, parent_counts_sha):
    """Deterministic continuation: previous angles move by the measured deviations (plus a digest nudge)."""
    nudge = (int(parent_counts_sha[:8], 16) / 0xFFFFFFFF - 0.5) * 0.02
    th = [angles[0] + math.pi * 0.5 * (f["p0"] - 0.5) + nudge,
          angles[1] + math.pi * 0.5 * (f["p1"] - 0.5) - nudge,
          angles[2] + math.pi * 0.5 * (f["p2"] - 0.5) + math.pi * 0.25 * (f["odd"] - 0.5)]
    return [round(fold(v), 6) for v in th]


def quil(a):
    return "\n".join(["DECLARE ro BIT[3]", f"RY({a[0]}) 0", f"RY({a[1]}) 1", f"RX({a[2]}) 2", "CNOT 0 1", "CNOT 1 2",
                      "MEASURE 0 ro[0]", "MEASURE 1 ro[1]", "MEASURE 2 ro[2]"]) + "\n"


def genesis():
    return {"schema": "zeref-spark-state/v1", "beast_id": BEAST_ID, "tick": 0, "last_hash": None,
            "angles": seed_angles(), "last_counts_sha256": None, "last_ok_at": None, "last_at": None,
            "consecutive_failures": 0, "seed": {**IBM_SEED, "note": SEED_NOTE, "seed_sha256": sha(IBM_SEED)},
            "label": LABEL}


def load(d):
    d = Path(d)
    sp = d / "state.json"
    return json.loads(sp.read_text()) if sp.exists() else genesis()

_SEGMENT_RE = re.compile(r"^ticks-(\d{6})\.jsonl$")


def _archive_segments(d):
    d = Path(d)
    if not d.exists():
        return []
    found = []
    for path in d.iterdir():
        m = _SEGMENT_RE.match(path.name)
        if m:
            found.append((int(m.group(1)), path))
    return [path for _, path in sorted(found)]


def _tail_entry(path):
    """Last JSON entry of a jsonl file, read from a bounded tail window."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return None
    window = 262144
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        while True:
            start = max(0, size - window)
            fh.seek(start)
            chunk = fh.read(size - start)
            lines = [ln for ln in chunk.split(b"\n") if ln.strip()]
            if lines and (start == 0 or len(lines) > 1):
                return json.loads(lines[-1])
            if start == 0:
                return None
            window *= 4


def _segment_anchor(d):
    """(tick, hash) of the last archived entry, or (0, None) before rotation."""
    archives = _archive_segments(d)
    if not archives:
        return 0, None
    tail = _tail_entry(archives[-1])
    if tail is None:
        raise SystemExit("archived spark segment is empty: " + archives[-1].name)
    return int(tail["tick"]), tail["hash"]


def _last_entry_any(d):
    tail = _tail_entry(Path(d) / "ticks.jsonl")
    if tail is not None:
        return tail
    archives = _archive_segments(d)
    return _tail_entry(archives[-1]) if archives else None


def _rotate_if_needed(d, incoming_bytes):
    """Archive the active segment before it crosses SEGMENT_MAX_BYTES.

    Archived segments are renamed, never deleted or rewritten. Returns the
    archive name, or None when no rotation was needed.
    """
    d = Path(d)
    active = d / "ticks.jsonl"
    if not active.exists():
        return None
    size = active.stat().st_size
    if size == 0 or size + incoming_bytes <= SEGMENT_MAX_BYTES:
        return None
    archives = _archive_segments(d)
    index = 1
    if archives:
        index = int(_SEGMENT_RE.match(archives[-1].name).group(1)) + 1
    name = f"ticks-{index:06d}.jsonl"
    tail = _tail_entry(active)
    active.rename(d / name)
    manifest_path = d / "segments.json"
    manifest = {"schema": "zeref-spark-segments/v1", "segments": []}
    if manifest_path.exists():
        try:
            loaded = json.loads(manifest_path.read_text())
            if isinstance(loaded, dict) and isinstance(loaded.get("segments"), list):
                manifest = loaded
        except ValueError:
            pass
    known = {row.get("name") for row in manifest["segments"] if isinstance(row, dict)}
    for path in _archive_segments(d):
        if path.name in known:
            continue
        seg_tail = tail if path.name == name else _tail_entry(path)
        manifest["segments"].append({
            "name": path.name, "bytes": path.stat().st_size,
            "last_tick": int(seg_tail["tick"]) if seg_tail else None,
            "last_hash": seg_tail["hash"] if seg_tail else None,
        })
    manifest["segments"].sort(key=lambda row: row["name"])
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    print(f"ZEREF_SPARK_SEGMENT_ROTATED {name} bytes={size}")
    return name


def _append_entry(d, entry):
    line = canon(entry) + "\n"
    _rotate_if_needed(d, len(line.encode()))
    with open(Path(d) / "ticks.jsonl", "a") as fh:
        fh.write(line)


def _verify_segmented(d, st, kind):
    anchor_tick, anchor_hash = _segment_anchor(d)
    prev, n = anchor_hash, anchor_tick
    lp = Path(d) / "ticks.jsonl"
    if lp.exists():
        with lp.open("r", encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                e = json.loads(line)
                body = {k: v for k, v in e.items() if k != "hash"}
                if kind == "local" and (e.get("backend") != LOCAL_BACKEND or e.get("label") != LOCAL_LABEL):
                    raise SystemExit("local chain entry is not labeled local-sim")
                if e["prev_hash"] != prev or sha(body) != e["hash"] or e["tick"] != n + 1:
                    raise SystemExit(f"{kind} spark chain invalid at tick {e.get('tick')}")
                prev, n = e["hash"], n + 1
    if st["tick"] != n or st["last_hash"] != prev:
        raise SystemExit("state.json does not match the tick log head")


def verify_chain(d):
    # Bounded resident: only the active segment is read, anchored on the
    # last archived entry. Archived segments stay on the branch for audit.
    _verify_segmented(d, load(d), "rigetti")


def reseed_for(st):
    """Return (angles, reseed_record) when an unused RECORDED IBM reseed exists, else (None, None)."""
    if not RESEED_FILE.exists():
        return None, None
    sd = json.loads(RESEED_FILE.read_text())
    used = set(st.get("reseeded_jobs") or []) | {st.get("reseeded_from")}
    if sd.get("source_class") != "RECORDED_IBM_HARDWARE" or sd.get("job") in used:
        return None, None
    w = {k: v["win_rate"] for k, v in sd["per_question_pair"].items()}
    a = st["angles"]
    th = [a[0] + 2 * math.pi * (w["x0y0"] - 0.75), a[1] + 2 * math.pi * (w["x0y1"] - 0.75),
          a[2] + 2 * math.pi * ((w["x1y0"] + w["x1y1"]) / 2 - 0.75)]
    rec = {"kind": "recorded-ibm-hardware", "backend": sd["backend"], "job": sd["job"], "win_rate": sd["win_rate"],
           "result_file_sha256": sd["result_file_sha256"], "from_angles": a, "label": "RECORDED IBM spark; ticks after it are Rigetti SIMULATED"}
    return [round(fold(v), 6) for v in th], rec


def plan(d, out, now):
    verify_chain(d)
    st = load(d)
    tick = st["tick"] + 1
    new_angles, reseed = reseed_for(st)
    if new_angles is not None:
        st = {**st, "angles": new_angles}
    q = quil(st["angles"])
    doc = {"schema": "zeref-spark-plan/v1", "beast_id": BEAST_ID, "tick": tick, "target": TARGET, "shots": SHOTS,
           "angles": st["angles"], "quil": q, "quil_sha256": sha(q), "cost_cap_usd": 0,
           "job_name": f"zeref-spark-tick-{tick}-{BEAST_ID}", "planned_at": now}
    if reseed:
        doc["reseed"] = reseed
    Path(out).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    print(f"ZEREF_SPARK_PLAN tick={tick} angles={st['angles']}")


def publish_cond62_spark(d, entry, now):
    """Single-writer public signal pointer alongside the matching spark tick.

    No new simulator job and no second writer. Only the last 600
    committed lines are resident, with a 2 MiB byte cap per segment.
    The exact trained producer, provenance and original clock are used.
    """
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from beastbox.spark_feed import parse_ticks, fresh_spark_block
    from beastbox.spark_signal import absent_signal, published_block
    d = Path(d)
    cap = 2 * 1024 * 1024
    files = [d / "ticks.jsonl", *reversed(_archive_segments(d))]
    lines = []
    try:
        for path in files:
            if len(lines) >= 600:
                break
            with path.open("rb") as stream:
                size = stream.seek(0, os.SEEK_END)
                start = max(0, size-cap)
                stream.seek(start)
                raw = stream.read(cap)
            if start:
                raw = raw.split(b"\n", 1)[1] if b"\n" in raw else b""
            lines = (raw.splitlines() + lines)[-600:]
        rows = parse_ticks(b"\n".join(lines).decode("utf-8"), 600)
        block = fresh_spark_block(now=now, ticks=rows)
        last_good = rows[-1] if rows else {}
        # Every contributing row is hash-checked, even across rotation.
        if any(row.get("hash") != sha({k:v for k,v in row.items() if k!="hash"})
               for row in rows):
            raise ValueError("spark signal input hash mismatch")
        block.update(source="rigetti_producer_direct", source_head_tick=entry["tick"],
                     source_head_sha256=entry["hash"],
                     source_tick_sha256=last_good.get("hash"),
                     source_tail_sha256=sha([row["hash"] for row in rows]),
                     source_tail_rows=len(rows))
    except (OSError, ValueError, KeyError, TypeError):
        block = published_block(absent_signal("INVALID", "producer tail could not be verified"))
        block.update(source="rigetti_producer_direct", source_head_tick=entry["tick"],
                     source_head_sha256=entry["hash"], source_tick_sha256=None,
                     source_tail_sha256=None, source_tail_rows=0)
    tmp = d / "cond62-spark.json.tmp"
    tmp.write_text(json.dumps(block, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(d / "cond62-spark.json")
    return block


def apply(d, plan_path, receipt_path, now):
    verify_chain(d)
    d = Path(d)
    d.mkdir(parents=True, exist_ok=True)
    st = load(d)
    pl = json.loads(Path(plan_path).read_text())
    rc = json.loads(Path(receipt_path).read_text())
    if pl["tick"] != st["tick"] + 1 or pl["beast_id"] != BEAST_ID:
        raise SystemExit("plan does not match the next tick")
    ok = bool(rc.get("ok")) and rc.get("target") == TARGET and rc.get("job_id") and rc.get("counts") is not None
    f = None
    if ok:
        try:
            f = features(rc["counts"], int(rc["shots"]))
        except ValueError:
            ok = False
    since = None if st["last_at"] is None else round(now - st["last_at"], 1)
    late_by = None if since is None else max(0.0, round(since - LATE_FACTOR * INTERVAL_S, 1))
    # Retain the actual producer epoch, including fractional seconds.
    # Rounding to tenths can put the hash-chained tick ahead of its
    # direct pointer's generated_at_epoch, making fresh Spark unavailable
    # to the strict Pages reader. Existing committed ticks stay untouched.
    entry = {"schema": SCHEMA, "beast_id": BEAST_ID, "tick": pl["tick"],
             "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "at_epoch": float(now),
             "simulated": True, "label": LABEL, "interval_target_s": INTERVAL_S,
             "since_previous_s": since, "late": bool(late_by), "late_by_s": late_by,
             "continues_from": {"tick": st["tick"], "hash": st["last_hash"], "counts_sha256": st["last_counts_sha256"],
                                "seed": None if st["tick"] else "recorded-ibm-ibm_fez-db4q484vf2bc73cuuuag"},
             "seed_note": SEED_NOTE if st["tick"] == 0 else None,
             "angles": pl["angles"], "quil_sha256": pl["quil_sha256"], "prev_hash": st["last_hash"]}
    if pl.get("reseed"):
        entry["reseed"] = pl["reseed"]
        st["reseeded_from"] = pl["reseed"]["job"]
        st["reseeded_jobs"] = sorted(set(st.get("reseeded_jobs") or []) | {pl["reseed"]["job"]})
    if ok:
        counts = {k: int(rc["counts"][k]) for k in sorted(rc["counts"])}
        entry["status"] = "ok"
        entry["growth_source"] = {"kind": "rigetti-qvm-simulated", "simulated": True, "provider": "azure-quantum/rigetti",
                                  "target": TARGET, "job_id": str(rc["job_id"]), "job_name": pl["job_name"],
                                  "shots": int(rc["shots"]), "counts": counts, "counts_sha256": sha(counts),
                                  "seconds": rc.get("seconds"), "features": f}
        angles = next_angles(pl["angles"], f, entry["growth_source"]["counts_sha256"])
        st.update(angles=angles, last_counts_sha256=entry["growth_source"]["counts_sha256"], last_ok_at=now, consecutive_failures=0)
        st["last_ok"] = {"tick": entry["tick"], "at_epoch": entry["at_epoch"], "job_id": str(rc["job_id"]), "shots": int(rc["shots"]),
                         "counts": counts, "counts_sha256": entry["growth_source"]["counts_sha256"]}
        entry["next_angles"] = angles
    else:
        entry["status"] = "failed"
        entry["growth_source"] = {"kind": "none", "simulated": False, "target": TARGET, "job_id": rc.get("job_id"),
                                  "error": str(rc.get("error") or "no simulator result")[:240]}
        st["consecutive_failures"] += 1  # spark carried unchanged; no counts invented
        entry["next_angles"] = st["angles"]
    q = [x for x in (rc.get("quotas") or []) if x.get("dimension") == "emulator_hours"]
    if q:
        entry["emulator_hours"] = {k: q[0].get(k) for k in ("limit", "utilization", "holds", "period")}
    entry["hash"] = sha(entry)
    _append_entry(d, entry)
    st.update(tick=entry["tick"], last_hash=entry["hash"], last_at=now)
    (d / "state.json").write_text(json.dumps(st, indent=1, sort_keys=True) + "\n")
    latest = {"schema": "zeref-spark-latest/v1", "beast_id": BEAST_ID, "tick": entry["tick"], "at": entry["at"],
              "at_epoch": entry["at_epoch"], "status": entry["status"], "simulated": True, "label": LABEL,
              "late": entry["late"], "late_by_s": entry["late_by_s"], "since_previous_s": since,
              "interval_target_s": INTERVAL_S, "last_ok_at_epoch": st["last_ok_at"],
              "consecutive_failures": st["consecutive_failures"], "hash": entry["hash"],
              "last_ok": st.get("last_ok"), "target": TARGET, "job_id": entry["growth_source"].get("job_id"),
              "shots": entry["growth_source"].get("shots"), "counts": entry["growth_source"].get("counts"),
              "counts_sha256": entry["growth_source"].get("counts_sha256"), "continues_from": entry["continues_from"]}
    (d / "latest.json").write_text(json.dumps(latest, indent=1, sort_keys=True) + "\n")
    try:
        signal = publish_cond62_spark(d, entry, now)
        # Advertise the same small pointer inside the already-existing
        # latest.json. Older producers omit it, so browsers can stay on
        # the honest carrier without probing a missing file (404).
        latest["cond62_spark"] = signal
        latest_tmp = d / "latest.json.tmp"
        latest_tmp.write_text(json.dumps(latest, indent=1, sort_keys=True) + "\n")
        latest_tmp.replace(d / "latest.json")
        print("ZEREF_SPARK_DIRECT=" + json.dumps({
            "tick": signal.get("tick"), "head": entry["tick"],
            "mask": sum(signal.get("mask36", [])), "source": signal.get("source"),
            "age": signal.get("tick_age_seconds")}, sort_keys=True))
    except Exception as exc:
        # Optional transport must never stop or fake the original tick.
        (d / "cond62-spark.json").unlink(missing_ok=True)
        (d / "cond62-spark.json.tmp").unlink(missing_ok=True)
        (d / "latest.json.tmp").unlink(missing_ok=True)
        print("ZEREF_SPARK_DIRECT_UNAVAILABLE=" + type(exc).__name__)
    print("ZEREF_SPARK_TICK=" + json.dumps({k: latest[k] for k in ("tick", "status", "late", "late_by_s", "since_previous_s")}))


def subscription_auth_error(error):
    text = str(error or "").lower()
    return any(marker in text for marker in _AUTH_MARKERS)


def _apply_1q(state, qubit, mat):
    out = [0j] * 8
    bit = 1 << qubit
    for i in range(8):
        if i & bit:
            continue
        i1 = i | bit
        a, b = state[i], state[i1]
        out[i] = mat[0][0] * a + mat[0][1] * b
        out[i1] = mat[1][0] * a + mat[1][1] * b
    return out


def _cnot(state, control, target):
    out = [0j] * 8
    cbit, tbit = 1 << control, 1 << target
    for i, amp in enumerate(state):
        out[i ^ tbit if i & cbit else i] = amp
    return out


def _ry(theta):
    c, s = math.cos(theta / 2.0), math.sin(theta / 2.0)
    return ((c, -s), (s, c))


def _rx(theta):
    c, s = math.cos(theta / 2.0), math.sin(theta / 2.0)
    return ((c, -1j * s), (-1j * s, c))


def local_counts(angles, shots, tick, prior_hash):
    """Same 3-qubit quil, sampled on the runner. Seed is tick plus the prior Rigetti chain hash."""
    shots = int(shots)
    if shots <= 0 or len(angles) != 3:
        raise ValueError("local sampler needs 3 angles and a positive shot count")
    state = [0j] * 8
    state[0] = 1 + 0j
    state = _apply_1q(state, 0, _ry(float(angles[0])))
    state = _apply_1q(state, 1, _ry(float(angles[1])))
    state = _apply_1q(state, 2, _rx(float(angles[2])))
    state = _cnot(state, 0, 1)
    state = _cnot(state, 1, 2)
    probs = [abs(a) ** 2 for a in state]
    total = sum(probs)
    if total <= 0:
        raise ValueError("statevector norm vanished")
    probs = [p / total for p in probs]
    counts = {}
    seed = f"{int(tick)}:{prior_hash or ''}"
    for shot in range(shots):
        digest = hashlib.sha256(f"{seed}:{shot}".encode()).digest()
        u = int.from_bytes(digest[:8], "big") / 2**64
        acc = 0.0
        choice = 7
        for i, p in enumerate(probs):
            acc += p
            if u < acc:
                choice = i
                break
        bits = f"{choice & 1}{(choice >> 1) & 1}{(choice >> 2) & 1}"
        counts[bits] = counts.get(bits, 0) + 1
    return dict(sorted((k, v) for k, v in counts.items() if v))


def local_root(d):
    return Path(d) / "local-sim"


def load_local(d):
    sp = local_root(d) / "state.json"
    if sp.exists():
        return json.loads(sp.read_text())
    return {"schema": "zeref-spark-local-state/v1", "beast_id": BEAST_ID, "tick": 0, "last_hash": None,
            "backend": LOCAL_BACKEND, "label": LOCAL_LABEL, "last_rigetti_tick": None}


def verify_local_chain(d):
    _verify_segmented(local_root(d), load_local(d), "local")

def apply_local(d, plan_path, now):
    """Append one local-sim tick beside the Rigetti chain. Does not write the Rigetti files."""
    d = Path(d)
    pl = json.loads(Path(plan_path).read_text())
    rig = _last_entry_any(d)
    if rig is None:
        raise SystemExit("local fallback follows a failed Rigetti tick only")
    if rig.get("tick") != pl["tick"] or rig.get("status") != "failed" or rig.get("beast_id") != BEAST_ID:
        raise SystemExit("local fallback follows a failed Rigetti tick only")
    if pl.get("shots") != SHOTS or pl.get("beast_id") != BEAST_ID:
        raise SystemExit("local fallback refuses a plan that is not this spark")
    prior = rig["continues_from"]["hash"] or ""
    root = local_root(d)
    root.mkdir(parents=True, exist_ok=True)
    if (root / "ticks.jsonl").exists():
        verify_local_chain(d)
    st = load_local(d)
    if st.get("last_rigetti_tick") == pl["tick"] and (root / "latest.json").exists():
        return _last_entry_any(root)
    counts = local_counts(pl["angles"], pl["shots"], pl["tick"], prior)
    feat = features(counts, int(pl["shots"]))
    entry = {"schema": LOCAL_SCHEMA, "beast_id": BEAST_ID, "tick": st["tick"] + 1,
             "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "at_epoch": round(now, 1),
             "backend": LOCAL_BACKEND, "label": LOCAL_LABEL, "simulated": True, "status": "ok",
             "not_rigetti": True, "not_qpu": True, "not_ibm": True,
             "angles": pl["angles"], "quil_sha256": pl["quil_sha256"],
             "shots": int(pl["shots"]), "counts": counts, "counts_sha256": sha(counts),
             "sample_seed": {"rigetti_tick": pl["tick"], "prior_chain_hash": prior},
             "growth_source": {"kind": LOCAL_BACKEND, "backend": LOCAL_BACKEND, "label": LOCAL_LABEL,
                               "simulated": True, "provider": "runner-statevector", "target": LOCAL_BACKEND,
                               "shots": int(pl["shots"]), "counts": counts, "counts_sha256": sha(counts),
                               "features": feat},
             "prev_hash": st["last_hash"]}
    entry["hash"] = sha(entry)
    _append_entry(root, entry)
    st.update(tick=entry["tick"], last_hash=entry["hash"], last_rigetti_tick=pl["tick"], last_ok_at=now)
    (root / "state.json").write_text(json.dumps(st, indent=1, sort_keys=True) + "\n")
    latest = {"schema": "zeref-spark-local-latest/v1", "beast_id": BEAST_ID, "tick": entry["tick"],
              "at": entry["at"], "at_epoch": entry["at_epoch"], "status": "ok", "simulated": True,
              "backend": LOCAL_BACKEND, "label": LOCAL_LABEL, "shots": entry["shots"],
              "counts": counts, "counts_sha256": entry["counts_sha256"], "hash": entry["hash"],
              "rigetti_tick": pl["tick"], "prior_chain_hash": prior,
              "last_ok": {"tick": entry["tick"], "at_epoch": entry["at_epoch"], "shots": entry["shots"],
                          "counts": counts, "counts_sha256": entry["counts_sha256"]}}
    (root / "latest.json").write_text(json.dumps(latest, indent=1, sort_keys=True) + "\n")
    print("ZEREF_SPARK_LOCAL_TICK=" + json.dumps(
        {k: latest[k] for k in ("tick", "backend", "rigetti_tick", "counts_sha256")}, sort_keys=True))
    return entry


def maybe_local_fallback(d, plan_path, receipt, now):
    if not isinstance(receipt, dict) or receipt.get("ok") or not subscription_auth_error(receipt.get("error")):
        return None
    return apply_local(d, plan_path, now)


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = lambda k, default: float(a[a.index(k) + 1]) if k in a else default
    cmd = a[0] if a else ""
    now = opt("--now", time.time())
    if cmd == "genesis":
        verify_chain(a[1]) if (Path(a[1]) / "ticks.jsonl").exists() else None
        print(json.dumps(genesis(), indent=1, sort_keys=True))
    elif cmd == "plan":
        plan(a[1], a[2], now)
    elif cmd == "apply":
        apply(a[1], a[2], a[3], now)
    else:
        sys.exit(__doc__)
