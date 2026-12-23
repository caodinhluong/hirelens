.PHONY: up down test-unit test-web test-integration test-stress test-e2e test-all lint

DATABASE_URL ?= postgresql://hirelens:hirelens_dev@127.0.0.1:5438/hirelens
PYTHON ?= .venv/bin/python

up:
	docker compose up -d --build

down:
	docker compose down -v

lint:
	cd apps/web && npm run typecheck

test-unit:
	cd apps/api && $(PYTHON) -m pytest tests/test_engine.py -v --cov=app.engine --cov=app.auth --cov-report=term-missing --cov-fail-under=90

test-web:
	cd apps/web && npm test && npm run build

test-integration:
	cd apps/api && DATABASE_URL=$(DATABASE_URL) $(PYTHON) -m pytest tests/test_integration.py -v

test-stress:
	cd apps/api && DATABASE_URL=$(DATABASE_URL) $(PYTHON) -m pytest tests/test_stress.py -v

test-e2e:
	cd apps/web && npm run test:e2e

test-all: test-unit test-web test-integration test-stress test-e2e
