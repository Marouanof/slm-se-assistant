#!/usr/bin/env bash
# Import + verify the packaged SLM models into Ollama, then sanity-check the tags.
#
#   scripts/models_setup.sh            # verify -> import -> check
#   scripts/models_setup.sh verify     # package integrity (files + SHA256)
#   scripts/models_setup.sh import     # ollama create the two tags
#   scripts/models_setup.sh check      # ollama show + one prompt per tag
#
# The archive defaults to the handoff package and can be overridden:
#   MODELS_ARCHIVE=/path/to/archive scripts/models_setup.sh
#
# A host `ollama` install is used when present; otherwise the command runs inside
# the compose `ollama` service (start it with `make models-up`).
set -euo pipefail

ARCHIVE="${MODELS_ARCHIVE:-/home/ibrahim/Desktop/models/archive}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OLLAMA_HOST_URL="${OLLAMA_HOST_URL:-http://localhost:11434}"

TAG_BASE="slm-qwen3-base:q4_k_m"
TAG_15="slm-qwen15-sft-v3:q4_k_m"
MODELFILE_BASE="Modelfile.qwen3-base-local"
MODELFILE_15="Modelfile.qwen15-sft-v3"

die() { echo "error: $*" >&2; exit 1; }
step() { printf '\n== %s ==\n' "$*"; }

[ -d "$ARCHIVE" ] || die "archive not found: $ARCHIVE (set MODELS_ARCHIVE)"

# `ollama ...` resolved inside $ARCHIVE so the relative `FROM ./x.gguf` in the
# Modelfiles resolves, whether we use a host install or the compose container.
ollama_run() {
  if command -v ollama >/dev/null 2>&1; then
    (cd "$ARCHIVE" && ollama "$@")
  else
    (cd "$REPO_ROOT" && docker compose --profile models exec -T -w /weights ollama ollama "$@")
  fi
}

verify() {
  step "verify package · $ARCHIVE"
  command -v python3 >/dev/null 2>&1 || die "python3 not found"
  # Tag checks are skipped unless --ollama-host is reachable; file/SHA256 always checked.
  python3 "$ARCHIVE/verify_models.py" --dir "$ARCHIVE"
}

import_tags() {
  step "import Ollama tags"
  ollama_run create "$TAG_15" -f "$MODELFILE_15"
  ollama_run create "$TAG_BASE" -f "$MODELFILE_BASE"
  ollama_run list
}

check() {
  step "sanity-check tags"
  ollama_run show "$TAG_15"
  ollama_run show "$TAG_BASE"
  echo "-- one prompt against $TAG_BASE --"
  ollama_run run "$TAG_BASE" "Write a pytest test for a function add(a, b)."
  echo
  echo "To confirm the tags are visible to the app:"
  echo "  curl -s $OLLAMA_HOST_URL/api/tags | head -c 400"
}

case "${1:-all}" in
  verify) verify ;;
  import) import_tags ;;
  check)  check ;;
  all)    verify; import_tags; check ;;
  *)      die "unknown step '$1' (use: verify | import | check | all)" ;;
esac
