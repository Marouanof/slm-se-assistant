# Running DevSLM on Docker

This is the portable copy of the DevSLM project. Everything needed to build and run
the stack is included. Inference runs on real Ollama models behind the inference
gateway — there is no mock track.

---

## 1. Prerequisites

- **Docker Engine** + **Docker Compose v2** (`docker compose version`).
- Disk: ~3 GB for images plus the model weights.
- RAM: ~4 GB free for the model track (one model is resident at a time).
- Ports free on the host: `3000`, `8000`, `8002`, `5432`, `11434`.

> Windows/macOS: Docker Desktop. Linux: Docker Engine + the `docker` CLI (the backend
> drives a nested sandbox container through `/var/run/docker.sock`, so the daemon must
> be running).

---

## 2. Folder layout

Keep the weight archive available to the compose file. It mounts `../models/archive`
into the ollama service at `/weights` by default:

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

---

## 3. Quickstart — real stack

From the project folder:

```bash
cd devslm
cp .env.example .env          # first time only
# edit .env: GITHUB_TOKEN, ADMIN_PASSWORD, optionally DEPLOY_*_URL
docker compose up -d --build
```

Import + verify the packaged model tags into Ollama once the stack is up:

```bash
make models-setup             # verify -> ollama create -> sanity check
```

Wait for all services to report healthy, then open the app:

| Service | URL |
| --- | --- |
| Frontend | http://localhost:3000 |
| Backend API | http://localhost:8000/api/health |
| Inference gateway | http://localhost:8002/v1/models |
| Ollama | http://localhost:11434 |

**Admin login:** seeded from `ADMIN_EMAIL` / `ADMIN_PASSWORD` in `.env`.

The first `--build` takes a few minutes (it builds the frontend, backend, gateway and
sandbox images and installs dependencies inside them). `frontend/node_modules` is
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

Re-run `docker compose up -d --build` after changing source or dependencies.

---

## 5. Verify the stack

```bash
# Contract test against the real inference gateway
make contract-test            # expect: CONTRACT OK

# Smoke-check the running services (models, GPU stats, backend health)
make gateway-check
```

---

## 6. Models

The default stack runs Ollama + the inference gateway, and the backend talks to the
gateway's container port (`LLM_BASE_URL=http://inference-gateway:8001`). The browser
never calls the gateway directly.

Notes:

- One model is resident at a time (`OLLAMA_MAX_LOADED_MODELS=1`, `NUM_PARALLEL=1`).
- A **3 GiB free-RAM guard** returns `503 MODEL_OVERLOADED` when the host is low on
  memory. Lower it with `RAM_GUARD_GIB` (e.g. `RAM_GUARD_GIB=1.5`) if needed.
- Real tags: `slm-qwen3-base:q4_k_m` (default) and `slm-qwen15-sft-v3:q4_k_m`.

---

## 7. Make targets

| Target | What it does |
| --- | --- |
| `make dev up` | `docker compose up --build` (full stack) |
| `make down` | `docker compose down -v` |
| `make contract-test` | assert the gateway obeys the frozen `/v1/*` contract |
| `make gateway-check` | curl smoke-test of models/gpu + contract + backend health |
| `make test` | backend pytest + frontend typecheck (host toolchain) |
| `make models-setup` | import + verify the Ollama tags |
| `make lint` | ruff + tsc |

---

## 8. Troubleshooting

- **Port already in use** — change the host-side port in `docker-compose.yml`
  (e.g. `"3001:3000"`) or stop whatever holds it.
- **Backend can't reach inference** — confirm `LLM_BASE_URL` in `.env` is
  `http://inference-gateway:8001` and the gateway is healthy.
- **`503 MODEL_OVERLOADED`** — free RAM is below the guard; close other apps or lower
  `RAM_GUARD_GIB`.
- **Ollama can't find weights** — ensure `models/archive` is a sibling of `devslm/`,
  or set `MODELS_ARCHIVE` to its absolute path, then run `make models-setup`.
- **GitHub 403** — the PAT cannot read that repository; widen its scope. The app
  surfaces the real error rather than substituting data.
- **Sandbox steps fail on Linux** — the backend needs `/var/run/docker.sock`; make sure
  the Docker daemon is running.
- **Start clean** — `docker compose down -v && docker compose up -d --build`.
