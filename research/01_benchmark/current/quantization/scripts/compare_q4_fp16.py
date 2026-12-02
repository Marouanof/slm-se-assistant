"""Compare the quantized deployment summary with the FP16 reference metrics.

Usage:
    python compare_q4_fp16.py path/to/quantization_summary.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "fp16_reference_metrics.json"


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def fmt(value: float | int | None) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, int):
        return str(value)
    return f"{value:.4f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("summary", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    summary = load_json(args.summary)
    reference = load_json(REFERENCE)["profiles"]
    lines: list[str] = []
    lines.append("# Q4_K_M vs FP16")
    lines.append("")
    lines.append("Same prompts, private tests and sandbox. Delta = Q4 - FP16.")
    lines.append("")

    for profile in summary.get("profiles", []):
        name = profile["profile"]
        ref = reference.get(name)
        if not ref:
            lines.append(f"## {name}")
            lines.append("")
            lines.append("No FP16 reference for this profile.")
            lines.append("")
            continue
        lines.append(f"## {ref['fp16_label']} -> {profile['quantization']}")
        lines.append("")
        lines.append(f"- Q4 GGUF: `{profile['gguf_path']}`")
        lines.append(f"- Q4 run: `{profile['run_dir']}`")
        lines.append("")
        lines.append("| task | metric | FP16 | Q4_K_M | delta |")
        lines.append("|---|---|---:|---:|---:|")
        for task, task_ref in ref["tasks"].items():
            task_q4 = (profile.get("metrics") or {}).get(task, {})
            for metric, fp16_value in task_ref.items():
                if metric == "n":
                    continue
                q4_value = task_q4.get(metric)
                if isinstance(fp16_value, (int, float)) and isinstance(q4_value, (int, float)):
                    delta = q4_value - fp16_value
                    delta_text = f"{delta:+.4f}"
                else:
                    delta_text = "n/a"
                lines.append(
                    f"| {task} | {metric} | {fmt(fp16_value)} | {fmt(q4_value)} | {delta_text} |"
                )
        lines.append("")

    text = "\n".join(lines).rstrip() + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"Wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
