FROM python:3.11-slim

# The sandbox image is self-contained: it ships pytest, coverage, and a few common
# libraries so generated tests can import them. The backend never installs
# anything here at run time — the container is started with --network=none and the
# real repository files are supplied on stdin by entrypoint.sh.
# PyQt6/yt-dlp/requests/bs4 are included because the connected repositories'
# code imports them at module level; without them collection fails with
# ModuleNotFoundError before a single test can run. Qt runs headless via
# QT_QPA_PLATFORM=offscreen (see entrypoint.sh).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libegl1 libxkbcommon0 libdbus-1-3 libfontconfig1 \
        libglib2.0-0 libpulse0 libxcb-cursor0 libxcb-xinerama0 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pytest pytest-cov "fastapi>=0.110" "httpx>=0.27" \
        requests beautifulsoup4 lxml yt-dlp PyQt6

WORKDIR /app
COPY entrypoint.sh ./
RUN chmod +x entrypoint.sh

ENTRYPOINT ["/app/entrypoint.sh"]
