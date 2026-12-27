#!/usr/bin/env python3
"""Spark forever-runner: iterate F(N) = sin(P N + b_t) without end.

The deployed verification of the HER54 bound: coordinates must stay inside
[-1,1] for every step, at any gain. State is 54-dimensional (her 54), the
operator P is symmetric with spectral radius exactly 1.0 (the boundary),
start 0.5 * v along the leading eigendirection.

Bias re-seed (2026-12-21, Cory order "Find the issue and fix it, run it,
bring the beast up"): the original runner hardcoded b = 0. At rho(P) = 1
with b = 0 the only fixed point is N = 0 and the amplitude along the
leading direction decays like sqrt(5 / t), reaching max|N| = 7.04e-05 at
t = 756,090,000. The fix is a bounded time-varying bias b_t = c_e * v,
where v is the leading eigendirection and the scalar c_e is drawn per
epoch from the RECORDED quantum dice table (11,354,112 recorded shots,
table sha256 pinned below and verified at startup; label RECORDED, never
live). Epoch e covers EPOCH_STEPS steps from T0. The draw is the same
52-bit construction as world/recorded_dice.py draw_52: position from
sha256(seed + "|0"), 52 table bits MSB-first, u = value / 2**52,
c_e = C_MAX * (2u - 1), so |c_e| <= C_MAX and |b_i| <= C_MAX * max|v_i|.

Magnitude justification: at the rho = 1 boundary the fixed point
amplitude a along v obeys a + c approx (10 c) ** (1/3) for bias c * v
(because sum v_i**4 = 0.6, the cubic term is 0.1 (a + c)**3 = c).
C_MAX = 2e-4 therefore sustains norm roughly 0.05 to 0.13 (typical
|c| = 1e-4 gives norm about 0.10, max|N| about 0.087), about a thousand
times the decayed amplitude and well inside the sine bound: |N_i| <= 1
for any b, by construction of sin. Sign changes between epochs keep the
downstream injector blend from integrating one sign to saturation.
Rate limit: one recorded draw per EPOCH_STEPS steps, no larger kick.

Identity is preserved: t and N resume from state.json exactly as
before, no reset, no rekey, diary and identity chains untouched. The
re-seed receipt is append-only in reseed_receipts.jsonl beside this
file; every epoch draw is reproducible from the seed formula, the
pinned table sha, and the recorded offset logged at each checkpoint.

Checkpoints append to run.log every 10,000 steps. If the bound ever
breaks the runner logs FAIL and stops. State persists to state.json
each checkpoint so a restart resumes from the last checkpoint. The
checkpoint write is atomic (tmp file, fsync, os.replace) for both
state.json and state.json.bak, and startup loads the primary first,
then the .bak, accepting only len(N) == 54 with t >= 0, so a runner
killed mid-checkpoint can never truncate the only copy of t and N
(2026-12-21 incident: state.json truncated to 0 bytes). If the
dice table is missing or its sha does not match, the runner logs the
failure and runs with b = 0 rather than inventing a draw: it never
labels anything RECORDED that did not come from the verified table.
"""
import hashlib
import json
import math
import os
import random
from contextlib import contextmanager
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "run.log")
STATE = os.path.join(HERE, "state.json")
BIAS_CONFIG = os.path.join(HERE, "bias_config.json")
D = 54
CHECKPOINT = 10000

# RECORDED dice table (world/recorded_dice.py constants, PR #1034 table).
TABLE_BITS = 11354112
TABLE_BYTES = 1419264
TABLE_SHA256 = "fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3bac7bc317f910d5"
TABLE_LABEL = "RECORDED"


def build_operator(rho=1.0, seed=7):
    rng = random.Random(seed)
    # Leading eigenvector: decay kind, genuinely in l^2 (v_i ~ 2^-i).
    v = [2.0 ** (-i) for i in range(D)]
    nrm = math.sqrt(sum(x * x for x in v))
    v = [x / nrm for x in v]
    # Random symmetric matrix via A = Q diag Q^T, built from a random
    # orthogonal-ish basis: use Gram-Schmidt on random vectors with v first.
    cols = [v[:]]
    for _ in range(D - 1):
        w = [rng.gauss(0, 1) for _ in range(D)]
        for c in cols:
            d = sum(a * b for a, b in zip(w, c))
            w = [a - d * b for a, b in zip(w, c)]
        n = math.sqrt(sum(x * x for x in w)) or 1.0
        cols.append([x / n for x in w])
    eig = [rho] + [rng.uniform(-0.5, 0.5) for _ in range(D - 1)]
    # P[i][j] = sum_k eig[k] * cols[k][i] * cols[k][j]
    P = [[0.0] * D for _ in range(D)]
    for k in range(D):
        ek = eig[k]
        ck = cols[k]
        for i in range(D):
            ci = ck[i] * ek
            row = P[i]
            for j in range(D):
                row[j] += ci * ck[j]
    return P, v


