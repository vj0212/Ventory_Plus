.PHONY: setup dev test test-backend test-pipeline test-frontend docker-up docker-down

setup:        ## install userspace Python/Node/Mongo + dependencies
	./scripts/setup.sh

dev:          ## start MongoDB + FastAPI (:8001) + Vite (:3000)
	./scripts/dev.sh

test: test-pipeline test-backend

test-pipeline:
	cd pipeline && .venv/bin/python -m pytest

test-backend:
	cd backend && .venv/bin/python -m pytest

test-frontend:
	cd frontend && yarn typecheck

docker-up:    ## full lakehouse stack (needs ~8 GB RAM for Docker)
	cd pipeline && docker compose up -d --build

docker-down:
	cd pipeline && docker compose down -v
