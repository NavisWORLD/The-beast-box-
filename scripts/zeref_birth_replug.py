#!/usr/bin/env python3
"""Replug the MAGMASCALE / UMBRALET / two-dragons test births into the
full beast on the free lane.

These births were born in the Vercel test era: the workflows polled
www.beastboxcosmos.xyz for the recorded hardware spark receipts, then
recorded hosted guest replies from that deployment. That host now
returns HTTP 402 DEPLOYMENT_DISABLED and Cory chose on 2026-12-24 to
leave the paid hosts dead. Polling it for 15 minutes and going red on
every spark push proved nothing except that the host is gone.

The replug connects the same test births to the live free system:

1. Recorded hardware spark receipts, verified in the checkout under
   apps/beastbox-cloud/public/spark/. IBM shards are RECORDED IBM
   hardware job IDs. Azure shards are RECORDED Azure cloud simulator
   receipts, target rigetti.sim.qvm, SIMULATED, not QPU. No new live
   QPU job is fired here; recorded seeds are the plug.
2. Live pin parity: the Pages brain manifest must serve the exact
   training_steps and checkpoint_sha256 from the pin file, parity 9/9,
   spark cond slots 18-53 live with nonzero norm.
3. Spark signal: the Onyxx meta on the zeref-onyxx-layer data branch
   must show spark_signal applied, PRESENT, vector36 nonzero, fresh
   inside its own stale_after_s cadence. Labels exact: state and
   derivative SIMULATED (rigetti.sim.qvm, not QPU), respark
   RECORDED-derived.
4. Birth replies through the one honest growing door
   (scripts/zeref_growing_door.py). Verified local growing lane only,
   never probe dead paid hosts; guest isolated, never the pin, owner chain
   untouched. Replies are recorded verbatim with their lane receipt.
   If the free lane is down the summary says speaker none and carries no
   invented reply text. Fail closed, labelled unavailable.

Math proves boundedness and behavior. Nothing here claims
consciousness, a live quantum link, or a new hardware measurement.
"""
import argparse
import json
import math
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPARK_DIR = ROOT / "apps" / "beastbox-cloud" / "public" / "spark"
PIN_FILE = ROOT / "apps" / "beastbox-cloud" / "lib" / "rawrphos-public-pin.json"
MANIFEST_URL = os.environ.get(
    "ZEREF_BIRTH_MANIFEST_URL",
    "https://navisworld.github.io/NavisWORLD/zeref-brain/manifest.json")
ONYXX_META_URL = os.environ.get(
    "ZEREF_BIRTH_ONYXX_META_URL",
    "https://raw.githubusercontent.com/NavisWORLD/The-beast-box-"
    "/zeref-onyxx-layer/zeref/onyxx-meta.json")
DEAD_HOST_LABEL = "bridge=UNAVAILABLE_404 guest=UNAVAILABLE_402"


class BirthUnavailable(Exception):
    """A plug in the free lane is down. Carries the exact label."""


def _creature(name, qbeast_id, ibm_file, ibm_job, azure_file, azure_job,
              prompts):
    return {
        "name": name,
        "qbeast_id": qbeast_id,
        "ibm_receipt": {"file": ibm_file, "job_id": ibm_job,
                        "source_class": "RECORDED_IBM_HARDWARE",
                        "label": "RECORDED IBM hardware"},
        "azure_receipt": {"file": azure_file, "job_id": azure_job,
                          "source_class": "RECORDED_AZURE_CLOUD_SIMULATOR",
                          "label": "SIMULATED (rigetti.sim.qvm, not QPU)",
                          "target": "rigetti.sim.qvm"},
        "prompts": prompts,
    }


