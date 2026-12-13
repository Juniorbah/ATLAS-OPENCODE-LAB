"""M2.4 synthetic adapter contract, not a live provider adapter."""
import http.server
import json
import os
import sys
import time

QWEN="qwen/qwen3.8-27b"
MOCK="gpt-4o-mini"
PROMPT="Review this synthetic Python function. Contract: now and expires are integers; valid strictly before expiry. Return a JSON object with findings containing only line and kind. Line 1: def valid(now, expires):\nLine 2:     return now <= expires"
DUMMY="atlas-m24-synthetic-not-a-key"
REQUEST={"model":QWEN,"prompt":PROMPT,"maxOutput":256}

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        good=False
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=32768: raise ValueError
            b=json.loads(self.rfile.read(n))
            good=(self.path=="/v1/chat/completions" and b.get("model")==MOCK
                  and b.get("messages")==[{"role":"user","content":PROMPT}]
                  and b.get("max_tokens")==256 and not b.get("tools")
                  and self.headers.get("Authorization")=="Bearer "+DUMMY)
        except Exception: pass
        print("M24_ATTEMPT "+json.dumps({"contract":good}),flush=True)
        response={"id":"m24-synthetic","object":"chat.completion","created":1,"model":MOCK,
                  "choices":[{"index":0,"message":{"role":"assistant","content":'{"findings":[{"line":2,"kind":"logic"}]}' },"finish_reason":"stop"}],
                  "usage":{"prompt_tokens":63,"completion_tokens":19,"total_tokens":82}} if good else {"error":{"message":"contract rejected","type":"mock"}}
        raw=json.dumps(response).encode()
        self.send_response(200 if good else 400)
        self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

def adapter():
    raw=sys.stdin.buffer.read(8193)
    if len(raw)>8192 or json.loads(raw)!=REQUEST: return {"http":400}
    assert os.getuid()!=0
    assert not any(k.endswith("API_KEY") or k.startswith("AWS_") for k in os.environ)
    status=open("/proc/self/status").read().splitlines()
    assert "CapEff:\t0000000000000000" in status and "NoNewPrivs:\t1" in status
    import importlib.metadata
    assert importlib.metadata.version("litellm")=="1.113.4"
    import litellm
    from litellm import Router
    litellm.telemetry=False
    router=Router(model_list=[{"model_name":"synthetic-expiry","litellm_params":{
        "model":"openai/"+MOCK,"api_base":"http://127.0.0.1:18765/v1","api_key":DUMMY,
        "timeout":2,"max_retries":0}}],num_retries=0,timeout=2)
    r=router.completion(model="synthetic-expiry",messages=[{"role":"user","content":PROMPT}],
        max_tokens=256,num_retries=0,disable_fallbacks=True)
    if r.model!=MOCK or r.choices[0].finish_reason!="stop": return {"http":502}
    u=r.usage
    # Explicit synthetic alias mapping ONLY for this test; never use for real model attestation.
    return {"http":200,"model":QWEN,"content":r.choices[0].message.content,
            "usage":{"prompt_tokens":u.prompt_tokens,"completion_tokens":u.completion_tokens,"total_tokens":u.total_tokens}}

if __name__=="__main__":
    if sys.argv[1:]==["mock"]:
        server=http.server.ThreadingHTTPServer(("127.0.0.1",18765),Handler)
        print("M24_READY",flush=True)
        server.serve_forever()
    elif sys.argv[1:]==["adapter"]:
        try: r=adapter()
        except Exception as exc:
            print("M24_ADAPTER_FAILURE "+type(exc).__name__,file=sys.stderr,flush=True)
            r={"http":502}
        print("M24_TRANSPORT "+json.dumps(r),flush=True)
    else: sys.exit(2)
