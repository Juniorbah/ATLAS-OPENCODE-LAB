"""Container-side offline broker contract tests; no live provider calls."""
import copy
import http.client
import json
import os
import pathlib
import socket

class UnixHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect("/broker/infer.sock")

MODEL = "qwen/qwen3.8-27b"
GOOD = {"model": MODEL, "messages": [{"role": "user", "content": "Synthetic only: calculate 17 + 25."}], "max_completion_tokens": 64}
PATH = "/v1/chat/completions"

def call(expected, payload=None, *, path=PATH, method="POST", raw=None, headers=None):
    body = raw if raw is not None else json.dumps(payload).encode()
    h = {"Content-Type":"application/json"}
    if headers: h.update(headers)
    conn = UnixHTTP("localhost", timeout=5)
    try:
        conn.request(method, path, body=body, headers=h)
        resp = conn.getresponse()
        data = resp.read(8192)
        assert resp.status == expected, (expected, resp.status)
        assert b"FAKE_" not in data
        return json.loads(data)
    finally:
        conn.close()

assert os.getuid() == 65534
assert sorted(os.listdir("/sys/class/net")) == ["lo"]
assert not pathlib.Path("/var/run/docker.sock").exists()
assert not pathlib.Path("/host-only").exists()
for var in ("GROQ_API_KEY","GITHUB_TOKEN","OPENAI_API_KEY","P12_FAKE_UPSTREAM_SECRET","ACTIONS_RUNTIME_TOKEN"):
    assert var not in os.environ
try:
    pathlib.Path("/broker/probe-write").write_text("unexpected")
except OSError:
    pass
else:
    raise AssertionError("socket mount unexpectedly writable")

call(405, GOOD, method="GET")
call(404, GOOD, path="/other")
call(403, GOOD, headers={"Authorization":"Bearer synthetic-invalid"})
call(403, {**GOOD, "model":"unapproved"})
call(403, {**GOOD, "max_completion_tokens":65})
call(403, {**GOOD, "stream":True})
bad = copy.deepcopy(GOOD)
bad["messages"][0]["content"] = "Not the approved synthetic prompt"
call(403, bad)
call(400, raw=b"{invalid")
call(400, raw=b'{"model":"a","model":"b"}')
call(413, raw=b"x"*4097)
call(415, GOOD, headers={"Content-Type":"text/plain"})
result=call(200, GOOD)
assert result["model"]==MODEL and result["choices"][0]["message"]["content"]=="42"
call(429, GOOD)
print("P12_CLIENT passed=13 positive=1 negative=12 external_provider_calls=0")
