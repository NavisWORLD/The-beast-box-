"""Pure-stdlib JSON helpers for immutable RAWRPHOS growth manifests."""
import json
from pathlib import Path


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
