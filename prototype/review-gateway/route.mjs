// Synthetic-only route recommendation prototype. No network, credentials or execution.
export function route(request) {
  const deny = reason => ({decision:"deny",reason,route:null});
  if (!request || typeof request !== "object" || Array.isArray(request)) return deny("invalid_request");
  if (request.dataClass !== "synthetic") return deny("data_not_authorized");
  if (request.freePlanConfirmed !== true) return deny("free_plan_not_confirmed");
  if (!["structured_review","technical_contestation","tool_investigation"].includes(request.task)) return deny("unknown_task");
  if (!["low","high"].includes(request.risk)) return deny("unknown_risk");
  if (request.providerState !== "available") return deny("provider_not_available");
  if (request.task === "tool_investigation") return deny("tool_policy_not_qualified");
  if (request.risk === "high" || request.task === "technical_contestation") return {decision:"recommend",route:"groq_sdk_gpt_oss_120b",requiresHumanReview:true,automaticFallback:false,reason:"candidate_second_opinion"};
  return {decision:"recommend",route:"groq_sdk_qwen_27b",requiresHumanReview:true,automaticFallback:false,reason:"structured_review_pilot"};
}
