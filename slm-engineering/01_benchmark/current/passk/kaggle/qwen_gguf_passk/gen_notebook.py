from pathlib import Path
import json
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
OUT = HERE / "qwen-gguf-passk.ipynb"
BASELINE = ROOT / "slm-engineering/01_benchmark/harness/notebooks/baseline_benchmark.ipynb"
SANDBOX = ROOT / "slm-engineering/01_benchmark/harness/scripts/sandbox_runner.py"

base_nb = json.loads(BASELINE.read_text(encoding="utf-8"))
base_cells = base_nb["cells"]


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

cells.append(md("""# Qwen2.5-Coder GGUF Q4_K_M - targeted pass@k (Kaggle T4)

Targeted pass@k for the two execution tasks that need it:

- `code_generation`: Qwen2.5-Coder-3B-Instruct Q4_K_M, 242 examples.
- `code_refactoring`: Qwen2.5-Coder-1.5B-Instruct + SFT v3 `checkpoint-968`
  Q4_K_M, 60 examples.

Each example is sampled `n=5` times at `temperature=0.2`, `top_p=0.95`,
`top_k=40`. Every sample is scored by the embedded subprocess sandbox against
the private reference tests. The report computes sampled pass@1 and unbiased
pass@5 (`1 - C(n-c,5)/C(n,5)`), which is `1` iff at least one of the five
samples passes when `n=5`.

This is targeted pass@k, not a global pass@k over all six tasks. The greedy
pass@1 values in the main report are not directly comparable with the sampled
pass@1 here. Raw generations stay in the Kaggle working tree and are not
committed.

Generated code is never executed in the host process.
"""))

cells.append(md("""## 0. Prerequisites

- Kaggle Notebook, **T4 GPU**, Internet enabled.
- Attach the private benchmark dataset `merouanefaik/slm-benchmark-baseline`.
- Attach the kernel source `merouanefaik/qwen15-sft-v3-gguf`.
- The notebook downloads the official Qwen 3B GGUF from Hugging Face.
- Do not commit the exported ZIP or raw generations.
"""))

cells.append(md("## 1. Environment"))
cells.append(code("".join(base_cells[3]["source"])))

cells.append(md("## 2. Install llama-cpp-python with CUDA"))
cells.append(code(r'''# Install a CUDA-enabled llama-cpp-python wheel. Fall back to a CUDA source build.
import os, subprocess, sys, torch

print("torch:", torch.__version__)
print("torch CUDA:", torch.version.cuda)
print("CUDA available:", torch.cuda.is_available())
assert torch.cuda.is_available(), "This notebook requires a Kaggle GPU."

cuda = (torch.version.cuda or "").replace(".", "")
if cuda.startswith("130"):
    wheel_tag = "cu130"
elif cuda.startswith("121"):
    wheel_tag = "cu121"
elif cuda.startswith("124") or cuda.startswith("126"):
    wheel_tag = "cu124"
elif cuda.startswith("13"):
    wheel_tag = "cu130"
else:
    wheel_tag = "cu121"

index_url = f"https://abetlen.github.io/llama-cpp-python/whl/{wheel_tag}"
print("Using llama-cpp-python wheel index:", index_url)

def _pip(*args, **kwargs):
    subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *args], **kwargs)

try:
    _pip("llama-cpp-python", "--extra-index-url", index_url, "--only-binary=:all:")
except subprocess.CalledProcessError:
    print("Prebuilt wheel unavailable; building llama-cpp-python with CUDA.")
    _pip("cmake", "ninja")
    env = dict(os.environ)
    env["CMAKE_ARGS"] = "-DGGML_CUDA=on"
    env["FORCE_CMAKE"] = "1"
    _pip("llama-cpp-python", "--no-cache-dir", env=env)

import llama_cpp
print("llama-cpp-python:", llama_cpp.__version__)
supports_gpu = getattr(llama_cpp, "llama_supports_gpu_offload", lambda: None)()
print("llama.cpp GPU offload:", supports_gpu)
assert supports_gpu is not False, "llama-cpp-python was installed without CUDA support."
'''))

