FROM python:3.12-slim AS dependencies
WORKDIR /app
RUN pip install --no-cache-dir poetry==2.2.1 && python -m venv --without-pip /opt/venv
ENV VIRTUAL_ENV=/opt/venv PATH="/opt/venv/bin:$PATH"
COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root --no-interaction

FROM python:3.12-slim
WORKDIR /app
ENV PATH="/opt/venv/bin:$PATH" PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN python -m pip uninstall -y pip && useradd --uid 10001 --no-create-home app && mkdir certs
COPY --from=dependencies /opt/venv /opt/venv
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini .
COPY scripts/generate_keys.py ./scripts/
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health/ready', timeout=2).close()"]
CMD ["sh", "-ec", "alembic upgrade head && exec python -m app.run"]
