# job-finder in a container: a way to try it on any machine (docs/docker.md). The home
# server doesn't use it; it runs the same code from systemd units (deploy/systemd/).
#
#   docker build -t job-finder .
#   docker run --rm -v jf-data:/data job-finder init

# Stage 1: install the locked packages into /app/.venv with uv (not in the final image).
FROM ghcr.io/astral-sh/uv:0.13.10 AS uv
FROM python:3.12-slim-bookworm AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# The packages first, the code second: a code change reuses the cached package layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable

# Stage 2: Python, the virtual environment and nothing else.
FROM python:3.12-slim-bookworm
# A fixed user with no login and no home to write to: the same least privilege the
# systemd units give (User=, ProtectSystem=strict).
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin jobfinder \
    && mkdir /data && chown jobfinder /data
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    JOB_FINDER_DB=/data/job-finder.db \
    JOB_FINDER_LOG_DIR=/data/logs \
    JOB_FINDER_BACKUP_DIR=/data/backups \
    JOB_FINDER_SOURCES=/config/sources.toml \
    JOB_FINDER_CV_STYLE=/config/cv-style.toml
USER jobfinder
WORKDIR /data
VOLUME ["/data"]
ENTRYPOINT ["job-finder"]
CMD ["--help"]