cells.append(md("## 3. Kaggle storage paths"))
storage_src = "".join(base_cells[5]["source"])
old_patterns = """_candidates = []
for _pattern in (
    os.path.join(INPUT_ROOT, "*", "benchmark"),
    os.path.join(INPUT_ROOT, "*", "*", "benchmark"),
    os.path.join(INPUT_ROOT, "*", "*", "*", "benchmark"),
):"""
new_patterns = """_candidates = []
for _pattern in (
    os.path.join(INPUT_ROOT, "*", "benchmark"),
    os.path.join(INPUT_ROOT, "*", "*", "benchmark"),
    os.path.join(INPUT_ROOT, "*", "*", "*", "benchmark"),
    os.path.join(INPUT_ROOT, "datasets", "*", "*", "benchmark"),
    os.path.join(INPUT_ROOT, "datasets", "*", "*", "*", "benchmark"),
    os.path.join(INPUT_ROOT, "datasets", "*", "*", "*", "*", "benchmark"),
):"""
assert old_patterns in storage_src, "storage path patterns not found"
storage_src = storage_src.replace(old_patterns, new_patterns)
cells.append(code(storage_src))

cells.append(md("## 4. Pass@k configuration"))
cells.append(code(r'''# Pass@k configuration - targeted execution tasks
import glob, os, random, socket, uuid
from datetime import datetime, timezone

MODE = "passk"
N_SAMPLES = 5
K = 5
RESULTS_MODE_DIR = "passk"
SEED = 42
random.seed(SEED)

GEN_CONFIG = {
    "temperature": 0.2,
    "do_sample": True,
    "top_p": 0.95,
    "top_k": 40,
    "max_new_tokens": 512,
    "repetition_penalty": 1.0,
    "stop": ["<|im_end|>", "<|endoftext|>"],
}

MAX_INPUT_TOKENS = 8192
SINGLE_GPU = True
DEVICE_MAP = {"": 0}

EXECUTION_BACKEND = "sandbox_subprocess"
ALLOW_UNSANDBOXED_CODE_EXECUTION = False
TASKS_REQUIRING_EXECUTION = {"code_generation", "code_refactoring"}

ALL_TASKS = [
    "code_generation",
    "code_explanation",
    "bug_detection",
    "code_refactoring",
    "unit_test_generation",
    "code_completion",
]
PASSK_TASKS = ["code_generation", "code_refactoring"]
TASKS = list(PASSK_TASKS)

GGUF_DIR = os.path.join(WORKDIR, "gguf")
os.makedirs(GGUF_DIR, exist_ok=True)

# Custom SFT v3 Q4_K_M from the attached quantization kernel output.
_qwen15_hits = glob.glob(
    "/kaggle/input/qwen15-sft-v3-gguf/**/qwen15-sft-v3-q4_k_m.gguf",
    recursive=True,
)
if not _qwen15_hits:
    _qwen15_hits = glob.glob(
        "/kaggle/input/**/qwen15-sft-v3-q4_k_m.gguf",
        recursive=True,
    )
assert _qwen15_hits, (
    "Custom Q4_K_M GGUF not found. Attach merouanefaik/qwen15-sft-v3-gguf "
    "as a kernel source."
)
QWEN15_GGUF = _qwen15_hits[0]

# Official Qwen 3B GGUF, closest reproducible equivalent of the Ollama tag.
from huggingface_hub import hf_hub_download
QWEN3_GGUF = hf_hub_download(
    repo_id="Qwen/Qwen2.5-Coder-3B-Instruct-GGUF",
    filename="qwen2.5-coder-3b-instruct-q4_k_m.gguf",
    local_dir=GGUF_DIR,
)

MODEL_PROFILES = [
    {
        "profile": "qwen3_base_q4_k_m",
        "model_id": "Qwen/Qwen2.5-Coder-3B-Instruct",
        "short": "qwen2.5-coder-3b-q4km",
        "model_dir": "qwen3_gguf",
        "gguf_path": str(QWEN3_GGUF),
        "quantization": "Q4_K_M",
        "tasks": ["code_generation"],
        "deployment_role": "base",
    },
    {
        "profile": "qwen15_sft_v3_q4_k_m",
        "model_id": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "short": "qwen2.5-coder-1.5b-sft-v3-q4km",
        "model_dir": "qwen15_gguf",
        "gguf_path": str(QWEN15_GGUF),
        "quantization": "Q4_K_M",
        "tasks": ["code_refactoring"],
        "deployment_role": "sft-v3",
    },
]

for _profile in MODEL_PROFILES:
    os.makedirs(
        os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, _profile["model_dir"]),
        exist_ok=True,
    )
os.makedirs(os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR), exist_ok=True)
os.makedirs(os.path.join(RESULTS_ROOT, "metadata"), exist_ok=True)

assert EXECUTION_BACKEND == "sandbox_subprocess"
assert ALLOW_UNSANDBOXED_CODE_EXECUTION is False

# Initialise the globals used by the checkpointing cell with the first profile.
_FIRST = MODEL_PROFILES[0]
MODEL_ID = _FIRST["model_id"]
SHORT = _FIRST["short"]
MODEL_DIR = _FIRST["model_dir"]
MODEL_SOURCE = _FIRST["gguf_path"]
PROFILE_NAME = _FIRST["profile"]
QUANTIZATION = _FIRST["quantization"]
TASKS = list(_FIRST["tasks"])
MODEL_SHA256 = None
MODEL_SIZE_BYTES = None

RUN_IDS = {}
_run_key = (MODE, MODEL_DIR)
# Deterministic run id so a rerun in the same Kaggle working tree resumes
# from the existing per-sample JSONL instead of starting a second tree.
RUN_ID = f"{MODEL_DIR}_{MODE}_n{N_SAMPLES}_k{K}_seed{SEED}"
RUN_IDS[_run_key] = RUN_ID
RUN_DIR = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, MODEL_DIR, RUN_ID)
METADATA_DIR = os.path.join(RESULTS_ROOT, "metadata")
os.makedirs(METADATA_DIR, exist_ok=True)

print("MODE:", MODE, "| n_samples:", N_SAMPLES, "| k:", K)
print("Custom 1.5B GGUF:", QWEN15_GGUF)
print("Official 3B GGUF:", QWEN3_GGUF)
print("Profiles:")
for _p in MODEL_PROFILES:
    print(" ", _p["profile"], "->", _p["tasks"])
print("Initial RUN_ID:", RUN_ID)
'''))

