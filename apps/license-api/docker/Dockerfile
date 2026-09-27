FROM python:3.12-slim

# Pinned rather than :latest -- a mutable base here silently changes the
# toolchain that builds the image.
COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /bin/uv

WORKDIR /app

# Enable bytecode compilation
ENV UV_COMPILE_BYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PATH="/app/.venv/bin:$PATH"

# Copy dependency specifications and install
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

# Copy application code, migrations, and entrypoint
COPY app/ app/
COPY alembic/ alembic/
COPY alembic.ini ./
COPY scripts/ scripts/
COPY docker/entrypoint.sh docker/entrypoint.sh

# Run unprivileged. The previous image ran as root, so any RCE in the API gave
# an attacker root inside the container.
RUN chmod +x docker/entrypoint.sh \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

ENTRYPOINT ["docker/entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
