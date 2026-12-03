"""Copy only the aggregate pass@k summary out of a Kaggle output tree or ZIP.

Raw generations stay in the downloaded Kaggle output and are never copied into
the repository. This script finds ``passk_summary.json``, copies it to the
pass@k report directory, and regenerates the Markdown report.

Usage:
    python ingest_kaggle_output.py <downloaded_dir_or_zip>
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from build_passk_report import build_markdown


def find_summary(root: Path) -> Path:
    hits = sorted(root.rglob("passk_summary.json"), key=lambda p: len(str(p)))
    if hits:
        return hits[0]
    raise FileNotFoundError(f"no passk_summary.json under {root}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
    )
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    local_summary = args.output_dir / "passk_summary.json"

    with tempfile.TemporaryDirectory(prefix="passk_ingest_") as tmp:
        tmp_root = Path(tmp)
        if args.input.is_file() and args.input.suffix.lower() == ".zip":
            with zipfile.ZipFile(args.input) as zf:
                zf.extractall(tmp_root)
            summary_path = find_summary(tmp_root)
        else:
            summary_path = find_summary(args.input)
        shutil.copyfile(summary_path, local_summary)
        csv_path = summary_path.with_name("passk_summary.csv")
        if csv_path.is_file():
            shutil.copyfile(csv_path, args.output_dir / "passk_summary.csv")

    summary = json.loads(local_summary.read_text(encoding="utf-8"))
    md_path = args.output_dir / "passk_summary.md"
    md_path.write_text(build_markdown(summary) + "\n", encoding="utf-8")
    print(f"Wrote {local_summary}")
    print(f"Wrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
