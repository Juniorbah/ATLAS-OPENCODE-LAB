import { route } from './route.mjs';
import assert from 'node:assert/strict';
function tests(route, assert) {
 const base={dataClass:"synthetic",freePlanConfirmed:true,task:"structured_review",risk:"low",providerState:"available"};
 const checks=[
 ["low risk",base,"recommend","groq_sdk_qwen_27b"],
 ["high risk",{...base,risk:"high"},"recommend","groq_sdk_gpt_oss_120b"],
 ["contest",{...base,task:"technical_contestation"},"recommend","groq_sdk_gpt_oss_120b"],
 ["tools",{...base,task:"tool_investigation"},"deny",null],
 ["private",{...base,dataClass:"private"},"deny",null],
 ["missing classification",{...base,dataClass:undefined},"deny",null],
 ["public not synthetic",{...base,dataClass:"public"},"deny",null],
 ["free false",{...base,freePlanConfirmed:false},"deny",null],
 ["free missing",{...base,freePlanConfirmed:undefined},"deny",null],
 ["free string",{...base,freePlanConfirmed:"true"},"deny",null],
 ["quota",{...base,providerState:"rate_limited"},"deny",null],
 ["forbidden",{...base,providerState:"forbidden"},"deny",null],
 ["unknown provider",{...base,providerState:undefined},"deny",null],
 ["unknown risk",{...base,risk:"unknown"},"deny",null],
 ["unknown task",{...base,task:"execute"},"deny",null],
 ["null",null,"deny",null],
 ["array",[],"deny",null]
 ];
 for(const [name,input,decision,target] of checks){
   const out=route(input);
   assert(out.decision===decision && out.route===target,name);
   if(decision==="recommend")assert(out.requiresHumanReview===true && out.automaticFallback===false,name+" safeguards");
 }
 return checks.length;
}
console.log('PASS: '+tests(route, assert)+' route-policy cases');
