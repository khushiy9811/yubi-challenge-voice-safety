# Pinned base. For a fully reproducible build, pin by digest in CI:
#   FROM python:3.12.7-slim-bookworm@sha256:<digest>
FROM python:3.12.7-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Non-root user; the auditor must never run as root.
RUN useradd --create-home --uid 10001 auditor

# Copy the lockfile first so the dependency layer is cached across code changes.
COPY requirements.lock pyproject.toml README.md ./
# Retries + a generous timeout so a slow or flaky mirror does not fail the build.
RUN pip install --timeout 180 --retries 10 -r requirements.lock

COPY src ./src
COPY policies ./policies
COPY schemas ./schemas
COPY scripts ./scripts

RUN pip install --no-deps -e . && mkdir -p reports data/sample && chown -R auditor /app

USER auditor

# Default: the end-to-end demo pipeline (generate sample -> train -> audit
# held-out test + 10k fleet slice -> metrics -> reports/). Target < 3 min.
CMD ["python", "scripts/run_pipeline.py"]