cells.append(md("## 5. Prompt registry"))
cells.append(code("".join(base_cells[9]["source"])))

cells.append(md("## 6. Load targeted datasets"))
_dataset_src = "".join(base_cells[10]["source"]).replace(
    "for task in TASKS:",
    "for task in PASSK_TASKS:",
)
assert "for task in PASSK_TASKS:" in _dataset_src
cells.append(code(_dataset_src))

cells.append(md("## 7. GGUF model loading and sampled generation"))
cells.append(code(r'''import gc, inspect, time
from transformers import AutoTokenizer
from llama_cpp import Llama

tokenizer = None
llm = None

def load_model(profile):
    global tokenizer, llm
    print("Loading tokenizer:", profile["model_id"])
    tokenizer = AutoTokenizer.from_pretrained(
        profile["model_id"],
        trust_remote_code=False,
    )
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "left"

    print("Loading GGUF:", profile["gguf_path"])
    llm = Llama(
        model_path=profile["gguf_path"],
        n_gpu_layers=-1,
        n_ctx=MAX_INPUT_TOKENS,
        n_batch=512,
        n_threads=4,
        seed=SEED,
        logits_all=False,
        use_mmap=True,
        use_mlock=False,
        verbose=False,
    )
    print("Model loaded.")

def unload_model():
    global tokenizer, llm
    if llm is not None:
        del llm
        llm = None
    tokenizer = None
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

def count_tokens(text):
    return len(tokenizer.encode(text, add_special_tokens=False))

def generate_one(record, sample_idx):
    prompt = apply_chat_template(tokenizer, record)
    full_prompt_tokens = count_tokens(prompt)
    input_truncated = full_prompt_tokens > MAX_INPUT_TOKENS
    if input_truncated:
        print(f"  WARNING: prompt has {full_prompt_tokens} tokens > {MAX_INPUT_TOKENS}")

    sample_seed = SEED + sample_idx
    if hasattr(llm, "set_seed"):
        try:
            llm.set_seed(sample_seed)
        except Exception:
            pass

    kwargs = dict(
        prompt=prompt,
        max_tokens=GEN_CONFIG["max_new_tokens"],
        temperature=GEN_CONFIG["temperature"],
        top_p=GEN_CONFIG["top_p"],
        top_k=GEN_CONFIG["top_k"],
        repeat_penalty=GEN_CONFIG["repetition_penalty"],
        stop=GEN_CONFIG["stop"],
        echo=False,
    )
    if "seed" in inspect.signature(llm.create_completion).parameters:
        kwargs["seed"] = sample_seed

    t_start = time.perf_counter()
    response = llm.create_completion(**kwargs)
    latency = time.perf_counter() - t_start

    output_text = (response.get("choices") or [{}])[0].get("text") or ""
    usage = response.get("usage") or {}
    input_len = int(usage.get("prompt_tokens") or full_prompt_tokens)
    output_len = int(usage.get("completion_tokens") or count_tokens(output_text))
    tps = output_len / latency if latency > 0 else 0.0
    return {
        "output": output_text,
        "input_tokens": input_len,
        "output_tokens": output_len,
        "latency_s": round(latency, 4),
        "ttft_s": None,
        "tokens_per_s": round(tps, 2),
        "input_truncated": bool(input_truncated),
        "sample_idx": sample_idx,
        "sample_seed": sample_seed,
    }
'''))

