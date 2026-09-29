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

# 8000 serves the admin surface and licence checks; 8001 serves the copier,
# which accepts trade instructions from the internet. Separate ports so the two
# have different blast radii: an overload or a bug in the copier must not take
# the admin dashboard down with it.
EXPOSE 8000 8001

ENTRYPOINT ["docker/entrypoint.sh"]

# Both processes run in this one container. The API is exec'd so it is PID 1:
# when it dies the container dies rather than lingering on a dead shell, and the
# restart policy then does its job. The copier is backgrounded, so if only the
# copier dies the API keeps serving and the copier's failure shows up in the log
# rather than as a silently degraded stack.
#
# shell form is required here; the exec form cannot express "run two things".
CMD sh -c "uvicorn app.copier.main:app --host 0.0.0.0 --port 8001 & exec uvicorn app.main:app --host 0.0.0.0 --port 8000"
