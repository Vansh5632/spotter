FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS dependencies
WORKDIR /build
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv==0.10.6 && uv sync --locked --no-dev --no-install-project

FROM python:3.12-slim@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH \
    DJANGO_PRODUCTION=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
COPY --from=dependencies /opt/venv /opt/venv
COPY *.py ./
COPY config/ config/
COPY journeys/ journeys/
USER 10001:10001
CMD ["gunicorn", "config.wsgi:application", "--bind=0.0.0.0:8000", "--workers=2", "--timeout=60", "--no-control-socket", "--access-logfile=-", "--access-logformat=%(m)s %(s)s %(L)s"]