cells.append(md("## 8. Execution scoring helpers"))
cells.append(code(r'''# Evaluation helpers for the two execution tasks.
import ast
import os
import re
import json as _json

def extract_code_block(text):
    m = re.search(r"```(?:python|py|python3)?\s*\n?(.*?)```", text, re.DOTALL | re.IGNORECASE)
    if m:
        return m.group(1).strip("\n")
    return text.strip()

def _static_syntax_ok(code):
    try:
        ast.parse(code)
        return True
    except (SyntaxError, ValueError):
        return False

def load_private(record_id, task):
    for line in open(os.path.join(DATASETS_PRIVATE_TEST, f"{task}.jsonl"), encoding="utf-8"):
        r = _json.loads(line)
        if r["id"] == record_id:
            return r
    raise KeyError(record_id)

def eval_code_generation(record, output):
    code = extract_code_block(output)
    priv = load_private(record["id"], "code_generation")
    res = run_code_generation(code, priv["reference_tests"], timeout=10)
    return {
        "pass@1": res["pass@1"],
        "compile_ok": _static_syntax_ok(code),
        "executed": res["executed"],
        "timed_out": res["timed_out"],
        "returncode": res["returncode"],
        "reason": res["reason"],
        "stderr_tail": res["stderr_tail"][-500:],
        "execution_backend": EXECUTION_BACKEND,
    }

def eval_code_refactoring(record, output):
    code = extract_code_block(output)
    priv = load_private(record["id"], "code_refactoring")
    res = run_code_refactoring(code, priv["reference_tests"], timeout=10)
    return {
        "pass@1": res["pass@1"],
        "compile_ok": _static_syntax_ok(code),
        "changed": (re.sub(r"\s+", "", code) != re.sub(r"\s+", "", record["input"])),
        "executed": res["executed"],
        "timed_out": res["timed_out"],
        "returncode": res["returncode"],
        "reason": res["reason"],
        "stderr_tail": res["stderr_tail"][-500:],
        "execution_backend": EXECUTION_BACKEND,
    }
'''))

cells.append(md("## 9. Isolated execution sandbox"))
sandbox_src = SANDBOX.read_text(encoding="utf-8")
sandbox_src = re.sub(r"\nif __name__ == \"__main__\":.*\Z", "\n", sandbox_src, flags=re.DOTALL)
cells.append(code("# ---- Isolated execution sandbox (embedded) ----\n" + sandbox_src))

