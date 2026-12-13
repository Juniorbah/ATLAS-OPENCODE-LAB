"""P1.3 fixed-input live Groq adapter. Never forward arbitrary agent content."""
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
PROMPT = "Quanto é 17 + 25? Responda somente com o resultado."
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
    def handle_request(self, raw):
        obj = json.loads(raw)
        if not isinstance(obj, dict) or obj.get("model") != MODEL:
            return self.answer(403, b'{"error":"model denied"}')
        msgs = obj.get("messages")
        if not isinstance(msgs, list) or not msgs or len(msgs)>12:
            return self.answer(403, b'{"error":"messages denied"}')
        user = msgs[-1]
        if not isinstance(user,dict) or user.get("role")!="user":
            return self.answer(403,b'{"error":"user denied"}')
        val = user.get("content")
        if isinstance(val,list):
            val = "".join(p.get("text","") for p in val if isinstance(p,dict) and p.get("type")=="text")
        if val != PROMPT:
            return self.answer(403,b'{"error":"prompt denied"}')
        if self.server.calls:
            return self.answer(429,b'{"error":"budget exhausted"}')
        self.server.calls += 1
        # Consume the budget before contacting Groq. Never forward the agent body.
        import groq
        try:
            with groq.Groq(api_key=os.environ["GROQ_API_KEY"],base_url="https://api.groq.com",max_retries=0,timeout=25.0) as client:
                raw=client.chat.completions.with_raw_response.create(
                    model="qwen/qwen3.8-27b",messages=[{"role":"user","content":PROMPT}],
                    max_completion_tokens=64,temperature=0.7,reasoning_effort="none")
                result=raw.parse()
                usage=result.usage
                assert raw.status_code==200 and result.model=="qwen/qwen3.8-27b"
                assert result.choices[0].message.content.strip()=="42"
                assert usage is not None and type(usage.prompt_tokens) is int and type(usage.completion_tokens) is int
                assert 0<=usage.prompt_tokens<=4096 and 0<=usage.completion_tokens<=64
                self.server.usage={"prompt_tokens":usage.prompt_tokens,"completion_tokens":usage.completion_tokens,"total_tokens":usage.total_tokens}
                print("P13_UPSTREAM",json.dumps({"http":200,"model":result.model,"usage":self.server.usage}),flush=True)
        except groq.APIStatusError as exc:
            print("P13_UPSTREAM_ERROR",json.dumps({"status":exc.status_code}),flush=True)
            return self.answer(502,b'{"error":"upstream refused; no retry"}')
        except Exception as exc:
            print("P13_UPSTREAM_ERROR",json.dumps({"type":type(exc).__name__}),flush=True)
            return self.answer(502,b'{"error":"upstream failed; no retry"}')
        marker="42"
        if obj.get("stream") is True:
            def chunk(delta, finish=None):
                return {"id":"chatcmpl-atlas-mock","object":"chat.completion.chunk","created":1,"model":MODEL,"choices":[{"index":0,"delta":delta,"finish_reason":finish}]}
            frames=[chunk({"role":"assistant"}),chunk({"content":marker}),chunk({},"stop")]
            frames.append({"id":"chatcmpl-atlas-mock","object":"chat.completion.chunk","created":1,"model":MODEL,"choices":[],"usage":self.server.usage})
            data=("".join("data: "+json.dumps(f)+"\n\n" for f in frames)+"data: [DONE]\n\n").encode()
            self.answer(200,data,"text/event-stream")
        else:
            self.answer(200,json.dumps({"id":"chatcmpl-atlas-mock","object":"chat.completion","created":1,"model":MODEL,"choices":[{"index":0,"message":{"role":"assistant","content":marker},"finish_reason":"stop"}],"usage":self.server.usage}).encode())
        print("P13_BROKER calls=1 response=200",flush=True)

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
        print("P13_CLIENT",json.dumps({"exit":p.returncode,"errors":errors,"tools":tools,"text_events":len(texts),"answer_matches":out=="42"}),flush=True)
        assert p.returncode==0 and not errors and not tools and out=="42"
        # Host compares output with independently generated marker; never print raw stream.
        print("P13_ANSWER "+out,flush=True)
    finally:
        server.shutdown()

if __name__=="__main__":
    if sys.argv[1]=="host":
        with UnixServer(sys.argv[2],Mock) as s:
            s.calls=0
            assert os.environ.get("GROQ_API_KEY"), "Missing live key"
            pathlib.Path(sys.argv[2]).chmod(0o666)
            print("P13_READY",flush=True)
            s.serve_forever()
    elif sys.argv[1]=="client":
        client()
    else:
        raise SystemExit("unknown mode")
