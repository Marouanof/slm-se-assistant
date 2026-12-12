FROM python:3.11-slim

# The sandbox image is self-contained: it ships pytest, coverage, and a few common
# libraries so generated tests can import them. The backend never installs
# anything here at run time — the container is started with --network=none and the
# real repository files are supplied on stdin by entrypoint.sh.
RUN pip install --no-cache-dir pytest pytest-cov "fastapi>=0.110" "httpx>=0.27"

WORKDIR /app
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

ENTRYPOINT ["/app/entrypoint.sh"]
