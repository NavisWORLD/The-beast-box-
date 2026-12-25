#!/usr/bin/env python3
"""Fail-closed aggregation of parallel Zeref 006 variant legs.

2026-12-24 (Cory: "You decide :)"; decision: training compute speed).
The control and the four candidate workloads now run as parallel matrix
jobs instead of sequential steps in one 340-minute job. This script is
the only place their results are folded back into the single cycle
state the unchanged final scoring phase expects:

- every expected leg artifact must be present and valid, or nothing is
  selected (no partial selection, no best.json, no best-state.pt);
- candidates 0 to 2 must carry a trained receipt and candidate 3 must
  carry the job-clock skip receipt it carries today, so the dose and
  the selection pool are exactly what the sequential round produced;
- the winner is the same pairwise challenger_replaces fold, in index
  order, with each challenger judged against the selection bars its
  own leg measured, exactly as the sequential split round folded it;
- trainer logs are concatenated in variant order, the recovery pointer
  and the growth WIP are picked by the deterministic rules below, and
  the final phase then re-scores the pin and re-checks the winner
  against its own bars before any gate verdict (split_final_state).

Recovery pointer rule: if a candidate leg failed to produce a trained
receipt, the failed candidate with the most attempted updates (ties go
to the higher index) supplies the recovery snapshot, so interrupted
scoring still sees the furthest partial candidate. Otherwise the
highest-index candidate with a snapshot supplies it, matching the
sequential round where the last trained candidate wrote the pointer.
Growth WIP rule: the highest-index leg that produced one, matching the
sequential last-writer-wins file.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from zeref_training_recipe import challenger_replaces

VARIANTS = ["control", "candidate-0", "candidate-1", "candidate-2", "candidate-3"]
TRAINED = [0, 1, 2]
SKIPPED = [3]


def load_json(path):
    try:
        return json.loads(Path(path).read_text())
    except Exception:
        return None


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--legs", required=True, help="dir with one subdir per variant leg")
    parser.add_argument("--root", required=True, help="build/zeref-006 in the final job")
    parser.add_argument("--parent-path", default="", help="training parent checkpoint dir")
    args = parser.parse_args(argv)
    legs = Path(args.legs)
    root = Path(args.root)
    cycle = root / "cycle"
    cycle.mkdir(parents=True, exist_ok=True)
    failures = []

    # The prep artifact must have unpacked intact; without the shared
    # inputs the final phase would score a different round.
    for rel in ("chat-mix.jsonl", "inputs/native-evidence-manifest.json",
                "train-env.sh", "run-phase.sh", "spark-ticks.jsonl"):
        if not (root / rel).is_file():
            failures.append("prep file missing: " + rel)
    if args.parent_path and not (Path(args.parent_path) / "metadata.json").is_file():
        failures.append("training parent missing: " + args.parent_path)
    if not (root.parent / "public-14k" / "model.safetensors").is_file():
        failures.append("public 14000 reference missing")

    leg_dirs = {}
    for variant in VARIANTS:
        d = legs / variant
        if d.is_dir():
            leg_dirs[variant] = d
        else:
            failures.append("leg artifact missing: " + variant)

    # Trainer log in variant order, whatever legs produced one.
    log_parts = []
    for variant in VARIANTS:
        log = leg_dirs.get(variant, Path("/nonexistent")) / "trainer.log"
        if log.is_file():
            log_parts.append(log.read_bytes())
        elif variant in leg_dirs:
            failures.append("trainer log missing: " + variant)
    (root / "trainer.log").write_bytes(b"".join(log_parts))
    for variant in reversed(VARIANTS):
        hb = leg_dirs.get(variant, Path("/nonexistent")) / "heartbeat.json"
        if hb.is_file():
            shutil.copy2(hb, root / "heartbeat.json")
            break

    parent_sha = None
    control_dir = leg_dirs.get("control")
    if control_dir is not None:
        control = load_json(control_dir / "cycle" / "control.json")
        if not control or "control" not in control:
            failures.append("control receipt missing or invalid")
        else:
            parent_sha = control.get("parent_checkpoint_sha256")
            shutil.copy2(control_dir / "cycle" / "control.json", cycle / "control.json")
            clock = control_dir / "cycle" / "clock.json"
            if clock.is_file():
                shutil.copy2(clock, cycle / "clock.json")
            else:
                failures.append("control clock receipt missing")

    receipts = {}
    candidate_3_state = "missing"
    for ci in TRAINED + SKIPPED:
        variant = "candidate-%d" % ci
        d = leg_dirs.get(variant)
        if d is None:
            continue
        receipt_file = d / "cycle" / ("candidate-%d.json" % ci)
        data = load_json(receipt_file)
        if data is None:
            failures.append("candidate receipt missing or invalid: " + variant)
            continue
        shutil.copy2(receipt_file, cycle / ("candidate-%d.json" % ci))
        if ci in SKIPPED:
            candidate_3_state = "trained" if "rec" in data else "skipped" if "skipped" in data else "invalid"
            if "rec" in data:
                failures.append("candidate 3 trained; dose and selection pool would change")
            elif "skipped" not in data:
                failures.append("candidate 3 receipt is neither trained nor skipped")
            continue
        rec = data.get("rec")
        if not rec:
            failures.append("candidate did not train: " + variant)
            continue
        if rec.get("index") != ci:
            failures.append("candidate receipt index mismatch: " + variant)
            continue
        if parent_sha is None:
            parent_sha = data.get("parent_checkpoint_sha256")
        elif data.get("parent_checkpoint_sha256") != parent_sha:
            failures.append("candidate parent mismatch: " + variant)
            continue
        best = load_json(d / "cycle" / "best.json")
        state = d / "cycle" / "best-state.pt"
        if not best or best.get("index") != ci:
            failures.append("candidate best receipt mismatch: " + variant)
            continue
        if best.get("parent_checkpoint_sha256") != parent_sha:
            failures.append("candidate best parent mismatch: " + variant)
            continue
        if not state.is_file() or state.stat().st_size == 0:
            failures.append("candidate best state missing: " + variant)
            continue
        receipts[ci] = rec

    # Recovery pointer and growth WIP are copied even on failure, so
    # interrupted scoring and growth lineage keep their inputs. They
    # never feed selection.
    progress_by_variant = {}
    for variant in VARIANTS:
        d = leg_dirs.get(variant)
        if d is None:
            continue
        progress = load_json(d / "recovery-progress.json")
        if not progress:
            continue
        rel = Path(str(progress.get("checkpoint", "")))
        if rel.is_absolute() or ".." in rel.parts or not (d / rel).is_dir():
            continue
        expected = None if variant == "control" else int(variant.split("-")[1])
        if progress.get("candidate") != expected:
            continue
        if parent_sha and progress.get("parent_checkpoint_sha256") != parent_sha:
            continue
        progress_by_variant[variant] = (progress, rel)
    failed_candidates = [ci for ci in TRAINED if ci not in receipts]
    recovery_variant = None
    if failed_candidates:
        scored = []
        for ci in failed_candidates:
            variant = "candidate-%d" % ci
            if variant in progress_by_variant:
                attempted = progress_by_variant[variant][0].get("attempted_updates")
                scored.append((attempted if type(attempted) is int else -1, ci, variant))
        if scored:
            recovery_variant = max(scored)[2]
    if recovery_variant is None:
        for variant in reversed(VARIANTS):
            if variant in progress_by_variant:
                recovery_variant = variant
                break
    if recovery_variant is not None:
        progress, rel = progress_by_variant[recovery_variant]
        dest = root / rel
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(leg_dirs[recovery_variant] / rel, dest)
        (root / "recovery-progress.json").write_text(
            json.dumps(progress, sort_keys=True, indent=2))

    wip_dest = root / "growth" / "growth-wip-new.pt"
    wip_source = None
    for variant in reversed(VARIANTS):
        d = leg_dirs.get(variant)
        if d is not None and (d / "growth" / "growth-wip-new.pt").is_file():
            wip_source = d / "growth" / "growth-wip-new.pt"
            break
    if wip_source is not None:
        wip_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(wip_source, wip_dest)
    elif wip_dest.exists():
        wip_dest.unlink()

    winner = None
    if not failures and len(receipts) == len(TRAINED):
        incumbent = receipts[TRAINED[0]]
        for ci in TRAINED[1:]:
            challenger = receipts[ci]
            if challenger_replaces(incumbent, challenger,
                                   challenger.get("selection_bars")):
                incumbent = challenger
        winner = incumbent
        wi = winner["index"]
        shutil.copy2(leg_dirs["candidate-%d" % wi] / "cycle" / "best-state.pt",
                     cycle / "best-state.pt")
        best = {"index": wi, "chat_a_nll": winner["chat_a_nll"],
                "retention_nll": winner["retention_nll"],
                "selection_score": winner["selection_score"],
                "selection_bars": winner.get("selection_bars"),
                "effective_dose": winner["effective_dose"],
                "kept_step": winner["kept_step"],
                "ema_decay": winner["ema_decay"],
                "best_in_cycle": winner["best_in_cycle"],
                "recipe": winner["recipe"],
                "parent_checkpoint_sha256": parent_sha}
        (cycle / "best.json").write_text(json.dumps(best, sort_keys=True))
    else:
        # Never leave a selectable state behind on a partial round.
        for name in ("best.json", "best-state.pt"):
            stale = cycle / name
            if stale.exists():
                stale.unlink()
        if not failures:
            failures.append("trained candidate receipts incomplete")

    receipt = {"ok": winner is not None and not failures,
               "winner_index": winner["index"] if winner else None,
               "candidates_finished": sorted(receipts),
               "candidate_3": candidate_3_state,
               "recovery_variant": recovery_variant,
               "parent_checkpoint_sha256": parent_sha,
               "failures": failures}
    print("ZEREF_006_PARALLEL_AGGREGATE=" + json.dumps(receipt, sort_keys=True),
          flush=True)
    return 0 if receipt["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
