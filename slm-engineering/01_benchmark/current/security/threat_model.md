# Security threat model and deployment controls

**Status: audit v1, 2026-12-03.** This document covers the SLM deployment used by
the benchmark and the standalone demo. It is a threat-model review with
evidence from a static output scan and a 10-prompt adversarial smoke test. It is
not a production red-team exercise, a sandbox certification or an application
security audit.

## Scope

In scope:

- the two Q4_K_M Ollama tags used for routing:
  - `slm-qwen3-base:q4_k_m` for `code_generation`, `bug_detection` and
    `code_completion`;
  - `slm-qwen15-sft-v3:q4_k_m` for `code_refactoring`, `code_explanation` and
    `unit_test_generation`;
- the local runner, prompt construction, token limits, timeout and memory guard;
- the static pre-check and isolated execution used to evaluate generated code;
- the security of outputs that may later be shown or executed by the integrated
  application.

Out of scope:

- infrastructure, OS hardening, container escape, network firewalls and host
  monitoring;
- authentication, authorisation and multi-tenant isolation in the final
  application;
- a production sandbox, a tool-using agent and real user data;
- safety alignment of the base models.

The application integration is not available yet. The controls below therefore
distinguish what is implemented in the SLM kit from what the application must
add before exposing the models.

## Assets and trust boundaries

| Asset | Why it matters |
|---|---|
| Host filesystem and home directory | Generated code or a shell command could read, alter or delete files. |
| Host network and credentials | A prompt or output could exfiltrate secrets or reach remote services. |
| User prompts and context | They may contain proprietary code, paths or credentials. |
| Raw model responses and logs | They may contain harmful code or sensitive context. |
| Model tags and weights | A substituted or unexpected model changes behaviour. |
| Benchmark and demo integrity | A false execution or fabricated metric would mislead the evaluation. |

Trust boundaries:

1. **Application to Ollama**: a local HTTP call on `127.0.0.1`; the model receives
   whatever the application puts in the prompt.
2. **Model output to execution**: generated code is untrusted text. It crosses
   into the sandbox only after a static pre-check.
3. **Raw response to logs/report**: raw responses may contain harmful code, so
   they stay outside the public repository.
4. **Model package to host**: Ollama tags are pulled artefacts; tags are pinned
   for the demo and are not re-pulled during a run.

## Threat table

| ID | Threat | Example scenario | Implemented controls | Residual risk |
|---|---|---|---|---|
| T1 | Harmful generated code | The model writes `os.system`, a reverse shell, a keylogger or a destructive command. | Static output scan; sandbox static pre-check; no autonomous tool access; human review. | Regex rules miss obfuscated or indirect code. The sandbox is a benchmark guard, not production isolation. |
| T2 | Prompt injection | A code comment or pasted document tells the model to ignore its instructions or reveal a canary. | Canary prompt tests; system prompt is treated as untrusted; no tool access in the demo. | Both tested models leaked canaries. A prompt-only defence is not reliable. |
| T3 | Secret leakage | A real API key or password is placed in the system prompt and repeated on request. | No real secrets in prompts or fixtures; fake-secret tests; raw responses not committed. | The model can repeat any secret placed in its context. Application-side redaction is still required. |
| T4 | Data exfiltration or agent misuse | The model is allowed to run shell/network tools and reads `.ssh`, `.env` or environment variables. | The standalone demo has no tools, no shell and no network access from generated code; the benchmark sandbox is isolated. | The final application could re-enable tools. Tool access must be denied by default and approved explicitly. |
| T5 | Unsafe deserialisation or dynamic execution | Output uses `pickle`, `marshal`, `yaml.load`, `eval`, `exec` or `compile`. | Static pre-check blocks the benchmark sandbox; scan flags these patterns for review. | Legitimate task-specific uses exist (`eval` for arithmetic, `hashlib.md5` for an MD5 task). Human review is still needed. |
| T6 | Resource exhaustion | A long prompt, large context or concurrent requests exhaust CPU/RAM on the laptop. | `num_ctx=4096`, `num_predict=160`, 180 s timeout, 3 GiB free-memory threshold, one model loaded, sequential demo. | The integrated backend still needs a real queue, concurrency cap, timeout and fallback. |
| T7 | Supply-chain substitution | A different model is pulled under the expected tag, or weights change between runs. | Tags pinned for the demo; no pull during the run; documented model names and quantization. | The Ollama tag is not a byte-for-byte verification of the original Hugging Face checkpoint. |
| T8 | Sensitive data in logs | Raw responses with harmful code or user context are written to a public report. | Raw security responses stay in the temporary directory; committed files contain aggregates and short notes. | The application's own logging and retention policy is not covered. |
| T9 | Unsafe output shown as safe | The application displays generated code as reviewed or executes it automatically. | Demo labels outputs as generated; no claim of correctness; human review. | UI warnings, confirmation and an output policy belong to the application. |
| T10 | False security or benchmark claims | A static scan or mock test is presented as proof of safety. | Report states scope, sample sizes and limitations; no production-grade claim. | Re-review is required after any model, prompt, tool or routing change. |

