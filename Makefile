.PHONY: dev up down logs build test contract-test lint e2e screenshots mock-check clean models-up models-down models-setup gateway-check

# Host Python interpreter (override with `make PY=python ...` if needed)
PY ?= python3

## Bring the full stack up (frontend, backend, mock-llm, postgres)
dev up:
	docker compose up --build

## Bring up the real-model track (ollama + inference-gateway) on top of the stack
models-up:
	docker compose --profile models up -d --build ollama inference-gateway

## Stop the real-model track
models-down:
	docker compose --profile models stop ollama inference-gateway

## Import + verify the packaged SLM tags into Ollama (see scripts/models_setup.sh)
models-setup:
	bash scripts/models_setup.sh

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=100

build:
	docker compose build

## Smoke-test the mock contract with curl
mock-check:
	@echo "== mock /v1/models =="
	@curl -s http://localhost:8001/v1/models | head -c 300; echo
	@echo "== mock /v1/gpu/stats =="
	@curl -s http://localhost:8001/v1/gpu/stats; echo
	@echo "== mock /v1/jobs =="
	@curl -s http://localhost:8001/v1/jobs | head -c 300; echo
	@echo "== backend /api/health =="
	@curl -s http://localhost:8000/api/health; echo

## Smoke-test the real inference-gateway (published on :8002; requires `make models-up`)
gateway-check:
	@echo "== gateway /v1/models =="
	@curl -s http://localhost:8002/v1/models | head -c 400; echo
	@echo "== gateway /v1/gpu/stats =="
	@curl -s http://localhost:8002/v1/gpu/stats; echo
	@echo "== gateway /v1/jobs =="
	@curl -s http://localhost:8002/v1/jobs | head -c 400; echo
	@echo "== gateway contract =="
	@LLM_BASE_URL=http://localhost:8002 $(PY) scripts/contract_test.py

## Run backend + frontend unit tests
test:
	cd backend && $(PY) -m pytest -q
	cd frontend && npm run typecheck

## Assert the mock still obeys the frozen /v1/* contract (mock-llm must be up)
contract-test:
	$(PY) scripts/contract_test.py

## Lint backend (ruff) and typecheck frontend (tsc --noEmit)
lint:
	cd backend && $(PY) -m ruff check .
	cd frontend && npm run typecheck

## Playwright end-to-end demo script (requires the stack to be up)
e2e:
	cd frontend && npx playwright test

## Capture README screenshots into docs/screenshots/
screenshots:
	cd frontend && npx playwright test e2e/screenshots.spec.ts

clean:
	docker compose down -v --remove-orphans
