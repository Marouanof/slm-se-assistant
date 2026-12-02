# Ollama deployment files

These files assume Ollama is already installed and that the GGUF files are in
this directory (or update `FROM` to the real path).

## 1. Qwen 3B base

```powershell
ollama pull qwen2.5-coder:3b
ollama create slm-qwen3-base:q4_k_m -f Modelfile.qwen3-base
ollama show slm-qwen3-base:q4_k_m
```

`Modelfile.qwen3-base` inherits the official Ollama template and only pins the
benchmark parameters. Validate the template on one prompt before connecting the
backend.

## 2. Qwen 1.5B SFT v3

Put `qwen15-sft-v3-q4_k_m.gguf` next to `Modelfile.qwen15-sft-v3`, then:

```powershell
ollama create slm-qwen15-sft-v3:q4_k_m -f Modelfile.qwen15-sft-v3
ollama show slm-qwen15-sft-v3:q4_k_m
```

Optional quality reference:

```powershell
ollama create slm-qwen15-sft-v3:q8_0 -f Modelfile.qwen15-sft-v3-q8
```

## 3. Smoke test

```powershell
python ../scripts/smoke_test_ollama.py `
  --model slm-qwen15-sft-v3:q4_k_m `
  --prompt "Write a Python function that returns the sum of two integers."
```

Check:

- the model answers;
- the response uses the expected code block/format;
- `eval_count / eval_duration` gives a usable tokens/s estimate;
- the prompt is not truncated with `num_ctx 8192`.

## 4. Runtime notes

- On the target CPU-only laptop, keep one model loaded at a time if RAM is tight.
- Ollama may unload idle models. Set `OLLAMA_KEEP_ALIVE=30m` if you want to avoid
  reload latency.
- Do not use Q8_0 on the 2-core laptop for interactive work. It is a quality
  reference, not the deployment choice.
- The official `qwen2.5-coder:3b` tag may differ slightly from the HF checkpoint
  used in the benchmark. If exact parity matters, build the GGUF from the HF
  checkpoint instead.

## 5. Artifact policy

Keep GGUF files out of GitHub. Store them on Hugging Face, Kaggle private
storage or a local drive. This repository keeps only Modelfiles, scripts,
manifests and small reports.
