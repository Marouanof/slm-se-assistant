"""Add count-based metrics that older Kaggle summary cells did not emit.

Usage:
    python augment_summary.py path/to/quantization_summary.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def read_rows(run_dir: str, task: str) -> list[dict]:
    path = Path(run_dir) / f"{task}_results.jsonl"
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def rate(values) -> float | None:
    values = [bool(v) for v in values if v is not None]
    return round(sum(values) / len(values), 4) if values else None


def mean(values) -> float | None:
    values = [v for v in values if isinstance(v, (int, float))]
    return round(sum(values) / len(values), 4) if values else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("summary", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    summary = load_json(args.summary)
    for profile in summary.get("profiles", []):
        run_dir = profile.get("run_dir")
        for task, metrics in (profile.get("metrics") or {}).items():
            rows = [r for r in read_rows(run_dir, task) if "error" not in r]
            evals = [r.get("eval") or {} for r in rows]
            if task == "code_generation":
                metrics["n_passed"] = int(sum(1 for e in evals if e.get("pass@1")))
                metrics["n_compile_ok"] = int(sum(1 for e in evals if e.get("compile_ok")))
            elif task == "code_refactoring":
                metrics["n_passed"] = int(sum(1 for e in evals if e.get("pass@1")))
                metrics["n_compile_ok"] = int(sum(1 for e in evals if e.get("compile_ok")))
            elif task == "unit_test_generation":
                metrics["n_valid_suite"] = int(sum(1 for e in evals if e.get("valid_suite")))
                metrics["valid_and_kill_all_rate"] = rate([
                    bool(e.get("valid_suite")) and e.get("mutation_kill_rate") == 1.0
                    for e in evals
                ])
                metrics["n_valid_and_kill_all"] = int(sum(
                    1 for e in evals
                    if e.get("valid_suite") and e.get("mutation_kill_rate") == 1.0
                ))
                metrics["syntax_ok_rate"] = rate([e.get("syntax_ok") for e in evals])
                metrics["n_syntax_ok"] = int(sum(1 for e in evals if e.get("syntax_ok")))
            elif task == "bug_detection":
                tp = sum(int(e.get("tp") or 0) for e in evals)
                fp = sum(int(e.get("fp") or 0) for e in evals)
                tn = sum(int(e.get("tn") or 0) for e in evals)
                fn = sum(int(e.get("fn") or 0) for e in evals)
                metrics["accuracy"] = round((tp + tn) / (tp + fp + tn + fn), 4) if (tp + fp + tn + fn) else 0.0
            elif task == "code_explanation":
                metrics["n_headings_ok"] = int(sum(1 for e in evals if e.get("headings_ok")))
            elif task == "code_completion":
                metrics["n_exact_match"] = int(sum(1 for e in evals if e.get("exact_match")))

    out = args.out or args.summary.with_name(args.summary.stem + "_augmented.json")
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
