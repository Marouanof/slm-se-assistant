FROM python:3.11-slim

# The sandbox image is self-contained: it ships pytest, coverage, and the tiny
# target module the generated suites exercise. The backend never installs
# anything here at run time — the container is started with --network=none.
RUN pip install --no-cache-dir pytest pytest-cov "fastapi>=0.110" "httpx>=0.27"

WORKDIR /app
COPY app.py conftest.py entrypoint.sh ./
RUN chmod +x entrypoint.sh

ENTRYPOINT ["/app/entrypoint.sh"]
