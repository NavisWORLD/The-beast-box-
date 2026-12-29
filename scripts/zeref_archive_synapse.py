"""Verified QC67 archive input to the native 006 tick synapse.

Only an accepted optimizer event may commit. The existing forward condition,
per-token memory update, trace, caps and checkpoint selection are unchanged.
The archive is mixed historical parity counts, not acquisition order and not
a live quantum signal. Matched scratch projections never commit model weights.
"""
from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from types import SimpleNamespace

from scripts.zeref_recorded_scan import CHUNK, _respark12
from scripts.zeref_recorded_table import PROOF, PROOF_SHA, dice, verify_origin

SCHEMA = "zeref-archive-tick-synapse/v1"
GAIN = 0.125
LABEL = "DERIVED from mixed RECORDED and UNVERIFIED archive parity counts"


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


class ArchiveSynapse:
    """Bounded read of a hash-pinned table, indexed by parent and accepted step."""

    def __init__(self, path, parent_step):
        self.path = Path(path)
        if type(parent_step) is not int or parent_step < 0:
            raise ValueError("invalid archive parent step")
        self.parent_step = parent_step
        self.provenance = verify_origin(PROOF.read_bytes())["shots_by_class"]
        self.hashes = []
        full = hashlib.sha256()
        size = 0
        with self.path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(CHUNK), b""):
                size += len(chunk)
                if size > dice.TABLE_BYTES:
                    raise ValueError("archive table length")
                full.update(chunk)
                self.hashes.append(_sha(chunk))
        if size != dice.TABLE_BYTES or full.hexdigest() != dice.TABLE_SHA256:
            raise ValueError("archive table hash mismatch")
        self.accepted_step = 0

    def rows(self, accepted_step, count):
        if accepted_step != self.accepted_step + 1 or not 1 <= count <= 256:
            raise ValueError("archive step or batch size mismatch")
        # Stable across seed variants, no random draw from the training RNG.
        index = (self.parent_step + accepted_step - 1) % len(self.hashes)
        with self.path.open("rb") as stream:
            stream.seek(index * CHUNK)
            chunk = stream.read(CHUNK)
        if _sha(chunk) != self.hashes[index]:
            raise ValueError("archive changed after preflight")
        if len(chunk) < count:
            raise ValueError("archive chunk smaller than batch")
        # Every byte is assigned once. Irregular batch sizes and final
        # partial archive chunks cannot silently discard parity counts.
        rows = [_respark12(chunk[i * len(chunk)//count:(i+1)*len(chunk)//count])
                for i in range(count)]
        info = {"chunk_index": index, "chunk_sha256": self.hashes[index],
                "start_bit": index * CHUNK * 8, "chunk_bits": len(chunk) * 8,
                "end_bit_exclusive": (index * CHUNK + len(chunk)) * 8}
        return rows, info

    def apply(self, model, spark, step, posts, *, accepted_step,
              trace_state, dropped, protected_rows):
        import torch
        from rawrphos.architecture.model import tick_synapse_update

        if spark.ndim != 2 or spark.shape[1] != 36 or model.cond_in.weight.shape[1] != 62:
            raise ValueError("archive requires existing cond62")
        count = spark.shape[0]
        rows, info = self.rows(accepted_step, count)
        drop = torch.as_tensor(dropped, dtype=torch.bool, device=spark.device)
        protect = torch.as_tensor(protected_rows, dtype=torch.bool, device=spark.device)
        if drop.shape != (count,) or protect.shape != (count,):
            raise ValueError("archive row mask mismatch")
        keep = ~(drop | protect)
        pre = torch.tensor(rows, dtype=spark.dtype, device=spark.device)

        def blend(archive):
            out = spark.detach().clone()
            # Bounded additive input only to existing recorded-derived slots.
            out[keep, 24:36] = (out[keep, 24:36] + GAIN * archive[keep]).clamp(-1., 1.)
            return out

        correct = blend(pre)
        shuffled_pre = pre.clone()
        shuffled_pre[keep] = pre[keep].roll(1, dims=0)
        shuffled = blend(shuffled_pre)
        zero = spark.detach().clone()
        before = model.cond_in.weight.detach().clone()
        kwargs = dict(tick_id=f"applied-{accepted_step}", runner_age_s=0.0,
                      learning_event=True, dropped=dropped)
        # The native function operates on a tiny tensor-only scratch model.
        # It must never see the production parameter or real eligibility state
        # in a counterfactual. No forward, optimizer, token write or commit.
        def project(signal):
            scratch = SimpleNamespace(config=model.config, state_width=model.state_width,
                                      cond_in=SimpleNamespace(weight=before.clone()))
            scratch_trace = copy.deepcopy(trace_state)
            result = tick_synapse_update(scratch, signal, step, posts,
                                         trace_state=scratch_trace, **kwargs)
            return scratch.cond_in.weight, result

        correct_weight, correct_receipt = project(correct)
        shuffled_weight, shuffled_receipt = project(shuffled)
        zero_weight, zero_receipt = project(zero)
        if not torch.equal(model.cond_in.weight.detach(), before):
            raise ValueError("counterfactual committed model weights")
        # Exactly one native tick-synapse commit to the real model and trace.
        actual_receipt = tick_synapse_update(model, correct, step, posts,
                                             trace_state=trace_state, **kwargs)
        after = model.cond_in.weight.detach()
        if not torch.equal(after, correct_weight) or actual_receipt != correct_receipt:
            raise ValueError("native archive projection did not match commit")
        self.accepted_step = accepted_step
        delta = after.double() - before.double()
        marginal = after.double() - zero_weight.double()
        shuffled_marginal = after.double() - shuffled_weight.double()
        archive_norm = float(marginal[:, 42:54].norm())
        if not bool(keep.any()) and bool(marginal.count_nonzero()):
            raise ValueError("absent or protected rows altered archive counterfactual")
        chunk_bytes = info["chunk_bits"]//8
        eligible_bits = sum(((i+1)*chunk_bytes//count - i*chunk_bytes//count)*8
                            for i, allowed in enumerate(keep.tolist()) if allowed)
        receipt = dict(info, eligible_bits=eligible_bits,
                       excluded_bits=info["chunk_bits"]-eligible_bits, schema=SCHEMA, label=LABEL, table_sha256=dice.TABLE_SHA256,
                       proof_sha256=PROOF_SHA, parent_step=self.parent_step,
                       accepted_step=accepted_step, eligible_rows=int(keep.sum()),
                       protected_or_dropped_rows=count-int(keep.sum()), batch_rows=count,
                       gain=GAIN, actual_pre_delta_norm=float((correct-zero).double().norm()),
                       spark_intended_correct=actual_receipt["spark_columns_18_53_intended_delta_norm"],
                       spark_intended_shuffled=shuffled_receipt["spark_columns_18_53_intended_delta_norm"],
                       spark_intended_zero=zero_receipt["spark_columns_18_53_intended_delta_norm"],
                       actual_archive_slot_delta=float(delta[:, 42:54].norm()),
                       archive_marginal_vs_zero=archive_norm,
                       archive_marginal_vs_shuffled=float(shuffled_marginal[:, 42:54].norm()),
                       other_spark_marginal_vs_zero=float(marginal[:, 18:42].norm()),
                       step_marginal_vs_zero=float(marginal[:, 54:62].norm()),
                       archive_marginal_nonzero=archive_norm > actual_receipt["applied_threshold"],
                       applied=(bool(actual_receipt["applied"]) and
                                float(delta[:,42:54].norm()) > actual_receipt["applied_threshold"] and
                                archive_norm > actual_receipt["applied_threshold"]),
                       committed_native_updates=1, counterfactual_committed_updates=0,
                       raw_shot_order="UNVERIFIED", forward_condition_changed=False,
                       marginal_semantics="same-step matched scratch projection, not whole-round causal displacement")
        return actual_receipt, receipt


def accumulate(summary, receipt):
    """Retained via the existing selected raw/EMA checkpoint receipt."""
    if not summary:
        summary.update(schema=SCHEMA, label=LABEL, gain=GAIN,
                       table_sha256=receipt["table_sha256"], proof_sha256=receipt["proof_sha256"],
                       attempted=0, applied=0, absent=0, processed_bits=0,
                       eligible_bits=0, excluded_bits=0, chunks={},
                       marginal_vs_zero_path=0.0, marginal_vs_shuffled_path=0.0,
                       actual_archive_slot_delta_path=0.0,
                       committed_native_updates=0, counterfactual_committed_updates=0,
                       scope="candidate training, not live until normal promotion/export")
    if (receipt["accepted_step"] != summary["attempted"] + 1
            or receipt["table_sha256"] != summary["table_sha256"]
            or receipt["proof_sha256"] != summary["proof_sha256"]
            or receipt["committed_native_updates"] != 1
            or receipt["counterfactual_committed_updates"] != 0
            or receipt["eligible_bits"] + receipt["excluded_bits"] != receipt["chunk_bits"]):
        raise ValueError("archive receipt sequence or provenance mismatch")
    summary["attempted"] += 1
    summary["applied" if receipt["applied"] else "absent"] += 1
    summary["processed_bits"] += receipt["chunk_bits"]
    summary["eligible_bits"] += receipt["eligible_bits"]
    summary["excluded_bits"] += receipt["excluded_bits"]
    summary["chunks"][str(receipt["chunk_index"])] = receipt["chunk_bits"]
    summary["unique_processed_bits"] = sum(summary["chunks"].values())
    summary["marginal_vs_zero_path"] += receipt["archive_marginal_vs_zero"]
    summary["marginal_vs_shuffled_path"] += receipt["archive_marginal_vs_shuffled"]
    summary["actual_archive_slot_delta_path"] += receipt["actual_archive_slot_delta"]
    summary["committed_native_updates"] += receipt["committed_native_updates"]
    summary["last_receipt"] = receipt


def promoted_archive_receipt(carried, pin):
    """Surface only a valid selected checkpoint receipt, not scan telemetry."""
    import math
    archive = carried.get("archive_synapse")
    kept = carried.get("kept_checkpoint") or {}
    restored = carried.get("kept_checkpoint_restore") or {}
    split = carried.get("split_checkpoint_restore") or {}
    if not isinstance(archive, dict) or archive.get("schema") != SCHEMA:
        return {"status": "unavailable", "applied": False}
    attempted, applied, absent = (archive.get(k) for k in ("attempted", "applied", "absent"))
    valid = (
        all(type(v) is int and v >= 0 for v in (attempted, applied, absent))
        and attempted > 0 and attempted == applied + absent
        and attempted == kept.get("applied_optimizer_steps") == archive.get("committed_native_updates")
        and archive.get("counterfactual_committed_updates") == 0
        and archive.get("table_sha256") == dice.TABLE_SHA256
        and archive.get("proof_sha256") == PROOF_SHA
        and archive.get("label") == LABEL and archive.get("gain") == GAIN
        and restored.get("hash_verified") is True and split.get("hash_verified") is True
        and isinstance(kept.get("weights_sha256"),str)
        and kept["weights_sha256"] == restored.get("weights_sha256") == split.get("weights_sha256")
        and isinstance(pin,dict) and isinstance(pin.get("checkpoint_sha256"),str)
        and type(pin.get("training_steps")) is int
    )
    for key in ("marginal_vs_zero_path", "marginal_vs_shuffled_path", "actual_archive_slot_delta_path"):
        v = archive.get(key)
        valid = valid and type(v) in (float,int) and math.isfinite(v) and v >= 0
    if not valid:
        return {"status": "invalid_receipt", "applied": False}
    return {"status": "training_applied_checkpoint_verified" if applied else "recorded_no_applied_archive_marginal",
            "applied": applied > 0, "label": LABEL,
            "source_pin_step": pin["training_steps"], "source_checkpoint_sha256": pin["checkpoint_sha256"],
            "selected_snapshot_kind": kept.get("kind"),
            "selected_checkpoint_weights_sha256": kept["weights_sha256"],
            "checkpoint_restore_verified": True, "candidate_training_receipt": archive,
            "live_heartbeat_weight_write": False,
            "isolated_final_weight_contribution_proven": False}
