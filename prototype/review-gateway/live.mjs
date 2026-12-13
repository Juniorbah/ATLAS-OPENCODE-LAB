// Trusted host runner. No OpenCode agent, checkout, shell execution or arbitrary input.
import { spawnSync } from "node:child_process";
import { createExecutor } from "./executor.mjs";
import { fileURLToPath } from "node:url";
import path from "node:path";
const dir=path.dirname(fileURLToPath(import.meta.url));
const run=createExecutor(async request=>{
  const key=process.env.GROQ_API_KEY;
  if(!key) return {http:401};
  const child=spawnSync(path.join(dir,"sdk","bin","python"),["-I",path.join(dir,"transport.py")],{
    input:JSON.stringify(request),encoding:"utf8",timeout:35000,maxBuffer:65536,
    env:{PATH:"/usr/bin:/bin",LANG:"C.UTF-8",GROQ_API_KEY:key}
  });
  if(child.error||child.status!==0) throw new Error("transport failed");
  return JSON.parse(child.stdout);
});
const result=await run({caseId:"expiry-boundary-v1",dataClass:"synthetic",freePlanConfirmed:process.env.FREE_PLAN_CONFIRMED==="true",providerState:"available"});
console.log("P15_LIVE_RESULT",JSON.stringify(result));
if(result.status!=="review_ready") process.exitCode=1;
