# Running DevSLM on Docker

This is the portable copy of the DevSLM project. Everything needed to build and run
the stack on Docker is included. Inference is **mocked** by default so it runs on any
machine (no GPU); the real SLM model track (Ollama) is an opt-in profile.

---

## 1. Prerequisites

- **Docker Engine** + **Docker Compose v2** (`docker compose version`).
- Disk: ~1 GB for images; add ~3 GB only if you use the real-model track.
- RAM: ~2 GB free for the default (mock) stack; ~4 GB free for the real models.
- Ports free on the host: `3000`, `8000`, `8001`, `5432` (default) and `8002`, `11434`
  (real-model track only).

> Windows/macOS: Docker Desktop. Linux: Docker Engine + the `docker` CLI (the backend
> drives a nested sandbox container through `/var/run/docker.sock`, so the daemon must
> be running).

---

## 2. Folder layout on the USB

Keep the two folders **as siblings** — the compose file mounts the weight archive from
`../models/archive` by default:

```
KIOXIA/
├── devslm/            <- this project (run Docker from here)
└── models/
    └── archive/       <- GGUF weights + Modelfiles (handoff package)
```

If you move the weights elsewhere, point the stack at them explicitly:

```bash
export MODELS_ARCHIVE=/absolute/path/to/models/archive
```

(`devslm/` alone is enough for the default mocked run; the `models/` sibling is only
needed for the real-model profile in §6.)

---

## 3. Quickstart — default stack (mocked inference)

From the project folder:

```bash
cd devslm
cp .env.example .env          # first time only
docker compose up --build
```

Wait for all services to report healthy, then open the app:

| Service | URL |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000/api/health |
| Mock inference | http://localhost:8001/v1/models |

**Seeded login:** `alex@devslm.app` / `password`

The first `--build` takes a few minutes (it builds the frontend, backend and
`mock-llm` images and installs dependencies inside them). `frontend/node_modules` is
intentionally **not** shipped — it is installed inside the container.

---

## 4. Everyday commands

```bash
docker compose up -d          # start in the background
docker compose logs -f        # follow logs
docker compose stop           # stop (keeps the database volume)
docker compose down           # stop + remove containers
docker compose down -v        # stop + wipe the Postgres volume (fresh DB next start)
```

Re-run `docker compose up --build` after changing source or dependencies.

---

## 5. Verify the stack

```bash
# Contract test against the mock inference server
make contract-test            # expect: CONTRACT OK

# Smoke-check the running services
make mock-check
```

---

## 6. Optional — real model track (Ollama)

Runs the packaged SLM weights instead of the mock. Requires the `models/` sibling
folder (§2) and more RAM.

```bash
# 1. Start Ollama + the inference gateway
docker compose --profile models up -d --build

# 2. Import + verify the packaged tags into Ollama
make models-setup             # verify -> ollama create -> sanity check

# 3. Point the backend at the gateway
echo 'LLM_BASE_URL=http://inference-gateway:8001' >> .env
docker compose up -d backend  # restart the backend to pick up the URL
```

Verify the real gateway (published on `:8002`):

```bash
make gateway-check            # models/gpu/jobs + CONTRACT OK
```

Notes:

- One model is resident at a time (`OLLAMA_MAX_LOADED_MODELS=1`, `NUM_PARALLEL=1`).
- A **3 GiB free-RAM guard** returns `503 MODEL_OVERLOADED` when the host is low on
  memory. Lower it with `RAM_GUARD_GIB` (e.g. `RAM_GUARD_GIB=1.5`) if needed.
- Switch back to the mock by setting `LLM_BASE_URL=http://mock-llm:8001` and restarting
  the backend. The browser never calls the gateway directly — only the backend does.

---

## 7. Make targets

| Target | What it does |
| --- | --- |
| `make dev up` | `docker compose up --build` (full stack) |
| `make down` | `docker compose down -v` |
| `make contract-test` | assert the mock obeys the frozen `/v1/*` contract |
| `make mock-check` | curl smoke-test of models/gpu/jobs + backend health |
| `make test` | backend pytest + frontend typecheck (host toolchain) |
| `make models-up` | start only the `ollama` + `inference-gateway` services |
| `make models-setup` | import + verify the Ollama tags |
| `make models-down` | stop the real-model services |
| `make gateway-check` | smoke + contract test against the gateway on `:8002` |

---

## 8. Troubleshooting

- **Port already in use** — change the host-side port in `docker-compose.yml`
  (e.g. `"3001:3000"`) or stop whatever holds it.
- **Backend can't reach inference** — confirm `LLM_BASE_URL` in `.env` matches the
  service you started (`mock-llm:8001` default, `inference-gateway:8001` for models).
- **`503 MODEL_OVERLOADED`** — free RAM is below the guard; close other apps or lower
  `RAM_GUARD_GIB`.
- **`models` profile fails to find weights** — ensure `models/archive` is a sibling of
  `devslm/`, or set `MODELS_ARCHIVE` to its absolute path.
- **Sandbox steps fail on Linux** — the backend needs `/var/run/docker.sock`; make sure
  the Docker daemon is running.
- **Start clean** — `docker compose down -v && docker compose up --build`.
