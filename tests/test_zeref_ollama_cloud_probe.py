import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from zeref_ollama_cloud_probe import probe


def test_model_tag_and_single_public_request():
    calls=[]
    def fake(path,key,data=None):
        calls.append((path,key,data))
        if path=="/api/tags":
            return 200,{"models":[{"name":"gemma4:latest"},{"name":"other"}]}
        return 200,{"message":{"content":"The Sun."}}
    summary=probe([("a","secret-A"),("b","secret-B")],fake)
    assert summary["chat_attempts"]==1
    assert summary["teacher_probe"]["answer_mentions_sun"]
    assert calls[-1][2]["model"]=="gemma4:latest"
    assert calls[-1][2]["options"]["num_predict"]==16
    assert "secret-A" not in str(summary) and "secret-B" not in str(summary)


def test_billing_failure_no_retry_or_body_leak():
    calls=[]
    def fake(path,key,data=None):
        calls.append(path)
        if path=="/api/tags":return 200,{"models":[{"name":"gemma4"}]}
        return 402,{"error":"secret", "message":{"content":"secret"}}
    summary=probe([("a","secret")],fake)
    assert summary["teacher_probe"]["chat_http"]==402 and summary["chat_attempts"]==1
    assert calls==["/api/tags","/api/chat"]
    assert "secret" not in str(summary)


def test_missing_key_or_model_no_chat():
    result=probe([("a",""),("b","secret")],lambda *_:(200,{"models":[{"name":"other"}]}))
    assert result["chat_attempts"]==0
    assert not result["model_list_checks"][0]["configured"]
