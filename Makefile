.PHONY: help install backend test lint frontend dev build docker clean

help:
	@echo "install    install backend (dev) + frontend dependencies"
	@echo "backend    run the API on http://127.0.0.1:8000"
	@echo "frontend   run the UI on http://127.0.0.1:1420"
	@echo "test       run the backend test suite"
	@echo "lint       ruff check on the backend"
	@echo "build      production build of the frontend"
	@echo "docker     build and run backend + frontend with compose"
	@echo "clean      remove caches, build output and local databases"

install:
	cd backend && python -m pip install -e ".[dev]"
	cd frontend && npm install

backend:
	cd backend && uvicorn devora.main:app --reload --port 8000

frontend:
	cd frontend && npm run dev

test:
	cd backend && python -m pytest -q

lint:
	cd backend && python -m ruff check devora tests

build:
	cd frontend && npm run build

docker:
	docker compose up --build

clean:
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +
	rm -rf backend/.pytest_cache backend/devora.db backend/workspaces frontend/dist
