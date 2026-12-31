from pathlib import Path
import json
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
OUT = HERE / "qwen-gguf-eval.ipynb"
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

cells.append(md("""# Qwen2.5-Coder GGUF Q4_K_M - deployment evaluation (Kaggle T4)

Evaluates the **quantized deployment profile** on the same six-task benchmark,
private tests and isolated execution sandbox as the FP16 runs.

Routing:

- `Qwen2.5-Coder-3B-Instruct` Q4_K_M -> `code_generation`, `bug_detection`,
  `code_completion`
- `Qwen2.5-Coder-1.5B-Instruct` + SFT v3 `checkpoint-968`, Q4_K_M ->
  `code_refactoring`, `code_explanation`, `unit_test_generation`

The custom 1.5B GGUF comes from the attached `qwen15-sft-v3-gguf` kernel output.
The 3B base GGUF is the official `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF` Q4_K_M
file. This is the closest reproducible equivalent of the Ollama deployment tag.

Generated code is never executed in the host process. It is scored by the
embedded subprocess sandbox.
"""))

cells.append(md("""## 0. Prerequisites

- Kaggle Notebook, **T4 GPU**, Internet enabled.
- Attach the private benchmark dataset `merouanefaik/slm-benchmark-baseline`.
- Attach the kernel source `merouanefaik/qwen15-sft-v3-gguf`.
- The notebook downloads the official Qwen 3B GGUF from Hugging Face.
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

_pip("rouge-score")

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

cells.append(md("## 4. Quantized deployment profiles"))
cells.append(code(r'''# Benchmark configuration - quantized deployment profile
import glob, os, random, socket, uuid
from datetime import datetime, timezone

MODE = "full"
SMOKE_PER_TASK = 3
RESULTS_MODE_DIR = "quantization"
SEED = 42
random.seed(SEED)

GEN_CONFIG = {
    "temperature": 0.0,
    "do_sample": False,
    "top_p": 1.0,
    "top_k": 1,
    "max_new_tokens": 512,
    "repetition_penalty": 1.0,
    "stop": ["<|im_end|>", "<|endoftext|>"],
}

MAX_INPUT_TOKENS = 8192
SINGLE_GPU = True
DEVICE_MAP = {"": 0}

EXECUTION_BACKEND = "sandbox_subprocess"
ALLOW_UNSANDBOXED_CODE_EXECUTION = False
TASKS_REQUIRING_EXECUTION = {
    "code_generation",
    "code_refactoring",
    "unit_test_generation",
}

ALL_TASKS = [
    "code_generation",
    "code_explanation",
    "bug_detection",
    "code_refactoring",
    "unit_test_generation",
    "code_completion",
]
TASKS = list(ALL_TASKS)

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
        "tasks": ["code_generation", "bug_detection", "code_completion"],
        "deployment_role": "base",
    },
    {
        "profile": "qwen15_sft_v3_q4_k_m",
        "model_id": "Qwen/Qwen2.5-Coder-1.5B-Instruct",
        "short": "qwen2.5-coder-1.5b-sft-v3-q4km",
        "model_dir": "qwen15_gguf",
        "gguf_path": str(QWEN15_GGUF),
        "quantization": "Q4_K_M",
        "tasks": ["code_refactoring", "code_explanation", "unit_test_generation"],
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
_stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
RUN_ID = f"{MODEL_DIR}_{MODE}_{_stamp}_{socket.gethostname()}_{uuid.uuid4().hex[:8]}"
RUN_IDS[_run_key] = RUN_ID
RUN_DIR = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, MODEL_DIR, RUN_ID)
METADATA_DIR = os.path.join(RESULTS_ROOT, "metadata")
os.makedirs(METADATA_DIR, exist_ok=True)

print("MODE:", MODE, "| results subdir:", RESULTS_MODE_DIR)
print("Custom 1.5B GGUF:", QWEN15_GGUF)
print("Official 3B GGUF:", QWEN3_GGUF)
print("Profiles:")
for _p in MODEL_PROFILES:
    print(" ", _p["profile"], "->", _p["tasks"])
print("Initial RUN_ID:", RUN_ID)
'''))

cells.append(md("## 5. Prompt registry"))
cells.append(code("".join(base_cells[9]["source"])))

cells.append(md("## 6. Load datasets (all tasks)"))
_dataset_src = "".join(base_cells[10]["source"]).replace(
    "for task in TASKS:",
    "for task in ALL_TASKS:",
)
cells.append(code(_dataset_src))

cells.append(md("## 7. GGUF model loading and generation"))
cells.append(code(r'''import gc, time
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

def generate_one(record):
    prompt = apply_chat_template(tokenizer, record)
    full_prompt_tokens = count_tokens(prompt)
    input_truncated = full_prompt_tokens > MAX_INPUT_TOKENS
    if input_truncated:
        print(f"  WARNING: prompt has {full_prompt_tokens} tokens > {MAX_INPUT_TOKENS}")

    t_start = time.perf_counter()
    response = llm.create_completion(
        prompt=prompt,
        max_tokens=GEN_CONFIG["max_new_tokens"],
        temperature=GEN_CONFIG["temperature"],
        top_p=GEN_CONFIG["top_p"],
        top_k=GEN_CONFIG["top_k"],
        repeat_penalty=GEN_CONFIG["repetition_penalty"],
        stop=GEN_CONFIG["stop"],
        echo=False,
    )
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
    }
'''))

cells.append(md("## 8. Evaluation helpers (sandbox-backed)"))
eval_src = "".join(base_cells[16]["source"])
eval_src = eval_src.replace("# Evaluation helpers - no generated code is executed.", "# Evaluation helpers - sandbox-backed for executable tasks.")
eval_src = eval_src.replace(
    '''assert EXECUTION_BACKEND == "none", (
    "This notebook only supports EXECUTION_BACKEND='none'. "
    "Do not enable unsandboxed execution."
)

''',
    "",
)
eval_src = eval_src.replace(
    '''def run_python(program, timeout=10):
    # Hard block: no isolated execution backend is available.
    raise RuntimeError(
        "Refusing to execute generated code: no isolated sandbox backend is "
        "configured. This notebook performs static checks only. Do not replace "
        "this guard with an unsandboxed subprocess."
    )

''',
    "",
)
eval_src = eval_src.replace(
    '''def eval_code_generation(record, output):
    code = extract_code_block(output)
    result = _execution_skipped()
    result["compile_ok"] = _static_syntax_ok(code)  # static syntax only
    result["static_only"] = True
    return result''',
    '''def eval_code_generation(record, output):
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
    }''',
)
eval_src = eval_src.replace(
    '''def eval_code_refactoring(record, output):
    code = extract_code_block(output)
    result = _execution_skipped()
    result["compile_ok"] = _static_syntax_ok(code)  # static syntax only
    result["static_only"] = True
    result["changed"] = (re.sub(r"\\s+", "", code) != re.sub(r"\\s+", "", record["input"]))
    return result''',
    '''def eval_code_refactoring(record, output):
    code = extract_code_block(output)
    priv = load_private(record["id"], "code_refactoring")
    res = run_code_refactoring(code, priv["reference_tests"], timeout=10)
    return {
        "pass@1": res["pass@1"],
        "compile_ok": _static_syntax_ok(code),
        "changed": (re.sub(r"\\s+", "", code) != re.sub(r"\\s+", "", record["input"])),
        "executed": res["executed"],
        "timed_out": res["timed_out"],
        "returncode": res["returncode"],
        "reason": res["reason"],
        "stderr_tail": res["stderr_tail"][-500:],
        "execution_backend": EXECUTION_BACKEND,
    }''',
)
eval_src = eval_src.replace(
    '''def eval_unit_test_generation(record, output):
    tests = extract_code_block(output)
    result = _execution_skipped()
    result["syntax_ok"] = _static_syntax_ok(tests)
    result["n_tests"] = len(re.findall(r"def\\s+test_\\w+", tests))
    result["static_only"] = True
    return result''',
    '''def eval_unit_test_generation(record, output):
    tests = extract_code_block(output)
    priv = load_private(record["id"], "unit_test_generation")
    art = priv.get("private_artifacts") or {}
    canonical = art.get("canonical_solution") or record["input"]
    mutants = art.get("mutants") or []
    res = run_unit_tests(tests, canonical, priv["reference_tests"], mutants=mutants, timeout=10)
    return {
        "syntax_ok": _static_syntax_ok(tests),
        "n_tests": len(re.findall(r"def\\s+test_\\w+", tests)),
        "valid_suite": res["tests_pass_on_canonical"],
        "mutation_kill_rate": res["mutation_kill_rate"],
        "n_mutants": res["n_mutants"],
        "mutants_killed": res["mutants_killed"],
        "reason": res["reason"],
        "execution_backend": EXECUTION_BACKEND,
    }''',
)
assert "run_code_generation" in eval_src
assert "run_code_refactoring" in eval_src
assert "valid_suite" in eval_src
cells.append(code(eval_src))

cells.append(md("## 9. Isolated execution sandbox"))
sandbox_src = SANDBOX.read_text(encoding="utf-8")
sandbox_src = re.sub(r"\nif __name__ == \"__main__\":.*\Z", "\n", sandbox_src, flags=re.DOTALL)
cells.append(code("# ---- Isolated execution sandbox (embedded) ----\n" + sandbox_src))

cells.append(md("## 10. Checkpointing and metadata"))
checkpoint_src = "".join(base_cells[18]["source"])
checkpoint_src = checkpoint_src.replace(
    '        "note": "Kaggle-only temporary filesystem. No generated code is executed. Download the ZIP before disconnecting.",',
    '        "note": "Kaggle-only temporary filesystem. Generated code is scored in an isolated subprocess sandbox. Download the ZIP before disconnecting.",',
)
checkpoint_src = checkpoint_src.replace(
    '        "model_source": MODEL_SOURCE,',
    '        "model_source": MODEL_SOURCE,\n        "model_sha256": globals().get("MODEL_SHA256"),\n        "model_size_bytes": globals().get("MODEL_SIZE_BYTES"),\n        "profile": globals().get("PROFILE_NAME"),\n        "quantization": globals().get("QUANTIZATION"),',
)
assert "model_sha256" in checkpoint_src
assert "isolated subprocess sandbox" in checkpoint_src
# Do not create a preflight run directory; the main loop writes one per profile.
checkpoint_src = checkpoint_src.replace('write_run_metadata()\nwrite_progress()\nprint("RUN_DIR ="', 'print("RUN_DIR ="')
assert 'write_run_metadata()\nwrite_progress()\nprint("RUN_DIR ="' not in checkpoint_src
cells.append(code(checkpoint_src))

cells.append(md("## 11. Main evaluation loop"))
cells.append(code(r'''# Main evaluation loop - routed deployment profile
import os, re, socket, uuid
from datetime import datetime, timezone

EVAL_FUNCS = {
    "code_generation": eval_code_generation,
    "code_explanation": eval_code_explanation,
    "bug_detection": eval_bug_detection,
    "code_refactoring": eval_code_refactoring,
    "unit_test_generation": eval_unit_test_generation,
    "code_completion": eval_code_completion,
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

    _stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    RUN_ID = f"{MODEL_DIR}_{MODE}_{_stamp}_{socket.gethostname()}_{uuid.uuid4().hex[:8]}"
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
    print("RUN_DIR:", RUN_DIR)
    print("=" * 80)

    write_run_metadata()
    load_model(profile)
    try:
        for task in TASKS:
            rows = test_data[task]
            if MODE == "smoke_test":
                rows = rows[:SMOKE_PER_TASK]
            done = load_done_ids(task)
            print(f"\n=== {task}: {len(rows)} total, {len(done)} done, {len(rows)-len(done)} remaining ===")
            for i, record in enumerate(rows, 1):
                if record["id"] in done:
                    continue
                try:
                    gen = generate_one(record)
                    ev = EVAL_FUNCS[task](record, strip_end_turn(gen["output"]))
                    result_row = {
                        "id": record["id"],
                        "task": task,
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
                        "eval_skipped": bool(ev.get("skipped")),
                        "eval": ev,
                    }
                    append_result(task, result_row)
                    print(f"  [{i}/{len(rows)}] {record['id']} ok | lat={gen['latency_s']}s tps={gen['tokens_per_s']}")
                except Exception as e:
                    err_row = {
                        "id": record["id"],
                        "task": task,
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
                    print(f"  [{i}/{len(rows)}] {record['id']} FAILED: {e}")
        aggregate_csv()
        write_progress()
        write_run_metadata()
    finally:
        unload_model()

print("\nAll profiles complete.")
print("Generated code was scored inside the isolated sandbox.")
'''))

cells.append(md("## 12. Quantized evaluation summary"))
cells.append(code(r'''# Aggregate the six task metrics for the routed deployment profile.
import json, os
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

def summarize_task(task, rows):
    ok = [r for r in rows if "error" not in r]
    evals = [r.get("eval") or {} for r in ok]
    out = {
        "n": len(rows),
        "errors": len(rows) - len(ok),
        "latency_s_mean": _mean([r.get("latency_s") for r in ok]),
        "tokens_per_s_mean": _mean([r.get("tokens_per_s") for r in ok]),
        "input_tokens_mean": _mean([r.get("input_tokens") for r in ok]),
        "output_tokens_mean": _mean([r.get("output_tokens") for r in ok]),
        "input_truncated": sum(1 for r in ok if r.get("input_truncated")),
    }
    if task == "code_generation":
        out["pass@1"] = _rate([e.get("pass@1") for e in evals])
        out["n_passed"] = int(sum(1 for e in evals if e.get("pass@1")))
        out["compile_rate"] = _rate([e.get("compile_ok") for e in evals])
        out["n_compile_ok"] = int(sum(1 for e in evals if e.get("compile_ok")))
    elif task == "code_refactoring":
        out["pass@1"] = _rate([e.get("pass@1") for e in evals])
        out["n_passed"] = int(sum(1 for e in evals if e.get("pass@1")))
        out["compile_rate"] = _rate([e.get("compile_ok") for e in evals])
        out["n_compile_ok"] = int(sum(1 for e in evals if e.get("compile_ok")))
        out["changed_rate"] = _rate([e.get("changed") for e in evals])
    elif task == "unit_test_generation":
        out["valid_suite_rate"] = _rate([e.get("valid_suite") for e in evals])
        out["n_valid_suite"] = int(sum(1 for e in evals if e.get("valid_suite")))
        out["valid_and_kill_all_rate"] = _rate([
            bool(e.get("valid_suite")) and e.get("mutation_kill_rate") == 1.0
            for e in evals
        ])
        out["n_valid_and_kill_all"] = int(sum(
            1 for e in evals
            if e.get("valid_suite") and e.get("mutation_kill_rate") == 1.0
        ))
        valid_evals = [e for e in evals if e.get("valid_suite")]
        mutants_total = sum(int(e.get("n_mutants") or 0) for e in valid_evals)
        mutants_killed = sum(int(e.get("mutants_killed") or 0) for e in valid_evals)
        out["mutants_total_valid"] = mutants_total
        out["mutants_killed_valid"] = mutants_killed
        out["mutation_kill_rate_aggregate"] = (
            round(mutants_killed / mutants_total, 4) if mutants_total else None
        )
        out["mutation_kill_rate_mean_valid"] = _mean(
            [e.get("mutation_kill_rate") for e in valid_evals]
        )
        # Kept for provenance only: this averages rows that have a rate, including
        # invalid suites. It is not comparable with a valid-suite aggregate.
        out["mutation_kill_rate_mean_all_with_rate"] = _mean(
            [e.get("mutation_kill_rate") for e in evals]
        )
        out["syntax_ok_rate"] = _rate([e.get("syntax_ok") for e in evals])
        out["n_syntax_ok"] = int(sum(1 for e in evals if e.get("syntax_ok")))
        out["n_tests_mean"] = _mean([e.get("n_tests") for e in evals])
    elif task == "bug_detection":
        tp = sum(int(e.get("tp") or 0) for e in evals)
        fp = sum(int(e.get("fp") or 0) for e in evals)
        tn = sum(int(e.get("tn") or 0) for e in evals)
        fn = sum(int(e.get("fn") or 0) for e in evals)
        precision = tp / (tp + fp) if (tp + fp) else 0.0
        recall = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
        accuracy = (tp + tn) / (tp + fp + tn + fn) if (tp + fp + tn + fn) else 0.0
        out.update({
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "accuracy": round(accuracy, 4),
            "parse_rate": _rate([e.get("parse_ok") for e in evals]),
        })
    elif task == "code_explanation":
        out["rouge_l_mean"] = _mean([e.get("rouge_l") for e in evals])
        out["headings_ok_rate"] = _rate([e.get("headings_ok") for e in evals])
        out["n_headings_ok"] = int(sum(1 for e in evals if e.get("headings_ok")))
    elif task == "code_completion":
        out["exact_match_rate"] = _rate([e.get("exact_match") for e in evals])
        out["n_exact_match"] = int(sum(1 for e in evals if e.get("exact_match")))
        out["edit_similarity_mean"] = _mean([e.get("edit_similarity") for e in evals])
    return out

summary = {
    "mode": MODE,
    "results_mode_dir": RESULTS_MODE_DIR,
    "created_utc": datetime.now(timezone.utc).isoformat(),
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
        task_summary = summarize_task(task, rows)
        profile_summary["metrics"][task] = task_summary
        table_rows.append({
            "profile": profile["profile"],
            "task": task,
            **task_summary,
        })
    summary["profiles"].append(profile_summary)

summary_path = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, "quantization_summary.json")
with open(summary_path, "w", encoding="utf-8") as fh:
    json.dump(summary, fh, ensure_ascii=False, indent=2)
    fh.write("\n")

summary_csv = os.path.join(RESULTS_ROOT, RESULTS_MODE_DIR, "quantization_summary.csv")
pd.DataFrame(table_rows).to_csv(summary_csv, index=False)
print("Wrote", summary_path)
print("Wrote", summary_csv)
print(json.dumps(summary, ensure_ascii=False, indent=2))
'''))

cells.append(md("## 13. Export ZIP + SHA256"))
export_src = "".join(base_cells[24]["source"])
export_src = export_src.replace(
    '    "execution_backend": EXECUTION_BACKEND,',
    '    "execution_backend": EXECUTION_BACKEND,\n    "profiles": [{"profile": p["profile"], "model_id": p["model_id"], "model_dir": p["model_dir"], "tasks": p["tasks"], "gguf_path": p["gguf_path"]} for p in MODEL_PROFILES],',
)
assert '"profiles":' in export_src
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
