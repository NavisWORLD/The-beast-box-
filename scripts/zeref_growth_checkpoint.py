"""Grow a verified RAWRPHOS checkpoint and append immutable generation receipts.

This path uses real safetensors checkpoints and RawrphosLM.grow_depth. It is
unbounded by a parameter-count ceiling. Runner memory and disk remain physical
limits. Snapshots are inference-only candidates until independently trained
and gated. No pin or R_pin is modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tempfile
import urllib.request

import torch
from safetensors.torch import save_file, load_file

from rawrphos.architecture.model import RawrphosConfig, RawrphosLM, grow_depth
from rawrphos.training.checkpoint import load_checkpoint, parameter_hash, hash_file

PIN_STEP = 48304
PIN_LAYERS = 44
PIN_PARAMETER_COUNT = 22653912
PIN_SHA = "84fae433b0639b3b9bc19dd787e3d4961854c35e73824116d931763bcab5cdd4"
PIN_ARCHIVE_SHA = "6194f4eb1747f187e88d0786dc7148e2d5394fe1c1e339ada98f8792fb367489"
PIN_URL = (
    "https://github.com/NavisWORLD/The-beast-box-/releases/download/"
    "zeref-006-cycle-94-84fae433b063/zeref-006-cycle-94-84fae433b063.tar.gz"
)
QC67_REPO = "phera-ra/QC67_cosmo"
QC67_REV = "b414724c627300c41b099dcc6853766d08fd27a4"
LINEAGE_FILE = "generations.jsonl"
TOLERANCE = 1e-5



def build_growth_manifest(run_id: str, layers_before: int, layers_after: int, notes: str) -> dict:
    return {
        "run_id": run_id,
        "layers_before": layers_before,
        "layers_after": layers_after,
        "notes": notes,
    }


def write_growth_manifest(manifest_dict: dict, manifest_path: Path) -> None:
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(manifest_dict, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


def canonical(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def seed_for_generation(base_sha: str, generation: int) -> int:
    digest = hashlib.sha256((QC67_REV + ":" + base_sha + ":" + str(generation)).encode()).digest()
    return int.from_bytes(digest[:8], "big") % (2**63 - 1)


def safe_extract_checkpoint(archive: Path, destination: Path) -> Path:
    import tarfile

    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts or not name.parts:
                raise ValueError("unsafe archive path")
            if not (member.isfile() or member.isdir()):
                raise ValueError("archive contains unsupported link or special file")
        tar.extractall(destination, members=members, filter="data")
    candidates = [p.parent for p in destination.rglob("manifest.json") if p.parent.is_dir()]
    if len(candidates) != 1:
        raise ValueError("archive must contain exactly one checkpoint bundle")
    return candidates[0]


def acquire_pinned_checkpoint(workdir: Path) -> Path:
    workdir.mkdir(parents=True, exist_ok=True)
    archive = workdir / "pinned-48304.tar.gz"
    digest = hashlib.sha256()
    size = 0
    with urllib.request.urlopen(PIN_URL, timeout=180) as response, archive.open("wb") as output:
        if not response.geturl().startswith("https://"):
            raise ValueError("checkpoint download must remain HTTPS")
        while chunk := response.read(1024 * 1024):
            size += len(chunk)
            if size > 400 * 1024 * 1024:
                raise ValueError("pinned checkpoint archive exceeded expected maximum")
            digest.update(chunk)
            output.write(chunk)
        output.flush()
        os.fsync(output.fileno())
    if digest.hexdigest() != PIN_ARCHIVE_SHA:
        raise ValueError("pinned release archive SHA-256 mismatch")
    return safe_extract_checkpoint(archive, workdir / "extracted")


def verify_lineage(output: Path, base_sha: str) -> list[dict]:
    path = output / LINEAGE_FILE
    if not path.exists():
        return []
    records = []
    previous = base_sha
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        chain_sha = record.pop("chain_sha256", None)
        if record.get("previous_chain_sha256") != previous:
            raise ValueError("generation lineage previous hash mismatch")
        expected = sha256_bytes(previous.encode("ascii") + canonical(record))
        if chain_sha != expected:
            raise ValueError("generation lineage hash mismatch")
        folder = output / ("generation-%08d" % record["generation"])
        manifest_path = folder / "manifest.json"
        if not manifest_path.is_file() or manifest_path.is_symlink():
            raise ValueError("generation snapshot manifest is missing")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schema") != "rawrphos-growth-snapshot-v1":
            raise ValueError("generation snapshot manifest schema is invalid")
        files = manifest.get("files", {})
        if set(files) != {"model.safetensors", "config.json", "receipt.json"}:
            raise ValueError("generation snapshot manifest file set is invalid")
        for name, digest in files.items():
            target = folder / name
            if target.is_symlink() or not target.is_file() or hash_file(target) != digest:
                raise ValueError("generation snapshot file hash mismatch: " + name)
        if files["model.safetensors"] != record["model_file_sha256"]:
            raise ValueError("generation model file hash differs from lineage record")
        record["chain_sha256"] = chain_sha
        previous = chain_sha
        records.append(record)
    return records


def append_lineage(output: Path, record: dict, previous_chain: str) -> dict:
    line_record = dict(record)
    line_record["previous_chain_sha256"] = previous_chain
    line_record["chain_sha256"] = sha256_bytes(previous_chain.encode("ascii") + canonical(line_record))
    path = output / LINEAGE_FILE
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line_record, sort_keys=True, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return line_record


def load_latest_generation(records: list[dict], output: Path) -> RawrphosLM | None:
    if not records:
        return None
    last = records[-1]
    folder = output / ("generation-%08d" % last["generation"])
    if not folder.is_dir():
        raise ValueError("latest append-only generation snapshot is missing")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("schema") != "rawrphos-growth-snapshot-v1":
        raise ValueError("latest snapshot manifest schema is invalid")
    for name, digest in manifest.get("files", {}).items():
        target = folder / name
        if target.is_symlink() or not target.is_file() or hash_file(target) != digest:
            raise ValueError("latest snapshot file hash mismatch: " + name)
    if manifest["files"].get("model.safetensors") != last["model_file_sha256"]:
        raise ValueError("lineage model file SHA-256 does not match snapshot manifest")
    config = RawrphosConfig.from_dict(json.loads((folder / "config.json").read_text(encoding="utf-8")))
    model = RawrphosLM(config)
    weights = load_file(str(folder / "model.safetensors"), device="cpu")
    model.load_state_dict(weights, strict=True)
    model.eval()
    if parameter_hash(model) != last["checkpoint_sha256"]:
        raise ValueError("latest snapshot parameter SHA-256 does not match lineage")
    return model


def create_generation(model: RawrphosLM, output: Path, generation: int, add_layers: int,
                     parent_sha: str, source_pin_sha: str) -> tuple[RawrphosLM, dict]:
    folder = output / ("generation-%08d" % generation)
    if folder.exists():
        raise FileExistsError("generation snapshot already exists")
    grown, _fresh = grow_depth(model, add=add_layers)
    grown.eval()
    seed = seed_for_generation(source_pin_sha, generation)
    generator = torch.Generator(device="cpu").manual_seed(seed)
    ids = torch.randint(0, grown.config.vocab_size, (1, 12), generator=generator, dtype=torch.long)
    with torch.inference_mode():
        source_logits = model(ids)["logits"].float()
        expanded_logits = grown(ids)["logits"].float()
    max_abs = float((expanded_logits - source_logits).abs().max().item())
    if max_abs >= TOLERANCE:
        raise AssertionError("growth init logits parity exceeded 1e-5: %.12g" % max_abs)
    params_before = model.parameter_count()
    params_after = grown.parameter_count()
    if params_after <= params_before:
        raise AssertionError("generation must add parameters")

    staging = Path(tempfile.mkdtemp(prefix=".generation-stage-", dir=output))
    try:
        temp_weights = staging / "model.safetensors"
        save_file({k: v.detach().cpu().contiguous() for k, v in grown.state_dict().items()}, str(temp_weights))
        config = grown.config.to_dict()
        write_growth_manifest(config, staging / "config.json")
        weights_sha = hash_file(temp_weights)
        checkpoint_sha = parameter_hash(grown)
        record = {
            "schema": "rawrphos-growth-generation-v1",
            "generation": generation,
            "source_pin_sha256": source_pin_sha,
            "parent_checkpoint_sha256": parent_sha,
            "checkpoint_sha256": checkpoint_sha,
            "model_file_sha256": weights_sha,
            "parent_parameters": params_before,
            "parameters": params_after,
            "parent_layers": model.config.n_layers,
            "layers": grown.config.n_layers,
            "added_layers": add_layers,
            "qc67_seed": seed,
            "qc67_seed_source": QC67_REPO + "@" + QC67_REV,
            "qc67_seed_note": "Revision-derived deterministic test workload seed; no QPU data used in this test.",
            "parity_max_abs": max_abs,
            "parity_tolerance": TOLERANCE,
            "status": "inference-only initialization snapshot, not trained or promoted",
            "max_parameters": None,
        }
        write_growth_manifest(record, staging / "receipt.json")
        manifest = {
            "schema": "rawrphos-growth-snapshot-v1",
            "files": {
                "model.safetensors": weights_sha,
                "config.json": hash_file(staging / "config.json"),
                "receipt.json": hash_file(staging / "receipt.json"),
            },
        }
        write_growth_manifest(manifest, staging / "manifest.json")
        os.replace(staging, folder)
    finally:
        if staging.exists():
            import shutil
            shutil.rmtree(staging)
    return grown, record


def grow_checkpoint(checkpoint: Path, output: Path, generations: int = 2, add_layers: int = 2,
                    until_parameters: int | None = None,
                    expected_sha: str = PIN_SHA, expected_step: int = PIN_STEP) -> dict:
    if generations < 1 or add_layers < 1:
        raise ValueError("generations and add_layers must be positive")
    if until_parameters is not None and until_parameters < 1:
        raise ValueError("until_parameters must be positive when set")
    if output.exists() and not output.is_dir():
        raise ValueError("output path must be a directory")
    output.mkdir(parents=True, exist_ok=True)
    loaded = load_checkpoint(checkpoint, require_trained=True,
                             expected_checkpoint_sha256=expected_sha,
                             load_training_state=False)
    metadata = loaded["metadata"]
    if metadata.get("training_steps") != expected_step:
        raise ValueError("unexpected source checkpoint optimizer step")
    if metadata.get("parameter_count") != PIN_PARAMETER_COUNT:
        raise ValueError("pinned checkpoint parameter count differs from the verified 44-layer receipt")
    if loaded["config"].n_layers != PIN_LAYERS:
        raise ValueError("pinned checkpoint layer count differs from the verified receipt")
    model = loaded["model"].cpu().eval()
    base_sha = metadata["checkpoint_sha256"]
    records = verify_lineage(output, base_sha)
    latest = load_latest_generation(records, output)
    if latest is not None:
        model = latest
        parent_sha = records[-1]["checkpoint_sha256"]
        next_generation = records[-1]["generation"] + 1
    else:
        parent_sha = base_sha
        next_generation = 1
    created = []
    while len(created) < generations or (until_parameters is not None and model.parameter_count() <= until_parameters):
        generation = next_generation + len(created)
        grown, record = create_generation(model, output, generation, add_layers, parent_sha, base_sha)
        chained = append_lineage(output, record, records[-1]["chain_sha256"] if records else base_sha)
        records.append(chained)
        created.append(chained)
        model = grown
        parent_sha = chained["checkpoint_sha256"]
    return {
        "schema": "rawrphos-growth-run-v1",
        "base_checkpoint_sha256": base_sha,
        "base_training_steps": expected_step,
        "base_parameters": loaded["metadata"]["parameter_count"],
        "base_layers": loaded["config"].n_layers,
        "latest_generation": records[-1]["generation"],
        "latest_layers": model.config.n_layers,
        "latest_parameters": model.parameter_count(),
        "target_parameters": until_parameters,
        "target_exceeded": (until_parameters is None or model.parameter_count() > until_parameters),
        "generations_created": len(created),
        "generation_receipts": created,
        "lineage_file": str(output / LINEAGE_FILE),
        "lineage_append_only": True,
        "max_parameters": None,
        "qc67_seed_source": QC67_REPO + "@" + QC67_REV,
        "r_pin_preserved": True,
        "promoted": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, help="verified checkpoint directory")
    parser.add_argument("--download-pinned", action="store_true", help="download and verify the public 48,304-step pin release")
    parser.add_argument("--workdir", type=Path, default=Path("build/pinned-growth-source"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--generations", type=int, default=2)
    parser.add_argument("--add-layers", type=int, default=2)
    parser.add_argument("--until-parameters", type=int, help="keep appending generations until the parameter count exceeds this target")
    parser.add_argument("--expected-sha256", default=PIN_SHA)
    parser.add_argument("--expected-step", type=int, default=PIN_STEP)
    args = parser.parse_args()
    checkpoint = acquire_pinned_checkpoint(args.workdir) if args.download_pinned else args.checkpoint
    if checkpoint is None:
        parser.error("provide --checkpoint or --download-pinned")
    result = grow_checkpoint(checkpoint, args.output, args.generations, args.add_layers,
                             args.until_parameters, args.expected_sha256, args.expected_step)
    print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
