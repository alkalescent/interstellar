# DEV=1 includes dev dependencies
UV_SYNC := uv sync $(if $(DEV),--dev,--no-dev)
UV_SYNC_FROZEN := uv sync --frozen $(if $(DEV),--dev,--no-dev)

.PHONY: install ci lint type format smoke test cov build clean qr help all

help:
	@echo "Available targets:"
	@echo "  install - Install dependencies (DEV=1 for dev deps)"
	@echo "  ci      - Install with frozen lock file (DEV=1 for dev deps)"
	@echo "  lint    - Run ruff linter and formatter check"
	@echo "  type    - Run type checker (ty)"
	@echo "  format  - Run ruff formatter"
	@echo "  smoke   - Run smoke tests (NAME=./binary to test a binary)"
	@echo "  test    - Run tests with pytest"
	@echo "  cov     - Run tests with pytest and coverage"
	@echo "  build   - Build binary with Nuitka"
	@echo "  qr      - Generate QR codes for donation addresses"
	@echo "  clean   - Remove build artifacts"
	@echo "  all     - Build, smoke test, test with coverage, generate QR codes, and format"

install:
	$(UV_SYNC)

ci:
	$(UV_SYNC_FROZEN)

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

type:
	uv run --locked ty check src tests

format:
	uv run --locked ruff check . --fix
	uv run --locked ruff format .

test:
	uv run --locked python -m pytest

smoke:
	uv run --locked python tests/smoke.py $(NAME)

cov:
	uv run --locked python -m pytest --cov

build:
	bash scripts/build.sh

qr:
	uv run --locked python scripts/qr.py

clean:
	rm -rf cli.dist/ dist/ build/ *.egg-info/ .coverage coverage.xml
	rm -f nuitka-report.xml THIRD_PARTY_NOTICES.txt
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true

all: build smoke cov qr format
