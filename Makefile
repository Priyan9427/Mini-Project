.PHONY: help test test-v build dev-api dev-frontend lint clean docker-up docker-down

help: ## Show this help message
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

test: ## Run all backend tests (excluding real_noaa integration)
	python -m pytest tests/ -m "not real_noaa" -q --tb=short

test-v: ## Run tests with verbose output
	python -m pytest tests/ -m "not real_noaa" -v --tb=short

build: ## Build the React frontend
	cd frontend && npm run build

dev-api: ## Start the FastAPI dev server (port 8000)
	uvicorn oceanx.api.main:app --reload --port 8000 --env-file .env

dev-frontend: ## Start the React dev server (port 5173)
	cd frontend && npm run dev

lint: ## Run ruff linter on backend code
	ruff check oceanx/ tests/ --select E,W,F,I

clean: ## Remove Python cache files and build artifacts
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	find . -name ".pytest_cache" -type d -exec rm -rf {} + 2>/dev/null || true

docker-up: ## Start full stack with Docker Compose
	docker compose up -d --build

docker-down: ## Stop Docker Compose services
	docker compose down
