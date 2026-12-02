# syntax=docker/dockerfile:1
# Privacy compliance assistant MCP server over stdio. The jurisdiction registry is bundled in the package: the
# server needs no network or write access at run time. See README.md.

FROM python:3.11-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project --no-editable --no-dev
COPY README.md LICENSE NOTICE ./
COPY src ./src
RUN uv sync --locked --no-editable --no-dev

FROM python:3.11-slim
RUN useradd --create-home --uid 10001 --shell /usr/sbin/nologin appuser
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
USER appuser
ENTRYPOINT ["privacy-mcp"]
