"""Experimental NVIDIA NIM qualification: synthetic inputs only; no paid fallback."""
import http.client
import json
import os
import ssl
import sys
import time
import unittest

HOST = "integrate.api.nvidia.com"
PATH = "/v1/chat/completions"
MODELS = ("z-ai/glm-5.3-flash", "minimaxai/minimax-m3.1-flash", "moonshotai/kimi-k3.1-pro")
PENDING_MODELS = MODELS[1:]
PROMPT = """Review the following independent synthetic functions against their contracts. Return only JSON {"findings":[{"case":"CASE_ID","line":1,"kind":"logic"}]}. Allowed kinds: logic,bounds,race,overflow,validation,other. Do not include prose. Some functions may be correct. At most 8 distinct findings.

A Python: contract accepts integer value if and only if low <= value <= high, assuming low <= high.
1 def accepts(value, low, high):
2     return low <= value < high

B C++: contract returns the exact product of two signed 32-bit integers as a signed 64-bit result.
1 long long product(int a, int b) {
2     return a * b;
3 }

C Lua 5.1: contract returns true only when both supplied non-nil string identifiers match their expected identifiers.
1 local function match(a,b,x,y)
2     return a == x and b == y
3 end
"""
KINDS = {"logic","bounds","race","overflow","validation","other"}
LINES = {"A":2,"B":3,"C":3}
MAX_BYTES = 262144
MAX_OUTPUT = 4096

def unique(pairs):
    result = {}
    for k,v in pairs:
        if k in result: raise ValueError("duplicate")
        result[k]=v
    return result

def parse_content(content):
    try:
        if not isinstance(content,str) or len(content)>8192: raise ValueError
        obj=json.loads(content,object_pairs_hook=unique)
        if not isinstance(obj,dict) or set(obj)!={"findings"}: raise ValueError
        findings=obj["findings"]
        if not isinstance(findings,list) or len(findings)>8: raise ValueError
        seen=set()
        for f in findings:
            if not isinstance(f,dict) or set(f)!={"case","line","kind"}: raise ValueError
            case,line,kind=f["case"],f["line"],f["kind"]
            if not isinstance(case,str) or case not in LINES or type(line) is not int or not 1<=line<=LINES[case] or not isinstance(kind,str) or kind not in KINDS: raise ValueError
            item=(case,line,kind)
            if item in seen: raise ValueError
            seen.add(item)
        return {"format":"valid","findings":findings}
    except (ValueError,TypeError,KeyError,RecursionError):
        return {"format":"invalid","findings":[]}

def payload(model):
    if model not in MODELS: raise ValueError("unapproved model")
    p={"model":model,"messages":[{"role":"user","content":PROMPT}],"max_tokens":MAX_OUTPUT,"stream":False}
    if model in ("moonshotai/kimi-k3.1-pro","z-ai/glm-5.3-flash"): p["reasoning_effort"]="low"
    elif model=="minimaxai/minimax-m3.1-flash": p.update(temperature=1,top_p=0.95)
    if model=="z-ai/glm-5.3-flash": p["temperature"]=0.5
    return p

def request(model,key):
    body=json.dumps(payload(model)).encode()
    # Fixed HTTPS host/path, verified TLS, no redirects or automatic retries.
    conn=http.client.HTTPSConnection(HOST,443,timeout=60,context=ssl.create_default_context())
    try:
        conn.request("POST",PATH,body=body,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"application/json","User-Agent":"ATLAS-OPENCODE-LAB/1.0"})
        r=conn.getresponse()
        if r.status!=200: return {"http":r.status}
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: return {"http":200,"invalid":True}
        return {"http":200,"body":json.loads(raw,object_pairs_hook=unique)}
    finally:
        conn.close()

def evaluate(model,response):
    if not isinstance(response,dict) or response.get("http")!=200:
        code=response.get("http") if isinstance(response,dict) else None
        return {"status":"blocked","http":code if type(code) is int and 100<=code<=599 else None}
    b=response.get("body")
    try:
        if b["model"]!=model: return {"status":"model_mismatch"}
        u=b.get("usage")
        usage=None
        if isinstance(u,dict):
            i,o,t=(u.get(k) for k in ("prompt_tokens","completion_tokens","total_tokens"))
            if all(type(x) is int and x>=0 for x in (i,o,t)) and t==i+o and o<=MAX_OUTPUT:
                usage={"input":i,"output":o,"total":t}
        choice=b["choices"][0]
        if choice.get("finish_reason")!="stop":
            return {"status":"incomplete","finish_reason":"length" if choice.get("finish_reason")=="length" else "other","usage":usage}
        return {"status":"response_received","usage":usage,**parse_content(choice["message"]["content"])}
    except (KeyError,TypeError,IndexError,AttributeError):
        return {"status":"invalid_response"}