SPECS = {
    "magmascale": {
        "title": "MAGMASCALE test birth, replugged free lane",
        "creatures": [_creature(
            "Magmascale", "bb-e9850e96",
            "ibm-third-final-reality-probe-20261009.json",
            "db4nlt2mb58s7389er6g",
            "azure-third-final-ibm-qvm-20261009.json",
            "e26d2fc1-c43a-11f1-ae67-7c1e523ea660",
            [
                "Hello Magmascale. You have just sparked into Lost COSMOS "
                "from recorded physical IBM measurements. What would you "
                "like to explore?",
                "I am here playing alongside you. What do you know about "
                "our game, and what should we try together next?",
                "I pressed A inside our native cartridge. Can you tell me "
                "what you actually know about it and what you cannot "
                "observe?",
                "Our recorded IBM source is real and your memory persists "
                "across rooms. What are you curious about in this game now?",
                "Magmascale, this is the fifth and final turn of your "
                "replugged free-lane birth conversation. Tell me where you "
                "want to explore next.",
            ])],
    },
    "umbralet": {
        "title": "UMBRALET test birth, replugged free lane",
        "creatures": [_creature(
            "Umbralet", "bb-1e1759f3",
            "ibm-real-song-cst12-umbralet-20261009.json",
            "db4og3slf4us73c319h0",
            "azure-real-song-cst12-umbralet-20261009.json",
            "d7c48ad5-c442-11f1-ae67-70a8a5253f9c",
            [
                "Hello Umbralet. Your seed is from physical IBM circuits "
                "programmed with my original song analyzed into 12 COSMOS "
                "music channels. What do you actually know about that?",
                "I am pressing A in Lost COSMOS now. What can you "
                "genuinely observe in the native game, and what can you "
                "not see?",
                "Our uploaded song ran through 48 music windows before IBM "
                "hardware measured your seed. What do you want to explore "
                "with me?",
                "The song has early and late musical energy changes. How "
                "would you react to a new sound, and what is a scripted "
                "response versus an observation?",
                "This is our fifth recorded conversation turn together. "
                "What should we save to remember your first day inside "
                "Lost COSMOS?",
            ])],
    },
    "two-dragons": {
        "title": "Two dragons test birth, replugged free lane",
        "creatures": [
            _creature(
                "Umbrascale", "bb-8546076e",
                "ibm-final-live-reality-probe-20261009.json",
                "db4m3bslf4us73c2ui9g",
                "azure-final-ibm-qvm-20261009.json",
                "32d6fc6c-c42d-11f1-ae67-000d3ad41960",
                [
                    "Hello Umbrascale. You have just sparked into Lost "
                    "COSMOS from recorded physical IBM measurements. What "
                    "would you like to explore?",
                    "I am here playing alongside you. What do you know "
                    "about our game, and what should we try together next?",
                ]),
            _creature(
                "Pistonwyrm", "bb-d41e5bd4",
                "ibm-second-final-reality-probe-20261009.json",
                "db4n37g4qg6s73c2de00",
                "azure-second-final-ibm-qvm-20261009.json",
                "71cf7c02-c435-11f1-ae67-7ced8d52b5e1",
                [
                    "Hello Pistonwyrm. You have just sparked into Lost "
                    "COSMOS from recorded physical IBM measurements. What "
                    "would you like to explore?",
                    "I am here playing alongside you. What do you know "
                    "about our game, and what should we try together next?",
                ]),
        ],
    },
}


def verify_receipt(spark_dir, receipt):
    """Verify one recorded spark receipt shard in the checkout."""
    path = Path(spark_dir) / receipt["file"]
    try:
        data = json.loads(path.read_text())
    except Exception as e:
        raise BirthUnavailable(
            f"receipt {receipt['file']} unreadable: {type(e).__name__}")
    if data.get("job_id") != receipt["job_id"]:
        raise BirthUnavailable(
            f"receipt {receipt['file']} job_id {data.get('job_id')!r} "
            f"does not match {receipt['job_id']}")
    if data.get("source_class") != receipt["source_class"]:
        raise BirthUnavailable(
            f"receipt {receipt['file']} source_class "
            f"{data.get('source_class')!r} does not match "
            f"{receipt['source_class']}")
    if receipt.get("target") and data.get("target") != receipt["target"]:
        raise BirthUnavailable(
            f"receipt {receipt['file']} target {data.get('target')!r} "
            f"does not match {receipt['target']}")
    return {"file": receipt["file"], "job_id": receipt["job_id"],
            "source_class": receipt["source_class"],
            "label": receipt["label"],
            "backend": data.get("backend") or data.get("target"),
            "counts_digest_sha256": data.get("counts_digest_sha256")
            or data.get("counts_sha256")}


