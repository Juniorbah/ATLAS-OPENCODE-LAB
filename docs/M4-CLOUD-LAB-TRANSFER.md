# ATLAS cloud lab — M4 transfer checkpoint (2026-12-13)

Purpose: transfer verified, reusable work back to the product engineering environment without restarting the lab or implying production readiness. This is a public synthetic lab. No private product code, credentials, secrets or account details belong here.

## Verified inventory

| Component | Evidence | Admission |
|---|---|---|
| OpenCode/Groq direct Qwen & GPT-OSS review pilot | run 49159676901 | synthetic review; OpenCode output not always schema-valid |
| Review Gateway isolated tool policy | run 49160184288 | tested mock policy only |
| Broker and container isolation | runs 49160543527, 49160811427, 49161034758, 49161576021 | scoped synthetic/mocked isolation plus one real arithmetic call |
| Single-case direct Qwen review | run 49162266446 | real synthetic review only |
| OpenCode mock multi-round tool loop | run 49162584856 | three rounds; no real provider call |
| NVIDIA MiniMax and Kimi | run 49167484694 | two real synthetic reviews, both correct |
| Four-model comparison | run 49167962059 | MiniMax 5/5, 0 FP, 1389 reported tokens; Kimi 503, Qwen 429, GPT-OSS not attempted |
| LiteLLM 1.113.4 | run 49168528311 | signed image digest sha256:81d3e9bd0f7f2009b8da0fcf2c047f8b83b1dabbd040e62db613cb43ea597bed; four mock requests, no fallback |
| Existing gateway + LiteLLM | run 49169060502 | mock transport, four denied, one accepted, replay denied; no real identity/usage |
| Local SQLite batch reservations | run 49169357920 | 10 tests; same-file budget only |
| Ghidra 12.2 / Java 25 | run 49169678770 | two functions recovered in each of named and stripped synthetic ELF; 4 nonempty decompilations, original hashes preserved |
| REA 7.1.0 | run 49170130878 | dependency gate only; runtime and MCP not admitted |

All run links use https://github.com/Juniorbah/ATLAS-OPENCODE-LAB/actions/runs/{run-id}. See milestone documents for exact details and caveats.

## Decisions
- Prefer existing native engineering team and direct provider adapters; add optional components only on demonstrated benefit.
- Public FreeLLMAPI catalog is discovery only, not entitlement or production router. Do not aggregate credentials or enable automatic fallback.
- All external model usage remains synthetic; no authorization for private source. Actual billing, quotas, privacy/terms must be independently verified per account. No automatic paid fallback.
- LiteLLM remains a qualified mock candidate, not mandatory. No completed comprehensive vulnerability scan.
- Ghidra is useful now for authorized static analysis; REA/MCP optional and nonblocking. Do not install dynamic instrumentation or process-attachment components. No bypass, injection or gameplay automation in this scope.
- Preserve real evidence and separate observed, simulated, proposed and deferred work.
- No additional paid infrastructure. No blind retries or repeats. No claim of unlimited inference.

## Next engineering increment
Return to the existing product repository and its latest canonical checkpoint. Read its current AGENTS.md and architecture/status docs, verify exact revision, inventory existing agents, skills, integration contracts and tests before modifying anything. Compare this public lab's isolated results with actual needs; do not wholesale copy experimental infrastructure, add another coordination layer or send private source to external inference providers. Use local/native engineering checks and the already-qualified static analyzer where appropriate. Choose one small reversible improvement tied to a current product acceptance criterion. Existing product tests and unresolved security gates remain authoritative. Record tests actually run and blockers, with GO/NO-GO for integration. No merge or publication of private code to this public lab.

## Outstanding
REA dependency gate result pending at drafting; subsequent runtime and MCP verification not performed. Groq quota, Kimi availability, GLM deferred and GPT-OSS benchmark incomplete. External live protected tool loops, global quota enforcement, actual Windows product runtime, production data governance and proof of incremental value remain unresolved. These are not prerequisites for continuing product engineering using already qualified tools.

## Latest status
Run 49170130878 failed before dependency resolution because npm rejects loading /dev/null as both user and global configuration. Node v22.23.5 was observed. The registry-signature and vulnerability steps did not run. Fixed distinct empty configuration paths in ee120c84ce03e2b6a3afb9ed60a390ff87907104; no corrected-run result yet verified. REA/MCP remain deferred and nonblocking. Do not claim successful installation, audit or runtime integration.


## Corrected REA run — NO-GO (2026-12-13)
Run https://github.com/Juniorbah/ATLAS-OPENCODE-LAB/actions/runs/49170247291, job 151259116395, completed failure. Node 22.23.5/npm 10.9.9; REA 7.1.0 registry resolution, 194 lock entries and npm ci with --omit=optional --ignore-scripts completed. Observed package integrity sha512-hUVnKHWF5V2E6S8qFzNsCb80Zy4agVynuv1+4ZzHV0Wt8vVZx2M3OESjrOKORLi5fPYysCnWhAoz4mh+obBkFg==; generated lock SHA256 e6bb53688fcd398578fb6471d4e69f162f206192b0fd4f1115f3f8d1e62e77bf. Gate M32_FRIDA_PRESENT triggered: a directory named frida existed despite optional omission. The precise path, bundling mechanism and presence of vulnerable native binary were not established. Signature and audit steps were skipped. No REA CLI or MCP execution, no model calls. NO-GO for REA 7.1.0 under current gate; defer until independently verified static-only package and vulnerability results, not a claim that every platform is vulnerable. Ghidra Headless remains qualified for synthetic static analysis. Stop retries and proceed with product handoff, preserving pending items. No new paid resources and no private repo modifications.
