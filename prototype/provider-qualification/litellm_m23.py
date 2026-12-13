"""M2.3 independent local mock and isolated LiteLLM test client."""
import http.server
import json
import os
import sys
import time

CASES=("ok","limit","unavailable","slow")
MODEL="gpt-4o-mini"
DUMMY="atlas-synthetic-not-a-real-key"
PROMPT="Return the fixed synthetic marker."

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_POST(self):
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=32768: raise ValueError
            body=json.loads(self.rfile.read(n))
            route=self.path.split("/")[1]
            good=(self.path=="/"+route+"/v1/chat/completions" and route in (*CASES,"fallback")
                  and body.get("model")==MODEL
                  and body.get("messages")==[{"role":"user","content":PROMPT}]
                  and self.headers.get("Authorization")=="Bearer "+DUMMY
                  and body.get("max_tokens")==32
                  and not body.get("tools"))
        except Exception:
            route="invalid"; good=False
        print("M23_ATTEMPT "+json.dumps({"route":route if route in (*CASES,"fallback") else "invalid","contract":good}),flush=True)
        code=200 if route in ("ok","fallback") else {"limit":429,"unavailable":503,"slow":200}.get(route,400)
        if not good: code=400
        if route=="slow": time.sleep(5)
        result={"id":"mock-1","object":"chat.completion","created":1,"model":MODEL,
                "choices":[{"index":0,"message":{"role":"assistant","content":"ATLAS_MOCK_OK"},"finish_reason":"stop"}],
                "usage":{"prompt_tokens":7,"completion_tokens":3,"total_tokens":10}} if code==200 else {"error":{"message":"synthetic error","type":"mock","code":str(code)}}
        raw=json.dumps(result).encode()
        try:
            self.send_response(code)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except (BrokenPipeError,ConnectionResetError): pass

def mock():
    server=http.server.ThreadingHTTPServer(("127.0.0.1",18765),Handler)
    print("M23_READY",flush=True)
    server.serve_forever()

def client():
    assert os.getuid()!=0
    assert not any(k.endswith("API_KEY") or k.startswith("AWS_") for k in os.environ)
    status=open("/proc/self/status").read().splitlines()
    assert "CapEff:\t0000000000000000" in status
    assert "NoNewPrivs:\t1" in status
    import importlib.metadata
    assert importlib.metadata.version("litellm")=="1.113.4"
    import litellm
    from litellm import Router
    litellm.telemetry=False
    routes=[{"model_name":name,"litellm_params":{"model":"openai/"+MODEL,
        "api_base":"http://127.0.0.1:18765/"+name+"/v1","api_key":DUMMY,
        "timeout":2,"max_retries":0}} for name in (*CASES,"fallback")]
    router=Router(model_list=routes,num_retries=0,timeout=2,
        fallbacks=[{name:["fallback"]} for name in CASES],disable_cooldowns=True)
    expected={"limit":429,"unavailable":503}
    for name in CASES:
        start=time.monotonic()
        try:
            response=router.completion(model=name,messages=[{"role":"user","content":PROMPT}],
                max_tokens=32,num_retries=0,disable_fallbacks=True)
        except Exception as exc:
            code=getattr(exc,"status_code",None)
            passed=(name in expected and code==expected[name]) or (name=="slow" and isinstance(exc,litellm.Timeout))
            print("M23_CLIENT "+json.dumps({"case":name,"pass":passed,"http":code if type(code) is int else None,"exception":type(exc).__name__,"seconds":round(time.monotonic()-start,3)}),flush=True)
            if not passed: return 1
        else:
            passed=(name=="ok" and response.choices[0].message.content=="ATLAS_MOCK_OK" and response.usage.total_tokens==10 and response.usage.prompt_tokens==7 and response.usage.completion_tokens==3)
            print("M23_CLIENT "+json.dumps({"case":name,"pass":passed,"seconds":round(time.monotonic()-start,3)}),flush=True)
            if not passed: return 1
    return 0

if __name__=="__main__":
    if sys.argv[1:]==["mock"]: mock()
    elif sys.argv[1:]==["client"]: sys.exit(client())
    else: sys.exit(2)
