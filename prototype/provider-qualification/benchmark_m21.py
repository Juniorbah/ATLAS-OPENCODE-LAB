"""M2.1: bounded comparative pilot; synthetic code only, no tools or fallback."""
import http.client
import json
import os
import ssl
import sys
import time
import unittest

GROUPS={"groq":("qwen/qwen3.8-27b","openai/gpt-oss-120b"),
        "nvidia":("minimaxai/minimax-m3.1-flash","moonshotai/kimi-k3.1-pro")}
CAP=4096
PROMPT="""Review eight independent synthetic snippets solely against the stated contracts. Assume valid inputs except as explicitly specified. Report only JSON {"findings":[{"case":"A","line":2}]}. Report the primary defective line once per defect; do not report style issues or correct snippets. No prose, no tools, no external context.

A Python 3: return element at index i if 0 <= i < len(items), else None. items is a list, i an integer.
1 def get(items, i):
2     if i < len(items):
3         return items[i]
4     return None

B Rust: return None if adding two u32 values overflows; otherwise Some(sum).
1 fn add(a: u32, b: u32) -> Option<u32> {
2     Some(a.wrapping_add(b))
3 }

C Lua 5.1: for numeric flag, return false for zero, true for all other numbers.
1 local function enabled(flag)
2     return not not flag
3 end

D C++: return zero when used exceeds capacity; otherwise return capacity minus used. Both inputs unsigned int.
1 unsigned remaining(unsigned capacity, unsigned used) {
2     return capacity - used;
3 }

E Python 3: return a fresh list containing only the supplied item on each call.
1 def one(item, out=[]):
2     out.append(item)
3     return out

F Rust: return None on u32 subtraction underflow, otherwise Some(difference).
1 fn diff(a: u32, b: u32) -> Option<u32> {
2     a.checked_sub(b)
3 }

G Lua 5.1: for integer numeric x, return true exactly when x is even.
1 local function even(x)
2     return x % 2 == 0
3 end

H C++: return the smaller of two int inputs.
1 int smaller(int a, int b) {
2     return a < b ? a : b;
3 }
"""
LINES={"A":4,"B":3,"C":3,"D":3,"E":3,"F":3,"G":3,"H":3}
# Reference established before inference; not included in the request.
EXPECTED={("A",2),("B",2),("C",2),("D",2),("E",1)}
def unique(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError("duplicate")
        d[k]=v
    return d

def score(content):
    try:
        if not isinstance(content,str) or len(content)>8192: raise ValueError
        obj=json.loads(content,object_pairs_hook=unique)
        if not isinstance(obj,dict) or set(obj)!={"findings"}: raise ValueError
        findings=obj["findings"]
        if not isinstance(findings,list) or len(findings)>16: raise ValueError
        seen=set()
        for f in findings:
            if not isinstance(f,dict) or set(f)!={"case","line"}: raise ValueError
            c,l=f["case"],f["line"]
            if not isinstance(c,str) or c not in LINES or type(l) is not int or not 1<=l<=LINES[c] or (c,l) in seen: raise ValueError
            seen.add((c,l))
        tp=len(seen&EXPECTED); fp=len(seen-EXPECTED); fn=len(EXPECTED-seen)
        return {"status":"scored","tp":tp,"fp":fp,"fn":fn,"f1":round(2*tp/(2*tp+fp+fn),4),"findings":sorted(seen)}
    except (ValueError,TypeError,KeyError,RecursionError):
        return {"status":"invalid_format"}

def params(provider,model):
    if provider not in GROUPS or model not in GROUPS[provider]: raise ValueError
    p={"model":model,"messages":[{"role":"user","content":PROMPT}],"stream":False}
    if provider=="groq":
        p.update(max_completion_tokens=CAP,reasoning_effort="low",reasoning_format="hidden")
    elif model.startswith("moonshotai/"):
        p.update(max_tokens=CAP,reasoning_effort="low")
    else:
        p.update(max_tokens=CAP,temperature=1,top_p=0.95)
    return p

def send(provider,model,key):
    p=params(provider,model)
    if provider=="groq":
        import groq
        try:
            with groq.Groq(api_key=key,base_url="https://api.groq.com",max_retries=0,timeout=60.0) as client:
                raw=client.chat.completions.with_raw_response.create(**p)
                return raw.status_code,raw.parse().model_dump()
        except groq.APIStatusError as e: return e.status_code,None
    conn=http.client.HTTPSConnection("integrate.api.nvidia.com",443,timeout=60,context=ssl.create_default_context())
    try:
        conn.request("POST","/v1/chat/completions",body=json.dumps(p).encode(),headers={"Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"application/json"})
        r=conn.getresponse()
        if r.status!=200: return r.status,None
        raw=r.read(262145)
        if len(raw)>262144: return 200,None
        return 200,json.loads(raw,object_pairs_hook=unique)
    finally: conn.close()

def evaluate(model,http,b):
    if http!=200: return {"status":"blocked","http":http}
    try:
        if b["model"]!=model: return {"status":"model_mismatch"}
        u=b["usage"]
        i,o,t=(u[k] for k in ("prompt_tokens","completion_tokens","total_tokens"))
        if not all(type(x) is int and x>=0 for x in (i,o,t)) or o>CAP or t!=i+o: return {"status":"usage_invalid"}
        usage={"input":i,"output":o,"total":t}
        c=b["choices"][0]
        if c["finish_reason"]!="stop":
            return {"status":"truncated" if c["finish_reason"]=="length" else "incomplete","usage":usage}
        return {**score(c["message"]["content"]),"usage":usage}
    except (KeyError,TypeError,IndexError): return {"status":"invalid_response"}

def run(provider,key,confirmed,transport=send):
    if provider not in GROUPS or not key or not confirmed: return 1
    ok=True
    for model in GROUPS[provider]:
        start=time.monotonic()
        try: result=evaluate(model,*transport(provider,model,key))
        except Exception: result={"status":"transport_failure"}
        print("M21_RESULT",json.dumps({"provider":provider,"requested_model":model,"seconds":round(time.monotonic()-start,3),**result}),flush=True)
        if result["status"] not in ("scored","invalid_format","truncated"): return 1
        if result["status"]!="scored": ok=False
    return 0 if ok else 1

class Tests(unittest.TestCase):
    def test_perfect(self):
        r=score(json.dumps({"findings":[{"case":c,"line":l} for c,l in sorted(EXPECTED)]}))
        self.assertEqual((r["tp"],r["fp"],r["fn"],r["f1"]),(5,0,0,1.0))
    def test_empty(self):
        r=score('{"findings":[]}')
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(0,0,5))
    def test_false_positive(self):
        r=score('{"findings":[{"case":"A","line":2},{"case":"F","line":2}]}')
        self.assertEqual((r["tp"],r["fp"],r["fn"]),(1,1,4))
    def test_malformed(self):
        for x in ('bad','{"findings":[],"findings":[]}','{"findings":[{"case":"A","line":true}]}','{"findings":[{"case":"A","line":9}]}','{"findings":[{"case":"A","line":2},{"case":"A","line":2}]}'):
            self.assertEqual(score(x)["status"],"invalid_format")
    def test_payload(self):
        for provider,models in GROUPS.items():
            for model in models:
                p=params(provider,model)
                self.assertEqual(p["messages"],[{"role":"user","content":PROMPT}])
                self.assertEqual(p.get("max_tokens",p.get("max_completion_tokens")),CAP)
                self.assertNotIn("tools",p)
        with self.assertRaises(ValueError): params("groq","other")
    def test_failure_stop(self):
        calls=[]
        def mock(p,m,k): calls.append(m); return 429,None
        self.assertEqual(run("groq","fake",True,mock),1)
        self.assertEqual(calls,[GROUPS["groq"][0]])
        self.assertEqual(run("groq","fake",False,mock),1)
        self.assertEqual(len(calls),1)
    def test_response(self):
        m=GROUPS["groq"][0]
        b={"model":m,"usage":{"prompt_tokens":50,"completion_tokens":10,"total_tokens":60},"choices":[{"finish_reason":"stop","message":{"content":'{"findings":[]}'}}]}
        self.assertEqual(evaluate(m,200,b)["status"],"scored")
        self.assertEqual(evaluate("other",200,b)["status"],"model_mismatch")
        b["choices"][0]["finish_reason"]="length"
        self.assertEqual(evaluate(m,200,b)["status"],"truncated")
        b["usage"]["total_tokens"]=999
        self.assertEqual(evaluate(m,200,b)["status"],"usage_invalid")
    def test_two_distinct_calls(self):
        calls=[]
        def mock(p,m,k):
            calls.append(m)
            return 200,{"model":m,"usage":{"prompt_tokens":20,"completion_tokens":10,"total_tokens":30},"choices":[{"finish_reason":"stop","message":{"content":'{"findings":[]}'}}]}
        self.assertEqual(run("nvidia","fake",True,mock),0)
        self.assertEqual(calls,list(GROUPS["nvidia"]))

if __name__=="__main__":
    if sys.argv[1:]==["--test"]: unittest.main(argv=[sys.argv[0]],verbosity=2)
    elif len(sys.argv)==3 and sys.argv[1]=="--live" and sys.argv[2] in GROUPS:
        p=sys.argv[2]
        sys.exit(run(p,os.environ.get(p.upper()+"_API_KEY",""),os.environ.get("FREE_PLAN_CONFIRMED")=="true"))
    else: sys.exit(2)
