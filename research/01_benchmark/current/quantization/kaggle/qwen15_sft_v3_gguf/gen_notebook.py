from pathlib import Path
import json

OUT = Path(__file__).resolve().parent / "qwen15-sft-v3-gguf.ipynb"


def md(text: str):
    return {"cell_type": "markdown", "metadata": {}, "source": text.splitlines(keepends=True)}


def code(text: str):
    return {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": text.splitlines(keepends=True),
    }


cells = []

cells.append(md("""# Qwen2.5-Coder-1.5B SFT v3 -> GGUF for Ollama

Builds the custom deployment artifact for the CPU-only Ollama profile.

Pipeline:

1. find `checkpoint-968` from the attached `qwen15-sft-v3` Kaggle kernel source;
2. merge the PEFT adapter into `Qwen/Qwen2.5-Coder-1.5B-Instruct`;
3. convert the merged model to GGUF F16 with `llama.cpp`;
4. quantize to **Q4_K_M** and **Q8_0**;
5. write sizes and SHA256 in `quantization_manifest.json`.

The build runs on Kaggle with a T4 when available. The merge can use the GPU;
the GGUF conversion and quantization remain CPU-bound. The F16 intermediate and
the merged HF model are deleted after quantization so the Kaggle output only
contains the two GGUF files and the manifest.

**Do not commit the GGUF files to GitHub.**
"""))

cells.append(code("""# ---- Environment ----
import subprocess, sys
def pip(*pkgs):
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "--upgrade", *pkgs])

pip(
    "cmake", "ninja", "gguf", "sentencepiece", "protobuf",
    "huggingface_hub>=0.23", "transformers>=4.45",
    "peft>=0.13", "accelerate>=0.34",
)
import torch, transformers, peft, huggingface_hub
print("python", sys.version)
print("torch", torch.__version__, "cuda", torch.cuda.is_available())
print("transformers", transformers.__version__)
print("peft", peft.__version__)
print("huggingface_hub", huggingface_hub.__version__)
"""))

cells.append(code("""# ---- Config ----
import os, glob, json, shutil
from pathlib import Path

MODEL_ID = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
EXPECTED_STEP = 968
WORK = Path("/kaggle/working")
MODELS_DIR = WORK / "models"
MERGED_DIR = MODELS_DIR / "qwen15-sft-v3-merged"
GGUF_DIR = WORK / "gguf"
LLAMA_CPP_DIR = WORK / "llama.cpp"

for p in (MODELS_DIR, GGUF_DIR):
    p.mkdir(parents=True, exist_ok=True)

F16_GGUF = GGUF_DIR / "qwen15-sft-v3-f16.gguf"
Q4_GGUF = GGUF_DIR / "qwen15-sft-v3-q4_k_m.gguf"
Q8_GGUF = GGUF_DIR / "qwen15-sft-v3-q8_0.gguf"

print("MODEL_ID", MODEL_ID)
print("WORK", WORK)
print("GGUF_DIR", GGUF_DIR)
"""))

cells.append(code("""# ---- Find the SFT v3 adapter ----
history_paths = glob.glob("/kaggle/input/**/train_history.json", recursive=True)
best_step, best_loss = None, None
if history_paths:
    history = json.load(open(history_paths[0], encoding="utf-8"))
    evals = [e for e in history if "eval_loss" in e]
    if evals:
        best = min(evals, key=lambda e: e["eval_loss"])
        best_step = best.get("step")
        best_loss = best["eval_loss"]

def find_adapter():
    if best_step is not None:
        hits = glob.glob(f"/kaggle/input/**/checkpoint-{best_step}/adapter_config.json", recursive=True)
        if hits:
            return Path(hits[0]).parent
    for pattern in ("/kaggle/input/**/adapter/adapter_config.json", "/kaggle/input/**/adapter_config.json"):
        hits = glob.glob(pattern, recursive=True)
        if hits:
            return Path(hits[0]).parent
    return None

ADAPTER_SOURCE = find_adapter()
print("history:", history_paths[0] if history_paths else None)
print("best eval_loss:", best_loss, "at step:", best_step)
print("adapter:", ADAPTER_SOURCE)
assert ADAPTER_SOURCE is not None, "No adapter found. Attach merouanefaik/qwen15-sft-v3 as a kernel source."
assert best_step == EXPECTED_STEP, f"Expected checkpoint-{EXPECTED_STEP}, got {best_step}"
"""))

cells.append(code("""# ---- Download the exact base model ----
from huggingface_hub import snapshot_download

BASE_DIR = MODELS_DIR / "qwen15-base"
BASE_DIR = Path(snapshot_download(
    repo_id=MODEL_ID,
    local_dir=str(BASE_DIR),
    local_dir_use_symlinks=False,
    resume_download=True,
))
print("base:", BASE_DIR)
print("files:", len(list(BASE_DIR.rglob("*"))))
"""))

