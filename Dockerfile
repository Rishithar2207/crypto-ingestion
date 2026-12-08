FROM python:3.12-slim

# No .pyc files, unbuffered logs (so scheduler/uvicorn output shows up immediately).
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Install dependencies first so this layer is cached when only code changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Unprivileged user to run the app.
RUN groupadd --system app && useradd --system --gid app --no-create-home app \
    && chown app:app /app

COPY --chown=app:app app/ ./app/
COPY --chown=app:app tests/ ./tests/

USER app

EXPOSE 8000

# DATABASE_URL must be supplied at runtime (docker compose sets it).
# PORT defaults to 8000; platforms such as Render inject their own.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
