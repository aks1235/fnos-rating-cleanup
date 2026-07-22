# Dockerfile:多阶段构建(uv sync → 复制代码 → ENTRYPOINT)
FROM python:3.13-slim AS builder
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install --no-cache-dir uv && uv sync --frozen --no-dev

FROM python:3.13-slim
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY . /app
ENV PATH="/app/.venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
VOLUME ["/media/cloud", "/data", "/output"]
ENTRYPOINT ["python", "cleanup.py"]
