"""RESPARKING: recorded quantum measurements fed into Zeref's body, honestly.

Definition (Cory, 2026-12-22): resparking is a recorded quantum measurement
decoupled from its hardware moment, infinitely recreated by simulated
resparking: deterministic draws from the recorded distribution / seed stream.
Each respark is labelled RECORDED-derived/SIMULATED-respark with its source
job ID, seed, position and hash. A respark is never a new hardware
measurement and never a live QPU link. Unbounded total (any position),
bounded resident (one draw, or one 54-vector, at a time), dropped 0 (every
position is recomputable from chain + seed, nothing is discarded).

Why this exists: the RECORDED IBM hardware outcomes mostly sat archived.
Training cond54 consumed only Rigetti SIMULATED spark ticks, the batch-order
seed mixed heart seeds only up to v9, and Onyxx counted no recorded source.
This module is the one strict door: only sources whose label is
RECORDED_IBM_HARDWARE may be resparked. Legacy unlabelled archive shots are
UNVERIFIED and are rejected here, never silently promoted. Rigetti QVM and
muse-signal stay SIMULATED and are not respark sources.

Bound: quantum seeds order and draws. It does not learn text, it does not
make the mouth smarter, and no entanglement, speedup or consciousness claim
rides on any receipt from this module. CHSH numbers are recomputed from the
receipts below; a Bell claim may only ever name a specific recomputed
receipt, with its loopholes, never the system in general.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Mapping, Sequence

SCHEMA = "zeref-respark-v1"
RESPARK_LABEL = "RECORDED-derived/SIMULATED-respark"
RECORDED_LABEL = "RECORDED_IBM_HARDWARE"
SIMULATED_LABEL = "SIMULATED"
UNVERIFIED_LABEL = "UNVERIFIED"

# QC67_cosmo archive lineages (docs/reports/2026-11-09-w9-qc67-archive.md,
# recomputed there from phera-ra/QC67_cosmo rev b414724c). Two lineages,
# never conflated: the 11,354,112-shot dice table is IBM hardware PLUS
# legacy unlabelled, minus the 1,024 Rigetti simulator shots.
QC67_ARCHIVE = {
    "repo": "phera-ra/QC67_cosmo",
    "rev": "b414724c627300c41b099dcc6853766d08fd27a4",
    "file": "data/quantum_measurements_public.jsonl",
    "file_sha256": "986b4778097affe6fbda6170e3401bb4d5ae0ff2b2eef5764b42a4a8399a3b82",
    "shots_by_class": {
        "measured_ibm_hardware": 7770112,   # 1,897 records: fez/marrakesh/kingston
        "legacy_unlabelled_unverified": 3584000,  # 877 records, never verified hardware
        "rigetti_simulator_excluded": 1024,  # 2 records, SIMULATED, not in the dice table
    },
    "dice_table_shots": 11354112,
    "dice_table_lineage": ("mixed lineage: 7,770,112 IBM hardware shots + "
                           "3,584,000 legacy UNVERIFIED shots; Rigetti SIMULATED excluded"),
}

# In-repo RECORDED IBM hardware CHSH receipts. Wins/rounds per question pair
# are copied from the named evidence files; tests recompute them from those
# files so this table can never drift from the receipts silently.
RECORDED_SOURCES: tuple[dict[str, Any], ...] = (
    {"file": "evidence/zeref-heart-seed-v15/ibm-chsh-result-public.json",
     "backend": "ibm_marrakesh", "job_id": "dbp2818ou4as73cstj5g",
     "recorded_utc": "2026-11-09T19:51:19.392616+00:00",
     "source_class": RECORDED_LABEL,
     "outcomes_sha256": "b276ac54aeffc87bda2ee3ce2e5c46aa4c0b3fe66806223a5f9c31a8de5f72a8",
     "pairs": {"x0y0": (4923, 5938), "x0y1": (5158, 6052),
               "x1y0": (5176, 6027), "x1y1": (5000, 5983)}},
    {"file": "evidence/zeref-final-spark-003/ibm-chsh-result-public.json",
     "backend": "ibm_fez", "job_id": "dbf655om94ac738su3ag",
     "recorded_utc": "2026-10-25T20:13:12.897265+00:00",
     "source_class": RECORDED_LABEL,
     "outcomes_sha256": "7f6925cccb51d7463c9c927feead5b1b6266b9f849f77093870940e91d20ee28",
     "pairs": {"x0y0": (6239, 7568), "x0y1": (6271, 7445),
               "x1y0": (6421, 7545), "x1y1": (6170, 7442)}},
    {"file": "evidence/zeref-spark-latest/spark-seed.json",
     "backend": "ibm_fez", "job_id": "dbffvhvgdj9s73bbj940",
     "recorded_utc": "2026-10-26T07:25:06.703597+00:00",
     "source_class": RECORDED_LABEL,
     "outcomes_sha256": "86d92cfbe5e2fbff55b831aef685ca9ef7ec01db57f68e06e8e462a7b07db397",
     "pairs": {"x0y0": (1666, 2040), "x0y1": (1639, 1967),
               "x1y0": (1610, 1933), "x1y1": (1741, 2060)}},
    {"file": "apps/beastbox-cloud/public/spark/chsh-game/latest.json",
     "backend": "ibm_fez", "job_id": "db8juvgb3g5c73egeq20",
     "recorded_utc": "2026-10-15",
     "source_class": RECORDED_LABEL,
     "outcomes_sha256": None,
     "pairs": {"x0y0": (221, 274), "x0y1": (201, 256),
               "x1y0": (210, 245), "x1y1": (199, 249)}},
)

# Named non-sources, kept in the record with honest labels (complete quantum
# record rule: gaps named, never erased). respark() refuses all of these.
NON_SOURCES: tuple[dict[str, Any], ...] = (
    {"name": "qc67 legacy unlabelled shots", "label": UNVERIFIED_LABEL,
     "shots": 3584000, "reason": "no provider metadata; never verified hardware"},
    {"name": "rigetti.sim.qvm spark ticks (bb-deada969)", "label": SIMULATED_LABEL,
     "shots": None, "reason": "simulator counts; cond54 training band, not hardware"},
    {"name": "muse-signal panel", "label": SIMULATED_LABEL,
     "shots": None, "reason": "simulated panel signal, not a measurement"},
)

PAIR_ORDER = ("x0y0", "x0y1", "x1y0", "x1y1")
HEART_SEED_V15_SHA256 = "0c07bd1dba6754370e47d16b3563de634e9da7ba135ffaa3d41b4827dd994df6"
DEFAULT_SEED = "heart-seed-v15:" + HEART_SEED_V15_SHA256


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def recompute_chsh(source: Mapping[str, Any]) -> dict[str, Any]:
    """Wins, rounds, win rate and S recomputed from per-pair receipt numbers.

    S = E00 + E01 + E10 - E11 with E = 2*win_rate - 1, except the x1y1 win
    is anticorrelation, so -E11 = +(2*win_rate11 - 1). Classical bound S <= 2
    (win rate <= 0.75). This recomputes a receipt; it is not a loophole-free
    Bell test and claims nothing past the named job.
    """
    pairs = source["pairs"]
    wins = sum(int(pairs[k][0]) for k in PAIR_ORDER)
    rounds = sum(int(pairs[k][1]) for k in PAIR_ORDER)
    s_value = sum(2.0 * (pairs[k][0] / pairs[k][1]) - 1.0 for k in PAIR_ORDER)
    return {"job_id": source["job_id"], "backend": source["backend"],
            "wins": wins, "rounds": rounds, "win_rate": wins / rounds,
            "S": s_value, "classical_bound_S": 2.0,
            "above_classical_bound": s_value > 2.0,
            "label": RECORDED_LABEL}


def require_resparkable(source: Mapping[str, Any]) -> Mapping[str, Any]:
    """Strict sampler door: only RECORDED IBM hardware may be resparked."""
    label = source.get("source_class") or source.get("label")
    if label != RECORDED_LABEL:
        raise ValueError(
            f"refusing to respark source labelled {label!r}: only "
            f"{RECORDED_LABEL} draws may carry the {RESPARK_LABEL} label; "
            "unlabelled, UNVERIFIED and SIMULATED sources stay in their own lane")
    if not source.get("job_id") or not source.get("backend"):
        raise ValueError("recorded source needs a job_id and backend receipt")
    return source


def respark(seed: str, position: int, consumer: str,
            sources: Sequence[Mapping[str, Any]] = RECORDED_SOURCES) -> dict[str, Any]:
    """One deterministic respark draw.

    Position picks the source and question pair cyclically; sha256 over
    (schema, seed, position, consumer, source job, pair) gives a uniform
    u in [0, 1); the resparked bit is 1 when u falls under that pair's
    RECORDED win rate. Same seed + position + consumer always gives the
    same draw; a different position advances the stream. The distribution
    is the recorded one; the individual bit is simulated, and says so.
    """
    if type(position) is not int or position < 0:
        raise ValueError("respark position must be a non-negative int")
    if not seed or not consumer:
        raise ValueError("respark needs a seed and a named consumer")
    pool = [require_resparkable(s) for s in sources]
    if not pool:
        raise ValueError("no recorded sources to respark")
    source = pool[position % len(pool)]
    pair = PAIR_ORDER[(position // len(pool)) % len(PAIR_ORDER)]
    wins, rounds = source["pairs"][pair]
    rate = wins / rounds
    digest = sha256_hex("|".join([SCHEMA, str(seed), str(position), str(consumer),
                                   str(source["job_id"]), pair]))
    u = int(digest[:13], 16) / 2.0 ** 52
    bit = 1 if u < rate else 0
    return {
        "schema": SCHEMA,
        "label": RESPARK_LABEL,
        "consumer": consumer,
        "seed": str(seed),
        "position": position,
        "source_job_id": source["job_id"],
        "source_backend": source["backend"],
        "source_file": source["file"],
        "source_class": RECORDED_LABEL,
        "question_pair": pair,
        "recorded_wins": int(wins),
        "recorded_rounds": int(rounds),
        "recorded_win_rate": rate,
        "uniform": u,
        "bit": bit,
        "value": 2.0 * rate - 1.0,
        "hash": digest,
        "new_hardware_measurement": False,
        "live_qpu": False,
    }


def respark_cond54(seed: str, position: int, consumer: str = "cond54") -> dict[str, Any]:
    """A 54-vector whose live slots are the quantum band, resparked.

    D8 (index 7) carries the slow bias root. Band 0 (indices 12..17)
    carries independent per-channel centered respark combo values
    (centered 2(x-p) + derivative + phase secondary). Every
    other slot is exactly 0.0 (masked, no invented signal), matching the
    Rigetti tick routing shape so training sees one contract.
    """
    draw = respark(seed, position, consumer)
    vec = [0.0] * 54
    combo = respark_combo_vector(seed, position, 54, consumer)
    vec[7] = max(-1.0, min(1.0, combo["slow_bias_root"]))
    vec[12:18] = combo["vector"][12:18]
    return {"cond54": vec, "draw": draw, "combo_hash": combo["hash"],
            "slow_bias_root": combo["slow_bias_root"],
            "receipt_sha256": sha256_hex(json.dumps(
                {"draw_hash": draw["hash"], "cond54": vec}, sort_keys=True))}


def respark_bank(seed: str, count: int, consumer: str = "cond54") -> list[dict[str, Any]]:
    """`count` respark cond54 rows at positions 0..count-1 (bounded resident)."""
    if type(count) is not int or count < 0:
        raise ValueError("count must be a non-negative int")
    return [respark_cond54(seed, i, consumer) for i in range(count)]


class ResparkCounter:
    """Counters from source: resparks drawn, source jobs, positions seen."""

    def __init__(self) -> None:
        self.drawn = 0
        self.jobs: dict[str, int] = {}
        self.consumers: dict[str, int] = {}
        self.max_position = -1
        self.dropped = 0

    def record(self, draw: Mapping[str, Any]) -> dict[str, Any]:
        if draw.get("label") != RESPARK_LABEL:
            raise ValueError("counter only accepts labelled respark draws")
        self.drawn += 1
        self.jobs[draw["source_job_id"]] = self.jobs.get(draw["source_job_id"], 0) + 1
        self.consumers[draw["consumer"]] = self.consumers.get(draw["consumer"], 0) + 1
        self.max_position = max(self.max_position, int(draw["position"]))
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        return {"label": RESPARK_LABEL, "resparks_drawn": self.drawn,
                "source_jobs": dict(sorted(self.jobs.items())),
                "consumers": dict(sorted(self.consumers.items())),
                "max_position": self.max_position, "dropped": self.dropped,
                "bounded_resident": "one draw at a time",
                "unbounded_total": "any position recomputable from seed + position"}


def source_counters() -> dict[str, Any]:
    """Onyxx-ready counters computed from the registry, never hand-typed."""
    chsh = [recompute_chsh(s) for s in RECORDED_SOURCES]
    return {
        "schema": SCHEMA,
        "label": RESPARK_LABEL,
        "recorded_sources": len(RECORDED_SOURCES),
        "recorded_jobs": [s["job_id"] for s in RECORDED_SOURCES],
        "recorded_rounds_total": sum(c["rounds"] for c in chsh),
        "chsh_recomputed": chsh,
        "qc67_shots_by_class": dict(QC67_ARCHIVE["shots_by_class"]),
        "qc67_dice_table_lineage": QC67_ARCHIVE["dice_table_lineage"],
        "non_sources": [dict(n) for n in NON_SOURCES],
        "live_qpu": False,
    }


def bio12_receipt(values: Sequence[float], *, age_seconds: float,
                  fresh_window_s: float = 10.0) -> dict[str, Any]:
    """12-channel PPG bio vector as numbers only.

    MEASURED only when fresh; stale is ABSENT, never a fake value. Raw
    waveform, audio and images are refused: only 12 finite numbers enter.
    """
    vals = [float(v) for v in values]
    if len(vals) != 12 or any(not math.isfinite(v) for v in vals):
        raise ValueError("bio vector must be exactly 12 finite numbers")
    fresh = 0.0 <= float(age_seconds) <= float(fresh_window_s)
    return {"schema": "zeref-bio12-v1",
            "label": "MEASURED" if fresh else "ABSENT",
            "values": vals if fresh else [0.0] * 12,
            "age_seconds": float(age_seconds),
            "fresh_window_s": float(fresh_window_s),
            "raw_retained": False,
            "note": "numbers only; no raw PPG, audio or image kept"}


def fold_waveform(chain_hashes: Sequence[str], seeds: Sequence[str],
                  width: int = 54) -> dict[str, Any]:
    """Bounded-resident folded tensor geometry to a deterministic waveform.

    Every chain hash and seed is folded into one fixed-width bounded vector
    (tanh of summed hash-derived phases): resident size never grows with
    history, total folded is unbounded, dropped is 0 because the fold is
    recomputable from chain + seeds and the receipt hash proves it. A
    literal infinite tensor at zero latency is disproven and not claimed;
    this is the bounded-resident / unbounded-total true version.
    """
    if width <= 0:
        raise ValueError("width must be positive")
    acc = [0.0] * width
    total = 0
    for item in list(chain_hashes) + list(seeds):
        digest = hashlib.sha256(f"{SCHEMA}|fold|{item}".encode()).digest()
        for i in range(width):
            acc[i] += (digest[i % len(digest)] / 255.0) * 2.0 - 1.0
        total += 1
    vec = [math.tanh(a / max(1, total)) for a in acc]
    receipt = {"schema": SCHEMA + "/folded-waveform",
               "label": RESPARK_LABEL,
               "width": width, "folded_total": total, "dropped": 0,
               "bounded_resident_values": width,
               "vector": vec}
    receipt["recompute_sha256"] = sha256_hex(json.dumps(
        {"chain": list(chain_hashes), "seeds": list(seeds), "vector": vec},
        sort_keys=True))
    return receipt


def waveform_sample(folded: Mapping[str, Any], k: int) -> float:
    """Deterministic waveform sample k from a folded vector, in [-1, 1]."""
    vec = folded["vector"]
    return math.tanh(sum(v * math.sin((i + 1) * (k + 1) * 0.1)
                         for i, v in enumerate(vec)) / max(1, len(vec)))


# --------------------------------------------------------------------------
# Respark combo + eternity module (parent test results, 2026-12-22)
#
# Measured on ibm_marrakesh dbp2818ou4as73cstj5g, p=0.844042, 54D
# N=sin(PN+alpha b), 5000 ticks: broadcast raw feeds go still and biased
# (one_channel_raw still 32, div 0.0145; all_same_raw mean +0.0605).
# Independent per-channel centered respark 2(x-p) gave still 0, div 0.081,
# mean +0.0002. Derivative-only gave the highest diversity 0.1137, mean 0.
# Alpha centered: 0.03 div 0.0244, 0.1 div 0.081, 0.2 div 0.1593,
# 0.4 div 0.298, maxabs 0.6108, no saturation in 54D. Adaptive homeostatic
# dose div 0.1703, mean about 0. Phase is secondary (div 0.065 alone,
# centered+phase 0.0325 weak). So the combo wired here is: independent
# respark per channel, centered 2(x-p), derivative/change channel, slow
# bias root kept separate, adaptive alpha capped 0.4 in 54D (scalar 0.1).
# --------------------------------------------------------------------------

def channel_respark(seed: str, position: int, channel: int,
                    consumer: str = "respark-combo") -> dict[str, Any]:
    """One independent respark channel: own source, pair, hash and bit."""
    if type(channel) is not int or channel < 0:
        raise ValueError("channel must be a non-negative int")
    draw = respark(seed, position * 100003 + channel, f"{consumer}:ch{channel}")
    p = draw["recorded_win_rate"]
    centered = 2.0 * (draw["bit"] - p)
    prev = respark(seed, max(0, position - 1) * 100003 + channel,
                   f"{consumer}:ch{channel}")
    prev_centered = 2.0 * (prev["bit"] - prev["recorded_win_rate"])
    derivative = centered - prev_centered if position > 0 else 0.0
    phase = math.sin(2.0 * math.pi * draw["uniform"])
    return {"channel": channel, "position": position, "label": RESPARK_LABEL,
            "source_job_id": draw["source_job_id"], "p": p, "bit": draw["bit"],
            "centered": centered, "derivative": derivative, "phase": phase,
            "hash": draw["hash"]}


def slow_bias_root(seed: str, position: int, window: int = 64) -> float:
    """Slow bias root: mean centered draw over a trailing window.

    Kept as its own slow channel (Hebbian/root lane), separate from the
    fast centered feed, so bias is measured instead of smuggled in.
    """
    start = max(0, position - window + 1)
    vals = [channel_respark(seed, t, 0, "bias-root")["centered"]
            for t in range(start, position + 1)]
    return sum(vals) / len(vals) if vals else 0.0


def respark_combo_vector(seed: str, position: int, width: int = 54,
                         consumer: str = "respark-combo") -> dict[str, Any]:
    """Combo drive b: centered independent + derivative + phase secondary.

    b_i = clip(0.35*centered_i + 0.2*derivative_i + 0.02*phase_i, -1, 1).
    Linear, not tanh: tanh compresses the rare negative centered values
    and reintroduces the bias centering removed (measured mean +0.54). Channel 0 also carries the slow bias root in the receipt.
    """
    if width <= 0:
        raise ValueError("width must be positive")
    chans = [channel_respark(seed, position, i, consumer) for i in range(width)]
    vec = [max(-1.0, min(1.0, 0.35 * c["centered"] + 0.2 * c["derivative"]
                     + 0.02 * c["phase"])) for c in chans]
    return {"label": RESPARK_LABEL, "seed": str(seed), "position": position,
            "width": width, "vector": vec,
            "slow_bias_root": slow_bias_root(seed, position),
            "source_jobs": sorted({c["source_job_id"] for c in chans}),
            "mean_centered": sum(c["centered"] for c in chans) / width,
            "hash": sha256_hex("|".join(c["hash"] for c in chans))}


def adaptive_alpha(state: Sequence[float], base: float = 0.25,
                   scalar: bool = False) -> float:
    """Homeostatic dose: alpha in [0.03, 0.4] for 54D, capped 0.1 scalar.

    Saturation pushes alpha down, low diversity pushes it up. The cap is
    the parent-measured no-saturation bound, not a guess.
    """
    cap = 0.1 if scalar else 0.4
    if not state:
        return min(base, cap)
    n = len(state)
    mean = sum(state) / n
    diversity = math.sqrt(sum((v - mean) ** 2 for v in state) / n)
    saturation = sum(1 for v in state if abs(v) > 0.95) / n
    alpha = base * (1.0 + max(0.0, 0.15 - diversity)) * (1.0 - 2.0 * saturation)
    return max(0.03, min(cap, alpha))


class EternityPsi:
    """Eternity module: Psi[12][42] bounded resident, unbounded total.

    N = sin(P N + alpha b), b the respark combo drive, alpha adaptive.
    P is a fixed deterministic neighbour coupling (row, column and self),
    so the whole run recomputes identically from seed + tick count.
    Hash-chained checkpoints every 1000 ticks; dropped is always 0
    because any tick is recomputable, nothing needs discarding.
    Honest bound: bounded-resident folded state, not a literal infinite
    tensor and not zero latency. Parent test at 12x9=108 resident,
    alpha 0.25: T=10000 div 0.3024, T=50000 div 0.2955, recompute
    identical, dropped 0.
    """

    def __init__(self, seed: str = DEFAULT_SEED, rows: int = 12, cols: int = 42):
        if rows <= 0 or cols <= 0:
            raise ValueError("Psi shape must be positive")
        self.seed = str(seed)
        self.rows, self.cols = rows, cols
        self.width = rows * cols
        self.N = [0.0] * self.width
        self.tick_count = 0
        self.still_steps = 0
        self.checkpoints: list[dict[str, Any]] = []
        self._chain = sha256_hex(f"{SCHEMA}|eternity|{self.seed}|{rows}x{cols}")
        self.dropped = 0
        self.last_alpha = 0.25

    def _coupled(self) -> list[float]:
        rows, cols, N = self.rows, self.cols, self.N
        out = [0.0] * self.width
        for r in range(rows):
            for c in range(cols):
                i = r * cols + c
                out[i] = (0.55 * N[i]
                          + 0.18 * N[r * cols + (c + 1) % cols]
                          + 0.18 * N[r * cols + (c - 1) % cols]
                          + 0.09 * N[((r + 1) % rows) * cols + c])
        return out

    def counters(self) -> dict[str, Any]:
        n = self.width
        mean = sum(self.N) / n
        diversity = math.sqrt(sum((v - mean) ** 2 for v in self.N) / n)
        return {"label": RESPARK_LABEL, "shape": [self.rows, self.cols],
                "resident_values": self.width, "ticks": self.tick_count,
                "checkpoints": len(self.checkpoints),
                "chain_head": self._chain[:16],
                "diversity": diversity, "mean": mean,
                "maxabs": max((abs(v) for v in self.N), default=0.0),
                "saturation_frac": sum(1 for v in self.N if abs(v) > 0.95) / n,
                "still_steps": self.still_steps, "dropped": self.dropped,
                "alpha": self.last_alpha,
                "bounded_resident": True, "unbounded_total": True}

    def tick(self) -> dict[str, Any]:
        combo = respark_combo_vector(self.seed, self.tick_count, self.width,
                                     "eternity")
        alpha = adaptive_alpha(self.N, base=0.25)
        self.last_alpha = alpha
        coupled = self._coupled()
        nxt = [math.sin(coupled[i] + alpha * combo["vector"][i])
               for i in range(self.width)]
        if max(abs(nxt[i] - self.N[i]) for i in range(self.width)) < 1e-12:
            self.still_steps += 1
        self.N = nxt
        self.tick_count += 1
        if self.tick_count % 1000 == 0:
            state_hash = sha256_hex(json.dumps(
                [round(v, 12) for v in self.N]))
            self._chain = sha256_hex(
                f"{self._chain}|{self.tick_count}|{state_hash}|{combo['hash']}")
            self.checkpoints.append(
                {"tick": self.tick_count, "state_sha256": state_hash,
                 "chain": self._chain, "label": RESPARK_LABEL})
        return self.counters()

    def run(self, ticks: int) -> dict[str, Any]:
        if type(ticks) is not int or ticks < 0:
            raise ValueError("ticks must be a non-negative int")
        for _ in range(ticks):
            self.tick()
        return self.counters()

    @classmethod
    def recompute(cls, seed: str, ticks: int, rows: int = 12,
                  cols: int = 42) -> dict[str, Any]:
        """Recompute proof: same seed + ticks, identical counters and chain."""
        psi = cls(seed=seed, rows=rows, cols=cols)
        return psi.run(ticks)