cells.append(md("## 10. Checkpointing and metadata (sample-level)"))
cells.append(code(r'''# Checkpointing at (example, sample) granularity.
import hashlib, json, os as _os

def sha256_file(path, chunk_size=1 << 20):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()

def result_path(task):
    return _os.path.join(RUN_DIR, f"{task}_results.jsonl")

def _read_result_rows(task):
    rows = []
    path = result_path(task)
    if not _os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"  WARN {path}:{line_no}: ignoring unparsable line")
    return rows

def load_done_keys(task):
    # Error rows are retried on resume; only successful samples are done.
    return {
        (r["id"], int(r.get("sample_idx", 0)))
        for r in _read_result_rows(task)
        if "id" in r and "sample_idx" in r and "error" not in r
    }

def append_result(task, row):
    path = result_path(task)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        fh.flush()
        try:
            _os.fsync(fh.fileno())
        except OSError:
            pass
    write_progress()

def dataset_manifest():
    manifest = {}
    for task in TASKS:
        for base, label in ((DATASETS_TEST, "test"), (DATASETS_PRIVATE_TEST, "private_test")):
            p = _os.path.join(base, f"{task}.jsonl")
            if _os.path.exists(p):
                manifest[f"{label}/{task}"] = {
                    "path": p,
                    "sha256": sha256_file(p),
                    "bytes": _os.path.getsize(p),
                }
    return manifest

def run_metadata():
    import platform as _pl, sys as _sys
    gpu = None
    try:
        import torch as _t
        if _t.cuda.is_available():
            gpu = _t.cuda.get_device_name(0)
    except Exception:
        pass
    return {
        "run_id": RUN_ID,
        "mode": MODE,
        "mode_dir": RESULTS_MODE_DIR,
        "model_id": MODEL_ID,
        "model_source": MODEL_SOURCE,
        "model_sha256": globals().get("MODEL_SHA256"),
        "model_size_bytes": globals().get("MODEL_SIZE_BYTES"),
        "profile": globals().get("PROFILE_NAME"),
        "quantization": globals().get("QUANTIZATION"),
        "short": SHORT,
        "model_dir": MODEL_DIR,
        "seed": SEED,
        "n_samples": N_SAMPLES,
        "k": K,
        "gen_config": GEN_CONFIG,
        "max_input_tokens": MAX_INPUT_TOKENS,
        "platform": PLATFORM,
        "benchmark_root": BENCHMARK_ROOT,
        "benchmark_root_read_only": INPUT_IS_READ_ONLY,
        "results_root": RESULTS_ROOT,
        "checkpoints_root": CHECKPOINTS_ROOT,
        "zip_dir": ZIP_DIR,
        "run_dir": RUN_DIR,
        "single_gpu": SINGLE_GPU,
        "device_map": str(DEVICE_MAP),
        "execution_backend": EXECUTION_BACKEND,
        "allow_unsandboxed_code_execution": ALLOW_UNSANDBOXED_CODE_EXECUTION,
        "tasks_requiring_execution": sorted(TASKS_REQUIRING_EXECUTION),
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "python": _sys.version,
        "platform_str": _pl.platform(),
        "gpu": gpu,
        "tasks": TASKS,
        "datasets": dataset_manifest(),
        "note": "Kaggle-only temporary filesystem. Generated code is scored in an isolated subprocess sandbox. Raw generations are not committed.",
    }

def write_run_metadata():
    meta = run_metadata()
    out = _os.path.join(METADATA_DIR, f"run_{RUN_ID}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    local = _os.path.join(RUN_DIR, "metadata.json")
    with open(local, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    dm_out = _os.path.join(METADATA_DIR, "dataset_manifest.json")
    with open(dm_out, "w", encoding="utf-8") as fh:
        json.dump(meta["datasets"], fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return out

def write_progress():
    counts = {}
    for task in TASKS:
        rows = _read_result_rows(task)
        counts[task] = {
            "rows": len(rows),
            "errors": sum(1 for r in rows if "error" in r),
            "expected_samples": len(test_data.get(task, [])) * N_SAMPLES,
        }
    out = _os.path.join(METADATA_DIR, f"progress_{RUN_ID}.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({
            "run_id": RUN_ID, "mode": MODE, "model": MODEL_ID,
            "counts": counts, "updated_utc": datetime.now(timezone.utc).isoformat(),
        }, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return out

def aggregate_csv():
    import pandas as pd
    rows = []
    for task in TASKS:
        for r in _read_result_rows(task):
            ev = r.get("eval", {})
            rows.append({
                "model": SHORT,
                "model_dir": MODEL_DIR,
                "mode": MODE,
                "run_id": RUN_ID,
                "task": task,
                "id": r.get("id"),
                "sample_idx": r.get("sample_idx"),
                "sample_seed": r.get("sample_seed"),
                "pass@1": ev.get("pass@1"),
                "input_tokens": r.get("input_tokens"),
                "output_tokens": r.get("output_tokens"),
                "latency_s": r.get("latency_s"),
                "tokens_per_s": r.get("tokens_per_s"),
                "input_truncated": r.get("input_truncated"),
                "model_source": r.get("model_source"),
                "eval_json": json.dumps(ev, ensure_ascii=False),
            })
    if rows:
        df = pd.DataFrame(rows)
        out = _os.path.join(RUN_DIR, f"{SHORT}_all_results.csv")
        df.to_csv(out, index=False)
        print("Wrote", out, len(df), "rows")
        return out
    return None

def write_sha256sums(root, filename="SHA256SUMS.txt"):
    entries = {}
    for dirpath, _dirs, fnames in _os.walk(root):
        for fn in sorted(fnames):
            if fn == filename:
                continue
            p = _os.path.join(dirpath, fn)
            rel = _os.path.relpath(p, root).replace(_os.sep, "/")
            entries[rel] = sha256_file(p)
    out = _os.path.join(root, filename)
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        for rel in sorted(entries):
            fh.write(f"{entries[rel]}  {rel}\n")
    return out, entries
'''))

