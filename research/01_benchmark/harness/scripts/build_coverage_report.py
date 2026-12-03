"""Build a markdown report from unit-test coverage summaries.

Usage:
    python build_coverage_report.py coverage.json --out unit_test_coverage_report.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def fmt(value) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return f"{value:.4f}"
    return str(value)


def pct(value) -> str:
    if value is None:
        return "n/a"
    return f"{100.0 * float(value):.1f}%"


def cov_pct(value) -> str:
    """Format an already-percentage coverage value (0-100)."""
    if value is None:
        return "n/a"
    return f"{float(value):.1f}%"


def build(data: dict) -> str:
    lines = [
        "# Unit-test coverage - generated tests",
        "",
        "Line coverage of the private canonical solution by the model-generated",
        "unit tests. Coverage is measured only for suites that pass on the canonical",
        "solution; invalid suites count as 0% in `coverage_mean_all` and are excluded",
        "from `coverage_mean_valid`.",
        "",
        "| Run | n | Valid suites | Valid rate | Coverage measured | Mean coverage (valid) | Median (valid) | Full coverage | Mutation kill (aggregate, valid) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, summary in data.items():
        lines.append(
            f"| `{label}` | {fmt(summary.get('n'))} | "
            f"{fmt(summary.get('valid_suites'))} | "
            f"{pct(summary.get('valid_suite_rate'))} | "
            f"{fmt(summary.get('coverage_measured'))} | "
            f"{cov_pct(summary.get('coverage_mean_valid'))} | "
            f"{cov_pct(summary.get('coverage_median_valid'))} | "
            f"{fmt(summary.get('full_coverage_suites'))} | "
            f"{pct(summary.get('mutation_kill_rate_aggregate'))} |"
        )
    if "fp16" in data and "q4_k_m" in data:
        fp16 = data["fp16"]
        q4 = data["q4_k_m"]
        lines.extend(
            [
                "",
                "## FP16 vs Q4_K_M",
                "",
                "| Metric | FP16 | Q4_K_M | Delta |",
                "|---|---:|---:|---:|",
            ]
        )
        comparisons = [
            ("valid_suite_rate", "Valid suite rate", pct, "rate"),
            ("coverage_mean_valid", "Mean coverage (valid)", cov_pct, "pp"),
            ("coverage_mean_all", "Mean coverage (all)", cov_pct, "pp"),
            ("full_coverage_suites", "Full-coverage suites", fmt, "count"),
            ("mutation_kill_rate_aggregate", "Mutation kill (aggregate, valid)", pct, "rate"),
        ]
        for key, label, formatter, kind in comparisons:
            a = fp16.get(key)
            b = q4.get(key)
            if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
                continue
            delta = b - a
            if kind == "pp":
                delta_text = f"{delta:+.2f} pp"
            elif kind == "count":
                delta_text = f"{delta:+.0f}"
            else:
                delta_text = f"{100.0 * delta:+.2f} pp"
            lines.append(
                f"| {label} | {formatter(a)} | {formatter(b)} | {delta_text} |"
            )
    lines.extend(
        [
            "",
            "## Notes",
            "",
            "- Coverage is line coverage of the canonical solution, not branch coverage.",
            "- A suite can kill all mutants and still be invalid if it fails on the",
            "  canonical solution; those suites are not credited with coverage.",
            "- The generated tests are executed in the same isolated subprocess sandbox",
            "  as the benchmark; coverage runs are a separate local scoring step.",
            "- This report does not run a model and does not claim pass@k.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("coverage_json", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.coverage_json.read_text(encoding="utf-8"))
    args.out.write_text(build(data), encoding="utf-8", newline="\n")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
