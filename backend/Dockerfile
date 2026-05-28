FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV HOME=/home/user
ENV PATH="/home/user/.local/bin:/app/.venv/bin:$PATH"
ENV ENVIRONMENT=production
ENV PORT=7860

RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq-dev gcc libc6-dev python3-dev libgl1 libglib2.0-0 tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -u 1000 user
WORKDIR /app
RUN chown -R user:user /app
USER user

COPY --chown=user:user pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY --chown=user:user . .

RUN mkdir -p /home/user/data /home/user/chroma_db

EXPOSE 7860

CMD ["sh", "-c", "uv run alembic upgrade head && uv run uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