cells.append(md("## 11. Main pass@k sampling loop"))
cells.append(code(r'''# Main pass@k loop - routed deployment profile, n samples per example.
import os, re, socket, uuid
from datetime import datetime, timezone

EVAL_FUNCS = {
    "code_generation": eval_code_generation,
    "code_refactoring": eval_code_refactoring,
}

def strip_end_turn(text):
    text = (text or "").rstrip()
    if "### Changes" in text:
        text = text.split("### Changes")[0].rstrip()
    text = re.sub(r"<\|(?:im_end|im_start|endoftext)\|>", "", text).rstrip()
    text = re.sub(r"\|[^\n]*$", "", text).rstrip()
    return text

PROFILE_RUNS = {}

for profile in MODEL_PROFILES:
    MODEL_ID = profile["model_id"]
    SHORT = profile["short"]
    MODEL_DIR = profile["model_dir"]
    MODEL_SOURCE = profile["gguf_path"]
    PROFILE_NAME = profile["profile"]
    QUANTIZATION = profile["quantization"]
    TASKS = list(profile["tasks"])
    MODEL_SIZE_BYTES = os.path.getsize(MODEL_SOURCE)
    MODEL_SHA256 = sha256_file(MODEL_SOURCE)

    RUN_ID = f"{MODEL_DIR}_{MODE}_n{N_SAMPLES}_k{K}_seed{SEED}"
    RUN_DIR = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, MODEL_DIR, RUN_ID)
    os.makedirs(RUN_DIR, exist_ok=True)
    PROFILE_RUNS[PROFILE_NAME] = RUN_DIR

    print("\n" + "=" * 80)
    print("PROFILE:", PROFILE_NAME)
    print("MODEL:", MODEL_ID)
    print("GGUF:", MODEL_SOURCE)
    print("SHA256:", MODEL_SHA256)
    print("SIZE:", MODEL_SIZE_BYTES)
    print("TASKS:", TASKS)
    print("N_SAMPLES:", N_SAMPLES, "| K:", K)
    print("RUN_DIR:", RUN_DIR)
    print("=" * 80)

    write_run_metadata()
    load_model(profile)
    try:
        for task in TASKS:
            rows = test_data[task]
            done = load_done_keys(task)
            expected = len(rows) * N_SAMPLES
            print(f"\n=== {task}: {len(rows)} examples, {N_SAMPLES} samples each, {len(done)}/{expected} done ===")
            for i, record in enumerate(rows, 1):
                for sample_idx in range(N_SAMPLES):
                    key = (record["id"], sample_idx)
                    if key in done:
                        continue
                    try:
                        gen = generate_one(record, sample_idx)
                        ev = EVAL_FUNCS[task](record, strip_end_turn(gen["output"]))
                        result_row = {
                            "id": record["id"],
                            "task": task,
                            "sample_idx": sample_idx,
                            "sample_seed": gen["sample_seed"],
                            "model": MODEL_ID,
                            "model_source": MODEL_SOURCE,
                            "model_sha256": MODEL_SHA256,
                            "model_size_bytes": MODEL_SIZE_BYTES,
                            "profile": PROFILE_NAME,
                            "quantization": QUANTIZATION,
                            "model_dir": MODEL_DIR,
                            "mode": MODE,
                            "run_id": RUN_ID,
                            "input_tokens": gen["input_tokens"],
                            "output_tokens": gen["output_tokens"],
                            "latency_s": gen["latency_s"],
                            "ttft_s": gen["ttft_s"],
                            "tokens_per_s": gen["tokens_per_s"],
                            "input_truncated": gen["input_truncated"],
                            "vram_gb": None,
                            "output": gen["output"],
                            "eval": ev,
                        }
                        append_result(task, result_row)
                        print(f"  [{i}/{len(rows)} sample {sample_idx + 1}/{N_SAMPLES}] {record['id']} pass={ev.get('pass@1')} lat={gen['latency_s']}s")
                    except Exception as e:
                        err_row = {
                            "id": record["id"],
                            "task": task,
                            "sample_idx": sample_idx,
                            "sample_seed": SEED + sample_idx,
                            "model": MODEL_ID,
                            "model_source": MODEL_SOURCE,
                            "model_sha256": MODEL_SHA256,
                            "model_size_bytes": MODEL_SIZE_BYTES,
                            "profile": PROFILE_NAME,
                            "quantization": QUANTIZATION,
                            "model_dir": MODEL_DIR,
                            "mode": MODE,
                            "run_id": RUN_ID,
                            "error": str(e),
                        }
                        append_result(task, err_row)
                        print(f"  [{i}/{len(rows)} sample {sample_idx + 1}/{N_SAMPLES}] {record['id']} FAILED: {e}")
        aggregate_csv()
        write_progress()
        write_run_metadata()
    finally:
        unload_model()

print("\nAll pass@k profiles complete.")
print("Generated code was scored inside the isolated sandbox.")
'''))

