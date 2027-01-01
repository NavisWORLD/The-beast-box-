import json
from pathlib import Path
from beastbox.durable import DurableRuntime
from beastbox.memory_garden import run_skill, export_vault, plan_review
from beastbox.profiles import ProfileRegistry

def test_cst_memory_garden_native_runtime(tmp_path):
    rt=DurableRuntime(tmp_path/"beast")
    try:
        initial=rt.inspect()
        seed=run_skill(rt,"init")
        assert seed["source_checkpoint"]==initial["checkpoint_sha256"]
        assert run_skill(rt,"init")["status"]=="already_initialized"
        rt.respond("A pear is a fruit")
        first=run_skill(rt,"reflect")
        assert first["lessons"]==1
        assert run_skill(rt,"reflect")["lessons"]==0
        rt.respond("A pear is something you eat")
        assert run_skill(rt,"ruminate")["lessons"]==1
        med=run_skill(rt,"meditate")
        assert med["revisions"]==1
        proof=rt.inspect()
        assert proof["system_id"]==initial["system_id"]
        assert proof["valid"] is True
        review=plan_review(rt,"review")
        assert review["issues"][0]["severity"]=="review"
        redacted=export_vault(rt,tmp_path/"guest")
        assert len(redacted["files"])==7
        assert not any("pear" in p.read_text() for p in (tmp_path/"guest").glob("*.md"))
        private=export_vault(rt,tmp_path/"private",include_private=True)
        assert private["chain_head"]==proof["ledger_head"]
        assert "something you eat" in (tmp_path/"private"/"Lessons.md").read_text()
        assert "supersession" in (tmp_path/"private"/"Principles.md").read_text()
        assert rt.inspect()["checkpoint_sha256"]==proof["checkpoint_sha256"]
        assert rt.inspect()["memory"]["total"]>=initial["memory"]["total"] if "total" in proof["memory"] else True
        try:
            rt.store_external_memory("stale",expected_checkpoint=initial["checkpoint_sha256"])
            assert False
        except RuntimeError: pass
        assert rt.inspect()["checkpoint_sha256"]==proof["checkpoint_sha256"]
    finally: rt.close()

def test_new_profile_starter_and_separate_vault(tmp_path):
    registry=ProfileRegistry(tmp_path)
    a=registry.create("A");b=registry.create("B")
    for profile in (a,b):
        file=profile.root/"memory-garden"/"Principles.md"
        assert "Love first" in file.read_text()
        assert "chain_head: ABSENT" in file.read_text()
    assert a.root!=b.root
