"""Build a markdown report from the quantized Kaggle summary.

Usage:
    python build_quantized_report.py path/to/quantization_summary.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
QUANT_DIR = HERE.parent
REFERENCE = QUANT_DIR / "fp16_reference_metrics.json"
DEFAULT_OUT = QUANT_DIR / "quantized_report.md"


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def fmt(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, int):
        return str(value)
    return f"{value:.4f}"


def pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{100.0 * value:.1f}%"


def delta_text(fp16: float | int | None, q4: float | int | None) -> str:
    if not isinstance(fp16, (int, float)) or not isinstance(q4, (int, float)):
        return "n/a"
    delta = q4 - fp16
    if abs(delta) < 0.00005:
        return "0.0000"
    return f"{delta:+.4f}"


def resolve_run_dir(summary_path: Path, run_dir: str | None) -> Path | None:
    if not run_dir:
        return None
    path = Path(run_dir)
    if path.exists():
        return path
    normalized = run_dir.replace("\\", "/")
    marker = "results/quantization/"
    if marker in normalized:
        rel = normalized.split(marker, 1)[1]
        candidate = summary_path.parent / rel
        if candidate.exists():
            return candidate
    return path


def read_run_metadata(run_dir: str | Path | None) -> dict:
    if not run_dir:
        return {}
    path = Path(run_dir) / "metadata.json"
    if not path.exists():
        return {}
    try:
        return load_json(path)
    except Exception:
        return {}


def build(summary_path: Path) -> str:
    summary = load_json(summary_path)
    reference = load_json(REFERENCE)["profiles"]
    lines: list[str] = []
    lines.append("# Quantized deployment evaluation - Q4_K_M")
    lines.append("")
    lines.append("**Status:** full 670-example evaluation on Kaggle T4 with the same")
    lines.append("prompts, private tests and isolated execution sandbox as the FP16 runs.")
    lines.append("")
    lines.append("Q4_K_M is the deployment quantization. Q8_0 is only a quality")
    lines.append("reference and is not part of this routing. The target runtime is")
    lines.append("Ollama on a CPU-only laptop; the T4 numbers below measure quality and")
    lines.append("GPU throughput, not laptop latency.")
    lines.append("")

    lines.append("## Deployment profile")
    lines.append("")
    lines.append("| Task | Model | Quantization |")
    lines.append("|---|---|---|")
    for profile in summary.get("profiles", []):
        if profile.get("deployment_role") == "sft-v3":
            model_label = "Qwen2.5-Coder-1.5B-Instruct + SFT v3 checkpoint-968"
        elif profile.get("deployment_role") == "base":
            model_label = "Qwen2.5-Coder-3B-Instruct"
        else:
            model_label = profile.get("model_id", "")
        for task in profile.get("tasks", []):
            lines.append(
                f"| `{task}` | {model_label} | {profile.get('quantization', '')} |"
            )
    lines.append("")

    lines.append("## Artifacts")
    lines.append("")
    lines.append("| Profile | GGUF | Size (GiB) | SHA256 |")
    lines.append("|---|---|---:|---|")
    for profile in summary.get("profiles", []):
        meta = read_run_metadata(resolve_run_dir(summary_path, profile.get("run_dir")))
        size = meta.get("model_size_bytes")
        size_gib = f"{size / (1024 ** 3):.3f}" if isinstance(size, int) else "n/a"
        sha = meta.get("model_sha256") or "n/a"
        gguf = Path(profile.get("gguf_path", "")).name or "n/a"
        lines.append(
            f"| {profile.get('profile', '')} | `{gguf}` | {size_gib} | `{sha}` |"
        )
    lines.append("")

    lines.append("## FP16 vs Q4_K_M")
    lines.append("")
    lines.append("Delta = Q4_K_M - FP16. FP16 values are the full execution-based")
    lines.append("benchmark from `../execution_eval_results.md` and")
    lines.append("`../comparison_sft_v3_all_models.md`.")
    lines.append("")
    for profile in summary.get("profiles", []):
        name = profile.get("profile", "")
        ref = reference.get(name)
        if not ref:
            continue
        lines.append(f"### {ref['fp16_label']} -> {profile.get('quantization', 'Q4_K_M')}")
        lines.append("")
        lines.append("| Task | Metric | FP16 | Q4_K_M | Delta |")
        lines.append("|---|---|---:|---:|---:|")
        for task, task_ref in ref["tasks"].items():
            task_q4 = (profile.get("metrics") or {}).get(task, {})
            for metric, fp16_value in task_ref.items():
                if metric == "n":
                    continue
                q4_value = task_q4.get(metric)
                lines.append(
                    f"| `{task}` | {metric} | {fmt(fp16_value)} | "
                    f"{fmt(q4_value)} | {delta_text(fp16_value, q4_value)} |"
                )
        lines.append("")

    primary = {
        "code_generation": "pass@1",
        "bug_detection": "f1",
        "code_completion": "exact_match_rate",
        "code_refactoring": "pass@1",
        "code_explanation": "rouge_l_mean",
        "unit_test_generation": "valid_and_kill_all_rate",
    }
    deltas = []
    for profile in summary.get("profiles", []):
        ref = reference.get(profile.get("profile", ""))
        if not ref:
            continue
        for task, metric in primary.items():
            fp16_value = (ref.get("tasks", {}).get(task) or {}).get(metric)
            q4_value = (profile.get("metrics", {}).get(task) or {}).get(metric)
            if isinstance(fp16_value, (int, float)) and isinstance(q4_value, (int, float)):
                deltas.append((task, metric, q4_value - fp16_value))
    lines.append("## Verdict")
    lines.append("")
    if deltas:
        worst = min(deltas, key=lambda item: item[2])
        if worst[2] < -0.00005:
            lines.append(
                f"- Largest primary-metric regression: `{worst[0]}` `{worst[1]}` "
                f"{worst[2]:+.4f}."
            )
        else:
            lines.append("- No primary metric regressed below its FP16 value.")
        negatives = [item for item in deltas if item[2] < -0.00005]
        if negatives:
            lines.append(
                "- Negative primary deltas: "
                + ", ".join(
                    f"`{task}` {delta:+.4f}" for task, _, delta in negatives
                )
                + "."
            )
        lines.append(
            "- The deployment routing is unchanged: Q4_K_M is accepted because "
            "the measured deltas are small and mixed, not because every task "
            "improved."
        )
    else:
        lines.append("- No comparable primary metrics were found.")
    lines.append("")

    lines.append("## Measured counts")
    lines.append("")
    lines.append("| Profile | Task | n | Errors | Passed | Compile OK | Valid suites | Valid + kill all | Syntax OK | Exact match |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for profile in summary.get("profiles", []):
        for task, m in (profile.get("metrics") or {}).items():
            def c(key: str) -> str:
                value = m.get(key)
                return str(value) if isinstance(value, int) else "n/a"

            lines.append(
                f"| {profile.get('profile', '')} | `{task}` | {m.get('n', 'n/a')} | "
                f"{m.get('errors', 'n/a')} | {c('n_passed')} | {c('n_compile_ok')} | "
                f"{c('n_valid_suite')} | {c('n_valid_and_kill_all')} | "
                f"{c('n_syntax_ok')} | {c('n_exact_match')} |"
            )
    lines.append("")

    lines.append("## Throughput and size")
    lines.append("")
    lines.append("| Profile | Task | n | Mean latency (s) | Tokens/s | Input tok | Output tok | Errors | Truncated |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for profile in summary.get("profiles", []):
        for task, task_metrics in (profile.get("metrics") or {}).items():
            lines.append(
                f"| {profile.get('profile', '')} | `{task}` | "
                f"{task_metrics.get('n', 'n/a')} | "
                f"{fmt(task_metrics.get('latency_s_mean'))} | "
                f"{fmt(task_metrics.get('tokens_per_s_mean'))} | "
                f"{fmt(task_metrics.get('input_tokens_mean'))} | "
                f"{fmt(task_metrics.get('output_tokens_mean'))} | "
                f"{task_metrics.get('errors', 'n/a')} | "
                f"{task_metrics.get('input_truncated', 'n/a')} |"
            )
    lines.append("")

    lines.append("## Interpretation")
    lines.append("")
    lines.append("- These are measured Q4_K_M metrics, not estimates. Any task-level")
    lines.append("  regression is reported as measured; the routing is not changed to hide")
    lines.append("  it.")
    lines.append("- The 3B side uses the official `Qwen/Qwen2.5-Coder-3B-Instruct-GGUF`")
    lines.append("  Q4_K_M file. The Ollama tag is the same model family but may not be")
    lines.append("  byte-identical; this report does not claim exact Ollama parity.")
    lines.append("- The 1.5B side uses the project's custom SFT v3 `checkpoint-968` GGUF")
    lines.append("  produced by `qwen15-sft-v3-gguf`.")
    lines.append("- T4 latency is not laptop latency. The laptop has 2 CPU cores, no")
    lines.append("  CUDA, and only one request at a time is realistic.")
    lines.append("")

    lines.append("## Caveats")
    lines.append("")
    lines.append("- One example moves a 242-example task by about 0.41 points; small")
    lines.append("  deltas are not statistically robust.")
    lines.append("- Quantization can change outputs and failure modes. The sandbox")
    lines.append("  executes generated code, but the benchmark still has one seed and no")
    lines.append("  human evaluation.")
    lines.append("- Public-benchmark contamination is possible; the leakage audit is")
    lines.append("  exact-match only.")
    lines.append("")

    lines.append("## Reproduction")
    lines.append("")
    lines.append("```powershell")
    lines.append("kaggle kernels push -p slm-engineering/01_benchmark/current/quantization/kaggle/qwen_gguf_eval")
    lines.append("kaggle kernels output merouanefaik/qwen-gguf-q4-eval -p .\\qwen_gguf_eval_out")
    lines.append("python slm-engineering/01_benchmark/current/quantization/scripts/compare_q4_fp16.py <summary.json>")
    lines.append("```")
    lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("summary", type=Path)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    text = build(args.summary)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
