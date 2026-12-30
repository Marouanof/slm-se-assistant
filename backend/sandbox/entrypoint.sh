#!/bin/sh
# Real sandbox entrypoint. The backend writes a JSON payload on stdin:
#   {"test_file": "...", "test_code": "...", "files": {"path": "content"}, "target": "pkg.mod"}
# The repository files are materialised under the tmpfs, then pytest + coverage
# run inside this locked-down container. Nothing is fetched from the network.
set -e

cat > /tmp/devslm_payload.json

python - <<'PY'
import json
import os

payload = json.load(open("/tmp/devslm_payload.json"))
for path, content in (payload.get("files") or {}).items():
    dest = os.path.join("/tmp", path)
    os.makedirs(os.path.dirname(dest) or "/tmp", exist_ok=True)
    with open(dest, "w") as handle:
        handle.write(content)
test_file = payload.get("test_file", "test_generated.py")
with open(os.path.join("/tmp", test_file), "w") as handle:
    handle.write(payload.get("test_code", ""))
with open("/tmp/devslm_target", "w") as handle:
    handle.write(payload.get("target", "") or "")
with open("/tmp/devslm_test_file", "w") as handle:
    handle.write(test_file)
PY

cd /tmp
export PYTHONDONTWRITEBYTECODE=1
export COVERAGE_FILE=/tmp/.coverage
export PYTHONPATH=/tmp
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"

TARGET="$(cat /tmp/devslm_target)"
TEST_FILE="$(cat /tmp/devslm_test_file)"
if [ -n "$TARGET" ]; then
    COV="--cov=$TARGET"
else
    COV="--cov=."
fi

# -v (not -q): the Tests page log must name every test PASSED/FAILED, not "..F.".
# -u: unbuffered stdout so RUN ALL streams lines live instead of in one blob at exit.
exec python -u -m pytest -v -p no:cacheprovider $COV --cov-report=term-missing "/tmp/$TEST_FILE"
