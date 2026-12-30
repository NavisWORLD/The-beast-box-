"""Bind resumable Adam moments and sampling state to the selected training prefix."""

from copy import deepcopy


def capture(optimizer, generator, rng, *, attempted, applied, kind):
    if kind not in ("raw", "ema") or not 0 < applied <= attempted:
        raise ValueError("invalid selected training prefix")
    # state_dict contains references to live Adam tensors. The next step changes them.
    return {
        "optimizer": deepcopy(optimizer.state_dict()),
        "data_rng": generator.get_state().clone(),
        "rng": deepcopy(rng),
        "attempted": attempted,
        "applied": applied,
        "kind": kind,
    }


def restore(optimizer, generator, saved, *, attempted, applied, kind):
    if (saved["attempted"], saved["applied"], saved["kind"]) != (attempted, applied, kind):
        raise ValueError("selected optimizer prefix mismatch")
    optimizer.load_state_dict(saved["optimizer"])
    generator.set_state(saved["data_rng"])
    # Do not rewind the process-global stream used by other candidates.
    optimizer.zeref_kept_rng = saved["rng"]
    return {
        "schema": "zeref-kept-optimizer/v1",
        "attempted": attempted,
        "applied": applied,
        "weights": kind,
        "moments": "raw trajectory through selected update",
        "entries": len(optimizer.state),
        "data_rng_equal": generator.get_state().equal(saved["data_rng"]),
    }
