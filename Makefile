.PHONY: dev up down logs build test contract-test lint e2e screenshots gateway-check models-setup clean

# Host Python interpreter (override with `make PY=python ...` if needed)
PY ?= python3

## Bring the full stack up (frontend, backend, ollama, inference-gateway, postgres)
dev up:
	docker compose up --build

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=100

build:
	docker compose build

## Import + verify the packaged SLM tags into Ollama (see scripts/models_setup.sh)
models-setup:
	bash scripts/models_setup.sh

## Smoke-test the real inference-gateway (published on :8002)
gateway-check:
	@echo "== gateway /v1/models =="
	@curl -s http://localhost:8002/v1/models | head -c 400; echo
	@echo "== gateway /v1/gpu/stats =="
	@curl -s http://localhost:8002/v1/gpu/stats; echo
	@echo "== gateway contract =="
	@LLM_BASE_URL=http://localhost:8002 $(PY) scripts/contract_test.py
	@echo "== backend /api/health =="
	@curl -s http://localhost:8000/api/health; echo

## Run backend tests + frontend typecheck
test:
	cd backend && $(PY) -m pytest -q
	cd frontend && npm run typecheck

## Assert the gateway obeys the frozen /v1/* contract
contract-test:
	$(PY) scripts/contract_test.py

## Lint backend (ruff) and typecheck frontend (tsc --noEmit)
lint:
	cd backend && $(PY) -m ruff check .
	cd frontend && npm run typecheck

## Playwright end-to-end run (requires the stack to be up)
e2e:
	cd frontend && npx playwright test

## Capture README screenshots into docs/screenshots/
screenshots:
	cd frontend && npx playwright test e2e/screenshots.spec.ts

clean:
	docker compose down -v --remove-orphans
