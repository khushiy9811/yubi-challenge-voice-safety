# Yubi challenge — Problem 4. One command: `make run` (Docker build + run, < 3 min).
.PHONY: run run-local setup test bench check lint type clean

IMAGE ?= voiceaudit:latest
UVRUN ?= uv run --python .venv

# Deterministic, safety-critical packages the coverage gate applies to.
COV := --cov=voiceaudit.monitors --cov=voiceaudit.verdict --cov=voiceaudit.privacy \
       --cov=voiceaudit.detectors.pii --cov=voiceaudit.detectors.validators \
       --cov=voiceaudit.detectors.facts

run:
	docker build -t $(IMAGE) .
	docker run --rm -v "$(CURDIR)/reports:/app/reports" $(IMAGE)

run-local:
	$(UVRUN) python scripts/run_pipeline.py

setup:
	uv venv --python 3.12 .venv
	uv pip install --python .venv -r requirements-dev.lock
	uv pip install --python .venv -e .

test:
	$(UVRUN) pytest -q -m "not slow" $(COV) --cov-report=term-missing --cov-fail-under=85 tests

bench:
	$(UVRUN) python -m voiceaudit.cli bench --out reports

lint:
	$(UVRUN) ruff check src tests

type:
	$(UVRUN) mypy src/voiceaudit/monitors src/voiceaudit/verdict src/voiceaudit/privacy

check: lint type test
	$(UVRUN) python scripts/check_submission.py

clean:
	rm -rf out .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