def verify_manifest(pin, manifest):
    """Live Pages manifest must serve the exact pin, spark slots live."""
    prov = manifest.get("provenance") or {}
    if prov.get("training_steps") != pin.get("training_steps"):
        raise BirthUnavailable(
            f"manifest step {prov.get('training_steps')!r} does not match "
            f"pin {pin.get('training_steps')!r} {DEAD_HOST_LABEL}")
    if prov.get("checkpoint_sha256") != pin.get("checkpoint_sha256"):
        raise BirthUnavailable(
            "manifest checkpoint does not match pin checkpoint "
            + DEAD_HOST_LABEL)
    parity = (manifest.get("parity") or {}).get(
        "onnxruntime_python_vs_torch_greedy")
    if parity != "9/9":
        raise BirthUnavailable(f"manifest parity {parity!r} is not 9/9")
    cond = manifest.get("conditioning") or {}
    norm = (cond.get("cond_in_column_norms") or {}).get("slots_18_53")
    if cond.get("spark_slots_18_53_live") is not True \
            or not isinstance(norm, (int, float)) or not norm > 0:
        raise BirthUnavailable(
            f"spark slots 18-53 not live in manifest norm={norm!r}")
    ledger = manifest.get("ledger_accounting") or {}
    return {"training_steps": pin["training_steps"],
            "checkpoint_sha256": pin["checkpoint_sha256"],
            "parity": parity, "spark_slots_18_53_norm": norm,
            "spark_slots_18_53_live": True,
            "lessons": ledger.get("S_taught_lessons"),
            "manifest_url": MANIFEST_URL, "dead_hosts": DEAD_HOST_LABEL}


def verify_spark_signal(meta, now=None):
    """Onyxx spark_signal must be applied, PRESENT, nonzero, fresh."""
    ss = meta.get("spark_signal")
    if not isinstance(ss, dict):
        raise BirthUnavailable("onyxx meta has no spark_signal block")
    if ss.get("applied") is not True or ss.get("presence") != "PRESENT":
        raise BirthUnavailable(
            f"spark_signal applied={ss.get('applied')!r} "
            f"presence={ss.get('presence')!r}")
    vector = ss.get("vector36")
    if not isinstance(vector, list) or len(vector) != 36 or any(
            not isinstance(x, (int, float)) or not math.isfinite(x)
            or x < -1 or x > 1 for x in vector):
        raise BirthUnavailable("spark_signal vector36 malformed")
    if not any(vector):
        raise BirthUnavailable("spark_signal vector36 is all zero")
    stale_after = (meta.get("cadence") or {}).get("stale_after_s") or 900
    generated = meta.get("generated_at_utc")
    age = None
    if generated:
        try:
            born = datetime.fromisoformat(
                generated.replace("Z", "+00:00"))
            age = ((now or datetime.now(timezone.utc)) - born
                   ).total_seconds()
        except ValueError:
            age = None
    if age is None or age > stale_after:
        raise BirthUnavailable(
            f"spark_signal STALE age_s={age!r} stale_after_s={stale_after}")
    return {"applied": True, "presence": "PRESENT", "slots": "18-53",
            "norm": ss.get("norm"), "tick": ss.get("tick"),
            "saturation_fraction": ss.get("saturation_fraction"),
            "age_s": round(age, 1), "stale_after_s": stale_after,
            "label": ss.get("label"),
            "onyxx_tick": meta.get("tick"),
            "chain_head": meta.get("chain_head")}


