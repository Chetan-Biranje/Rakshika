FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apk upgrade --no-cache \
    && addgroup -S app \
    && adduser -S -G app -h /app app

COPY pyproject.toml README.md ./
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./

RUN python -m pip install --upgrade pip "setuptools>=84.1.0" \
    && python -m pip install . \
    && python -m pip install --upgrade "setuptools>=84.1.0" \
    && python -m pip check \
    && python -m pip uninstall -y pip setuptools \
    && rm -rf /usr/local/lib/python3.12/site-packages/pip* /usr/local/bin/pip*

USER app
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)"

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn universal_os.main:app --host 0.0.0.0 --port 8000"]
