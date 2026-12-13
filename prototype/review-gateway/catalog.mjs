// P1.4 synthetic catalog planner. No network, secrets, model calls or private source access.
import { route } from "./route.mjs";

const catalog = Object.freeze({
  "expiry-boundary-v1": Object.freeze({
    task:"structured_review", risk:"low",
    prompt:"Review this synthetic Python function. Contract: now and expires are integers; valid strictly before expiry. Return a JSON object with findings containing only line and kind. Line 1: def valid(now, expires):\nLine 2:     return now <= expires",
    maxOutput:256
  }),
  "counter-contest-v1": Object.freeze({
    task:"technical_contestation", risk:"high",
    prompt:"Review this synthetic Python function. Contract: concurrent callers share a counter and one lock, and each increments exactly once. Return a JSON object with findings containing only line and kind. Line 1: def bump(counter, lock):\nLine 2:     with lock:\nLine 3:         counter[0] += 1",
    maxOutput:256
  })
});

export function plan(input) {
  const deny = reason => ({decision:"deny",reason});
  if (!input || Object.getPrototypeOf(input)!==Object.prototype) return deny("invalid_input");
  const keys=Object.keys(input).sort().join(",");
  if (keys!=="caseId,dataClass,freePlanConfirmed,providerState") return deny("unexpected_fields");
  if (typeof input.caseId!=="string" || !Object.hasOwn(catalog,input.caseId)) return deny("unknown_case");
  const entry=catalog[input.caseId];
  const result=route({dataClass:input.dataClass,freePlanConfirmed:input.freePlanConfirmed,providerState:input.providerState,task:entry.task,risk:entry.risk});
  if(result.decision!=="recommend") return deny(result.reason);
  const model=result.route==="groq_sdk_qwen_27b"?"qwen/qwen3.8-27b":result.route==="groq_sdk_gpt_oss_120b"?"openai/gpt-oss-120b":null;
  if(!model) return deny("unqualified_route");
  return {decision:"recommend",caseId:input.caseId,route:result.route,model,prompt:entry.prompt,maxOutput:entry.maxOutput,maxAttempts:1,automaticFallback:false,requiresHumanReview:true};
}
