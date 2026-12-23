FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# git is required by the Version Control Engine; keep the image minimal otherwise.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
COPY devora ./devora
RUN pip install --upgrade pip && pip install .

RUN useradd --create-home --uid 10001 devora \
    && mkdir -p /data && chown -R devora:devora /data /app
USER devora

EXPOSE 8000
CMD ["uvicorn", "devora.main:app", "--host", "0.0.0.0", "--port", "8000"]