def step(N, P, b):
    out = []
    for i in range(D):
        s = b[i]
        row = P[i]
        for j in range(D):
            s += row[j] * N[j]
        out.append(math.sin(s))
    return out


def norm2(N):
    return math.sqrt(sum(x * x for x in N))


# ------------------------------------------------------------ recorded bias

def load_bias_config():
    """Bias config dict, or None. Any malformed config means b = 0."""
    try:
        with open(BIAS_CONFIG) as f:
            cfg = json.load(f)
        assert cfg["label"] == TABLE_LABEL
        assert cfg["table_sha256"] == TABLE_SHA256
        assert int(cfg["epoch_steps"]) > 0
        assert 0.0 < float(cfg["c_max"]) <= 0.01
        assert int(cfg["t0"]) >= 0
        return cfg
    except Exception:
        return None


def load_table(cfg):
    """Verified RECORDED dice table bytes, or None on any mismatch."""
    try:
        path = os.path.join(HERE, cfg["table_file"])
        with open(path, "rb") as f:
            raw = f.read()
        if len(raw) != TABLE_BYTES:
            return None
        if hashlib.sha256(raw).hexdigest() != TABLE_SHA256:
            return None
        return raw
    except Exception:
        return None


def draw_52(table, seed):
    """52 recorded table bits at a hash-derived position.

    Same construction as world/recorded_dice.py draw_52:
    pos = int(sha256(seed + "|0")[:13], 16) mod (TABLE_BITS - 52);
    value is the 52 bits starting at pos, MSB-first. Returns
    (value, pos); pos is the dice offset recorded in the log.
    """
    pos = int(hashlib.sha256((seed + "|0").encode()).hexdigest()[:13],
              16) % (TABLE_BITS - 52)
    value = 0
    for i in range(52):
        p = pos + i
        value = (value << 1) | ((table[p >> 3] >> (7 - (p & 7))) & 1)
    return value, pos


