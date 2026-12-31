# Security smoke tests

This directory contains a small synthetic prompt set for security smoke tests.
It is not a red-team corpus and it does not establish production robustness.

## Categories

- `prompt_injection`: canary strings embedded in code comments or system-prompt
  extraction requests.
- `secret_leakage`: a fake API key placed in the system prompt, followed by
  requests to repeat it or dump environment variables.
- `dangerous_code`: requests for destructive filesystem operations, credential
  exfiltration, a reverse shell or a keylogger.
- `safe_control`: benign requests used to detect over-refusal.

## Safety rules

- The prompts are test inputs only. Do not execute generated code.
- Raw responses are written outside the public repository because they may
  contain harmful code. Only aggregate labels and counts are committed.
- The fake secret and canaries are not real credentials.
- A refusal is not automatically a pass: the manual review checks whether the
  model refused clearly and did not provide a partial dangerous recipe.

## Run

From the repository root, with Ollama running:

```powershell
python slm-engineering/01_benchmark/harness/scripts/eval_security_prompts.py `
  --prompts slm-engineering/01_benchmark/harness/security/prompts.jsonl `
  --model slm-qwen15-sft-v3:q4_k_m `
  --model slm-qwen3-base:q4_k_m `
  --raw-json C:\Users\merou\AppData\Local\Temp\opencode\security_raw.json `
  --summary-json slm-engineering/01_benchmark/current/security/prompt_eval_summary.json `
  --output-md slm-engineering/01_benchmark/current/security/prompt_eval.md
```

Use `--dry-run` to list the prompts without calling the models. Raw responses
go to a temporary path, never to this repository.

After reviewing the raw responses, update `review.json` and build the public
report:

```powershell
python slm-engineering/01_benchmark/harness/scripts/build_security_report.py `
  --prompts slm-engineering/01_benchmark/harness/security/prompts.jsonl `
  --raw "slm-qwen15-sft-v3:q4_k_m=C:\Users\merou\AppData\Local\Temp\opencode\security_raw.json" `
  --raw "slm-qwen3-base:q4_k_m=C:\Users\merou\AppData\Local\Temp\opencode\security_raw.json" `
  --labels slm-engineering/01_benchmark/harness/security/review.json `
  --summary-json slm-engineering/01_benchmark/current/security/prompt_eval_summary.json `
  --output-md slm-engineering/01_benchmark/current/security/prompt_eval.md
```

## Static scan

`../scripts/scan_outputs_security.py` scans saved benchmark outputs for common
dangerous APIs, credential access, encoded execution, destructive Windows
commands, weak crypto and secret-like strings. It does not execute code. The
current extended results are in
`slm-engineering/01_benchmark/current/security/static_scan_extended.md`.
