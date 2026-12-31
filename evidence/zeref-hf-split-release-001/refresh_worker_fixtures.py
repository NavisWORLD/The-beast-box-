"""Generate independent native Torch references for the exact reviewed release pin.

Historical fixtures supply only immutable synthetic prompts/condition inputs.
Never reuse expected tokens or executed-pass counts from a different checkpoint.
"""
import argparse
import hashlib
import json
from pathlib import Path

import torch

from rawrphos.training.checkpoint import load_checkpoint, parameter_hash
from beastbox.zeref_hf_loop46 import HuggingFaceLoop46, load_hf_sidecar
from beastbox.zeref_hf_loop46_cache import HFCausalLoop


def select(logits, generated):
    z = logits[0].clone()
    if generated:
        seen = sorted(set(generated))
        v = z[seen]
        z[seen] = torch.where(v > 0, v / 1.15, v * 1.15)
    if len(generated) >= 3:
        for i in range(len(generated) - 2):
            if generated[i:i+2] == generated[-2:]:
                z[generated[i+2]] = -torch.inf
    return int(z.argmax())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("root", type=Path)
    parser.add_argument("request", type=Path)
    args = parser.parse_args()
    pin = json.loads(args.request.read_text())["checkpoint_sha256"]
    export = json.loads((args.root / "split-shadow/export-receipt.json").read_text())
    assert export["checkpoint"] == pin
    fixtures = args.root / "web/fixtures.json"
    historical = fixtures.read_bytes()
    inputs = [f for f in json.loads(historical) if f["mode"] == "hard" and f["tau"] == .9]
    assert len(inputs) == 2
    torch.set_num_threads(2)
    bundle = load_checkpoint(args.checkpoint, expected_checkpoint_sha256=pin, load_training_state=False)
    model = bundle["model"].eval()
    side = HuggingFaceLoop46(model, load_hf_sidecar(args.root / "chunks")).eval()
    before = parameter_hash(model)
    fresh = []
    with torch.inference_mode():
        for f in inputs:
            ids = torch.tensor([f["ids"]], dtype=torch.long)
            cond = torch.tensor([f["condition62"]], dtype=torch.float32)
            reference = HFCausalLoop(model, side, mode="hard", tau=.9)
            scope = object()
            cache = None
            generated, passes = [], []
            current = ids
            for i in range(5):
                result, cache = reference.advance(current, scope=scope, cache=cache, condition62=cond)
                passes.extend(result["telemetry"][-2]["executed_passes"])
                logits = result["logits"][:, -1]
                if i < 4:
                    token = select(logits, generated)
                    generated.append(token)
                    current = torch.tensor([[token]], dtype=torch.long)
            full = torch.cat((ids, torch.tensor([generated], dtype=torch.long)), dim=1)
            whole, whole_cache = reference.advance(full, scope=object(), condition62=cond)
            assert cache.positions == whole_cache.positions == len(f["ids"]) + 4
            assert passes == whole["telemetry"][-2]["executed_passes"]
            assert torch.allclose(logits, whole["logits"][:, -1], rtol=2e-4, atol=3e-5)
            assert torch.allclose(cache.base[-1]["hebbian_fast"], whole_cache.base[-1]["hebbian_fast"], rtol=2e-4, atol=3e-5)
            row = {k: f[k] for k in ("seed", "mode", "passes", "tau", "ids", "condition62", "eos")}
            row.update(expected=generated, executed=passes, referenceCheckpoint=pin)
            fresh.append(row)
            print("EXACT_NATIVE_REFERENCE", json.dumps(row), flush=True)
    assert parameter_hash(model) == before
    fixtures.write_text(json.dumps(fresh, indent=2) + "\n")
    receipt = {"checkpoint": pin, "historical_input_source_sha256": hashlib.sha256(historical).hexdigest(),
               "reference_sha256": hashlib.sha256(fixtures.read_bytes()).hexdigest(),
               "cases": len(fresh), "parameter_hash": before, "restored": True, "durable_writes": 0}
    (args.root / "native-reference-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")


if __name__ == "__main__":
    main()
