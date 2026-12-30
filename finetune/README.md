# DevSLM fine-tuning (external, Colab)

This package documents how the DevSLM fine-tune is produced. Training runs
**outside the app**, on Google Colab with a free GPU, using
[Unsloth](https://github.com/unslothai/unsloth) and LoRA/QLoRA (PEFT). The
DevSLM host has no local GPU and does no training; the backend only imports the
exported adapter as an Ollama tag and serves it through the inference gateway.

The result of this workflow is the served tag `slm-qwen15-sft-v3:q4_k_m` (a
LoRA/SFT fine-tune of Qwen2.5-Coder-1.5B), alongside the base
`slm-qwen3-base:q4_k_m`.

- Notebook: [`DevSLM_QLoRA_Colab.ipynb`](DevSLM_QLoRA_Colab.ipynb)
- Inference boundary: [`../docs/contract.md`](../docs/contract.md)
- Routing tables: `inference-gateway/routing.py`, `backend/agents/routing.py`

---

## 1. Dataset preparation

Build a small software-engineering instruction dataset as JSONL, one record per
line, in chat format:

```json
{"messages": [
  {"role": "system", "content": "You are a test generation agent."},
  {"role": "user", "content": "Write a pytest test for a function add(a, b)."},
  {"role": "assistant", "content": "def test_add():\n    assert add(1, 2) == 3\n"}
]}
```

Guidelines:

- Keep it small (a few hundred to a few thousand high-quality rows beats a large
  noisy set for an SLM).
- Cover the tasks the fine-tune is routed for: `unit_test_generation`,
  `code_refactoring`, `code_explanation`.
- Match the ChatML template the base model uses; `tokenizer.apply_chat_template`
  handles this in the notebook.
- Upload the file to the Colab session (or mount Drive) and point
  `DATASET_PATH` at it.

## 2. Unsloth QLoRA configuration

The notebook loads the base model in 4-bit and attaches a LoRA:

| Setting | Value |
| --- | --- |
| Base model | `unsloth/Qwen2.5-Coder-1.5B-Instruct` |
| Quantization | 4-bit (QLoRA) |
| `max_seq_length` | 8192 (matches the served tags) |
| `r` | 16 |
| `lora_alpha` | 16 |
| `lora_dropout` | 0.0 |
| `bias` | `none` |
| `target_modules` | `q_proj, k_proj, v_proj, o_proj, gate_proj, up_proj, down_proj` |
| `use_gradient_checkpointing` | `"unsloth"` |

Training uses `SFTTrainer` (`trl`) with `learning_rate=2e-4`, `optim="adamw_8bit"`,
a linear schedule and bfloat16/float16 autocast. These are starting points, not
fixed rules — tune them on your dataset.

## 3. Training

Run the notebook top to bottom on a GPU runtime. It trains for one epoch and
logs loss every 10 steps. Watch the loss fall; if it plateaus, increase epochs or
data quality before touching the LoRA rank.

## 4. Adapter export

The notebook saves the LoRA adapter (`model.save_pretrained`) and then exports a
**GGUF** quantized at `q4_k_m` to match the tags the gateway serves:

```python
model.save_pretrained_gguf("devslm-qwen15-sft-gguf", tokenizer, quantization_method="q4_k_m")
```

It also shows the merged 16-bit export (`save_pretrained_merged(..., "merged_16bit")`)
for merging the adapter into a standalone model. Download the GGUF from the
Colab file browser.

## 5. Serving the adapter through the gateway

Fine-tuning ends when you have a GGUF. To serve it:

1. Import the GGUF as an Ollama tag (on the host that runs Ollama), pointing at
   the downloaded file and the model's ChatML template / stop tokens:

   ```bash
   ollama create slm-qwen15-sft-v3:q4_k_m -f Modelfile.qwen15-sft-v3
   ollama list
   ```

2. Register the tag in the routing tables so a task resolves to it:
   - `inference-gateway/routing.py` — add it to `KNOWN_TAGS`, `TAG_QUANT`, and the
     relevant `TASK_ROUTING` entries.
   - `backend/agents/routing.py` — mirror the same `TASK_ROUTING` changes.

3. Restart the gateway/backend and verify:

   ```bash
   make gateway-check       # curl /v1/models + contract test
   make contract-test       # /v1/* contract must pass
   ```

`GET /v1/models` will now report the tag with `ready: true`, and any task routed
to it is served by the fine-tuned model. There is no training UI or job API in
the app — fine-tuning is entirely this off-app workflow.
