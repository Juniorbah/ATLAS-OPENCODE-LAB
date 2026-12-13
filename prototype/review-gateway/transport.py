"""Fixed synthetic P1.5 live transport. No arbitrary prompts or model selection."""
import json
import os
import sys
import groq

MODEL = "qwen/qwen3.8-27b"
PROMPT = "Review this synthetic Python function. Contract: now and expires are integers; valid strictly before expiry. Return a JSON object with findings containing only line and kind. Line 1: def valid(now, expires):\nLine 2:     return now <= expires"
EXPECTED = {"model": MODEL, "prompt": PROMPT, "maxOutput": 256}
KINDS = ["logic","bounds","race","lifetime","null","validation","overflow","resource","error_handling","other"]
SCHEMA = {"type":"object","properties":{"findings":{"type":"array","items":{"type":"object","properties":{"line":{"type":"integer"},"kind":{"type":"string","enum":KINDS}},"required":["line","kind"],"additionalProperties":False}}},"required":["findings"],"additionalProperties":False}

def main():
    raw = sys.stdin.buffer.read(8193)
    if len(raw)>8192 or json.loads(raw)!=EXPECTED:
        return {"http":400}
    key=os.environ.get("GROQ_API_KEY","")
    if not key:
        return {"http":401}
    try:
        with groq.Groq(api_key=key,base_url="https://api.groq.com",max_retries=0,timeout=25.0) as client:
            response=client.chat.completions.with_raw_response.create(
                model=MODEL,messages=[{"role":"user","content":PROMPT}],
                max_completion_tokens=256,temperature=0.7,reasoning_effort="none",
                response_format={"type":"json_schema","json_schema":{"name":"review_findings","strict":True,"schema":SCHEMA}})
            result=response.parse()
            usage=result.usage
            return {"http":response.status_code,"model":result.model,"content":result.choices[0].message.content,"usage":None if usage is None else {"prompt_tokens":usage.prompt_tokens,"completion_tokens":usage.completion_tokens,"total_tokens":usage.total_tokens}}
    except groq.APIStatusError as exc:
        return {"http":exc.status_code}
    except Exception:
        return {"http":502}

if __name__=="__main__":
    try:
        output=main()
        print(json.dumps(output))
    except Exception:
        print('{"http":400}')
