// P1.5: one-shot synthetic catalog executor. Transport is injected; no implicit fallback.
import { plan } from "./catalog.mjs";
const kinds=new Set(["logic","bounds","race","lifetime","null","validation","overflow","resource","error_handling","other"]);
const limits=Object.freeze({"expiry-boundary-v1":2,"counter-contest-v1":3});
const exact=(x,keys)=>x!==null&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join(",")===keys;
export function createExecutor(transport) {
  if(typeof transport!=="function") throw new TypeError("transport required");
  let consumed=false;
  return async function execute(input) {
    const stop=(reason,attempted=false)=>({status:"blocked",reason,attempted,automaticFallback:false});
    if(consumed) return stop("budget_consumed");
    let p;
    try { p=plan(input); } catch { return stop("invalid_input"); }
    if(p.decision!=="recommend") return stop(p.reason);
    // Reserve before awaiting. A failed or concurrent call cannot reopen the budget.
    consumed=true;
    const request=Object.freeze({model:p.model,prompt:p.prompt,maxOutput:p.maxOutput});
    let r;
    try { r=await transport(request); } catch { return stop("transport_failure",true); }
    if(!r||r.http!==200) {
      const code=r?.http;
      return stop(code===429?"rate_limited":code===401||code===403?"access_denied":"upstream_failure",true);
    }
    if(r.model!==p.model) return stop("model_mismatch",true);
    if(!exact(r.usage,"completion_tokens,prompt_tokens,total_tokens")) return stop("usage_invalid",true);
    const {prompt_tokens:i,completion_tokens:o,total_tokens:t}=r.usage;
    if(![i,o,t].every(Number.isSafeInteger)||i<0||o<0||i>4096||o>p.maxOutput||t!==i+o) return stop("usage_invalid",true);
    if(typeof r.content!=="string"||r.content.length>8192) return stop("output_invalid",true);
    let obj;
    try {obj=JSON.parse(r.content);} catch {return stop("output_invalid",true);}
    if(!exact(obj,"findings")||!Array.isArray(obj.findings)||obj.findings.length>12) return stop("output_invalid",true);
    const seen=new Set(), findings=[];
    for(const f of obj.findings){
      if(!exact(f,"kind,line")||!Number.isSafeInteger(f.line)||f.line<1||f.line>limits[p.caseId]||!kinds.has(f.kind)) return stop("output_invalid",true);
      const key=f.line+":"+f.kind;
      if(seen.has(key)) return stop("output_invalid",true);
      seen.add(key);findings.push({line:f.line,kind:f.kind});
    }
    return {status:"review_ready",caseId:p.caseId,model:p.model,findings,usage:{prompt_tokens:i,completion_tokens:o,total_tokens:t},attempted:true,automaticFallback:false,requiresHumanReview:true};
  };
}
