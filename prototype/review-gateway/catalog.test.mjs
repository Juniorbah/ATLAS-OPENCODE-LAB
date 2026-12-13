import assert from "node:assert/strict";
import { plan } from "./catalog.mjs";
const base={caseId:"expiry-boundary-v1",dataClass:"synthetic",freePlanConfirmed:true,providerState:"available"};
const a=plan(base);
assert.equal(a.decision,"recommend");
assert.equal(a.model,"qwen/qwen3.8-27b");
assert.equal(a.maxOutput,256);
assert.equal(a.maxAttempts,1);
assert.equal(a.automaticFallback,false);
assert.equal(a.requiresHumanReview,true);
const b=plan({...base,caseId:"counter-contest-v1"});
assert.equal(b.model,"openai/gpt-oss-120b");
const negative=[
 null, [], {}, {...base,caseId:"unknown"}, {...base,caseId:"__proto__"},
 {...base,caseId:"constructor"}, {...base,dataClass:"private"},
 {...base,freePlanConfirmed:false}, {...base,freePlanConfirmed:"true"},
 {...base,providerState:"rate_limited"}, {...base,providerState:"forbidden"},
 {...base,prompt:"external text"}, {...base,model:"other"},
 {...base,maxOutput:10000}, {...base,task:"tool_investigation"},
 {...base,automaticFallback:true}, {...base,caseId:123}
];
for(const v of negative) assert.equal(plan(v).decision,"deny");
console.log("P14_RESULT positive=2 negative="+negative.length+" provider_calls=0");
