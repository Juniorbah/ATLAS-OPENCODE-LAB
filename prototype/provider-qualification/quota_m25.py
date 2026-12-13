"""M2.5: local synthetic batch budget, not a provider/account quota service.
No networking, credentials, automatic retries, or paid fallback.
"""
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

CATALOG={
 "qwen/qwen3.8-27b":("groq","rate_limited"),
 "openai/gpt-oss-120b":("groq","provider_deferred"),
 "minimaxai/minimax-m3.1-flash":("nvidia","prior_success"),
 "moonshotai/kimi-k3.1-pro":("nvidia","unavailable"),
 "z-ai/glm-5.3-flash":("nvidia","deferred"),
}
# Internal lab batch ceilings, NOT published or measured free-tier quotas.
MAX_REQUESTS=2
MAX_RESERVED_TOKENS=16384
MAX_INPUT=4096
MAX_OUTPUT=4096

def reserve(db, request_id, model, input_bound, output_bound, *,
            synthetic=False, free_confirmed=False, current_available=False):
    deny=lambda reason: {"decision":"deny","reason":reason}
    if synthetic is not True or free_confirmed is not True or current_available is not True:
        return deny("missing_attestation")
    if not isinstance(model,str) or model not in CATALOG:
        return deny("unapproved_model")
    provider, observed=CATALOG[model]
    if observed!="prior_success":
        return deny("historical_hold")
    if not isinstance(request_id,str) or not 1<=len(request_id)<=64 or not request_id.isascii() or not request_id.isalnum():
        return deny("invalid_id")
    if type(input_bound) is not int or type(output_bound) is not int or not 1<=input_bound<=MAX_INPUT or not 1<=output_bound<=MAX_OUTPUT:
        return deny("invalid_reservation")
    total=input_bound+output_bound
    conn=sqlite3.connect(db,timeout=5,isolation_level=None)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS reservations (id TEXT PRIMARY KEY, provider TEXT NOT NULL, model TEXT NOT NULL, reserved INTEGER NOT NULL CHECK(reserved>0))")
        if conn.execute("SELECT 1 FROM reservations WHERE id=?",(request_id,)).fetchone():
            conn.rollback(); return deny("duplicate")
        n,t=conn.execute("SELECT COUNT(*),COALESCE(SUM(reserved),0) FROM reservations WHERE provider=?",(provider,)).fetchone()
        if n>=MAX_REQUESTS or t+total>MAX_RESERVED_TOKENS:
            conn.rollback(); return deny("local_budget_exhausted")
        conn.execute("INSERT INTO reservations VALUES (?,?,?,?)",(request_id,provider,model,total))
        conn.commit()
        return {"decision":"reserved","provider":provider,"model":model,"reserved_tokens":total,"automatic_fallback":False,"live_authorized":False}
    except sqlite3.Error:
        conn.rollback()
        return deny("ledger_failure")
    finally:
        conn.close()

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=str(Path(self.tmp.name)/"batch.sqlite")
        self.model="minimaxai/minimax-m3.1-flash"
        self.flags=dict(synthetic=True,free_confirmed=True,current_available=True)
    def attempt(self,i,model=None,a=4096,b=4096,**flags):
        return reserve(self.db,i,model or self.model,a,b,**{**self.flags,**flags})
    def test_positive(self):
        r=self.attempt("a")
        self.assertEqual(r["reserved_tokens"],8192)
        self.assertFalse(r["live_authorized"])
        self.assertFalse(r["automatic_fallback"])
    def test_hold(self):
        for model in CATALOG:
            if model!=self.model: self.assertEqual(self.attempt("a",model)["reason"],"historical_hold")
        self.assertEqual(self.attempt("a","unlisted")["reason"],"unapproved_model")
    def test_attestations(self):
        for k in self.flags:
            self.assertEqual(self.attempt("a",**{k:False})["reason"],"missing_attestation")
            self.assertEqual(self.attempt("a",**{k:"true"})["reason"],"missing_attestation")
    def test_bounds(self):
        for a,b in [(0,1),(1,0),(4097,1),(1,4097),(True,1),(1,1.5)]:
            self.assertEqual(self.attempt("a",a=a,b=b)["reason"],"invalid_reservation")
    def test_replay(self):
        self.assertEqual(self.attempt("a")["decision"],"reserved")
        self.assertEqual(self.attempt("a")["reason"],"duplicate")
    def test_durable_limit(self):
        self.assertEqual(self.attempt("a")["decision"],"reserved")
        self.assertEqual(self.attempt("b")["decision"],"reserved")
        self.assertEqual(self.attempt("c")["reason"],"local_budget_exhausted")
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*),sum(reserved) FROM reservations").fetchone(),(2,16384))
    def test_concurrent(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results=list(pool.map(self.attempt,["a","b","c","d","e","f"]))
        self.assertEqual(sum(r["decision"]=="reserved" for r in results),2)
    def test_concurrent_duplicate(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results=list(pool.map(self.attempt,["same"]*4))
        self.assertEqual(sum(r["decision"]=="reserved" for r in results),1)
    def test_bad_id(self):
        for i in ("","a-b","a"*65,"é",None):
            self.assertEqual(self.attempt(i)["reason"],"invalid_id")
    def test_ledger_failure(self):
        self.db=str(Path(self.tmp.name)/"missing"/"db")
        # connect failure is caught by the wrapper below
        self.assertEqual(safe_reserve(self.db,"a",self.model,1,1,**self.flags)["reason"],"ledger_failure")

def safe_reserve(*args,**kwargs):
    try: return reserve(*args,**kwargs)
    except (sqlite3.Error,OSError): return {"decision":"deny","reason":"ledger_failure"}

if __name__=="__main__":
    unittest.main(verbosity=2)