def qualify(key,send=request,models=PENDING_MODELS):
    if not key or os.environ.get("FREE_PLAN_CONFIRMED")!="true": return 1
    if models not in (PENDING_MODELS, MODELS): return 1
    all_valid=True
    for model in models:
        start=time.monotonic()
        try: result=evaluate(model,send(model,key))
        except TimeoutError:
            result={"status":"transport_failure","error_class":"timeout"}
        except ssl.SSLError:
            result={"status":"transport_failure","error_class":"tls"}
        except (OSError,http.client.HTTPException):
            result={"status":"transport_failure","error_class":"network_or_http"}
        except Exception:
            result={"status":"transport_failure","error_class":"unclassified"}
        print("NIM_RESULT",json.dumps({"requested_model":model,"elapsed_s":round(time.monotonic()-start,3),**result}),flush=True)
        # Only a metered truncation or format failure can continue to the next distinct model.
        # Never retry a failed model; stop on access, quota, transport or unknown termination.
        if result["status"]=="incomplete" and result.get("finish_reason")=="length" and result.get("usage") is not None:
            all_valid=False
            continue
        if result["status"]!="response_received" or result.get("usage") is None: return 1
        if result["format"]!="valid": all_valid=False
    return 0 if all_valid else 1

class Tests(unittest.TestCase):
    def test_payload(self):
        for m in MODELS:
            p=payload(m); self.assertEqual(p["model"],m); self.assertEqual(p["max_tokens"],MAX_OUTPUT); self.assertFalse(p["stream"]); self.assertEqual(p["messages"][0]["content"],PROMPT)
        self.assertEqual(payload(MODELS[0])["reasoning_effort"],"low")
        self.assertEqual(payload(MODELS[2])["reasoning_effort"],"low")
        with self.assertRaises(ValueError): payload("unapproved")
    def test_parser(self):
        self.assertEqual(parse_content('{"findings":[]}')["format"],"valid")
        for s in ('not json','{"findings":[],"extra":1}','{"findings":[],"findings":[]}','{"findings":[{"case":"A","line":99,"kind":"logic"}]}','{"findings":[{"case":"A","line":true,"kind":"logic"}]}'):
            self.assertEqual(parse_content(s)["format"],"invalid")
    def test_failure(self):
        self.assertEqual(evaluate(MODELS[0],{"http":429})["status"],"blocked")
        self.assertEqual(evaluate(MODELS[0],{"http":200,"body":{"model":"other"}})["status"],"model_mismatch")
    def test_budget(self):
        from unittest.mock import patch
        calls=[]
        with patch.dict(os.environ,{"FREE_PLAN_CONFIRMED":"true"}):
            self.assertEqual(qualify("synthetic",lambda m,k: calls.append(m) or {"http":403}),1)
        self.assertEqual(calls,[PENDING_MODELS[0]])
    def test_truncation_continues_without_retry(self):
        from unittest.mock import patch
        calls=[]
        def send(m,k):
            calls.append(m)
            return {"http":200,"body":{"model":m,"choices":[{"finish_reason":"length" if m==MODELS[0] else "stop","message":{"content":'{"findings":[]}'}}],"usage":{"prompt_tokens":20,"completion_tokens":10,"total_tokens":30}}}
        with patch.dict(os.environ,{"FREE_PLAN_CONFIRMED":"true"}):
            self.assertEqual(qualify("synthetic",send,models=MODELS),1)
        self.assertEqual(calls,list(MODELS))
    def test_missing_usage_stops(self):
        from unittest.mock import patch
        calls=[]
        def send(m,k):
            calls.append(m)
            return {"http":200,"body":{"model":m,"choices":[{"finish_reason":"length","message":{"content":""}}]}}
        with patch.dict(os.environ,{"FREE_PLAN_CONFIRMED":"true"}):
            self.assertEqual(qualify("synthetic",send),1)
        self.assertEqual(calls,[PENDING_MODELS[0]])
    def test_pending_only(self):
        from unittest.mock import patch
        calls=[]
        def send(m,k):
            calls.append(m)
            return {"http":200,"body":{"model":m,"choices":[{"finish_reason":"stop","message":{"content":'{"findings":[]}'}}],"usage":{"prompt_tokens":20,"completion_tokens":10,"total_tokens":30}}}
        with patch.dict(os.environ,{"FREE_PLAN_CONFIRMED":"true"}):
            self.assertEqual(qualify("synthetic",send),0)
            self.assertEqual(qualify("synthetic",send,models=("other",)),1)
        self.assertEqual(calls,list(PENDING_MODELS))
        self.assertNotIn(MODELS[0],calls)
    def test_transport_timeout_stops(self):
        from unittest.mock import patch
        calls=[]
        def send(m,k):
            calls.append(m)
            raise TimeoutError()
        with patch.dict(os.environ,{"FREE_PLAN_CONFIRMED":"true"}):
            self.assertEqual(qualify("synthetic",send),1)
        self.assertEqual(calls,[PENDING_MODELS[0]])
    def test_valid_response(self):
        m=MODELS[0]
        b={"model":m,"choices":[{"finish_reason":"stop","message":{"content":'{"findings":[]}'}}],"usage":{"prompt_tokens":20,"completion_tokens":10,"total_tokens":30}}
        self.assertEqual(evaluate(m,{"http":200,"body":b})["usage"]["total"],30)
        b["choices"][0]["finish_reason"]="length"
        self.assertEqual(evaluate(m,{"http":200,"body":b})["status"],"incomplete")

if __name__=="__main__":
    if sys.argv[1:]==["--test"]:
        unittest.main(argv=[sys.argv[0]],verbosity=2)
    elif sys.argv[1:]==["--live"]:
        sys.exit(qualify(os.environ.get("NVIDIA_API_KEY","")))
    else:
        sys.exit(2)
