"""Pinned RAWRPHØS checkpoint readiness, without downloads or inference."""
import json
import os
import re
from pathlib import Path
import urllib.request

from beastbox.zeref_measurement_policy import MEASURE_2026_12_27, current_pin_policy_passed, sha256_string
from beastbox.providers import _local_opener
from beastbox.cgroup_memory import available_bytes, MIN_HEADROOM_BYTES

MODEL = "rawrphos-native"
BASE_STEP = 14000
BASE_SHA = "4e45850bfe7b3e2be1d5b12e1956286e1f3f8cfde7b01b70212ad75fbc8610a5"
PIN_PATH = Path(__file__).resolve().parent.parent / "apps/beastbox-cloud/lib/rawrphos-public-pin.json"


# 2026-11-12 2:37 PM CT, Cory: "Loosen both the training gate and the chat door".
# A promotion recorded under scripts/zeref_promotion_rule.py LOOSE_2026_11_12 may carry
# chat_not_worse=false (report-only now) but must carry candidate_leaks == 0 (hard).
# The strict 2026-10-22 shape (chat_not_worse true) is still accepted unchanged.
LOOSE_PROMOTION_RULE = "loose-2026-11-12"


def _promotion_rule_passed(promo):
    if not isinstance(promo,dict):
        return False
    tag = str(promo.get("release_tag",""))
    match = re.fullmatch(r"zeref-006-cycle-(\d+)-[0-9a-f]{12}",tag)
    if match and int(match.group(1))>121 and promo.get("promotion_rule")!=MEASURE_2026_12_27:
        return False
    if promo.get("promotion_rule")==MEASURE_2026_12_27:
        return current_pin_policy_passed(promo)
    if promo.get("chat_not_worse") is True:
        return True
    return (promo.get("promotion_rule") == LOOSE_PROMOTION_RULE
            and type(promo.get("candidate_leaks")) is int and promo.get("candidate_leaks") == 0
            and promo.get("promote") is True)


def _public_pin():
    """Serve the reviewed public pin; any malformed/unproven promotion keeps 14000."""
    try:
        pin = json.loads(PIN_PATH.read_text())
        promo = pin.get("promotion")
        if pin.get("schema") != "rawrphos-public-pin-v1" or pin.get("model_id") != MODEL:
            raise ValueError
        if promo is None:
            if (pin.get("training_steps"), pin.get("checkpoint_sha256")) != (BASE_STEP, BASE_SHA):
                raise ValueError
            return BASE_STEP, BASE_SHA
        step, sha = pin.get("training_steps"), pin.get("checkpoint_sha256")
        if (type(step) is not int or step <= BASE_STEP or not isinstance(sha, str) or len(sha) != 64
                or not _promotion_rule_passed(promo) or promo.get("baseline_sha256") != BASE_SHA
                or promo.get("candidate_sha256") != sha or not str(promo.get("release_tag", "")).startswith("zeref-006-cycle-")
                or len(str(promo.get("chat_eval_sha256", ""))) != 64):
            raise ValueError
        if promo.get("promotion_rule")==MEASURE_2026_12_27:
            if (not sha256_string(sha) or not promo["release_tag"].endswith(sha[:12])
                    or promo["rollback"]["training_steps"] >= step):
                raise ValueError
        return step, sha
    except (OSError, ValueError, TypeError, AttributeError):
        return BASE_STEP, BASE_SHA


STEP, SHA = _public_pin()
URL = "http://127.0.0.1:8767/v1"


def profile():
    return {"kind": "compatible", "model": MODEL, "base_url": URL,
            "allow_remote": False, "api_key_env": "RAWRPHOS_API_KEY"}


def status():
    result = {"choice": "rawrphos_native", "model": MODEL,
              "label": "RAWRPHØS Native — Local CPU (14K)" if STEP == BASE_STEP else f"RAWRPHØS Native — Local CPU (step {STEP})", "kind": "local",
              "configured": False, "requires_spend_approval": False,
              "readiness": "AVAILABLE_NOT_INSTALLED", "loaded_step": None}
    path = os.environ.get("RAWRPHOS_CHECKPOINT_PATH", "")
    if not path or not Path(path).exists():
        return result
    directory = Path(path)
    try:
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("unsafe directory")
        m, f = directory / "metadata.json", directory / "manifest.json"
        if m.is_symlink() or f.is_symlink():
            raise ValueError("unsafe metadata")
        if max(m.stat().st_size, f.stat().st_size) > 65536:
            raise ValueError("oversized metadata")
        metadata = json.loads(m.read_text())
        manifest = json.loads(f.read_text())
        if (metadata.get("model_id") != MODEL or metadata.get("lineage") != "native-from-scratch"
                or metadata.get("training_steps") != STEP or metadata.get("checkpoint_sha256") != SHA
                or manifest.get("schema") != "rawrphos-checkpoint-v1"
                or manifest.get("files", {}).get("model.safetensors") != SHA):
            raise ValueError("wrong checkpoint")
    except (OSError, ValueError, TypeError, AttributeError):
        result["readiness"] = "FAILED_CHECKPOINT_VERIFICATION"
        return result
    result["configured"] = True
    free = available_bytes()
    if free is not None and free < MIN_HEADROOM_BYTES:
        result["readiness"] = "INSUFFICIENT_RESOURCES"
        return result
    key = os.environ.get("RAWRPHOS_API_KEY", "")
    if len(key) < 32 or any(ch in key for ch in "\r\n"):
        result["readiness"] = "OFFLINE_OR_DISCONNECTED"
        return result
    request = urllib.request.Request(URL.removesuffix("/v1") + "/model/info",
                                     headers={"Authorization": "Bearer " + key})
    try:
        with _local_opener().open(request, timeout=5) as response:
            raw = response.read(16385)
            if response.status != 200 or len(raw) > 16384:
                raise ValueError("invalid server response")
        info = json.loads(raw)
    except (OSError, ValueError, TypeError):
        result["readiness"] = "OFFLINE_OR_DISCONNECTED"
        return result
    if (not isinstance(info, dict) or info.get("ready") is not True or info.get("model_id") != MODEL
            or info.get("lineage") != "native-from-scratch" or info.get("training_steps") != STEP
            or info.get("checkpoint_sha256") != SHA or info.get("serving_backend") != "pytorch-cpu"):
        result["readiness"] = "FAILED_CHECKPOINT_VERIFICATION"
        return result
    result.update(readiness="INSTALLED_AND_READY", loaded_step=STEP, checkpoint_sha256=SHA, cond54=info.get("cond54") is True, cond_extra_dim=info.get("cond_extra_dim") if type(info.get("cond_extra_dim")) is int else 0, cond_width=info.get("cond_width") if type(info.get("cond_width")) is int else 54)
    return result
