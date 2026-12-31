"""Bounded live provider diagnostic; never prints credentials or provider bodies."""
import json
import os
import sys
import re
import urllib.error
import urllib.request
from pathlib import Path

UPSTREAM = "https://ollama.com"
LIMIT = 256 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(path, key, data=None):
    if path not in ("/api/tags", "/api/chat"):
        raise ValueError("unexpected path")
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    try:
        req = urllib.request.Request(UPSTREAM + path, headers=headers, data=body)
        with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
            raw = response.read(LIMIT + 1)
            if len(raw) > LIMIT:
                return response.status, None
            return response.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (OSError, ValueError):
        return None, None


def probe(keys, call=request):
    checks = []
    candidates = []
    for name, key in keys:
        if not key:
            checks.append({"credential": name, "configured": False})
            continue
        status, body = call("/api/tags", key)
        models = body.get("models") if isinstance(body, dict) else None
        available = []
        if status == 200 and isinstance(models, list):
            for model in models:
                if isinstance(model, dict):
                    tag = model.get("name") or model.get("model")
                    if isinstance(tag, str) and re.fullmatch(r"gemma4(?::[A-Za-z0-9_.-]{1,70})?", tag, re.I):
                        available.append(tag)
            available = sorted(set(available))
        checks.append({"credential": name, "configured": True, "tags_http": status,
                       "listed_model_count": len(models) if isinstance(models,list) else None,
                       "gemma4_tags": available})
        if available:
            # Exact catalog tags only, prefer the user's unqualified model.
            preferred = min(available,key=lambda t:(t.lower()!="gemma4",t.lower()!="gemma4:latest",t))
            candidates.append((name,key,preferred))
    result = {"schema":"zeref-ollama-cloud-probe/v1","label":"MEASURED",
              "model_list_checks":checks,"chat_attempts":0,
              "production_routing_changed":False,"teacher_role":"TEACHER_NOT_BEAST_VOICE"}
    if candidates:
        name,key,model=candidates[0]
        result["chat_attempts"]=1
        status,body=call("/api/chat",key,{"model":model,"stream":False,
                                     "options":{"num_predict":16,"temperature":0},
                                     "messages":[{"role":"user","content":"For a short public science lesson, name the star at the center of our solar system."}]})
        msg=body.get("message") if isinstance(body,dict) else None
        answer=msg.get("content") if isinstance(msg,dict) else None
        answer_ok=isinstance(answer,str) and bool(answer.strip()) and all(
            secret not in answer for _,secret in keys if secret)
        result["teacher_probe"]={"credential":name,"model":model,"chat_http":status,
                                 "nonempty_safe_reply":bool(answer_ok),
                                 "answer_mentions_sun":bool(answer_ok and re.search(r"\bsun\b",answer,re.I))}
    return result


def auth_only_probe(keys, call=request):
    """Compare a known-invalid bearer with configured credentials without inference.

    An unknown, noncatalog model and zero messages deliberately cannot request
    a real model response. The result distinguishes provider authentication
    and billing statuses, not successful inference or a user's iPhone key.
    """
    missing_model = "zeref-auth-check-model-that-does-not-exist-20261231"
    fixture_key = "fixture-invalid-key-never-real-12345"
    status, body = call("/api/tags", fixture_key)
    models = body.get("models") if isinstance(body, dict) else None
    known = [m.get("name") or m.get("model") for m in models
             if isinstance(m, dict)] if isinstance(models, list) else []
    result = {"schema": "zeref-ollama-auth-only/v1", "label": "MEASURED",
              "catalog_http": status, "catalog_count": len(known),
              "noncatalog_probe_verified": status == 200 and bool(known) and missing_model not in known,
              "generation_attempts": 0, "credential_checks": [],
              "production_routing_changed": False}
    if not result["noncatalog_probe_verified"]:
        return result
    payload = {"model": missing_model, "messages": [], "stream": False}
    control_status, _ = call("/api/chat", fixture_key, payload)
    result["invalid_control_http"] = control_status
    for name, key in keys:
        row = {"credential": name, "configured": bool(key)}
        if key:
            provider_status, _ = call("/api/chat", key, payload)
            row["non_generating_http"] = provider_status
        result["credential_checks"].append(row)
    return result


if __name__=="__main__":
    keys=[("OLLAMA_API_KEY",os.environ.get("OLLAMA_API_KEY","")),
          ("ZEREFS_TEACHERS",os.environ.get("ZEREFS_TEACHERS",""))]
    # Same installed secret may be present under both names; both list calls
    # are read-only. There is deliberately at most one chat request.
    result=auth_only_probe(keys) if "--auth-only" in sys.argv[1:] else probe(keys)
    output=Path("build/ollama-cloud-probe.json")
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
