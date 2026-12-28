"""Explicit disposable native archive Hebbian profile, never a promotion path.

Use admitted public dictionary training rows and the normal native optimizer
and tick-synapse functions. The experimental archive pre signal belongs to
the tick write only, not the model's live cond62 producer. Matched arms
preserve the existing one update per accepted optimizer step.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

from scripts.zeref_educational_screen import screen_mix_rows, verify_mix_rows
from scripts.zeref_recorded_archive_probe import ARMS, chunks, pre_rows, sha_file
from scripts.zeref_recorded_table import PROOF, PROOF_SHA, dice, verify_origin
from scripts.zeref_served_shape import encode_chat_row
from scripts.zeref_onyxx_publish import digest

PROFILE = "archive-native-training-diagnostic/v1"
ROWS = 8
LABEL = "DERIVED from mixed RECORDED and UNVERIFIED parity counts"


class ArchiveTickProfile:
    """Verified table input for explicitly disposable candidate training only."""

    def __init__(self, table, source_checkpoint, profile, arm):
        from scripts.zeref_loop46 import PIN
        if profile != PROFILE or arm not in ARMS:
            raise ValueError("explicit experimental profile and valid arm required")
        self.arm = arm
        self.source_checkpoint = source_checkpoint
        if source_checkpoint != PIN:
            raise ValueError("unreviewed source checkpoint")
        self.lineage = verify_origin(PROOF.read_bytes())["shots_by_class"]
        # First fail-closed verification before any update can happen.
        self.chunk_hashes = [hashlib.sha256(chunk).hexdigest()
                             for chunk in chunks(table)]
        self.rows = iter(chunks(table))
        self.trace = {}
        self.step = 0
        self.processed = 0

    def apply(self, model, posts, *, accepted_step):
        """One archive-synapse attempt after one actual accepted optimizer step."""
        if accepted_step != self.step + 1 or posts.shape[0] != ROWS:
            raise ValueError("duplicate, skipped or mis-sized experimental step")
        data = next(self.rows)
        if hashlib.sha256(data).hexdigest() != self.chunk_hashes[self.step]:
            raise ValueError("archive changed after preflight")
        import torch
        from rawrphos.architecture.model import tick_synapse_update
        pre = pre_rows(data, self.arm)
        before = model.cond_in.weight.detach().clone()
        receipt = tick_synapse_update(
            model, pre, torch.zeros(ROWS, 8), posts,
            trace_state=self.trace, tick_id=f"archive-trained-{accepted_step}",
            learning_event=True)
        delta = model.cond_in.weight.detach().double() - before.double()
        actual = float(delta[:, 18:54].norm())
        if (bool(delta[:, :18].count_nonzero()) or bool(delta[:, 54:].count_nonzero())
                or abs(actual - receipt["spark_columns_18_53_delta_norm"]) > 1e-12
                or (self.arm == "zero" and bool(delta.count_nonzero()))):
            raise ValueError("experimental archive destination mismatch")
        self.processed += len(data) * 8
        self.step += 1
        return {
            "profile": PROFILE, "arm": self.arm, "step": self.step,
            "label": LABEL, "source_checkpoint_sha256": self.source_checkpoint,
            "table_sha256": dice.TABLE_SHA256, "proof_sha256": PROOF_SHA,
            "chunk_sha256": hashlib.sha256(data).hexdigest(),
            "chunk_count": len(data) * 8, "processed": self.processed,
            "pre_sha256": digest({"pre": pre}),
            "actual_spark_delta": actual,
            "actual_archive_slots_delta": float(delta[:, 42:54].norm()),
            "native_receipt": receipt, "production_transform": False,
            "live_write": False,
        }


def admitted_rows(path):
    """Existing licensed, reviewed public dictionary lessons only."""
    data = Path(path).read_bytes()
    picked = []
    seen = set()
    for line in data.splitlines():
        row = json.loads(line)
        p = row.get("provenance") or {}
        if (row.get("mode") != "chat" or row.get("label") != "TAUGHT"
                or row.get("license") != "CC-BY-SA-4.0"
                or p.get("label") != "TEACHER_NOT_BEAST_VOICE"
                or p.get("teacher_review_passed") is not True
                or p.get("source_lane") != "zeref-dictionary-shelf"
                or p.get("dictionary_license") != "CC-BY-SA-4.0"
                or not str(p.get("dictionary_source_url", "")).startswith(
                    "https://en.wiktionary.org/wiki/")):
            continue
        key = row["user"]
        if key not in seen:
            picked.append(row)
            seen.add(key)
    kept, screen = screen_mix_rows(picked)
    confirmed = verify_mix_rows(kept)
    if confirmed["excluded_rows"] or confirmed["invalid_rows"]:
        raise ValueError("training-only archive profile screen failed")
    return kept, screen, hashlib.sha256(data).hexdigest()


def run(table, checkpoint, corpus, out, profile, updates):
    import torch
    from safetensors.torch import save_file, load_file
    from scripts.zeref_loop46 import engine, PIN
    if profile != PROFILE or not 1 <= updates <= 8:
        raise ValueError("explicit bounded disposable profile required")
    e = engine(checkpoint)
    model = e.model
    checkpoint_file = checkpoint / "model.safetensors"
    if sha_file(checkpoint_file) != PIN:
        raise ValueError("checkpoint provenance failed")
    rows, screen, corpus_sha = admitted_rows(corpus)
    examples = []
    for row in rows:
        example = encode_chat_row(e.tokenizer.encode, row)
        if example is None:
            continue
        examples.append((example, digest(row)))
    if len(examples) < ROWS * updates:
        raise ValueError("insufficient screened training rows")
    examples = examples[:ROWS * updates]
    # Train the ordinary final normalization parameters only. All other
    # base parameters are frozen; native archive writes only cond_in.
    model.requires_grad_(False)
    model.norm.requires_grad_(True)
    baseline = {k: v.detach().clone() for k, v in model.state_dict().items()}
    out.mkdir(parents=True, exist_ok=False)
    results, final = {}, {}
    journal_head = "genesis"
    with (out / "journal.jsonl").open("x") as journal:
        for arm in ARMS:
            model.load_state_dict(baseline)
            model.eval()
            opt = torch.optim.AdamW(model.norm.parameters(), lr=1e-4,
                                    weight_decay=0.0)
            hook = ArchiveTickProfile(table, PIN, profile, arm)
            losses = []
            applied = 0
            for n in range(updates):
                batch = examples[n*ROWS:(n+1)*ROWS]
                length = max(len(e_["input"]) for e_, _ in batch)
                x = torch.tensor([e_["input"] + [0]*(length-len(e_["input"]))
                                  for e_, _ in batch], dtype=torch.long)
                y = torch.tensor([e_["target"] + [-100]*(length-len(e_["target"]))
                                  for e_, _ in batch], dtype=torch.long)
                mask = torch.tensor([[True]*len(e_["input"]) + [False]*(length-len(e_["input"]))
                                     for e_, _ in batch], dtype=torch.bool)
                opt.zero_grad(set_to_none=True)
                # Zero forward condition preserves matched base optimizer
                # doses and isolates actual archive Hebbian destination.
                loss = model(x, targets=y, attention_mask=mask,
                             condition54=torch.zeros(ROWS,62))["loss"]
                if not bool(torch.isfinite(loss)):
                    raise ValueError("nonfinite training loss")
                loss.backward()
                grad = float(torch.nn.utils.clip_grad_norm_(model.norm.parameters(),1.0,
                                                             error_if_nonfinite=True))
                opt.step()
                posts = model.token(x).detach().mean(1)
                receipt = hook.apply(model, posts, accepted_step=n+1)
                losses.append(float(loss.detach()))
                applied += bool(receipt["native_receipt"]["applied"])
                event = dict(receipt, training_row_sha256=[h for _,h in batch],
                             target_tokens=int((y!=-100).sum()), training_loss=losses[-1],
                             optimizer_gradient_norm=grad, optimizer_steps=n+1,
                             optimizer_parameters="norm_only", previous=journal_head)
                journal_head = digest(event)
                journal.write(json.dumps(dict(event,seal=journal_head), sort_keys=True,
                                         allow_nan=False)+"\n")
            changed = sorted(k for k,v in model.state_dict().items()
                             if not torch.equal(v,baseline[k]))
            if any(k!="cond_in.weight" and not k.startswith("norm.") for k in changed):
                raise ValueError("experimental profile modified frozen base")
            q = model.cond_in.weight.detach().clone()
            final[arm] = q
            receipt_file = out/(arm+"-weights.safetensors")
            # This contains only experimental parameters, never a serving brain.
            save_file({k:model.state_dict()[k].detach().cpu().contiguous()
                       for k in ("cond_in.weight", *[k for k in changed if k.startswith("norm.")])},
                      str(receipt_file))
            restored = load_file(str(receipt_file))
            if not torch.equal(restored["cond_in.weight"],q):
                raise ValueError("experimental reload mismatch")
            results[arm] = {"optimizer_steps":updates,"archive_attempted":updates,
                "archive_applied":applied,"processed_counts":hook.processed,
                "losses":losses,"changed_tensors":changed,"artifact_sha256":sha_file(receipt_file),
                "archive_slots_net":float((q[:,42:54].double()-baseline["cond_in.weight"][:,42:54].double()).norm())}
    model.load_state_dict(baseline)
    if sha_file(checkpoint_file) != PIN or sha_file(table) != dice.TABLE_SHA256:
        raise ValueError("source checkpoint or archive modified")
    if not torch.equal(final["zero"],baseline["cond_in.weight"]):
        raise ValueError("absent archive altered native condition weights")
    diff = final["correct"].double()-final["shuffled"].double()
    summary = {
        "profile":PROFILE,"source_checkpoint_sha256":PIN,
        "table_sha256":dice.TABLE_SHA256,"corpus_sha256":corpus_sha,
        "screen":screen,"train_rows_each_arm":ROWS*updates,"optimizer_parameter_scope":"norm_only",
        "total_archive_counts":dice.TABLE_BITS,"processed_each_arm":results["correct"]["processed_counts"],
        "unprocessed_each_arm":dice.TABLE_BITS-results["correct"]["processed_counts"],
        "dropped":0,
        "semantic_alignment_claim":False,"production_transform":False,"live_write":False,
        "promotable_checkpoint":False,"source_unchanged":True,
        "exact_archive_slots_correct_shuffled_delta":float(diff[:,42:54].norm()),
        "other_slots_correct_shuffled_delta":float(diff[:,:42].norm())+float(diff[:,54:].norm()),
        "journal_head":journal_head,"journal_sha256":sha_file(out/"journal.jsonl"),"arms":results,
        "lineage":verify_origin(PROOF.read_bytes())["shots_by_class"],"label":LABEL,
    }
    (out/"summary.json").write_text(json.dumps(summary,sort_keys=True,indent=2,allow_nan=False)+"\n")
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("table","checkpoint","corpus","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--profile",required=True,choices=(PROFILE,))
    parser.add_argument("--updates",type=int,default=4)
    args=parser.parse_args()
    print(json.dumps(run(args.table,args.checkpoint,args.corpus,args.out,args.profile,args.updates),sort_keys=True))
if __name__=="__main__":
    main()