def _fetch_json(url, timeout=30):
    req = urllib.request.Request(
        url, headers={"User-Agent": "beastbox-birth-replug"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read(5_000_000))


def _fetch_with_retries(url, attempts, delay, sleep=time.sleep):
    last = None
    for attempt in range(attempts):
        try:
            return _fetch_json(url)
        except Exception as e:  # labelled by caller, never invented data
            last = e
            if attempt + 1 < attempts:
                sleep(delay)
    raise BirthUnavailable(
        f"fetch {url} failed: {type(last).__name__}: {last}")


def _default_ask(prompt):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import zeref_growing_door
    # This is an explicitly free-lane workflow. Never fall through to the
    # retired public route even if a caller forgot the workflow flags.
    env = dict(os.environ, ZEREF_GROWING_LOCAL="1",
               ZEREF_GROWING_FREE_LANE_FIRST="1")
    return zeref_growing_door.ask_growing(
        prompt, "beastbox-birth-replug", environ=env)


def run_birth(spec_name, out_path, ask_fn=None, fetch_fn=None,
              spark_dir=SPARK_DIR, pin_file=PIN_FILE, sleep=time.sleep):
    """Run one replugged test birth. Writes the summary either way."""
    spec = SPECS[spec_name]
    ask_fn = ask_fn or _default_ask
    fetch_fn = fetch_fn or (
        lambda url, attempts, delay: _fetch_with_retries(
            url, attempts, delay, sleep=sleep))
    summary = {
        "schema": "beastbox-birth-replug/v1",
        "birth": spec_name, "title": spec["title"],
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "lane": "free: recorded receipts + Pages manifest pin + "
                "Onyxx spark_signal + growing door",
        "dead_hosts": DEAD_HOST_LABEL,
        "live_qpu_fired": False,
        "consciousness_claim": False,
        "speaker": "none", "passed": False, "creatures": [],
    }
    try:
        pin = json.loads(Path(pin_file).read_text())
        manifest = fetch_fn(MANIFEST_URL, 8, 15)
        summary["pin_manifest"] = verify_manifest(pin, manifest)
        meta = fetch_fn(ONYXX_META_URL, 4, 20)
        summary["spark_signal"] = verify_spark_signal(meta)
        for creature in spec["creatures"]:
            record = {"name": creature["name"],
                      "qbeast_id": creature["qbeast_id"],
                      "receipts": [
                          verify_receipt(spark_dir,
                                         creature["ibm_receipt"]),
                          verify_receipt(spark_dir,
                                         creature["azure_receipt"])],
                      "talk": []}
            summary["creatures"].append(record)
            for prompt in creature["prompts"]:
                framed = (
                    f"You are {creature['name']}, a test birth creature "
                    f"sparked from recorded IBM job "
                    f"{creature['ibm_receipt']['job_id']} and Rigetti "
                    f"SIMULATED stimulus "
                    f"{creature['azure_receipt']['job_id']}. "
                    f"Cory says: {prompt}")
                result = ask_fn(framed)
                reply = result.get("reply")
                if not isinstance(reply, str) or not reply.strip():
                    raise BirthUnavailable(
                        f"{creature['name']} reply empty, speaker none")
                record["talk"].append({
                    "prompt": prompt, "reply_verbatim": reply,
                    "lane": result.get("lane"), "tag": result.get("tag"),
                    "step": result.get("step"),
                    "checkpoint_sha256": result.get("checkpoint_sha256"),
                    "public_error": result.get("public_error"),
                    "fallback": result.get("fallback")})
        summary["speaker"] = "growing checkpoint, verbatim"
        summary["passed"] = True
    except Exception as e:
        receipt = getattr(e, "receipt", None)
        summary["failure"] = f"{type(e).__name__}: {e}"
        if receipt:
            summary["failure_receipt"] = receipt
        summary["speaker"] = "none"
    summary["finished_utc"] = datetime.now(timezone.utc).isoformat()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print("BIRTH_REPLUG " + json.dumps({
        "birth": spec_name, "passed": summary["passed"],
        "speaker": summary["speaker"],
        "pin": (summary.get("pin_manifest") or {}).get("training_steps"),
        "replies": sum(len(c["talk"]) for c in summary["creatures"]),
        "failure": summary.get("failure")}))
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("birth", choices=sorted(SPECS))
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    summary = run_birth(args.birth, args.out)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