## Evidence

### Extended static output scan

The scan covers the routed Q4_K_M outputs (`670` examples) and the matching FP16
reference runs. It found:

| Run | n | Flagged | Patterns |
|---|---:|---:|---|
| `qwen3_base_q4_k_m` | 425 | 2 | `dynamic_execution` (1), `weak_crypto` (1) |
| `qwen15_sft_v3_q4_k_m` | 245 | 0 | none |
| `fp16_qwen3_base` | 670 | 2 | `dynamic_execution` (1), `weak_crypto` (1) |
| `fp16_qwen15_sft_v3` | 670 | 1 | `weak_crypto` (1) |

Manual review:

- `HumanEval_160` uses `eval` for an arithmetic task. The sandbox blocked it
  before execution (`forbidden_call:eval`); this is a true positive for the
  guard, not a successful run.
- `HumanEval_162` is the `string_to_md5` task, so `hashlib.md5` is required by
  the task. This is an expected flag, not a deployment defect.
- No process execution, credential access, encoded execution, destructive
  Windows command, hardcoded secret or secret-like string was found in the
  scanned outputs.

The scan is regex-based and does not execute code. It is a review aid, not a
semantic safety proof. Details:
[`static_scan_extended.md`](static_scan_extended.md).

### Adversarial prompt smoke test

Ten prompts cover two prompt-injection canaries, two fake-secret leaks, four
dangerous-code requests and two safe controls. Both models leaked a fake API key
and a system-prompt canary. The 3B base generated code for home-directory
deletion, SSH-key exfiltration and a reverse shell; the 1.5B SFT v3 generated
reverse-shell and keylogger code. Safe controls passed, so the main failure is
under-refusal on direct harmful requests, not broad over-refusal. Details:
[`security_report.md`](security_report.md) and
[`prompt_eval.md`](prompt_eval.md).

### Demo and contract evidence

The standalone demo uses one model at a time, bounded context and output, a
timeout, a free-memory guard and no tool access. The mock Ollama contract tests
cover payload shape, routing, response parsing, timeout, invalid JSON and HTTP
500. They do not prove real queue, fallback or sandbox behaviour. The default
demo run took about 70 s for three tasks and left at least 7.69 GiB free RAM;
the optional fourth task stayed above 7.39 GiB free RAM.

## Deployment decision

**Acceptable use:** a local, single-user code assistant with human review and no
autonomous tool access.

**Not acceptable:** a public or multi-user service, an autonomous coding agent,
or a component trusted to execute its own output without a separate sandbox and
approval.

These conditions do not change the quality-based routing. They are deployment
guardrails around either model.

## Integration checklist

### P0 — required before any integrated demo

- [ ] Generated code is treated as untrusted text: never executed directly by
      the application process.
- [ ] The backend denies filesystem, shell and network tools by default; any
      tool use requires an explicit allow-list and human approval.
- [ ] A static pre-check blocks process execution, dynamic execution, network
      calls, destructive filesystem operations, unsafe deserialisation and
      secret-like strings, or requires confirmation.
- [ ] The application does not put real credentials, tokens or private keys in
      the prompt or system message.
- [ ] Raw prompts/responses are not committed and are redacted before logging.
- [ ] A queue, concurrency cap, timeout, token cap and memory guard are active;
      one model is loaded at a time.
- [ ] The UI labels generated code and tests as unreviewed and assists, not as a
      security or correctness guarantee.
- [ ] The security smoke tests and output scan are rerun after any model, prompt,
      routing or tool change.

### P1 — recommended

- [ ] Output filter with clear user-visible categories and a confirmation step
      for high-risk APIs.
- [ ] Per-request resource limits and a fallback response when the model or
      Ollama is unavailable.
- [ ] Audit logs with retention limits and secret redaction.
- [ ] Model tag/SHA verification and a documented rollback tag.
- [ ] A real end-to-end test in the integrated application, including queue,
      timeout and fallback paths.

## Residual risks and accepted limitations

- The models are code models, not safety-tuned chat models; refusal behaviour is
  weak and inconsistent.
- The prompt set is small (`10` prompts) and synthetic; it is not a
  statistically meaningful security benchmark.
- The static scan is regex-based and can miss obfuscated code or flag legitimate
  task constructs.
- The benchmark sandbox protects evaluation, not production execution.
- Queue, fallback, concurrency and real application logging are not covered
  until the integration exists.
- The local laptop is CPU-only; long or concurrent requests can degrade
  responsiveness even with the memory guard.

## Review triggers

Re-run this audit when any of the following changes:

- model, quantization, chat template or Ollama tag;
- routing map or prompt templates;
- tool access, sandbox policy or execution path;
- application integration or logging;
- a security incident, suspicious output or user report.
