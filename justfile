# Deterministic checks only; nothing here makes paid model calls.

default: check

sync:
    uv sync

test:
    uv run pytest

doctest:
    uv run pytest --doctest-modules src

lint:
    uv run ruff check src tests
    uv run ruff format --check src tests

format:
    uv run ruff format src tests
    uv run ruff check --fix src tests

mypy:
    uv run mypy src

browser:
    uv run playwright install chromium

# Real launcher, prover, approval UI and receipts with a fake coder (no model calls).
test-browser: browser
    CLAUZ3_BENCHMARK_BROWSER_TESTS=1 uv run pytest tests/test_browser_integration.py

check: lint mypy test
