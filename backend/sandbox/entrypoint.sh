#!/bin/sh
# Real sandbox entrypoint. The generated test file arrives on stdin, is written
# to the tmpfs, then executed with pytest + coverage inside this locked-down
# container. Nothing is fetched from the network.
set -e

cp /app/app.py /tmp/app.py
cp /app/conftest.py /tmp/conftest.py
cat > /tmp/test_generated.py

cd /tmp
export PYTHONDONTWRITEBYTECODE=1
export COVERAGE_FILE=/tmp/.coverage
export PYTHONPATH=/tmp

exec python -m pytest -q -p no:cacheprovider \
    --cov=app --cov-report=term-missing /tmp/test_generated.py
