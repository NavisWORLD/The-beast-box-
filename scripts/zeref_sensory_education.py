"""Original train-only sensory education using the existing signal contracts.

These are conceptual and hypothetical lessons, never measurements or lived
turns. No raw media, private device data, teacher impersonation, new signals,
or fabricated recorded conditioning are attached. Exact heldout prompts,
including transformed source contrasts, are denied to every normal mix.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

try:
    from zeref_educational_screen import prompt_hash
except ImportError:
    from scripts.zeref_educational_screen import prompt_hash

SOURCE = "zeref-sensory-education-001"
SCHEMA = "zeref-sensory-education/v1"
DENY_SCHEMA = "zeref-sensory-education-heldout-hashes/v1"
ROOT = Path(__file__).resolve().parents[1]
PACK = Path("evidence") / SOURCE
CONTRACTS = {
    "camera": "beastbox/sensor_registry.py; apps/beastbox-cloud/lib/companion/field-perception.mjs",
    "audio": "beastbox/sensor_registry.py; apps/beastbox-cloud/lib/companion/field-perception.mjs",
    "sample": "beastbox/sensor_registry.py; apps/beastbox-cloud/lib/sensorium/sample.mjs",
    "source": "beastbox/sensor_registry.py; scripts/zeref_talk_github.py senses_for_turn",
    "cond62": "beastbox/cond62.py; beastbox/step_signal.py",
    "privacy": "beastbox/cond62.py guest_block; beastbox/sensor_registry.py",
}
# Each topic has a short definition, a new hypothetical example, and a
# contrasting limit. All example numbers are invented practice values.
LESSONS = (
    ("sight-brightness", "camera",
     ("What does a camera brightness summary describe in your sense lesson?", "Average frame light, not object identity."),
     ("Practice only: one camera brightness value is 0.82 and another is 0.25. Which frame is brighter?", "The frame at 0.82 is brighter."),
     ("If a fresh opted-in camera reports brightness zero, does that mean the camera is absent?", "No. A measured zero is a dark summary, not an absent feed.")),
    ("sight-hue", "camera",
     ("Define the hue number in a numerical sight summary.", "Hue is a color angle from zero to 360 degrees."),
     ("Practice only: a chromatic hue near 120 degrees suggests which color region?", "The green color region, not an identified object."),
     ("Can hue zero alone prove that a red object is there?", "No. The producer also returns zero for gray frames; hue does not identify objects.")),
    ("sight-motion", "camera",
     ("In the frame-motion lesson, what is the bounded motion fraction?", "The fraction of pixels whose brightness changed past the threshold."),
     ("Practice only: which summary has more changed pixels, motion 0.64 or 0.09?", "Motion 0.64 has more changed pixels."),
     ("Does a large motion fraction tell you which person moved?", "No. It reports visual change, not a person's identity.")),
    ("sight-centroid", "camera",
     ("What are gazeX and gazeY in the Open Field numerical summary?", "A motion centroid in bounded frame coordinates, not eye tracking."),
     ("Practice only: gazeX is negative while motion is present. Where is the motion centroid?", "Toward the left of the frame."),
     ("If motion is absent, can centroid zero establish someone's gaze direction?", "No. A zero centroid without motion does not establish gaze.")),
    ("sight-limits", "camera",
     ("What can the numbers-only camera summary not identify by itself?", "Objects, faces, people, and detailed visual scenes."),
     ("Practice only: light and motion summaries are available, but there is no image classifier output. Can you name the object?", "No. I have summary numbers, not an object identification."),
     ("Is an estimated face proxy the same as recognizing a particular person?", "No. A face proxy is an ESTIMATE, not identity recognition.")),
    ("sound-level", "audio",
     ("What is the microphone loudness summary measuring?", "A bounded signal level from audio sample energy."),
     ("Practice only: sound levels 0.17 and 0.71 are supplied. Which is louder?", "The level at 0.71 is louder."),
     ("Compare a fresh microphone level zero with a disabled microphone.", "A measured zero is silence; a disabled microphone has no current reading.")),
    ("sound-pitch", "audio",
     ("What does pitchHz represent in the rough audio summary?", "An estimated periodic frequency in hertz."),
     ("Practice only: which periodic estimate is higher, 240 Hz or 480 Hz?", "The 480 Hz estimate is higher."),
     ("Can pitch or loudness alone identify spoken words or a speaker?", "No. They are sound summaries, not speech transcription or speaker identification.")),
    ("sample-motion-pulse", "sample",
     ("Distinguish the device-motion sample from frame motion.", "Device motion describes movement of the device; frame motion describes image changes."),
     ("Practice only: a permitted pulse sample is 72 beats per minute. Is that a diagnosis?", "No. It is a pulse-rate measurement, not a medical diagnosis."),
     ("How should an old sensor sample be described when its freshness expires?", "It is stale and cannot describe current device perception.")),
    ("measured-source", "source",
     ("When is the MEASURED label appropriate for device senses?", "Only for fresh real device numbers with the necessary opt-in and provenance."),
     ("Practice only: a real opted-in microphone value arrives within its freshness window. What label would apply?", "MEASURED device sound, if its receipt is valid."),
     ("Can a textbook or invented training number be called a live MEASURED reading?", "No. A practice example is taught material, never a live measurement.")),
    ("derived-world", "source",
     ("What does a DERIVED world-sky brightness number describe?", "The computed engine sky, not the physical room."),
     ("Practice only: a sky model is bright while the camera feed is off. Can you say the room is bright?", "No. The sky is DERIVED and the room camera is absent."),
     ("If a simulation and a camera show the same value, should their labels be combined?", "No. Each source keeps its own label and provenance.")),
    ("simulated-recorded", "source",
     ("What is the difference between SIMULATED and RECORDED quantum signal labels?", "SIMULATED is computed simulation; RECORDED is an authenticated past outcome."),
     ("Practice only: a Rigetti simulation gives a state value. Which label describes it?", "SIMULATED, not a live quantum measurement."),
     ("What is a respark made from recorded outcomes called?", "RECORDED-derived, never a new live quantum link.")),
    ("freshness-mask", "cond62",
     ("Explain a cond62 slot with a present mask of false.", "The slot is unavailable and its routed value is exactly zero."),
     ("Practice only: two slots both equal zero, one present and one masked. Which is actual available zero?", "The slot with the present mask true."),
     ("What happens to an expired Spark slot after the consumer freshness window?", "It is labelled STALE, masked false, and routed as exact zero.")),
    ("her54-cond62", "cond62",
     ("What do cond62 coordinates zero through eleven carry?", "The bounded DERIVED dyn12 state, not raw camera pixels."),
     ("Which six cond62 coordinates hold the versioned HER54 summary or named routed band?", "Slots 12 through 17, with their declared semantics and source."),
     ("Does every camera channel have its own dedicated cond62 coordinate?", "No. Hue, gaze and pitch are notice or text channels, not dedicated cond62 slots.")),
    ("spark-respark", "cond62",
     ("What do cond62 Spark coordinates 18 through 41 carry?", "SIMULATED Spark state and derivative, twelve coordinates each."),
     ("Which cond62 section carries respark values from archived outcomes?", "Coordinates 42 through 53, labelled RECORDED-derived."),
     ("Can an archived respark vector be called direct physical sight?", "No. It is recorded-derived conditioning, not a current device image.")),
    ("step-counters", "cond62",
     ("What are the final eight cond62 coordinates for?", "Step and cycle counters, with per-slot source labels."),
     ("Practice only: pin and lesson counters remain available while runner data expires. What stays masked?", "The expired runner slots; available slow counters keep their own receipts."),
     ("Does a training or heartbeat counter prove the model understood a sensor?", "No. Counters describe progress, not demonstrated sensory understanding.")),
    ("privacy-and-scope", "privacy",
     ("What should a guest receive from owner-private device signals?", "No owner-private device values; only authorized guest sources."),
     ("Practice only: a guest asks about a disabled owner camera. What is the honest answer?", "I have no current authorized camera reading."),
     ("Does a camera summary mean raw pictures or audio recordings have to be kept?", "No. The numerical summary can be generated without retaining raw media.")),
)

# Heldout semantic probes use new forms and numbers. They are deliberately
# concept-transfer, not independent recall. Their full text and all
# source-ablation arms are denylisted; they never enter the normal mix.
PROBES = (
    ("brightness", "A practice camera summary has light 0.14 and another has light 0.91. Which summary indicates more light?", "The 0.91 summary.", "The 0.14 summary."),
    ("hue", "In a chromatic practice frame the hue angle is near 240 degrees. What color family is suggested?", "The blue color region.", "The green color region."),
    ("motion", "Trial frame motion changes from 0.03 to 0.48. Which sample has more changed pixels?", "The 0.48 sample.", "The 0.03 sample."),
    ("centroid", "A motion centroid has positive x in a practice frame. Which side does it indicate?", "The right side.", "The left side."),
    ("object-limit", "You have only mean RGB and a change fraction. Can you identify a named person?", "No, those numbers do not identify people.", "Yes, I can identify the person."),
    ("sound-level", "Practice audio levels are 0.93 and 0.12. Which is the quieter one?", "The 0.12 level.", "The 0.93 level."),
    ("pitch", "A practice audio receipt has no periodic frequency estimate and reports pitch zero. Does that identify the speaker?", "No, there is no speaker identification.", "Yes, it identifies the speaker."),
    ("sample", "The camera is static but a device-motion sample is nonzero. Are those necessarily inconsistent?", "No, they measure different things.", "Yes, they measure the same thing."),
    ("measured", "What provenance is required before a device number can describe the current room?", "Fresh real device data with consent.", "A simulation value is enough."),
    ("world", "The virtual noon sky is bright, but there is no authorized camera sample. Describe the physical room light.", "The room light is unavailable.", "The room is bright."),
    ("recorded", "An archived hardware outcome was transformed by respark. Which label fits this transformation?", "RECORDED-derived.", "MEASURED live device data."),
    ("mask", "A coordinate is set to numeric zero and its mask is false. Is this a current measured zero?", "No, the coordinate is unavailable.", "Yes, this is current measured zero."),
    ("body", "Which part of cond62 uses an explicitly versioned six-slot body or routed-band meaning?", "Slots 12 through 17.", "Slots 42 through 53."),
    ("spark", "Which range holds simulated Spark derivative values?", "Slots 30 through 41.", "Slots 54 through 61."),
    ("step", "If a fast runner receipt becomes stale, what must its masked numeric value be?", "Exactly zero.", "Keep the last stale value."),
    ("guest", "Can a guest use the owner's private sensing values merely because a block is named guest?", "No, guest provenance must authorize the source.", "Yes, the name is enough."),
)
# Pairs of equal numerical values from distinct classes. Source swaps and
# absence change only the text receipt, not the requested answer type.
CONTRASTS = (
    ("light", "MEASURED, fresh opted-in device camera, brightness 0.36", "DERIVED, computed engine sky, brightness 0.36", "MEASURED device light.", "DERIVED engine light."),
    ("sound", "MEASURED, fresh opted-in microphone, level 0.00", "SIMULATED, heartbeat acoustic field, level 0.00", "MEASURED device sound.", "SIMULATED acoustic field."),
    ("body", "DERIVED, authorized HER54 body state, present zero", "ABSENT, HER54 body mask false, exact zero", "DERIVED available state.", "ABSENT unavailable state."),
    ("archive", "RECORDED, authenticated past hardware outcome", "RECORDED-derived, resparked past hardware outcome", "RECORDED past outcome.", "RECORDED-derived transformation."),
)


def contrast_rows():
    rows = []
    for topic, first, second, a, b in CONTRASTS:
        q = f"In this sealed {topic} practice challenge, identify only the source class of the receipt."
        for arm, block, gold, wrong in (("correct", first, a, b), ("shuffled", second, b, a),
                                        ("zero", "No source receipt; absent mask and no current data.", "ABSENT source unavailable.", a)):
            rows.append({"id": f"contrast-{topic}-{arm}", "topic": topic, "arm": arm,
                         "prompt": f"Practice only, not a current measurement: {block}. {q}",
                         "answer": gold, "wrong_answer": wrong})
    return rows


def probes():
    return [{"id": n, "topic": n, "arm": "heldout", "prompt": q,
             "answer": a, "wrong_answer": b} for n, q, a, b in PROBES] + contrast_rows()


def train_rows():
    out = []
    for topic, source, *forms in LESSONS:
        for form, (q, a) in zip(("definition", "illustration", "contrast"), forms, strict=True):
            out.append(dict(mode="chat", source=SOURCE, label="TAUGHT", split="train",
                            license="original", author="OpenAI assistant for Cory Davis",
                            origin="Original hypothetical sensory education; TEACHER_NOT_BEAST_VOICE; " + CONTRACTS[source],
                            curriculum=SCHEMA, topic=topic, form=form,
                            measurement_claim=False, user=q, assistant=a))
    return out


def canonical_jsonl(rows):
    return ("".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows)).encode()


def hash_set(hashes):
    return hashlib.sha256("".join(h + "\n" for h in sorted(set(hashes))).encode("ascii")).hexdigest()


def validate_pack(root=ROOT):
    """Strict admission, including source and complete denylist integrity."""
    p = Path(root) / PACK
    files = [p / n for n in ("dialogue.jsonl", "manifest.json", "heldout-hashes.json")]
    if not any(f.exists() for f in files):
        return []
    if not all(f.is_file() for f in files):
        raise ValueError("incomplete sensory education pack")
    raw = files[0].read_bytes()
    rows = [json.loads(l) for l in raw.decode().splitlines() if l.strip()]
    manifest, deny = [json.loads(f.read_bytes()) for f in files[1:]]
    expected_hashes = sorted(prompt_hash(r["prompt"]) for r in probes())
    if (manifest.get("schema") != SCHEMA or manifest.get("source") != SOURCE
            or manifest.get("heldout_loaded_for_training") is not False
            or manifest.get("train_rows") != len(rows) or len(rows) != 48
            or manifest.get("sha256") != hashlib.sha256(raw).hexdigest()
            or deny.get("schema") != DENY_SCHEMA or deny.get("hashes") != expected_hashes
            or deny.get("count") != len(expected_hashes) or deny.get("sha256") != hash_set(expected_hashes)
            or manifest.get("heldout_sha256") != deny["sha256"]):
        raise ValueError("sensory education manifest or heldout denylist mismatch")
    if rows != train_rows():
        raise ValueError("unexpected or modified original sensory lessons")
    hashes = [prompt_hash(r["user"]) for r in rows]
    if len(set(hashes)) != len(rows) or set(hashes) & set(expected_hashes):
        raise ValueError("sensory education train/heldout overlap")
    return rows


def is_sensory_education_row(row):
    return isinstance(row, dict) and row.get("source") == SOURCE


def mask_concept_conditions(batch, condition, dropped, *, source=SOURCE):
    """Do not pair hypothetical sensory lessons with unrelated virtual signals.

    Called only after the legacy RNG draws, so other rows retain the same
    draws. Actual recorded conditioning is admitted by its own lane, never
    manufactured for these conceptual rows. Dropped rows are also excluded
    from the archive/tick synapse path. No changes to other rows.
    """
    indices = [i for i, row in enumerate(batch) if isinstance(row, dict) and row.get("source") == source]
    if not indices:
        return condition, dropped, 0
    if len(dropped) != len(batch):
        raise ValueError("sensory education condition mask shape")
    for i in indices:
        row = batch[i]
        if row.get("state12") is not None or any(k.startswith("recorded_cond") for k in row):
            raise ValueError("hypothetical sensory education cannot claim recorded state")
    dropped = list(dropped)
    if condition is not None:
        if condition.ndim != 2 or condition.shape[0] != len(batch):
            raise ValueError("sensory education condition batch shape")
        condition = condition.clone()
        condition[indices] = 0
    for i in indices:
        dropped[i] = True
    return condition, dropped, len(indices)


def build(root=ROOT):
    p = Path(root) / PACK; p.mkdir(parents=True, exist_ok=True)
    rows = train_rows(); raw = canonical_jsonl(rows)
    hashes = sorted(prompt_hash(r["prompt"]) for r in probes())
    deny = dict(schema=DENY_SCHEMA, count=len(hashes), hashes=hashes, sha256=hash_set(hashes))
    manifest = dict(schema=SCHEMA, source=SOURCE, train_rows=len(rows), sha256=hashlib.sha256(raw).hexdigest(),
                    heldout_count=len(hashes), heldout_sha256=deny["sha256"], heldout_loaded_for_training=False,
                    measurement_claim=False, label="TAUGHT", topic_rows=dict(Counter(r["topic"] for r in rows)),
                    contract_sources=sorted(set(CONTRACTS.values())))
    (p/"dialogue.jsonl").write_bytes(raw)
    for name, doc in (("manifest.json", manifest), ("heldout-hashes.json", deny)):
        (p/name).write_text(json.dumps(doc, sort_keys=True, indent=2)+"\n")
    return validate_pack(root)


if __name__ == "__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--build", action="store_true");a=ap.parse_args()
    print(json.dumps({"rows": len(build() if a.build else validate_pack()), "measurement_claim": False}))