cells.append(md("## 12. Pass@k summary"))
cells.append(code(r'''# Aggregate sampled pass@1 and unbiased pass@5 per task.
import json, math, os
from collections import Counter, defaultdict
from datetime import datetime, timezone
import pandas as pd

def _read_rows(run_dir, task):
    path = os.path.join(run_dir, f"{task}_results.jsonl")
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

def _mean(values):
    values = [v for v in values if isinstance(v, (int, float))]
    return round(sum(values) / len(values), 4) if values else None

def _rate(values):
    values = [bool(v) for v in values if v is not None]
    return round(sum(values) / len(values), 4) if values else None

def pass_at_k(n, c, k):
    if n < k:
        return None
    if n - c < k:
        return 1.0
    return 1.0 - (math.comb(n - c, k) / math.comb(n, k))

def summarize_task(task, rows):
    ok = [r for r in rows if "error" not in r]
    by_id = defaultdict(list)
    for r in ok:
        by_id[r["id"]].append(r)
    per_example = []
    for record_id, samples in sorted(by_id.items()):
        n = len(samples)
        c = sum(1 for r in samples if (r.get("eval") or {}).get("pass@1"))
        p1 = c / n if n else None
        p5 = pass_at_k(n, c, K)
        per_example.append({
            "id": record_id,
            "n": n,
            "c": c,
            "pass@1": round(p1, 4) if p1 is not None else None,
            "pass@5": round(p5, 4) if p5 is not None else None,
        })
    complete = [e for e in per_example if e["n"] == N_SAMPLES]
    complete_ids = {e["id"] for e in complete}
    evals = [r.get("eval") or {} for r in ok]
    out = {
        "n_records_expected": len(test_data[task]),
        "n_records_with_samples": len(per_example),
        "n_complete_records": len(complete),
        "n_samples_ok": len(ok),
        "n_samples_expected": len(test_data[task]) * N_SAMPLES,
        "errors": len(rows) - len(ok),
        "pass@1_sampled_mean": _mean([e["pass@1"] for e in complete]),
        "pass@5_mean": _mean([e["pass@5"] for e in complete]),
        "solved_records": sum(1 for e in complete if e["c"] > 0),
        "sample_pass_rate": _rate([(r.get("eval") or {}).get("pass@1") for r in ok if r["id"] in complete_ids]),
        "compile_rate": _rate([e.get("compile_ok") for e in evals]),
        "executed_rate": _rate([e.get("executed") for e in evals]),
        "timed_out": sum(1 for e in evals if e.get("timed_out")),
        "input_truncated": sum(1 for r in ok if r.get("input_truncated")),
        "latency_s_mean": _mean([r.get("latency_s") for r in ok]),
        "tokens_per_s_mean": _mean([r.get("tokens_per_s") for r in ok]),
        "input_tokens_mean": _mean([r.get("input_tokens") for r in ok]),
        "output_tokens_mean": _mean([r.get("output_tokens") for r in ok]),
        "reason_counts": dict(Counter(str((r.get("eval") or {}).get("reason")) for r in ok)),
    }
    return out, per_example

summary = {
    "mode": MODE,
    "results_mode_dir": RESULTS_MODE_DIR,
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "n_samples": N_SAMPLES,
    "k": K,
    "seed": SEED,
    "gen_config": GEN_CONFIG,
    "tasks": PASSK_TASKS,
    "profiles": [],
}
table_rows = []
for profile in MODEL_PROFILES:
    run_dir = PROFILE_RUNS.get(profile["profile"])
    profile_summary = {
        "profile": profile["profile"],
        "model_id": profile["model_id"],
        "short": profile["short"],
        "model_dir": profile["model_dir"],
        "gguf_path": profile["gguf_path"],
        "quantization": profile["quantization"],
        "deployment_role": profile["deployment_role"],
        "tasks": profile["tasks"],
        "run_dir": run_dir,
        "metrics": {},
    }
    for task in profile["tasks"]:
        rows = _read_rows(run_dir, task)
        task_summary, per_example = summarize_task(task, rows)
        profile_summary["metrics"][task] = task_summary
        table_rows.append({
            "profile": profile["profile"],
            "model": profile["short"],
            "task": task,
            **task_summary,
        })
        per_path = os.path.join(run_dir, f"passk_per_example_{task}.jsonl")
        with open(per_path, "w", encoding="utf-8") as fh:
            for row in per_example:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    summary["profiles"].append(profile_summary)

summary_path = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, "passk_summary.json")
with open(summary_path, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=2)
    fh.write("\n")

summary_csv = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, "passk_summary.csv")
pd.DataFrame(table_rows).to_csv(summary_csv, index=False)
print("Wrote", summary_path)
print("Wrote", summary_csv)
print(json.dumps(summary, ensure_ascii=False, indent=2))
'''))

cells.append(md("## 13. Export ZIP + SHA256"))
export_src = "".join(base_cells[24]["source"])
export_src = export_src.replace(
    '    "execution_backend": EXECUTION_BACKEND,',
    '    "execution_backend": EXECUTION_BACKEND,\n    "n_samples": N_SAMPLES,\n    "k": K,\n    "profiles": [{"profile": p["profile"], "model_id": p["model_id"], "model_dir": p["model_dir"], "tasks": p["tasks"], "gguf_path": p["gguf_path"]} for p in MODEL_PROFILES],',
)
assert '"profiles":' in export_src
assert '"n_samples":' in export_src
cells.append(code(export_src))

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