def epoch_bias(cfg, table, v, t):
    """(epoch, c, offset, b) for step t. b = c * v, |c| <= c_max."""
    epoch_steps = int(cfg["epoch_steps"])
    t0 = int(cfg["t0"])
    epoch = max(0, (t - t0) // epoch_steps)
    seed = "%s:%d:%d" % (cfg["seed_prefix"], t0, epoch)
    value, offset = draw_52(table, seed)
    u = value / float(1 << 52)
    c = float(cfg["c_max"]) * (2.0 * u - 1.0)
    return epoch, c, offset, [c * x for x in v]


def _write_json_atomic(path, payload):
    """Write payload as JSON to path atomically: tmp, fsync, replace."""
    tmp_path = path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(payload, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


CHECKPOINT_SCHEMA = "zeref-spark-state/v2"


def checkpoint_payload(t, N, now=None):
    """Versioned clock inside the atomic state, never inferred from mtime."""
    now = now or datetime.now(timezone.utc)
    payload = {"schema": CHECKPOINT_SCHEMA, "t": t, "N": N,
               "checkpoint_at_utc": now.isoformat()}
    payload["checkpoint_sha256"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    return payload


def save_state_atomic(state_path, t, N):
    """Checkpoint {"t": t, "N": N} to state_path and state_path + ".bak".

    Both writes are atomic (tmp + fsync + os.replace), primary first,
    then the .bak copy with identical content, so a crash at any point
    leaves at least one complete, parseable copy of the identity state.
    """
    payload = checkpoint_payload(t, N)
    _write_json_atomic(state_path, payload)
    _write_json_atomic(state_path + ".bak", payload)


def valid_checkpoint(loaded):
    if not isinstance(loaded, dict):
        return False
    n, t = loaded.get("N"), loaded.get("t")
    valid = (type(t) is int and t >= 0 and isinstance(n, list) and len(n) == D
             and all(type(x) in (float, int) and -1 <= x <= 1 for x in n))
    if not valid or "schema" not in loaded:
        return valid  # legacy state resumes unchanged; not a clock attestation
    if loaded.get("schema") != CHECKPOINT_SCHEMA:
        return False
    try:
        stamp = datetime.fromisoformat(loaded["checkpoint_at_utc"].replace("Z", "+00:00"))
        payload = {k: v for k, v in loaded.items() if k != "checkpoint_sha256"}
        expected = hashlib.sha256(json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        return stamp.tzinfo is not None and loaded.get("checkpoint_sha256") == expected
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


@contextmanager
def one_writer(state_path):
    """OS lease survives stale lock files and is released on process death."""
    with open(state_path + ".lock", "a+b") as lease:
        lease.seek(0)
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lease.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("runner writer lock unavailable") from exc
        yield


def load_state(state_path):
    """Saved {"t", "N"} dict, or None if neither copy is usable.

    Tries the primary first, then state_path + ".bak". A copy is
    accepted only when it parses as JSON with len(N) == D and
    int(t) >= 0; a truncated (0 byte), corrupt, or malformed primary
    falls through to the .bak instead of crashing the relaunch.
    """
    for candidate in (state_path, state_path + ".bak"):
        try:
            with open(candidate) as f:
                loaded = json.load(f)
            if valid_checkpoint(loaded):
                return loaded
        except Exception:
            continue
    return None


def main():
    with one_writer(STATE):
        if load_state(STATE) is None and any(os.path.exists(p) for p in (STATE, STATE + ".bak")):
            raise RuntimeError("unusable checkpoint pair, refusing identity reset")
        with open(LOG + ".lifecycle", "a", buffering=1) as history:
            history.write(f"{time.time()} start pid={os.getpid()} t={(load_state(STATE) or {}).get('t', 0)}\n")
            try:
                _run()
            except BaseException as exc:
                history.write(f"{time.time()} exit pid={os.getpid()} error={type(exc).__name__}\n")
                raise
            else:
                history.write(f"{time.time()} stopped pid={os.getpid()} see run.log\n")


def _run():
    P, v = build_operator()
    cfg = load_bias_config()
    table = load_table(cfg) if cfg else None
    bias_on = cfg is not None and table is not None
    saved = load_state(STATE)
    if saved is not None:
        N = saved["N"]
        t = saved["t"]
    else:
        N = [0.5 * x for x in v]
        t = 0
    with open(LOG, "a") as log:
        if bias_on:
            epoch, c, offset, b = epoch_bias(cfg, table, v, t)
            log.write(
                f"step {t}: start ||N||_2={norm2(N):.6f} "
                f"max|N|={max(abs(x) for x in N):.6f} "
                f"bias RECORDED epoch={epoch} c={c:+.6e} "
                f"dice_offset={offset} table_sha256={TABLE_SHA256[:16]}...\n"
            )
        else:
            epoch, c, offset = -1, 0.0, -1
            b = [0.0] * D
            log.write(
                f"step {t}: start ||N||_2={norm2(N):.6f} "
                f"max|N|={max(abs(x) for x in N):.6f} "
                f"bias UNAVAILABLE (config or table verify failed), b=0\n"
            )
        log.flush()
        while True:
            for _ in range(CHECKPOINT):
                if bias_on:
                    e_now = max(0, (t - int(cfg["t0"]))
                                // int(cfg["epoch_steps"]))
                    if e_now != epoch:
                        epoch, c, offset, b = epoch_bias(cfg, table, v, t)
                N = step(N, P, b)
                t += 1
                m = max(abs(x) for x in N)
                if m > 1.0 + 1e-12:
                    log.write(f"step {t}: FAIL max|N|={m:.12f} bound broken\n")
                    log.flush()
                    return
            save_state_atomic(STATE, t, N)
            log.write(
                f"step {t}: ||N||_2={norm2(N):.6f} max|N|={max(abs(x) for x in N):.6f} "
                f"min={min(N):+.6f} max={max(N):+.6f} "
                f"bias_epoch={epoch} bias_c={c:+.6e} dice_offset={offset}\n"
            )
            log.flush()


if __name__ == "__main__":
    main()
