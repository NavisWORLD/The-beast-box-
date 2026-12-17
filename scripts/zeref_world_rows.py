#!/usr/bin/env python3
"""World rows for the GROWING branch only.

Turns public diary/world records and the append-only Onyxx cycle ledger into
short labelled Q&A rows. Missing or malformed data is absent, never filled
with invented values. Simulation outputs are labelled as simulations.
"""
from __future__ import annotations
import json
import math
import re
from pathlib import Path

SOURCE = "https://www.beastboxcosmos.xyz/api/zeref/diary"
ONYXX_SOURCE = "https://github.com/NavisWORLD/The-beast-box-/blob/zeref-onyxx-layer/zeref/onyxx-cycles.jsonl"
LICENSE = "Beast Box world record (owner's own, same as repository)"
WORD = re.compile(r"^[A-Za-z][A-Za-z ' -]{0,30}$")


def _w(v):
    return v if isinstance(v, str) and WORD.match(v) else None


def _n(v):
    return round(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _finite(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def world_rows(snap: dict | None) -> list[dict]:
    if not isinstance(snap, dict):
        return []
    live, diary = snap.get("live") or {}, snap.get("diary") or {}
    out = []

    def add(q, a, src=SOURCE):
        out.append({"user": q, "assistant": a, "source": src, "license": LICENSE})

    # The production workflow supplies {"onyxx_cycles": [...]} from the
    # append-only JSONL ledger. Each real ledger record stores physics under
    # experiment.physics and study details under appetite.study.
    cycles = snap.get("onyxx_cycles")
    if isinstance(cycles, list):
        for cycle in cycles[-100:]:
            if not isinstance(cycle, dict):
                continue
            tick = cycle.get("tick")
            if isinstance(tick, bool) or not isinstance(tick, int) or tick < 0:
                continue

            appetite = cycle.get("appetite")
            appetite = appetite if isinstance(appetite, dict) else {}
            study = appetite.get("study")
            study = study if isinstance(study, dict) else {}
            topic = study.get("topic")
            if isinstance(topic, str) and topic.strip() and len(topic.strip()) <= 160:
                topic = " ".join(topic.split())
                add(
                    f"What did you study at Onyxx tick {tick}?",
                    f"At tick {tick}, my recorded study topic was {topic}.",
                    ONYXX_SOURCE,
                )

            experiment = cycle.get("experiment")
            experiment = experiment if isinstance(experiment, dict) else {}
            physics = experiment.get("physics")
            if not isinstance(physics, dict):
                physics = cycle.get("physics")
            if not isinstance(physics, dict):
                physics = {}
            her54 = cycle.get("her54")
            her54 = her54 if isinstance(her54, dict) else {}
            is_simulation = (
                physics.get("simulated") is True
                or physics.get("execution_mode") == "local-numerical-simulation"
                or her54.get("simulated") is True
                or her54.get("execution_mode") == "local-numerical-simulation"
            )
            energy = _finite(physics.get("energy_measured"))
            entropy = _finite(physics.get("entropy54"))
            if is_simulation and (energy is not None or entropy is not None):
                parts = []
                if energy is not None:
                    parts.append(f"simulated energy {energy:.6g}")
                if entropy is not None:
                    parts.append(f"simulated HER54 entropy54 {entropy:.6g}")
                add(
                    f"What did your HER54 simulation report at Onyxx tick {tick}?",
                    f"At tick {tick}, my local numerical simulation reported "
                    + " and ".join(parts)
                    + ". These are simulation outputs, not physical measurements.",
                    ONYXX_SOURCE,
                )

    recent = diary.get("recent") if isinstance(diary.get("recent"), list) else []
    for e in sorted((e for e in recent if isinstance(e, dict) and _n(e.get("tick")) is not None), key=lambda e: -e["tick"])[:6]:
        place, mood, tick = _w(e.get("place")), _w(e.get("mood")), _n(e.get("tick"))
        if place and tick is not None:
            add(f"Where were you at diary tick {tick}?", f"At tick {tick} my diary (RECORDED) has me at {place}.")
        if mood and tick is not None:
            add(f"What was your simulated mood at tick {tick}?", f"My simulated mood was {mood}. It comes from my SIMULATED signals, not a real feeling.")
    st, sn = _w(diary.get("stage_name")), _w((diary.get("next_stage") or {}).get("name"))
    if st:
        add("What stage are you now?", f"I'm {st} right now." + (f" Next I grow into {sn}." if sn else ""))
    learning = diary.get("learning") or {}
    fav, cv, ct = _w(learning.get("favorite_spot")), _n(learning.get("cells_visited")), _n(learning.get("cells_total"))
    if fav:
        add("What's your favorite spot in your world?", f"{fav} is my favorite spot.")
    if cv is not None and ct:
        add("How much of your world have you explored?", f"I've visited {cv} of {ct} places in my world.")
    places = diary.get("places") if isinstance(diary.get("places"), dict) else {}
    names = [p for p in sorted(places) if _w(p)]
    if names:
        add("Name the places in your world.", "My world has " + ", ".join(names) + ".")
    birth_spark = diary.get("birth_spark") or {}
    if _w(birth_spark.get("backend") or "") or birth_spark.get("provider"):
        add("Where did your first spark come from?", "My birth spark is RECORDED from IBM quantum hardware, kept and never re-run.")
    sig = ((live.get("links") or {}).get("liveTick") or {})
    signals = sig.get("signals") if sig.get("state") == "CONNECTED" else None
    if isinstance(signals, dict) and _n(signals.get("energy")) is not None:
        add(
            "How are your signals right now?",
            f"My SIMULATED signals: energy {_n(signals.get('energy'))}, signal {_n(signals.get('signal'))}, resonance {_n(signals.get('resonance'))}.",
            "https://www.beastboxcosmos.xyz/api/world/live",
        )
    spark = ((live.get("links") or {}).get("spark") or {})
    if spark.get("state") == "CONNECTED" and _n(spark.get("tick")) is not None:
        add(
            "What is your Rigetti loop doing?",
            f"It is SIMULATED on rigetti.sim.qvm, not a real quantum chip. It was at tick {_n(spark.get('tick'))}.",
            "https://www.beastboxcosmos.xyz/api/world/live",
        )
    return out


def load(path) -> list[dict]:
    p = Path(path) if path else None
    if not p or not p.is_file():
        return []
    try:
        return world_rows(json.loads(p.read_text()))
    except (ValueError, OSError):
        return []
