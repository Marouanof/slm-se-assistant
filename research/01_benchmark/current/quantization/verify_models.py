#!/usr/bin/env python3
"""Verify the SLM model manifest against local files and Ollama tags.

This script does not download anything. It checks the package the handoff
recipient received: file presence, size, SHA256 and (optionally) the Ollama
tags. It exits non-zero when a required artifact is missing or does not match.

Examples:
    python verify_models.py --dir .\\models
    python verify_models.py --dir .\\models --ollama-host http://localhost:11434
    python verify_models.py --json-out verification.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_MANIFEST = Path(__file__).with_name("model_manifest.json")


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_files(
    manifest: dict[str, Any], directory: Path
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for model in manifest.get("models", []):
        file_name = model.get("file")
        item: dict[str, Any] = {
            "id": model.get("id"),
            "required": bool(model.get("required")),
            "verify_required_file": bool(model.get("verify_required_file")),
            "file": file_name,
            "expected_size_bytes": model.get("size_bytes"),
            "expected_sha256": model.get("sha256"),
        }
        if not file_name:
            item["status"] = "no_file"
            results.append(item)
            continue

        path = directory / file_name
        item["path"] = str(path)
        if not path.exists():
            item["status"] = "missing"
            results.append(item)
            continue

        actual_size = path.stat().st_size
        item["actual_size_bytes"] = actual_size
        if model.get("size_bytes") is not None and actual_size != model["size_bytes"]:
            item["status"] = "size_mismatch"
            results.append(item)
            continue

        expected_sha = model.get("sha256")
        if expected_sha:
            actual_sha = sha256_file(path)
            item["actual_sha256"] = actual_sha
            if actual_sha.lower() != str(expected_sha).lower():
                item["status"] = "sha256_mismatch"
                results.append(item)
                continue

        item["status"] = "ok"
        results.append(item)
    return results


def fetch_ollama_tags(host: str) -> set[str]:
    request = urllib.request.Request(host.rstrip("/") + "/api/tags")
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return {
        str(model.get("name"))
        for model in payload.get("models", [])
        if model.get("name")
    }


def verify_tags(
    manifest: dict[str, Any], host: str | None
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    tags: set[str] | None = None
    error: str | None = None
    if host:
        try:
            tags = fetch_ollama_tags(host)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            error = str(exc)

    for model in manifest.get("models", []):
        ollama = model.get("ollama") or {}
        tag = ollama.get("tag")
        if not tag:
            continue
        item: dict[str, Any] = {
            "id": model.get("id"),
            "required": bool(model.get("required")),
            "tag": tag,
        }
        if not host:
            item["status"] = "not_checked"
        elif error:
            item["status"] = "check_error"
            item["error"] = error
        elif tag in tags:
            item["status"] = "ok"
        else:
            item["status"] = "missing"
        results.append(item)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="model manifest JSON",
    )
    parser.add_argument(
        "--dir",
        type=Path,
        default=Path("."),
        help="directory containing the GGUF files",
    )
    parser.add_argument(
        "--ollama-host",
        default=None,
        help="Ollama base URL, for example http://localhost:11434",
    )
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    file_results = verify_files(manifest, args.dir)
    tag_results = verify_tags(manifest, args.ollama_host)

    print(f"Manifest: {args.manifest}")
    print(f"File directory: {args.dir.resolve()}")
    print()
    print("Model files")
    print("| id | status | expected size | actual size | file |")
    print("|---|---|---:|---:|---|")
    for item in file_results:
        print(
            "| `{}` | {} | {} | {} | `{}` |".format(
                item["id"],
                item["status"],
                item.get("expected_size_bytes") or "-",
                item.get("actual_size_bytes") or "-",
                item.get("file") or "-",
            )
        )

    print()
    print("Ollama tags")
    if not args.ollama_host:
        print("(skipped; pass --ollama-host to check)")
    else:
        print(f"Host: {args.ollama_host}")
        print("| id | status | tag |")
        print("|---|---|---|")
        for item in tag_results:
            print(
                f"| `{item['id']}` | {item['status']} | `{item['tag']}` |"
            )

    failures: list[str] = []
    for item in file_results:
        if item["verify_required_file"] and item["status"] != "ok":
            failures.append(f"{item['id']}: {item['status']}")
    for item in tag_results:
        if item["required"] and item["status"] not in ("ok", "not_checked"):
            failures.append(f"{item['id']}: tag {item['status']}")

    print()
    if failures:
        print("RESULT: package NOT ready")
        for failure in failures:
            print(f"  - {failure}")
        status = 1
    else:
        print("RESULT: required artifacts verified")
        status = 0

    if args.json_out:
        payload = {
            "manifest": str(args.manifest),
            "directory": str(args.dir.resolve()),
            "ollama_host": args.ollama_host,
            "files": file_results,
            "tags": tag_results,
            "failures": failures,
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
