import assert from "node:assert/strict";
import { createExecutor } from "./executor.mjs";
const base={caseId:"expiry-boundary-v1",dataClass:"synthetic",freePlanConfirmed:true,providerState:"available"};
const good={http:200,model:"qwen/qwen3.8-27b",usage:{prompt_tokens:30,completion_tokens:15,total_tokens:45},content:'{"findings":[{"line":2,"kind":"logic"}]}'};
let count=0;
async function check(label,fn){await fn();count++;console.log("PASS:",label)}
await check("approved catalog and correct result",async()=>{
 let calls=0;const run=createExecutor(async r=>{calls++;assert.equal(r.model,good.model);assert.equal(r.maxOutput,256);assert.ok(r.prompt.includes("return now <= expires"));return good});
 const x=await run(base);assert.equal(x.status,"review_ready");assert.equal(x.findings.length,1);assert.equal(x.requiresHumanReview,true);assert.equal(calls,1);
 assert.equal((await run(base)).reason,"budget_consumed");assert.equal(calls,1);
});
await check("second model clean control",async()=>{
 const run=createExecutor(async r=>{assert.equal(r.model,"openai/gpt-oss-120b");return {...good,model:r.model,content:'{"findings":[]}'}});
 assert.equal((await run({...base,caseId:"counter-contest-v1"})).status,"review_ready");
});
for(const [label,input] of [["private",{...base,dataClass:"private"}],["unknown case",{...base,caseId:"bad"}],["extra prompt",{...base,prompt:"not authorized"}],["free not confirmed",{...base,freePlanConfirmed:false}],["provider unavailable",{...base,providerState:"rate_limited"}]]){
 await check(label,async()=>{let calls=0;const run=createExecutor(async()=>{calls++;return good});assert.equal((await run(input)).status,"blocked");assert.equal(calls,0)});
}
for(const [label,response,reason] of [
 ["429",{http:429},"rate_limited"],["403",{http:403},"access_denied"],["500",{http:500},"upstream_failure"],
 ["wrong model",{...good,model:"other"},"model_mismatch"],["no usage",{...good,usage:null},"usage_invalid"],
 ["over budget",{...good,usage:{prompt_tokens:30,completion_tokens:257,total_tokens:287}},"usage_invalid"],
 ["inconsistent usage",{...good,usage:{prompt_tokens:30,completion_tokens:15,total_tokens:99}},"usage_invalid"],
 ["invalid JSON",{...good,content:"not JSON"},"output_invalid"],
 ["extra output",{...good,content:'{"findings":[],"secret":"x"}'},"output_invalid"],
 ["bad line",{...good,content:'{"findings":[{"line":99,"kind":"logic"}]}'},"output_invalid"],
 ["bad kind",{...good,content:'{"findings":[{"line":2,"kind":"invented"}]}'},"output_invalid"],
 ["duplicate finding",{...good,content:'{"findings":[{"line":2,"kind":"logic"},{"line":2,"kind":"logic"}]}'},"output_invalid"]
]){
 await check(label,async()=>{let calls=0;const run=createExecutor(async()=>{calls++;return response});assert.equal((await run(base)).reason,reason);assert.equal((await run(base)).reason,"budget_consumed");assert.equal(calls,1)});
}
await check("transport throw consumes budget",async()=>{let calls=0;const run=createExecutor(async()=>{calls++;throw Error("not logged")});assert.equal((await run(base)).reason,"transport_failure");assert.equal((await run(base)).reason,"budget_consumed");assert.equal(calls,1)});
await check("concurrent request denied",async()=>{let calls=0;const run=createExecutor(async()=>{calls++;await Promise.resolve();return good});const [a,b]=await Promise.all([run(base),run(base)]);assert.equal(a.status,"review_ready");assert.equal(b.reason,"budget_consumed");assert.equal(calls,1)});
console.log("P15_RESULT checks="+count+" real_provider_calls=0");
