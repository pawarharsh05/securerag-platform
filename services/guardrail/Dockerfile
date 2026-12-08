# Build from the repository root: docker build -f services/guardrail/Dockerfile .
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Numeric UID so Kubernetes can verify runAsNonRoot.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

WORKDIR /srv

COPY libs/common /tmp/common
COPY services/guardrail/requirements.txt .
RUN pip install -r requirements.txt /tmp/common && rm -rf /tmp/common

COPY services/guardrail/app ./app

USER 10001
EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
