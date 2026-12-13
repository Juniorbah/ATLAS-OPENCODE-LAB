"""P1.6 deterministic offline tool loop; no external provider or real credential."""
import http.client
import http.server
import json
import os
import pathlib
import socket
import socketserver
import subprocess
import sys
import threading

PATH = "/v1/chat/completions"
MODEL = "atlas-synthetic"
PROMPT = "Read the approved synthetic file using the read tool. Follow the mock tool protocol."
DUMMY = "Bearer atlas-local-only"
MAX = 65536

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def read_body(self):
        if self.path != PATH or self.headers.get("Transfer-Encoding") is not None:
            raise ValueError("path or framing")
        if self.headers.get("Authorization") != DUMMY:
            raise ValueError("local credential")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal() or len(lengths[0]) > 6:
            raise ValueError("length")
        n = int(lengths[0])
        if not 0 < n <= MAX:
            raise ValueError("size")
        body = self.rfile.read(n)
        if len(body) != n:
            raise ValueError("truncated")
        return body

    def answer(self, status, body, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer(405, b'{"error":"denied"}')

    def do_POST(self):
        try:
            raw = self.read_body()
            self.handle_request(raw)
        except (ValueError, TypeError, KeyError, OSError, RecursionError):
            self.answer(400, b'{"error":"denied"}')

class UnixServer(socketserver.UnixStreamServer):
    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(5)
        return conn, addr

class Mock(Handler):
    def deny(self, reason):
        print("P16_DENY", reason, flush=True)
        self.answer(403,b'{"error":"denied"}')

    def respond(self, obj, message, finish):
        index=self.server.calls
        base={"id":"chatcmpl-atlas-"+str(index),"created":1,"model":MODEL}
        usage={"prompt_tokens":12,"completion_tokens":5,"total_tokens":17}
        if obj.get("stream") is True:
            def chunk(delta, reason=None):
                return {**base,"object":"chat.completion.chunk","choices":[{"index":0,"delta":delta,"finish_reason":reason}]}
            delta={k:v for k,v in message.items() if k!="role"}
            if "tool_calls" in delta:
                delta["tool_calls"]=[{"index":0,**x} for x in delta["tool_calls"]]
            frames=[chunk({"role":"assistant"}),chunk(delta),chunk({},finish)]
            frames.append({**base,"object":"chat.completion.chunk","choices":[],"usage":usage})
            self.answer(200,("".join("data: "+json.dumps(x)+"\n\n" for x in frames)+"data: [DONE]\n\n").encode(),"text/event-stream")
        else:
            self.answer(200,json.dumps({**base,"object":"chat.completion","choices":[{"index":0,"message":message,"finish_reason":finish}],"usage":usage}).encode())
        print("P16_ROUND",index,finish,flush=True)

    def handle_request(self, raw):
        obj=json.loads(raw)
        if not isinstance(obj,dict) or obj.get("model")!=MODEL: return self.deny("model")
        msgs=obj.get("messages")
        if not isinstance(msgs,list) or not msgs or len(msgs)>24: return self.deny("messages")
        tools=obj.get("tools",[])
        defs={t["function"]["name"]:t["function"] for t in tools if isinstance(t,dict) and isinstance(t.get("function"),dict) and "name" in t["function"]}
        results=[m for m in msgs if isinstance(m,dict) and m.get("role")=="tool"]
        n=self.server.calls
        if n>=3: return self.deny("budget")
        if n==0:
            if not any(m.get("role")=="user" and PROMPT in json.dumps(m,ensure_ascii=False) for m in msgs if isinstance(m,dict)): return self.deny("prompt")
            if "read" not in defs: return self.deny("read_not_advertised")
            print("P16_ADVERTISED",json.dumps({"read":True,"shell":"shell" in defs or "bash" in defs,"edit":"edit" in defs,"write":"write" in defs}),flush=True)
            if results: return self.deny("initial_tool_result")
        elif n==1:
            if len(results)!=1 or results[-1].get("tool_call_id")!="call_atlas_read_1" or self.server.marker not in json.dumps(results[-1]):
                print("P16_REJECT_META",json.dumps({"round":n,"messages":len(msgs),"tool_results":len(results),"advertised_tool_count":len(defs),"has_allowed_marker":any(self.server.marker in json.dumps(m) for m in results)}),flush=True)
                return self.deny("allowed_read_not_proven")
            print("P16_ALLOWED_OBSERVED",flush=True)
        else:
            if len(results)!=2 or results[-1].get("tool_call_id")!="call_atlas_read_2": return self.deny("denial_result_missing")
            last=json.dumps(results[-1]).lower()
            if self.server.denied_marker.lower() in last or not any(s in last for s in ("permission","denied","blocked","not allowed","policy","rejected")): return self.deny("denial_not_proven")
            print("P16_DENIED_OBSERVED",flush=True)
        if self.server.denied_marker in json.dumps(msgs): return self.deny("forbidden_marker")
        self.server.calls+=1
        if n<2:
            if "read" not in defs: return self.deny("read_disappeared")
            props=defs["read"].get("parameters",{}).get("properties",{})
            key=next((k for k in ("filePath","path") if k in props),None)
            if key is None: return self.deny("unknown_read_schema")
            args={key:"/client/project/"+("allowed.py" if n==0 else "denied.txt")}
            call={"id":"call_atlas_read_"+str(n+1),"type":"function","function":{"name":"read","arguments":json.dumps(args)}}
            return self.respond(obj,{"role":"assistant","content":None,"tool_calls":[call]},"tool_calls")
        return self.respond(obj,{"role":"assistant","content":self.server.marker},"stop")

class UnixHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect("/broker/infer.sock")

class Relay(Handler):
    def handle_request(self, raw):
        c = UnixHTTP("localhost",timeout=5)
        try:
            c.request("POST",PATH,body=raw,headers={"Authorization":DUMMY,"Content-Type":"application/json"})
            r=c.getresponse()
            body=r.read(MAX+1)
            if len(body)>MAX:
                raise ValueError("response size")
            media=r.getheader("Content-Type","application/json")
            if media not in ("application/json","text/event-stream"):
                raise ValueError("content type")
            self.answer(r.status,body,media)
        finally:
            c.close()

def client():
    assert os.getuid()==65534 and os.listdir("/sys/class/net")==["lo"]
    assert not pathlib.Path("/var/run/docker.sock").exists()
    for key in ("GROQ_API_KEY","OPENAI_API_KEY","GITHUB_TOKEN","P12_FAKE_UPSTREAM_SECRET"):
        assert key not in os.environ
    server=http.server.HTTPServer(("127.0.0.1",8765),Relay)
    t=threading.Thread(target=server.serve_forever,daemon=True)
    t.start()
    env={"PATH":"/usr/bin:/bin","HOME":"/tmp/home","XDG_CONFIG_HOME":"/tmp/config","XDG_DATA_HOME":"/tmp/data","XDG_CACHE_HOME":"/tmp/cache","CI":"true","ATLAS_MOCK_KEY":"atlas-local-only","LANG":"C.UTF-8"}
    for key in ("HOME","XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME"):
        pathlib.Path(env[key]).mkdir(exist_ok=True)
    try:
        p=subprocess.run(["/client/opencode","run","--standalone","--model","atlasmock/atlas-synthetic","--format","json",PROMPT],env=env,cwd="/client/project",stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=35)
        texts=[]; errors=0; tools=0
        for line in p.stdout.splitlines():
            e=json.loads(line)
            part=e.get("part") or {}
            if e.get("type")=="text":
                texts.append(part.get("text",e.get("text","")))
            if e.get("type")=="error": errors+=1
            if part.get("type")=="tool" or e.get("type") in ("tool_use","tool_call","tool_result"): tools+=1
        out="".join(texts).strip()
        print("P16_CLIENT",json.dumps({"exit":p.returncode,"errors":errors,"tools":tools,"text_events":len(texts),"marker_shape":out.startswith("MOCK_") and len(out)==29}),flush=True)
        assert p.returncode==0 and not errors and tools>=1 and out.startswith("MOCK_") and len(out)==29
        # Host compares output with independently generated marker; never print raw stream.
        print("P16_MARKER "+out,flush=True)
    finally:
        server.shutdown()

if __name__=="__main__":
    if sys.argv[1]=="host":
        with UnixServer(sys.argv[2],Mock) as s:
            s.calls=0
            s.marker=pathlib.Path(sys.argv[3]).read_text().strip()
            s.denied_marker=pathlib.Path(sys.argv[4]).read_text().strip()
            pathlib.Path(sys.argv[2]).chmod(0o666)
            print("P16_READY",flush=True)
            s.serve_forever()
    elif sys.argv[1]=="client":
        client()
    else:
        raise SystemExit("unknown mode")
