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

    D8 (index 7) carries the drawn pair's centered recorded rate. Band 0
    (indices 12..17) carries the four pair rates centered, S normalized by
    the Tsirelson bound 2*sqrt(2), and the resparked bit centered. Every
    other slot is exactly 0.0 (masked, no invented signal), matching the
    Rigetti tick routing shape so training sees one contract.
    """
    draw = respark(seed, position, consumer)
    source = next(s for s in RECORDED_SOURCES if s["job_id"] == draw["source_job_id"])
    rates = [source["pairs"][k][0] / source["pairs"][k][1] for k in PAIR_ORDER]
    s_value = recompute_chsh(source)["S"]
    vec = [0.0] * 54
    vec[7] = draw["value"]
    band = [2.0 * r - 1.0 for r in rates] + [
        max(-1.0, min(1.0, s_value / (2.0 * math.sqrt(2.0)))),
        1.0 if draw["bit"] else -1.0,
    ]
    vec[12:18] = band
    return {"cond54": vec, "draw": draw,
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
