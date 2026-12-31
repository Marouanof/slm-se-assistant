#!/usr/bin/env python3
"""Verify the private benchmark data package against DATA_MANIFEST.json.

The package is assembled outside Git (under ``dist/data``) and transferred
privately. This script checks presence, byte size and SHA256 for the dataset
JSONL files and the raw result ZIPs. It does not download anything.

Example:
    python verify_data.py --manifest DATA_MANIFEST.json --dir .
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

DEFAULT_MANIFEST = Path(__file__).with_name("DATA_MANIFEST.json")


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_entry(entry: dict[str, Any], base: Path) -> dict[str, Any]:
    item = {
        "path": entry["path"],
        "expected_size_bytes": entry.get("size_bytes"),
        "expected_sha256": entry.get("sha256"),
    }
    path = (base / entry["path"]).resolve()
    item["resolved_path"] = str(path)
    if not path.exists():
        item["status"] = "missing"
        return item
    actual_size = path.stat().st_size
    item["actual_size_bytes"] = actual_size
    if entry.get("size_bytes") is not None and actual_size != entry["size_bytes"]:
        item["status"] = "size_mismatch"
        return item
    expected_sha = entry.get("sha256")
    if expected_sha:
        actual_sha = sha256_file(path)
        item["actual_sha256"] = actual_sha
        if actual_sha.lower() != str(expected_sha).lower():
            item["status"] = "sha256_mismatch"
            return item
    item["status"] = "ok"
    return item


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="DATA_MANIFEST.json path",
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path("."),
        help="package root containing the datasets and results directories",
    )
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    entries = list(manifest.get("datasets", [])) + list(
        manifest.get("raw_results", [])
    )
    results = [verify_entry(entry, args.dir) for entry in entries]

    print(f"Manifest: {args.manifest}")
    print(f"Package root: {args.dir.resolve()}")
    print()
    print("| path | status | expected size | actual size |")
    print("|---|---|---:|---:|")
    for item in results:
        print(
            "| `{}` | {} | {} | {} |".format(
                item["path"],
                item["status"],
                item.get("expected_size_bytes") or "-",
                item.get("actual_size_bytes") or "-",
            )
        )

    failures = [item for item in results if item["status"] != "ok"]
    print()
    if failures:
        print("RESULT: package NOT ready")
        for item in failures:
            print(f"  - {item['path']}: {item['status']}")
        status = 1
    else:
        print(f"RESULT: {len(results)} files verified")
        status = 0

    if args.json_out:
        payload = {
            "manifest": str(args.manifest),
            "directory": str(args.dir.resolve()),
            "files": results,
            "failures": [
                {"path": item["path"], "status": item["status"]}
                for item in failures
            ],
            "ready": not failures,
        }
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {args.json_out}")

    return status


if __name__ == "__main__":
    raise SystemExit(main())
