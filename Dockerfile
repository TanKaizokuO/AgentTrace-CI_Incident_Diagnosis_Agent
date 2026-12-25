# The demo server. It replays recorded model replies, so it needs no model, key or login.
FROM ghcr.io/astral-sh/uv:0.11.5-python3.13-trixie-slim
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-install-project
COPY src ./src
COPY evals ./evals
COPY docs/runbook.md ./docs/runbook.md
RUN uv sync --locked --no-editable
RUN useradd --system --no-create-home app
USER app
ENV PATH="/app/.venv/bin:$PATH" AGENTTRACE_API_REPLAY=true AGENTTRACE_API_BIND=0.0.0.0
EXPOSE 8090
CMD ["python", "-m", "agenttrace.api"]