cells.append(code("""# ---- Merge the adapter into the base model (GPU when available) ----
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

if MERGED_DIR.exists():
    shutil.rmtree(MERGED_DIR)
MERGED_DIR.mkdir(parents=True, exist_ok=True)

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
DTYPE = torch.float16 if DEVICE == "cuda" else torch.float32
print("merge device:", DEVICE, "dtype:", DTYPE)

tokenizer = AutoTokenizer.from_pretrained(ADAPTER_SOURCE, trust_remote_code=False)
base = AutoModelForCausalLM.from_pretrained(
    BASE_DIR,
    torch_dtype=DTYPE,
    device_map=DEVICE,
    trust_remote_code=False,
    low_cpu_mem_usage=True,
)
model = PeftModel.from_pretrained(base, ADAPTER_SOURCE, torch_dtype=DTYPE)
model = model.merge_and_unload()
model.eval()

model.save_pretrained(MERGED_DIR, safe_serialization=True, max_shard_size="5GB")
tokenizer.save_pretrained(MERGED_DIR)
print("merged:", MERGED_DIR)
print("merged files:", len(list(MERGED_DIR.rglob("*"))))
"""))

cells.append(code("""# ---- Build llama.cpp ----
def run(cmd, cwd=None):
    print("+", " ".join(str(x) for x in cmd))
    subprocess.check_call([str(x) for x in cmd], cwd=cwd)

if not LLAMA_CPP_DIR.exists():
    run(["git", "clone", "--depth", "1", "https://github.com/ggerganov/llama.cpp", str(LLAMA_CPP_DIR)])

run([
    "cmake", "-S", str(LLAMA_CPP_DIR), "-B", str(LLAMA_CPP_DIR / "build"),
    "-DCMAKE_BUILD_TYPE=Release",
    "-DLLAMA_CURL=OFF",
    "-DGGML_NATIVE=OFF",
])
run([
    "cmake", "--build", str(LLAMA_CPP_DIR / "build"),
    "--target", "llama-quantize",
    "--config", "Release",
    "-j", "2",
])

llama_commit = subprocess.check_output(
    ["git", "-C", str(LLAMA_CPP_DIR), "rev-parse", "HEAD"], text=True
).strip()
print("llama.cpp commit:", llama_commit)

quantize_candidates = [
    LLAMA_CPP_DIR / "build" / "bin" / "llama-quantize",
    LLAMA_CPP_DIR / "build" / "bin" / "quantize",
]
QUANTIZE_BIN = next((p for p in quantize_candidates if p.exists()), None)
assert QUANTIZE_BIN is not None, "llama-quantize binary not found"
print("quantize:", QUANTIZE_BIN)
"""))

cells.append(code("""# ---- Convert merged HF model to GGUF F16 ----
CONVERT = LLAMA_CPP_DIR / "convert_hf_to_gguf.py"
assert CONVERT.exists(), "convert_hf_to_gguf.py not found"
if F16_GGUF.exists():
    F16_GGUF.unlink()

run([
    sys.executable, str(CONVERT), str(MERGED_DIR),
    "--outfile", str(F16_GGUF),
    "--outtype", "f16",
])
print("f16:", F16_GGUF, F16_GGUF.stat().st_size)
"""))

cells.append(code("""# ---- Quantize Q4_K_M and Q8_0 ----
for out, qtype in ((Q4_GGUF, "Q4_K_M"), (Q8_GGUF, "Q8_0")):
    if out.exists():
        out.unlink()
    run([QUANTIZE_BIN, F16_GGUF, out, qtype])
    print(qtype, out, out.stat().st_size)
"""))

cells.append(code("""# ---- Manifest, hashes, cleanup ----
import hashlib, datetime

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

manifest = {
    "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "base_model": MODEL_ID,
    "adapter_kernel": "merouanefaik/qwen15-sft-v3",
    "adapter_step": best_step,
    "adapter_eval_loss": best_loss,
    "adapter_path": str(ADAPTER_SOURCE),
    "llama_cpp_commit": llama_commit,
    "quantize_binary": str(QUANTIZE_BIN),
    "files": [],
}
for p, qtype in ((Q4_GGUF, "Q4_K_M"), (Q8_GGUF, "Q8_0")):
    manifest["files"].append({
        "path": p.name,
        "quantization": qtype,
        "size_bytes": p.stat().st_size,
        "sha256": sha256(p),
    })

manifest_path = WORK / "quantization_manifest.json"
manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
print(json.dumps(manifest, indent=2))

# Keep the Kaggle output small.
if F16_GGUF.exists():
    F16_GGUF.unlink()
if MERGED_DIR.exists():
    shutil.rmtree(MERGED_DIR)
print("removed F16 and merged HF directory")
print("final output:", [str(p) for p in (Q4_GGUF, Q8_GGUF, manifest_path)])
"""))

nb = {
    "cells": cells,
    "metadata": {
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python"},
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}

OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {len(cells)} cells)")
