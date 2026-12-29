import hashlib
import json
from pathlib import Path

import pytest
import torch

from rawrphos.architecture.model import RawrphosConfig, RawrphosLM, tick_synapse_update, tick_synapse_checkpoint_receipt
from scripts import zeref_archive_synapse as a


@pytest.fixture
def table(tmp_path, monkeypatch):
    # Two full chunks and one partial chunk, synthetic fixture only.
    raw = bytes(((i*131 + i//7) % 256 for i in range(144)))
    path = tmp_path/"fixture.bin"
    path.write_bytes(raw)
    monkeypatch.setattr(a,"CHUNK",64)
    monkeypatch.setattr(a.dice,"TABLE_BYTES",len(raw))
    monkeypatch.setattr(a.dice,"TABLE_SHA256",hashlib.sha256(raw).hexdigest())
    monkeypatch.setattr(a,"verify_origin",lambda _: {"shots_by_class":{"fixture":len(raw)*8}})
    return path


def model():
    torch.manual_seed(91)
    return RawrphosLM(RawrphosConfig(vocab_size=256,d_model=32,n_heads=4,n_layers=2,
        state_mode="tri",cond54=True,cond54_direct=True,cond_extra_dim=8)).eval()


def inputs():
    g=torch.Generator().manual_seed(123)
    return torch.rand(8,36,generator=g)*2-1,torch.rand(8,8,generator=g)*2-1,torch.randn(8,32,generator=g)


def test_commits_once_and_matches_counterfactual(table):
    m=model(); state={}; arc=a.ArchiveSynapse(table,0); before=m.cond_in.weight.detach().clone()
    spark,step,post=inputs(); original=spark.clone()
    base=model()
    tick_synapse_update(base,spark,step,post,trace_state={},tick_id="applied-1",
                       runner_age_s=0.,learning_event=True,dropped=[False]*8)
    receipt, row=arc.apply(m,spark,step,post,accepted_step=1,trace_state=state,
                          dropped=[False]*8,protected_rows=[False]*8)
    delta=m.cond_in.weight.detach().double()-base.cond_in.weight.detach().double()
    assert torch.equal(spark,original)
    assert torch.equal(m.cond_in.weight[:,:18],before[:,:18])
    assert row["committed_native_updates"]==1 and row["counterfactual_committed_updates"]==0
    assert row["archive_marginal_vs_zero"]==float(delta[:,42:54].norm())>1e-9
    assert row["archive_marginal_vs_shuffled"]>1e-9
    assert row["applied"] and receipt["applied"]
    assert state["last_tick_id"]=="applied-1"
    actual=m.cond_in.weight.detach().clone()
    with pytest.raises(ValueError,match="step"):
        arc.apply(m,spark,step,post,accepted_step=1,trace_state=state,
                  dropped=[False]*8,protected_rows=[False]*8)
    assert torch.equal(m.cond_in.weight,actual)


def test_protected_recorded_and_dropped_rows_match_baseline(table):
    spark,step,post=inputs()
    for dropped,protected in (([True]*8,[False]*8),([False]*8,[True]*8)):
        m=model();base=model(); arc=a.ArchiveSynapse(table,0)
        tick_synapse_update(base,spark,step,post,trace_state={},tick_id="applied-1",
                           runner_age_s=0.,learning_event=True,dropped=dropped)
        _,r=arc.apply(m,spark,step,post,accepted_step=1,trace_state={},
                      dropped=dropped,protected_rows=protected)
        assert r["eligible_rows"]==0 and not r["applied"]
        assert r["archive_marginal_vs_zero"]==0 and torch.equal(m.cond_in.weight,base.cond_in.weight)


def test_unique_coverage_partial_and_kept_snapshot(table):
    m=model();state={}; arc=a.ArchiveSynapse(table,0); stats={}
    spark,step,post=inputs()
    for n in range(1,5):
        _,r=arc.apply(m,spark,step,post,accepted_step=n,trace_state=state,
                      dropped=[False]*8,protected_rows=[False]*8)
        a.accumulate(stats,r)
    assert stats["attempted"]==4 and stats["applied"]+stats["absent"]==4
    assert stats["unique_processed_bits"]==144*8
    assert stats["processed_bits"]==(144+64)*8
    assert stats["counterfactual_committed_updates"]==0
    assert state["round_path_spark"]<=.02 and state["round_path_step"]<=.02
    kept=tick_synapse_checkpoint_receipt(m); kept.update(kind="raw",applied_optimizer_steps=4)
    restored=tick_synapse_checkpoint_receipt(m,expected_sha256=kept["weights_sha256"])
    carried={"archive_synapse":stats,"kept_checkpoint":kept,
             "kept_checkpoint_restore":restored,"split_checkpoint_restore":restored}
    pin={"checkpoint_sha256":"a"*64,"training_steps":58864}
    p=a.promoted_archive_receipt(carried,pin)
    assert p["status"]=="training_applied_checkpoint_verified" and p["applied"]
    assert not p["live_heartbeat_weight_write"]
    assert not p["isolated_final_weight_contribution_proven"]
    carried["archive_synapse"]["counterfactual_committed_updates"]=1
    assert a.promoted_archive_receipt(carried,pin)["status"]=="invalid_receipt"


def test_tamper_fails_before_real_write(table):
    m=model(); before=m.cond_in.weight.detach().clone()
    arc=a.ArchiveSynapse(table,0)
    data=bytearray(table.read_bytes());data[0]^=1;table.write_bytes(data)
    with pytest.raises(ValueError,match="changed"):
        arc.apply(m,*inputs(),accepted_step=1,trace_state={},dropped=[False]*8,protected_rows=[False]*8)
    assert torch.equal(m.cond_in.weight,before)
    with pytest.raises(ValueError,match="hash"):
        a.ArchiveSynapse(table,0)


def test_workflow_training_and_mirror_wired():
    root=Path(__file__).resolve().parents[1]
    workflow=(root/".github/workflows/zeref-continuous-learning-006.yml").read_text()
    trainer=(root/"scripts/zeref_continuation_006.py").read_text()
    assert "ZEREF_ARCHIVE_SYNAPSE: '1'" in workflow
    assert "python scripts/zeref_recorded_table.py build/zeref-006/recorded-archive.bin" in workflow
    assert "build/zeref-006/spark-ticks.jsonl build/zeref-006/recorded-archive.bin" in workflow
    assert trainer.index('opt.step();applied+=1')<trainer.index('archive_synapse.apply(')
    assert 'kept_tick_receipt=json.loads(json.dumps(STEP_INFO["tick_synapse"]))' in trainer
    assert "promoted_archive_receipt(carried, pin)" in (root/"scripts/zeref_onyxx_layer.py").read_text()
