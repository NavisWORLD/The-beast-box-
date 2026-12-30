import json
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
import urllib.request
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_ollama_gateway import handler_factory, ORIGIN


def test_real_http_gateway():
    cloud = "fixture-cloud-secret"
    token = "fixture-owner-gateway-token-separate"
    calls = []

    def simulated(path, key, payload=None):
        assert key == cloud and token not in str(payload)
        calls.append((path, payload))
        if path == "/api/tags":
            return 200, {"models": [{"name": "fixture:1"}, {"name": "forbidden:2"}]}
        return 200, {"message": {"content": "Plants use light to make sugars."}}

    server = ThreadingHTTPServer(("127.0.0.1", 0),
                                 handler_factory(cloud, token, {"fixture:1"}, simulated, hourly=1))
    Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"

    def request(path, data=None, method=None, headers=None):
        hdr = {"Origin": ORIGIN, "Authorization": "Bearer " + token, **(headers or {})}
        req = urllib.request.Request(base+path,
                                     data=json.dumps(data).encode() if data is not None else None,
                                     headers=hdr, method=method)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    try:
        code, headers, _ = request("/api/chat", method="OPTIONS", headers={
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type"})
        assert code == 204 and headers["Access-Control-Allow-Origin"] == ORIGIN
        assert not calls
        assert request("/api/tags", headers={"Origin": "https://untrusted.test"})[0] == 403
        assert request("/api/tags", headers={"Authorization": "Bearer wrong"})[0] == 401
        assert request("/not-allowed")[0] == 404
        code, _, body = request("/api/tags")
        assert code == 200 and json.loads(body)["models"] == [{"name": "fixture:1"}]
        payload = {"model": "fixture:1", "messages": [{"role": "user", "content": "Explain photosynthesis."}]}
        assert request("/api/chat", {**payload, "model": "forbidden:2"})[0] == 403
        assert request("/api/chat", {**payload, "messages": [{"role":"system","content":"private"}]})[0] == 400
        assert request("/api/chat", {**payload, "messages": [{"role":"user","content":"My password is secret."}]})[0] == 400
        code, _, body = request("/api/chat", payload)
        assert code == 200
        assert json.loads(body)["role"] == "TEACHER_NOT_BEAST_VOICE"
        assert cloud.encode() not in body and token.encode() not in body
        assert calls[-1][1]["options"]["num_predict"] == 128
        assert request("/api/chat", payload)[0] == 429
        assert len(calls) == 2
    finally:
        server.shutdown()
        server.server_close()


def test_explicit_byok_mode_uses_only_current_request_key():
    calls=[]
    keys=["caller-key-first-12345","caller-key-second-67890"]
    def fixture(path,key,payload=None):
        calls.append((path,key))
        if path=="/api/tags":return 200,{"models":[{"name":"gemma4:31b"}]}
        return (402,{}) if key==keys[1] else (200,{"message":{"content":"The Sun is a star."}})
    server=ThreadingHTTPServer(("127.0.0.1",0),handler_factory("","",{"gemma4:31b"},fixture,byok=True))
    Thread(target=server.serve_forever,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}"
    payload=json.dumps({"model":"gemma4:31b","messages":[{"role":"user","content":"What is the Sun?"}]}).encode()
    def call(path,key,data=None,origin=ORIGIN):
        req=urllib.request.Request(url+path,data=data,headers={"Origin":origin,"Authorization":"Bearer "+key})
        try:
            with urllib.request.urlopen(req) as r:return r.status,r.read()
        except urllib.error.HTTPError as e:return e.code,e.read()
    try:
        assert call("/api/tags",keys[0])[0]==200
        code,body=call("/api/chat",keys[0],payload)
        assert code==200 and b"TEACHER_NOT_BEAST_VOICE" in body
        assert all(k.encode() not in body for k in keys)
        assert call("/api/chat",keys[1],payload)[0]==402
        assert call("/api/chat","short",payload)[0]==401
        assert call("/api/chat",keys[0],payload,origin="https://wrong.test")[0]==403
        assert calls==[("/api/tags",keys[0]),("/api/chat",keys[0]),("/api/chat",keys[1])]
    finally:
        server.shutdown()
        server.server_close()
