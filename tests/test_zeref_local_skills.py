from pathlib import Path
import json
import hashlib
import pytest
from scripts import zeref_local_skills as skills
from scripts import zeref_talk_github as talk


def catalog():
    return skills.verify_catalog((skills.ROOT / skills.CATALOG).read_bytes())


@pytest.mark.parametrize("query,expected", [
    ("Can you describe the camera light?", "sense"),
    ("Please calculate the sum", "calculate"),
    ("What did I tell you earlier about books?", "remember"),
    ("Define the word tundra", "define"),
    ("Compare the difference between the two materials", "compare"),
    ("Explain how the pump works", "explain"),
    ("Summarize this article", "summarize"),
    ("Clarify what my question meant", "clarify"),
])
def test_independent_procedure_routing(query, expected):
    r = skills.route_catalog(catalog(), query)
    assert r["status"] == "selected"
    assert r["skill"] == expected
    assert r["signature_verified"] is True
    assert r["confidence"] >= .75
    assert "TEACHER_NOT_BEAST_VOICE" in r["guidance"]
    assert r["external_calls"] == 0 and r["new_hebbian_writes"] == 0
    assert r["training_admission"] == "none"
    assert r["guidance_sha256"] == hashlib.sha256(r["guidance"].encode()).hexdigest()


@pytest.mark.parametrize("query,status", [
    ("Hello Zeref", "heldout_screened"),
    ("camera", "no_match"),
    ("What is two plus two?", "heldout_screened"),
    ("My secret word is hazel", "private_or_unsupported_query"),
    ("What is my email at test@example.com", "private_or_unsupported_query"),
    ("Describe camera at 1234567890", "private_or_unsupported_query"),
    ("PLANETARY sample compare between two", "private_or_unsupported_query"),
])
def test_negative_controls(query, status):
    r = skills.route_catalog(catalog(), query)
    assert r["status"] == status and "guidance" not in r


def test_signature_tamper_and_eval_route():
    data = json.loads((skills.ROOT / skills.CATALOG).read_bytes())
    data["payload"] = data["payload"].replace("Use the fresh signal", "Use the forged signal")
    data["sha256"] = hashlib.sha256(data["payload"].encode()).hexdigest()
    with pytest.raises(Exception):
        skills.verify_catalog(json.dumps(data).encode())
    assert skills.route_catalog(catalog(), "What do you see?", evaluation=True)["status"] == "evaluation_disabled"


def test_native_prompt_budget_and_receipt():
    q = "Can you describe the camera light?"
    selected = skills.route_catalog(catalog(), q)
    block = selected["guidance"]
    messages, receipt = talk.assemble_talk_messages([], q, "Senses DERIVED: brightness .2", skill_block=block)
    assert messages[-1] == {"role": "user", "content": q}
    assert messages[-2] == {"role": "system", "content": block}
    assert receipt["planetary_skill_present"]
    assert skills.consumed_receipt(selected, present=True)["status"] == "attached"
    messages, receipt = talk.assemble_talk_messages([], q, "Senses DERIVED: brightness .2", max_prompt_bytes=25, skill_block=block)
    assert not receipt["planetary_skill_present"]
    assert all(m["content"] != block for m in messages)
    assert skills.consumed_receipt(selected, present=False)["status"] == "budget_dropped"
    assert "guidance" not in skills.consumed_receipt(selected, present=True)


def test_current_source_screen_fail_closed(monkeypatch):
    from scripts import zeref_educational_screen as screen
    monkeypatch.setattr(screen, "_gate_hashes", lambda: {screen.prompt_hash("Can you describe the camera light?")})
    assert skills.select_skill("Can you describe the camera light?")["status"] == "heldout_screened"
    assert skills.select_skill("What do you see?", root=Path("/nonexistent"))["status"] == "unavailable"
